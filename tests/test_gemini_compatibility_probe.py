"""Offline launch-boundary checks using real recorded synthetic source bundles."""
import json
from unittest.mock import MagicMock

import pytest
from google.genai import types

from scripts import run_gemini_compatibility as probe
from tests.test_cooperative_protocol import cooperative_run


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    # Source provenance is real recording/inspection. Only external SDKs are mocked.
    from village.config import load_config
    monkeypatch.setattr(probe, "load_config", lambda _path: load_config("tests/fixtures/pre_luna_config.yaml"))
    result, events = cooperative_run(tmp_path / 'source', monkeypatch)
    starts = [e for e in events if e['event_type'] == 'model_operation_started' and e['actor_id'] == 'gemini_flash']
    monkeypatch.setattr(probe, 'SOURCE_ROOT', result.bundle_path.parent)
    monkeypatch.setattr(probe, 'SOURCES', tuple((result.bundle_path.name, e['event_index']) for e in starts))
    monkeypatch.setattr(probe, 'ROOT', tmp_path / 'probe')
    return probe.prepare()


def test_probe_rejects_wrong_hash_without_credentials(prepared):
    loader = MagicMock()
    with pytest.raises(ValueError, match='hash'):
        probe.execute('wrong', environment_loader=loader)
    loader.assert_not_called()


def test_probe_records_six_responses_and_cannot_repeat(prepared):
    # Empty text is an observed result, not an instruction to retry autonomously.
    path, sha = prepared
    client = MagicMock()
    client.models.generate_content.return_value = types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role='model', parts=[]), finish_reason='STOP')],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=10,total_token_count=10),
    )
    factory = MagicMock(return_value=client)
    result = probe.execute(sha, client_factory=factory, environment_loader=lambda *a, **kw: None,
                           resolve=lambda *a: None)
    data = json.loads(result.read_text())
    assert data['completed_calls'] == 6
    assert data['error_category'] is None
    assert data['source_unchanged']
    assert factory.call_args.kwargs['http_options'].retry_options.attempts == 1
    assert client.models.generate_content.call_count == 6
    records = [json.loads(line) for line in (path.parent/'calls.jsonl').read_text().splitlines()]
    assert len(records) == 18
    assert all(r['empty_text'] for r in records if r['stage']=='interpreted')
    with pytest.raises(ValueError, match='consumed'):
        probe.execute(sha, client_factory=factory, resolve=lambda *a: None)
    assert client.models.generate_content.call_count == 6


def test_probe_stops_on_unknown_usage_and_preserves_raw_response(prepared):
    _, sha = prepared
    client = MagicMock()
    client.models.generate_content.return_value = types.GenerateContentResponse()
    result = probe.execute(sha, client_factory=lambda **kw: client,
                           environment_loader=lambda *a, **kw: None, resolve=lambda *a: None)
    data = json.loads(result.read_text())
    assert data['unresolved_call_usage']
    assert data['completed_calls'] == 0
    assert client.models.generate_content.call_count == 1
    assert '"stage": "response"' in (result.parent/'calls.jsonl').read_text()


def test_dns_failure_does_not_consume_the_plan(prepared):
    _, sha = prepared
    def blocked(*args):
        raise OSError('offline')
    with pytest.raises(OSError):
        probe.execute(sha, resolve=blocked)
    assert not (probe.ROOT/'claim.json').exists()
