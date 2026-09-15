"""Freeze and execute a single bounded Gemini request-replay probe.

This is diagnostic evidence, not a formal task run or a cooperative gate result.
Saved fictional contexts are replayed independently. No memory or artifacts change.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import socket
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

from experiment.cooperation import parse_task_action
from experiment.inspection import inspect_run_bundle
from scripts.run_phase3_pilot import PROJECT_ROOT, read_source_state
from village.agent import GeminiAgent, _gemini_usage_counts
from village.config import load_config

MODEL = 'gemini-3.8-flash'
CEILING = 0.20
SOURCES = (
    ('4d24571f-54ec-49c1-96e6-d5a61db28a99', 27),
    ('4e8a808b-5340-4afd-bca3-9938b9da4414', 28),
    ('c052a36d-8288-4bf6-a904-c4af6b90a3d8', 28),
)
SOURCE_ROOT = PROJECT_ROOT / 'data/runs/phase5a-live-20260911-retry1/runs'
ROOT = PROJECT_ROOT / 'data/runs/phase5a-gemini-compat-20260911'


def digest(content: bytes) -> str:
    """Return the SHA-256 identity of exact plan or evidence bytes."""
    return hashlib.sha256(content).hexdigest()


def contract() -> dict:
    """Build provider-free requests and provenance from inspected saved contexts.

    Returns:
        Complete plan with actual request text, settings, origins, and fixed limits.
    Why:
        Approval must cover the request bytes and all changes from historical input.
    """
    runtime = load_config(PROJECT_ROOT / 'config.yaml')
    if 'gemini_flash' not in runtime.agents:
        raise ValueError('Historical Gemini probe requires the gemini_flash participant. Current roster is incompatible.')
    config = replace(runtime.agents['gemini_flash'],
                     model=MODEL, gemini_request_profile='cooperative-text-v1',
                     gemini_thinking_level='low')
    # Only the pure request-preparation method is needed. No client or credentials.
    agent = object.__new__(GeminiAgent)
    agent.config, agent.name, agent.display_name = config, config.name, config.display_name
    contexts = []
    for run_id, index in SOURCES:
        bundle = SOURCE_ROOT / run_id
        report = inspect_run_bundle(bundle)
        if report.status.value != 'valid':
            raise ValueError('Source bundle failed inspection.')
        raw = (bundle / 'events.jsonl').read_bytes()
        event = json.loads(raw.splitlines()[index - 1])
        if event['event_type'] != 'model_operation_started' or event['actor_id'] != 'gemini_flash':
            raise ValueError('Source operation differs from the reviewed context.')
        payload = event['payload']
        history = agent._request_history(payload['input_messages'])
        request = {'model': MODEL, 'contents': [
            {'role': 'model' if m['role'] == 'assistant' else 'user', 'parts': [{'text': m['content']}]} for m in history],
            'config': {'system_instruction': payload['system_prompt'], 'max_output_tokens': 1024,
                       'thinking_config': {'thinking_level': 'LOW'}}}
        context_bytes = len(payload['system_prompt'].encode()) + len(json.dumps(history, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())
        if context_bytes > 32000 or request['contents'][-1]['role'] != 'user':
            raise ValueError('Request violates the approved context shape or byte bound.')
        contexts.append({'run_id': run_id, 'event_index': index, 'operation_id': event['operation_id'],
                         'events_sha256': digest(raw), 'context_bytes': context_bytes, 'request': request})
    return {'schema': 'gemini-compatibility-probe-1', 'source_sha256': read_source_state()[2],
            'output_root': str(ROOT), 'contexts': contexts, 'repetitions': 2, 'max_calls': 6,
            'max_total_cost_usd': CEILING, 'input_usd_per_million': 0.75,
            'output_usd_per_million': 3.75, 'pricing_verified': '2026-09-11',
            'http_attempts': 1, 'timeout_ms': 30000, 'request_profile': 'cooperative-text-v1'}


def prepare() -> tuple[Path, str]:
    """Freeze one fresh plan without credentials or network access.

    Returns:
        Plan path and digest for explicit paid-run approval.
    Why:
        An existing or consumed attempt must never be overwritten.
    """
    record = contract()
    ROOT.mkdir(parents=True, exist_ok=False)
    raw = (json.dumps(record, sort_keys=True, indent=2) + '\n').encode()
    path = ROOT / 'plan.json'
    path.write_bytes(raw)
    return path, digest(raw)


def check(approved_hash: str) -> dict:
    """Reject stale source, changed requests, or a consumed plan before launch.

    Args:
        approved_hash: Digest explicitly approved by the user.
    Returns:
        Fully reconstructed and validated contract.
    Why:
        Possession of a plan file alone does not authorize a different execution.
    """
    raw = (ROOT / 'plan.json').read_bytes()
    if digest(raw) != approved_hash:
        raise ValueError('Approved hash differs from plan.')
    record = json.loads(raw)
    if record != contract():
        raise ValueError('Source or request contract changed.')
    if any((ROOT / name).exists() for name in ('claim.json', 'calls.jsonl', 'result.json')):
        raise ValueError('Attempt already consumed.')
    return record


def execute(approved_hash: str, *, client_factory=genai.Client, environment_loader=load_dotenv,
            resolve=socket.getaddrinfo) -> Path:
    """Run the fixed request list once, retaining each intent and raw response.

    Args:
        approved_hash: Approved frozen contract digest.
        client_factory: SDK boundary, replaced only in offline tests.
        environment_loader: Local credential loading boundary.
        resolve: Credential-free DNS preflight boundary.
    Returns:
        Local result path, including partial evidence on failure.
    Why:
        Six independent probes answer recurrence without autonomous reruns or memory writes.
    """
    plan = check(approved_hash)
    resolve('generativelanguage.googleapis.com', 443)
    with (ROOT / 'claim.json').open('x') as stream:
        json.dump({'plan_sha256': approved_hash, 'started_unix': time.time()}, stream)
    total = 0.0
    completed = 0
    error = None
    unknown_usage = False
    client = None
    try:
        environment_loader(PROJECT_ROOT / '.env', override=False)
        client = client_factory(api_key=os.environ['GOOGLE_API_KEY'], http_options=types.HttpOptions(
            timeout=30000, retry_options=types.HttpRetryOptions(attempts=1)))
        with (ROOT / 'calls.jsonl').open('x') as stream:
            for repetition in range(2):
                for context in plan['contexts']:
                    if total >= CEILING:
                        raise ValueError('Estimated-cost gate reached.')
                    if read_source_state()[2] != plan['source_sha256']:
                        raise ValueError('Source changed during probe.')
                    call_id = f'{repetition + 1}:{context["run_id"]}:{context["event_index"]}'
                    stream.write(json.dumps({'stage': 'started', 'call_id': call_id,
                                             'request_sha256': digest(json.dumps(context['request'], sort_keys=True).encode())}) + '\n')
                    stream.flush()
                    unknown_usage = True
                    response = client.models.generate_content(**context['request'])
                    # Preserve response evidence before interpreting or calculating usage.
                    raw_response = response.model_dump(mode='json', exclude={'sdk_http_response'})
                    stream.write(json.dumps({'stage': 'response', 'call_id': call_id, 'response': raw_response}) + '\n')
                    stream.flush()
                    if response.usage_metadata is None:
                        raise ValueError('Provider omitted usage.')
                    inp, out = _gemini_usage_counts(response.usage_metadata)
                    if (response.usage_metadata.prompt_token_count is None
                            or response.usage_metadata.total_token_count != inp + out):
                        raise ValueError('Provider usage is incomplete or does not reconcile.')
                    cost = (inp * 0.75 + out * 3.75) / 1_000_000
                    total += cost
                    unknown_usage = False
                    text = response.text or ''
                    action = parse_task_action(text)
                    stream.write(json.dumps({'stage': 'interpreted', 'call_id': call_id,
                                             'empty_text': not text.strip(), 'action_kind': action.kind,
                                             'syntax_error': action.error, 'estimated_cost_usd': cost}) + '\n')
                    stream.flush()
                    completed += 1
    except (Exception, KeyboardInterrupt) as exc:
        error = type(exc).__name__
    finally:
        if client is not None:
            try:
                client.close()
            except Exception as exc:
                error = error or type(exc).__name__
        final_source = read_source_state()[2]
        result = {'plan_sha256': approved_hash, 'completed_calls': completed,
                  'known_estimated_cost_usd': total, 'unresolved_call_usage': unknown_usage,
                  'error_category': error, 'final_source_sha256': final_source,
                  'source_unchanged': final_source == plan['source_sha256']}
        path = ROOT / 'result.json'
        with path.open('x') as stream:
            json.dump(result, stream, indent=2)
    return path


def main() -> None:
    """Expose separate provider-free plan/check and explicit execution commands."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('plan', 'check', 'execute'))
    parser.add_argument('--confirm-plan-sha256')
    args = parser.parse_args()
    if args.command == 'plan':
        print(prepare())
    elif not args.confirm_plan_sha256:
        parser.error('A confirmed plan hash is required.')
    elif args.command == 'check':
        check(args.confirm_plan_sha256)
        print('Plan verified. No provider calls.')
    else:
        print(execute(args.confirm_plan_sha256))


if __name__ == '__main__':
    main()
