"""Own the lifetime of a trusted CLI and its inheriting child processes.

Call ``stop_and_wait`` even after ``poll`` reports normal completion. Windows
uses a non-inheritable Job Object; POSIX uses a new session/process group and
keeps the leader unreaped until group cleanup, preventing PGID reuse. POSIX
requires Linux procfs to verify that group members have stopped. This boundary
does not sandbox a hostile executable that deliberately escapes a POSIX session.
"""

from __future__ import annotations

import ctypes
import os
import signal
import subprocess
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, cast

_CREATE_SUSPENDED = 0x00000004
_CREATE_NO_WINDOW = 0x08000000
_KILL_ON_JOB_CLOSE = 0x00002000
_CLEANUP_TIMEOUT = 5.0
# Typeshed omits native APIs on the opposite platform. Dynamic types stay at
# these OS boundaries; process arguments and the public interface stay typed.
_windows: Any = ctypes
_posix: Any = os
_posix_signal: Any = signal


class ProcessOwnershipError(RuntimeError):
    """Ownership could not be established or cleanup could not be verified."""

    def __init__(self, message: str, *, cleanup_confirmed: bool = True) -> None:
        super().__init__(message)
        # start() returns no owner on failure. Tell its caller when resources
        # must remain held because the just-created child's cleanup is uncertain.
        self.cleanup_confirmed = cleanup_confirmed


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("per_process_time", ctypes.c_longlong),
        ("per_job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD),
        ("minimum_working_set", ctypes.c_size_t),
        ("maximum_working_set", ctypes.c_size_t),
        ("active_process_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority_class", wintypes.DWORD),
        ("scheduling_class", wintypes.DWORD),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [
        (name, ctypes.c_ulonglong)
        for name in (
            "read_operations",
            "write_operations",
            "other_operations",
            "read_bytes",
            "write_bytes",
            "other_bytes",
        )
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits),
        ("io", _IoCounters),
        ("process_memory_limit", ctypes.c_size_t),
        ("job_memory_limit", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t),
        ("peak_job_memory", ctypes.c_size_t),
    ]


class _CompletionPort(ctypes.Structure):
    _fields_ = [
        ("key", ctypes.c_void_p),
        ("port", wintypes.HANDLE),
    ]


def _native_error(operation: str) -> ProcessOwnershipError:
    error = _windows.get_last_error()
    return ProcessOwnershipError(f"Process ownership {operation} failed (OS error {error})")


