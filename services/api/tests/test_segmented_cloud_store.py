"""The store hands back exactly what was put in, and forgets on schedule."""

from __future__ import annotations

from pathlib import Path

from app.services.segmented_cloud_store import SegmentedCloudStore


class FakeClock:
    """A clock the test moves by hand, so expiry needs no sleeping."""

    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def _store(tmp_path: Path, **kwargs) -> tuple[SegmentedCloudStore, FakeClock]:
    clock = FakeClock()
    return SegmentedCloudStore(root=tmp_path, clock=clock, **kwargs), clock


def test_round_trips_bytes_unchanged(tmp_path: Path) -> None:
    store, _clock = _store(tmp_path)
    payload = b"ply\nformat binary_little_endian 1.0\n" + bytes(range(256))

    cloud_id = store.put(payload)

    assert store.get(cloud_id) == payload


def test_unknown_id_is_none_rather_than_an_error(tmp_path: Path) -> None:
    store, _clock = _store(tmp_path)

    assert store.get("PGVsqZ3fXn8sQ2mKdT4bWc9y") is None


def test_refuses_ids_that_are_not_ids(tmp_path: Path) -> None:
    """Path traversal cannot reach the filesystem: the shape is checked first."""
    store, _clock = _store(tmp_path)
    store.put(b"real content")

    for hostile in [
        "../../../../etc/passwd",
        "..\\..\\windows\\system32",
        "/absolute/path",
        "has spaces",
        "short",
        "",
        "a" * 200,
    ]:
        assert store.get(hostile) is None


def test_forgets_after_the_ttl_and_deletes_the_file(tmp_path: Path) -> None:
    store, clock = _store(tmp_path, ttl_seconds=600)
    cloud_id = store.put(b"expires")
    on_disk = next(tmp_path.glob("*.ply"))

    clock.advance(599)
    assert store.get(cloud_id) == b"expires"

    clock.advance(2)
    assert store.get(cloud_id) is None
    assert not on_disk.exists(), "an expired cloud must not be left on disk"


def test_keeps_only_the_newest_entries_up_to_the_cap(tmp_path: Path) -> None:
    store, clock = _store(tmp_path, max_entries=3)

    ids = []
    for index in range(5):
        ids.append(store.put(f"cloud {index}".encode()))
        clock.advance(1)

    # The two oldest are gone, the three newest survive.
    assert [store.get(i) for i in ids[:2]] == [None, None]
    assert [store.get(i) for i in ids[2:]] == [b"cloud 2", b"cloud 3", b"cloud 4"]
    assert len(list(tmp_path.glob("*.ply"))) == 3


def test_reserve_then_commit_registers_a_file_the_pipeline_wrote(tmp_path: Path) -> None:
    store, _clock = _store(tmp_path)

    cloud_id, path = store.reserve()
    assert store.get(cloud_id) is None, "nothing is fetchable before it is written"

    path.write_bytes(b"written by the pipeline")
    assert store.commit(cloud_id, path) == cloud_id
    assert store.get(cloud_id) == b"written by the pipeline"


def test_a_second_worker_can_serve_what_the_first_one_wrote(tmp_path: Path) -> None:
    """uvicorn runs several workers; the one that answers the download is
    usually not the one that ran the pipeline. Sharing a root is what makes the
    id resolvable, and the id is the filename, so no shared memory is needed."""
    writer, _ = _store(tmp_path)
    reader, _ = _store(tmp_path)  # a different process, same filesystem

    cloud_id = writer.put(b"written by worker A")

    assert reader.get(cloud_id) == b"written by worker A"


def test_default_root_is_stable_across_instances() -> None:
    """Two stores made with no explicit root must land in the same directory,
    or the multi-worker fix above never applies in production."""
    assert SegmentedCloudStore().root == SegmentedCloudStore().root


