"""Tiny real-process checks for the run-owned process tree boundary."""

from __future__ import annotations

import ctypes
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

_PARENT_CODE = """
import json, os, pathlib, subprocess, sys, time
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
pathlib.Path(sys.argv[1]).write_text(json.dumps({'parent': os.getpid(), 'child': child.pid}))
if sys.argv[2] == 'exit':
    sys.exit(7)
time.sleep(30)
"""


def _module():
    return importlib.import_module("app.services.owned_process")


def _wait_until(predicate, message, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    pytest.fail(message)


class _Observer:
    """Hold a Windows identity handle so PID reuse cannot fool assertions."""

    def __init__(self, pid):
        self.pid = pid
        self.handle = None
        if os.name == "nt":
            from ctypes import wintypes

            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            self.kernel.OpenProcess.restype = wintypes.HANDLE
            self.kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            self.kernel.WaitForSingleObject.restype = wintypes.DWORD
            self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.kernel.CloseHandle.restype = wintypes.BOOL
            self.handle = self.kernel.OpenProcess(0x00100000, False, pid)
            assert self.handle, "test child must be alive before cleanup"

    def running(self):
        if self.handle is not None:
            return self.kernel.WaitForSingleObject(self.handle, 0) == 258
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        # A killed grandchild can await its new parent's reap on Linux.
        stat = Path(f"/proc/{self.pid}/stat")
        if stat.exists():
            return stat.read_text().split(")", 1)[1].split()[0] != "Z"
        return True

    def close(self):
        if self.handle is not None:
            assert self.kernel.CloseHandle(self.handle)
            self.handle = None


@pytest.mark.parametrize("caller_reason", ["timeout", "cancelled"])
def test_stop_and_wait_stops_descendants_and_reaps_parent(tmp_path, caller_reason):
    owned = _module().OwnedProcess.start(
        [sys.executable, "-c", _PARENT_CODE, str(tmp_path / "pids.json"), "sleep"],
        cwd=str(tmp_path),
        env=os.environ.copy(),
    )
    observers = []
    try:
        _wait_until((tmp_path / "pids.json").exists, "tiny parent did not start")
        pids = json.loads((tmp_path / "pids.json").read_text())
        observers = [_Observer(pids["parent"]), _Observer(pids["child"])]
        assert all(observer.running() for observer in observers), caller_reason
        assert owned.poll() is None
        owned.stop_and_wait()
        # No extra grace period after returning the admission slot is allowed.
        assert not any(observer.running() for observer in observers)
        assert owned.poll() is not None
        if os.name == "posix":
            with pytest.raises(ChildProcessError):
                os.waitpid(pids["parent"], os.WNOHANG)
        owned.stop_and_wait()
    finally:
        owned.stop_and_wait()
        for observer in observers:
            observer.close()


def test_normal_leader_exit_still_cleans_up_surviving_child(tmp_path):
    owned = _module().OwnedProcess.start(
        [sys.executable, "-c", _PARENT_CODE, str(tmp_path / "pids.json"), "exit"],
        cwd=str(tmp_path),
        env=os.environ.copy(),
    )
    child = None
    try:
        _wait_until((tmp_path / "pids.json").exists, "tiny parent did not write child PID")
        pids = json.loads((tmp_path / "pids.json").read_text())
        child = _Observer(pids["child"])
        _wait_until(lambda: owned.poll() is not None, "leader did not exit")
        assert owned.poll() == 7
        assert child.running()
        owned.stop_and_wait()
        assert not child.running()
        assert owned.poll() == 7
        owned.stop_and_wait()
    finally:
        owned.stop_and_wait()
        if child is not None:
            child.close()


def test_environment_cwd_and_shell_metacharacters_are_literal_arguments(tmp_path):
    marker = tmp_path / "argument.json"
    literal = "space & echo unexpected > injected.txt"
    child_env = os.environ.copy()
    child_env["TREEQ_OWNERSHIP_TEST"] = "exact-value"
    code = (
        "import json, os, pathlib, sys; "
        "pathlib.Path(sys.argv[1]).write_text(json.dumps("
        "[os.getcwd(), os.environ['TREEQ_OWNERSHIP_TEST'], sys.argv[2]]))"
    )
    owned = _module().OwnedProcess.start(
        [sys.executable, "-c", code, str(marker), literal],
        cwd=str(tmp_path),
        env=child_env,
    )
    try:
        _wait_until(lambda: owned.poll() is not None, "tiny argument process did not exit")
        assert owned.poll() == 0
        assert json.loads(marker.read_text()) == [str(tmp_path), "exact-value", literal]
        assert not (tmp_path / "injected.txt").exists()
    finally:
        owned.stop_and_wait()


def test_startup_failure_is_a_controlled_error(tmp_path):
    module = _module()
    with pytest.raises(module.ProcessOwnershipError) as failure:
        module.OwnedProcess.start(
            [str(tmp_path / "missing-executable")], cwd=str(tmp_path), env=os.environ.copy()
        )
    assert failure.value.cleanup_confirmed is True


def test_discarded_output_does_not_block_completion(tmp_path):
    owned = _module().OwnedProcess.start(
        [sys.executable, "-c", "import os; os.write(1, b'x' * 262144); os.write(2, b'y' * 262144)"],
        cwd=str(tmp_path),
        env=os.environ.copy(),
    )
    try:
        _wait_until(lambda: owned.poll() is not None, "child output blocked on a captured pipe")
        assert owned.poll() == 0
        assert owned._process.stdout is None
        assert owned._process.stderr is None
    finally:
        owned.stop_and_wait()


def test_cleanup_leaves_unrelated_service_child_alive(tmp_path):
    unrelated = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    owned = None
    try:
        owned = _module().OwnedProcess.start(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            cwd=str(tmp_path),
            env=os.environ.copy(),
        )
        owned.stop_and_wait()
        assert unrelated.poll() is None
    finally:
        if owned is not None:
            owned.stop_and_wait()
        unrelated.kill()
        unrelated.wait(timeout=5)
        if os.name == "nt":
            unrelated._handle.Close()


@pytest.mark.parametrize("command", [[], "echo unsafe", ["\x00"]])
def test_invalid_command_is_rejected_before_start(tmp_path, command):
    module = _module()
    with pytest.raises(module.ProcessOwnershipError):
        module.OwnedProcess.start(command, cwd=str(tmp_path), env=os.environ.copy())


@pytest.mark.skipif(os.name != "nt", reason="Windows job ownership boundary")
@pytest.mark.parametrize("failure_step", ["assign", "resume"])
def test_windows_ownership_failure_reaps_suspended_child(tmp_path, monkeypatch, failure_step):
    module = _module()
    created = []
    real_popen = subprocess.Popen

    def recording_popen(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        created.append(process)
        return process

    def fail_ownership(self, process):
        raise module.ProcessOwnershipError("test ownership unavailable")

    monkeypatch.setattr(module.subprocess, "Popen", recording_popen)
    monkeypatch.setattr(module._WindowsJob, failure_step, fail_ownership)
    with pytest.raises(module.ProcessOwnershipError):
        module.OwnedProcess.start(
            [sys.executable, "-c", "import pathlib; pathlib.Path('should-not-run').touch()"],
            cwd=str(tmp_path),
            env=os.environ.copy(),
        )
    assert len(created) == 1
    assert created[0].returncode is not None
    assert created[0]._handle.closed
    assert not (tmp_path / "should-not-run").exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows native handle lifecycle")
def test_stop_closes_process_and_job_handles(tmp_path):
    owned = _module().OwnedProcess.start(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        cwd=str(tmp_path),
        env=os.environ.copy(),
    )
    process_handle = owned._process._handle
    try:
        owned.stop_and_wait()
        assert process_handle.closed
        assert owned._job._handle is None
        assert owned._job._port is None
        owned.stop_and_wait()
    finally:
        owned.stop_and_wait()


@pytest.mark.skipif(os.name != "nt", reason="Windows job cleanup failure")
def test_failed_completion_wait_retains_ownership_for_retry(tmp_path, monkeypatch):
    module = _module()
    owned = module.OwnedProcess.start(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        cwd=str(tmp_path),
        env=os.environ.copy(),
    )
    real_wait = owned._job.terminate_and_wait

    def fail_wait():
        raise module.ProcessOwnershipError("test completion wait failed")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(owned._job, "terminate_and_wait", fail_wait)
            with pytest.raises(module.ProcessOwnershipError):
                owned.stop_and_wait()
            assert not owned._closed
            assert owned._job._handle is not None
            assert not owned._process._handle.closed
        real_wait()
        owned.stop_and_wait()
        assert owned.poll() is not None
        assert owned._job._handle is None
    finally:
        owned.stop_and_wait()


@pytest.mark.skipif(os.name != "nt", reason="Windows suspended startup cleanup")
def test_startup_cleanup_error_is_controlled_and_still_reaps_child(tmp_path, monkeypatch):
    module = _module()
    created = []
    real_popen = subprocess.Popen

    def recording_popen(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        real_kill = process.kill

        def kill_then_error():
            real_kill()
            raise OSError("test termination acknowledgement failed")

        monkeypatch.setattr(process, "kill", kill_then_error)
        created.append(process)
        return process

    def fail_assign(self, process):
        raise module.ProcessOwnershipError("test assignment failed")

    monkeypatch.setattr(module.subprocess, "Popen", recording_popen)
    monkeypatch.setattr(module._WindowsJob, "assign", fail_assign)
    try:
        with pytest.raises(module.ProcessOwnershipError) as failure:
            module.OwnedProcess.start(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                cwd=str(tmp_path),
                env=os.environ.copy(),
            )
        assert failure.value.cleanup_confirmed is False
        assert created[0].returncode is not None
        assert created[0]._handle.closed
    finally:
        for process in created:
            process.wait(timeout=5)
            process._handle.Close()
