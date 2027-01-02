"""Bounded local audit probes. No network and no large allocations.

Run from repo root with the ML venv. Pass 'chm' or 'store'.
The store probe may instead use the API venv.
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def chm_probe():
    sys.path.insert(0, str(ROOT / 'services/ml'))
    import numpy as np
    from pipeline.canopy_height_model import compute_chm_array

    requested = {}
    points = np.array([[0, 0, 5], [100000, 100000, 10]], dtype=float)

    def refuse_allocation(shape, fill_value, dtype):
        requested['shape'] = list(shape)
        requested['bytes'] = int(shape[0]) * int(shape[1]) * np.dtype(dtype).itemsize
        raise RuntimeError('AUDIT_STOPPED_BEFORE_ALLOCATION')

    with patch('pipeline.canopy_height_model.np.full', side_effect=refuse_allocation):
        try:
            compute_chm_array(points)
        except RuntimeError as exc:
            assert str(exc) == 'AUDIT_STOPPED_BEFORE_ALLOCATION'
    return {'probe': 'chm', 'point_count': 2, 'requested': requested,
            'large_allocation_executed': False,
            'scope': 'Direct production CHM function. Not an HTTP exploit or whole-pipeline run.'}


def store_probe():
    sys.path.insert(0, str(ROOT / 'services/api'))
    from app.services.segmented_cloud_store import SegmentedCloudStore

    clock = [0.0]
    with tempfile.TemporaryDirectory(prefix='treeq-audit-store-') as folder:
        writer = SegmentedCloudStore(root=Path(folder), ttl_seconds=60, clock=lambda: clock[0])
        cloud_id = writer.put(b'ply-audit-fixture')
        clock[0] = 120.0
        restarted_reader = SegmentedCloudStore(root=Path(folder), ttl_seconds=60, clock=lambda: clock[0])
        served = restarted_reader.get(cloud_id) == b'ply-audit-fixture'
        return {'probe': 'store', 'ttl_seconds': 60, 'elapsed_seconds': 120,
                'served_by_new_store_after_ttl': served,
                'scope': 'Two store instances sharing a temporary directory; fake clock, no real user files.'}


if __name__ == '__main__':
    mode = sys.argv[1]
    result = {'chm': chm_probe, 'store': store_probe}[mode]()
    print(json.dumps(result))
