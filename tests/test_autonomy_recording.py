"""Provider-free evidence uses real files and never fabricates model usage."""

import json
from uuid import uuid4

import pytest

from experiment.autonomy_recording import AutonomyRecorder, make_manifest
from experiment.recorder import RecorderStateError


def manifest():
    # Empty memory is an explicit initial condition, not a failed lookup.
    return make_manifest(
        task='Investigate', participants=('a', 'b'), max_requests=8, max_concurrent=2,
        max_context_bytes=10000, max_action_bytes=2000,
        store_id=str(uuid4()), lineage_id='test', memory_limits={
            'max_record_bytes': 1000, 'max_retained_bytes': 100000},
        initial_records=[], initial_retained_bytes=0,
    )


def test_recorder_persists_intent_before_finalization_and_never_overwrites(tmp_path):
    # An unfinished operation remains visible after a process-like close.
    data = manifest()
    recorder = AutonomyRecorder(tmp_path, data)
    recorder.append('session_started', {'initial_records_sha256': data['initial_records_sha256']})
    recorder.close()
    saved = json.loads((recorder.bundle_path / 'manifest.json').read_text())
    events = (recorder.bundle_path / 'events.jsonl').read_text().splitlines()
    assert saved['backend'] == 'scripted'
    assert saved['lifecycle']['state'] == 'running'
    assert len(events) == 1
    assert json.loads(events[0])['event_index'] == 0
    with pytest.raises(RecorderStateError):
        recorder.append('session_started', {})
    with pytest.raises(FileExistsError):
        AutonomyRecorder(tmp_path, data)