class _WindowsJob:
    def __init__(self) -> None:
        # ctypes' Windows API is loaded lazily so this module also imports on POSIX.
        self._kernel: Any = _windows.WinDLL("kernel32", use_last_error=True)
        self._resume: Any = _windows.WinDLL("ntdll").NtResumeProcess
        self._resume.argtypes = [wintypes.HANDLE]
        self._resume.restype = wintypes.LONG
        self._kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self._kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self._kernel.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        self._kernel.SetInformationJobObject.restype = wintypes.BOOL
        self._kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self._kernel.AssignProcessToJobObject.restype = wintypes.BOOL
        self._kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self._kernel.TerminateJobObject.restype = wintypes.BOOL
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.CloseHandle.restype = wintypes.BOOL
        self._kernel.CreateIoCompletionPort.argtypes = [
            wintypes.HANDLE,
            wintypes.HANDLE,
            ctypes.c_size_t,
            wintypes.DWORD,
        ]
        self._kernel.CreateIoCompletionPort.restype = wintypes.HANDLE
        self._kernel.GetQueuedCompletionStatus.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.POINTER(ctypes.c_void_p),
            wintypes.DWORD,
        ]
        self._kernel.GetQueuedCompletionStatus.restype = wintypes.BOOL
        self._port: int | None = None
        self._empty_notified = False
        self._handle: int | None = self._kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise _native_error("job creation")
        limits = _ExtendedLimits()
        limits.basic.flags = _KILL_ON_JOB_CLOSE
        if not self._kernel.SetInformationJobObject(
            self._handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            error = _native_error("job limits")
            self.close()
            raise error
        self._port = self._kernel.CreateIoCompletionPort(wintypes.HANDLE(-1), None, 0, 1)
        if not self._port:
            error = _native_error("completion port creation")
            self.close()
            raise error
        completion = _CompletionPort(self._handle, self._port)
        if not self._kernel.SetInformationJobObject(
            self._handle, 7, ctypes.byref(completion), ctypes.sizeof(completion)
        ):
            error = _native_error("completion port association")
            self.close()
            raise error

    def assign(self, process: subprocess.Popen[bytes]) -> None:
        if not self._kernel.AssignProcessToJobObject(self._handle, cast(Any, process)._handle):
            raise _native_error("job assignment")

    def resume(self, process: subprocess.Popen[bytes]) -> None:
        # Popen closes the primary thread handle. Resume the suspended process
        # only after successful assignment, using the native process handle.
        status = int(self._resume(cast(Any, process)._handle))
        if status < 0:
            raise ProcessOwnershipError(f"Process ownership resume failed (NTSTATUS {status})")

    def terminate_and_wait(self) -> None:
        if not self._kernel.TerminateJobObject(self._handle, 1):
            raise _native_error("job termination")
        deadline = time.monotonic() + _CLEANUP_TIMEOUT
        # ActiveProcesses accounting alone can reach zero before descendant
        # process handles become signaled. Use the job's completion notification.
        while not self._empty_notified:
            remaining_ms = max(0, int((deadline - time.monotonic()) * 1000))
            if not remaining_ms:
                raise ProcessOwnershipError(
                    "Owned process tree did not stop before cleanup deadline"
                )
            message, key, value = wintypes.DWORD(), ctypes.c_size_t(), ctypes.c_void_p()
            if not self._kernel.GetQueuedCompletionStatus(
                self._port,
                ctypes.byref(message),
                ctypes.byref(key),
                ctypes.byref(value),
                remaining_ms,
            ):
                raise _native_error("job completion wait")
            self._empty_notified = key.value == self._handle and message.value == 4

    def close(self) -> None:
        if self._handle is not None:
            if not self._kernel.CloseHandle(self._handle):
                raise _native_error("job handle close")
            self._handle = None
        if self._port is not None:
            if not self._kernel.CloseHandle(self._port):
                raise _native_error("completion port close")
            self._port = None


def _close_process_handle(process: subprocess.Popen[bytes]) -> None:
    if os.name == "nt":
        cast(Any, process)._handle.Close()


def _posix_group_stopped(leader_pid: int) -> bool:
    """Check live group members while the unreaped leader pins its identity."""
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
        except FileNotFoundError:
            continue
        # stat fields after comm: state, ppid, pgrp, session. Zombies cannot run
        # or create more descendants; grandchildren are reaped by their new parent.
        if int(fields[2]) == leader_pid and fields[0] not in {"Z", "X"}:
            return False
    return True


class OwnedProcess:
    """Service-owned CLI lifetime; cleanup failures must keep admission closed."""

    def __init__(self, process: subprocess.Popen[bytes], job: _WindowsJob | None) -> None:
        self._process = process
        self._job = job
        self._closed = False
        self._returncode: int | None = None

    @classmethod
    def start(cls, command: list[str], *, cwd: str, env: dict[str, str]) -> OwnedProcess:
        """Start trusted service-selected arguments with no shell or pipe capture."""
        if (
            not isinstance(command, list)
            or not command
            or not command[0]
            or any(not isinstance(argument, str) or "\x00" in argument for argument in command)
        ):
            raise ProcessOwnershipError("A nonempty argument array is required")
        if os.name not in {"nt", "posix"}:
            raise ProcessOwnershipError("Process tree ownership is unavailable on this OS")
        if os.name == "posix" and (
            not all(hasattr(os, name) for name in ("waitid", "WNOWAIT", "P_PID", "WEXITED"))
            or not Path("/proc/self/stat").is_file()
        ):
            raise ProcessOwnershipError("POSIX process ownership requires waitid and Linux procfs")
        job = None
        process = None
        try:
            job = _WindowsJob() if os.name == "nt" else None
            process = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                start_new_session=os.name == "posix",
                creationflags=(_CREATE_SUSPENDED | _CREATE_NO_WINDOW) if job is not None else 0,
            )
            if job is not None:
                job.assign(process)
                job.resume(process)
            return cls(process, job)
        except (OSError, TypeError, ValueError, AttributeError, ProcessOwnershipError) as exc:
            # On Windows the child is suspended and cannot have created children
            # if assignment failed. If resume failed, it is already job-owned.
            try:
                try:
                    if process is not None:
                        try:
                            process.kill()
                        finally:
                            # Even an OS termination error can race with child
                            # exit. Reap and close its handle before reporting it.
                            process.wait(timeout=_CLEANUP_TIMEOUT)
                            _close_process_handle(process)
                finally:
                    if job is not None:
                        job.close()
            except (
                OSError,
                ValueError,
                subprocess.TimeoutExpired,
                ProcessOwnershipError,
            ) as cleanup:
                raise ProcessOwnershipError(
                    "Failed startup cleanup could not be verified", cleanup_confirmed=False
                ) from cleanup
            if isinstance(exc, ProcessOwnershipError):
                raise
            raise ProcessOwnershipError("Owned process could not be started") from exc

    def poll(self) -> int | None:
        """Report leader exit without releasing ownership of surviving children."""
        if self._closed or self._returncode is not None:
            return self._returncode
        try:
            if self._job is not None:
                self._returncode = self._process.poll()
            else:
                result = _posix.waitid(
                    _posix.P_PID,
                    self._process.pid,
                    _posix.WEXITED | _posix.WNOHANG | _posix.WNOWAIT,
                )
                if result is not None:
                    self._returncode = (
                        int(result.si_status)
                        if result.si_code == _posix.CLD_EXITED
                        else -int(result.si_status)
                    )
            return self._returncode
        except OSError as exc:
            raise ProcessOwnershipError("Owned process state could not be read") from exc

    def stop_and_wait(self) -> None:
        """Kill inheriting descendants, reap the leader and close native handles.

        Idempotent on success. On error the ownership object remains open for a
        retry; the caller must retain its permit and scratch and must not publish.
        """
        if self._closed:
            return
        try:
            if self._job is not None:
                self._job.terminate_and_wait()
            else:
                _posix.killpg(self._process.pid, _posix_signal.SIGKILL)
                deadline = time.monotonic() + _CLEANUP_TIMEOUT
                while not _posix_group_stopped(self._process.pid):
                    if time.monotonic() >= deadline:
                        raise ProcessOwnershipError("Owned process group did not stop")
                    time.sleep(0.01)
            self._returncode = self._process.wait(timeout=_CLEANUP_TIMEOUT)
            _close_process_handle(self._process)
            if self._job is not None:
                self._job.close()
            self._closed = True
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            raise ProcessOwnershipError("Owned process cleanup could not be verified") from exc