def test_commit_declines_a_file_the_pipeline_never_wrote(tmp_path: Path) -> None:
    """A run with no segmented output must not advertise one."""
    store, _clock = _store(tmp_path)

    cloud_id, path = store.reserve()
    assert store.commit(cloud_id, path) is None

    path.write_bytes(b"")
    assert store.commit(cloud_id, path) is None
    assert store.get(cloud_id) is None


def test_a_restarted_reader_enforces_the_original_expiry(tmp_path: Path) -> None:
    writer, clock = _store(tmp_path, ttl_seconds=60)
    cloud_id = writer.put(b"expires across workers")
    reader = SegmentedCloudStore(root=tmp_path, clock=clock, ttl_seconds=9999)
    clock.advance(59)
    assert reader.get(cloud_id) == b"expires across workers"
    clock.advance(1)
    assert reader.get(cloud_id) is None
    assert not (tmp_path / f"{cloud_id}.ply").exists()


def test_restart_counts_previous_workers_files_against_the_cap(tmp_path: Path) -> None:
    writer, clock = _store(tmp_path, max_entries=2)
    first = writer.put(b"first")
    clock.advance(1)
    second = writer.put(b"second")
    clock.advance(1)
    restarted = SegmentedCloudStore(root=tmp_path, clock=clock, max_entries=2)
    third = restarted.put(b"third")
    assert restarted.get(first) is None
    assert restarted.get(second) == b"second"
    assert restarted.get(third) == b"third"
    assert len(list(tmp_path.glob("*.ply"))) == 2


def test_untracked_legacy_file_is_not_served_as_if_it_has_a_fresh_ttl(tmp_path: Path) -> None:
    store, _ = _store(tmp_path)
    cloud_id = "legacy_file_without_record"
    (tmp_path / f"{cloud_id}.ply").write_bytes(b"unknown lifetime")
    assert store.get(cloud_id) is None
    assert not (tmp_path / f"{cloud_id}.ply").exists()


def test_corrupt_expiry_metadata_cannot_fall_back_to_the_payload(tmp_path: Path) -> None:
    store, clock = _store(tmp_path)
    cloud_id = store.put(b"payload with broken metadata")
    (tmp_path / f"{cloud_id}.json").write_text('{"expires_at": "invalid"}', encoding="ascii")
    reader = SegmentedCloudStore(root=tmp_path, clock=clock)
    assert reader.get(cloud_id) is None


def test_extreme_json_integer_timestamp_is_discarded_without_overflow(tmp_path: Path) -> None:
    import json

    store, clock = _store(tmp_path)
    cloud_id = store.put(b"invalid timestamp")
    (tmp_path / f"{cloud_id}.json").write_text(
        json.dumps({"version": 1, "created_at": 10**400, "expires_at": 10**401}),
        encoding="ascii",
    )
    reader = SegmentedCloudStore(root=tmp_path, clock=clock)
    assert reader.get(cloud_id) is None


def test_commit_rejects_a_path_outside_its_reservation(tmp_path: Path) -> None:
    import pytest

    store, _ = _store(tmp_path / "store")
    cloud_id, _ = store.reserve()
    other = tmp_path / "unrelated-file.ply"
    other.write_bytes(b"leave this file untouched")
    with pytest.raises(ValueError, match="reserved"):
        store.commit(cloud_id, other)
    assert other.read_bytes() == b"leave this file untouched"


def test_locked_expired_file_does_not_break_valid_reads(tmp_path: Path, monkeypatch) -> None:
    store, clock = _store(tmp_path, ttl_seconds=60)
    expired = store.put(b"held by another reader")
    clock.advance(30)
    valid = store.put(b"still valid")
    clock.advance(30)
    locked_path = tmp_path / f"{expired}.ply"
    original_unlink = Path.unlink

    def locked_unlink(path, *args, **kwargs):
        if path == locked_path:
            raise PermissionError("simulated Windows open file handle")
        return original_unlink(path, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(Path, "unlink", locked_unlink)
        assert store.get(valid) == b"still valid"
        assert store.get(expired) is None
        assert locked_path.exists()
    assert store.get(expired) is None
    assert not locked_path.exists()
