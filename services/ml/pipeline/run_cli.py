"""Isolated v2 CLI: exact bound bundle, atomic publication, no overwrite."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import treeq_contracts
from pydantic import ValidationError
from treeq_contracts import RunRequest, digest
from treeq_contracts.bundle import RunBundle, parse_run_bundle
from treeq_contracts.report import RuntimeIdentity

from pipeline.io.point_cloud import PointCloudInputError, ReadLimits, read_point_cloud
from pipeline.protocols.isolated_tree import IsolatedProtocolError, analyze_isolated_tree

DEFAULT_LIMITS = ReadLimits(10 * 1024 * 1024, 65536, 4096, 200000, 20000)


def capture_runtime() -> tuple[RuntimeIdentity, dict[str, Any]]:
    """Inspect named source/dependency subsets, never arbitrary environment secrets."""
    pipeline_root = Path(__file__).resolve().parent
    contracts_root = Path(treeq_contracts.__file__).resolve().parent
    files = {}
    for namespace, root in (("pipeline", pipeline_root), ("contracts", contracts_root)):
        for path in sorted(root.rglob("*.py")):
            files[f"{namespace}/{path.relative_to(root).as_posix()}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    source = {"basis": "on_disk_python_sources.v1", "files": files}
    environment = {
        "basis": "inspected_dependency_versions.v1",
        "python": platform.python_version(),
        "system": platform.system(),
        "machine": platform.machine(),
        "packages": {name: importlib.metadata.version(name) for name in ("numpy", "scipy", "pydantic", "treeq-contracts")},
    }
    revision, dirty = None, None
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=pipeline_root, stderr=subprocess.DEVNULL, timeout=5
        ).decode("ascii").strip()
        dirty = bool(subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=pipeline_root, stderr=subprocess.DEVNULL, timeout=5
        ).strip())
    except (OSError, subprocess.SubprocessError, UnicodeError):
        revision, dirty = None, None
    runtime = RuntimeIdentity(
        code_revision=revision, code_reason=None if revision else "GIT_UNAVAILABLE",
        code_dirty=dirty, dirty_reason=None if dirty is not None else "GIT_UNAVAILABLE",
        source_digest=digest(source), source_reason=None,
        environment_digest=digest(environment), environment_reason=None,
        platform=platform.system(),
    )
    return runtime, {"identity": runtime.model_dump(mode="json"), "source": source, "environment": environment}


def publish_bundle(path: Path, bundle: RunBundle) -> None:
    """Hard-link a fully written same-directory file; refuse existing targets."""
    encoded = json.dumps(bundle.model_dump(mode="json"), ensure_ascii=True, allow_nan=False).encode("ascii")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Provisional isolated geometry, no accepted carbon")
    parser.add_argument("--request", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limits")
    args = parser.parse_args(argv)
    try:
        with Path(args.request).open("rb") as request_stream:
            request_bytes = request_stream.read(16385)
        if len(request_bytes) > 16384:
            raise PointCloudInputError("REQUEST_BYTE_LIMIT")
        try:
            request = RunRequest.model_validate_json(request_bytes)
        except ValidationError as exc:
            raise PointCloudInputError("REQUEST_INVALID") from exc
        limits = DEFAULT_LIMITS
        if args.limits:
            with Path(args.limits).open("rb") as limits_stream:
                raw_limits = limits_stream.read(4097)
            if len(raw_limits) > 4096:
                raise PointCloudInputError("LIMIT_CONFIG_INVALID")
            limits = ReadLimits(**json.loads(raw_limits))
        cloud = read_point_cloud(Path(args.input), request, limits=limits, seed=0)
        runtime, manifest = capture_runtime()
        result = analyze_isolated_tree(cloud, request, run_id=args.run_id, runtime=runtime)
        bundle = parse_run_bundle(
            {"schema_version": "treeq.run-bundle.v1", "report": result.report,
             "snapshot": result.snapshot, "runtime_manifest": manifest},
            request=request, run_id=args.run_id, original_file_sha256=cloud.lineage.original_file_sha256,
        )
        publish_bundle(Path(args.output), bundle)
        return 0
    except PointCloudInputError as exc:
        print(f"INPUT_REJECTED:{exc.code}", file=sys.stderr)
        return 2
    except ValidationError:
        print("PRODUCER_REPORT_INVALID", file=sys.stderr)
        return 3
    except (OSError, ValueError, IsolatedProtocolError, TypeError):
        print("RUN_FAILED", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
