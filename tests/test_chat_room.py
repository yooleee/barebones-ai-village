# =============================================================================
# tests/test_chat_room.py
# -----------------------------------------------------------------------------
# Tests for village/chat_room.py — primarily the orchestration loop logic.
# Agent.generate() and display functions are mocked so no API calls or
# terminal output occur during tests.
# =============================================================================

import json
import pytest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch, call

from experiment.artifacts import capture_canonical_json_submission
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.protocol import BudgetPlan
from experiment.recorder import RecorderWriteError, RunBundleRecorder
from experiment.schema import (
    ArtifactDisposition,
    ArtifactRole,
    BudgetPurpose,
    EventRecord,
    EventType,
    LifecycleSummary,
    ModelOperationPurpose,
    ResolvedArtifactBinding,
    RunManifest,
    RunState,
    ShutdownStage,
    ShutdownStageStatus,
    TaskSemantic,
    render_task_context,
    task_context_sha256,
    TerminationReason as ExperimentTerminationReason,
)
from main import _build_run_manifest
from village.agent import Agent, AgentResponse, ClaudeAgent, ResponseFormat
from village.chat_room import ChatRoom, SessionState, TerminationReason, _log_turn
from village.cost_controller import CostController
from village.config import Config, CostControls, Pricing, AgentConfig
import village.memory as memory_module


# ---------------------------------------------------------------------------
# Autouse fixture: redirect memory writes to tmp_path
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def redirect_memory_dir(tmp_path):
    """
    Redirect MEMORY_DIR to a temp directory for every test in this file.

    Why: ChatRoom._shutdown() calls save_personal() and save_shared(), which
    write to the real data/memory/ directory. Without this fixture, every
    pytest run pollutes the real memory files with mock agent responses
    like "Hello group." and "Done! [COMPLETE]".
    """
    with patch.object(memory_module, "MEMORY_DIR", tmp_path / "memory"):
        yield


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_config(max_turns: int = 2, cap: int = 10000) -> Config:
    """Minimal Config for orchestration tests."""
    return Config(
        cost_controls=CostControls(
            max_turns_per_session=max_turns,
            inter_turn_delay_seconds=0.0,  # no sleep in tests
            per_agent_token_cap=cap,
            thinking_enabled=False,
            user_input_enabled=True,
        ),
        pricing=Pricing(
            claude_haiku_input=1.00, claude_haiku_output=5.00,
            gpt4o_mini_input=0.15,  gpt4o_mini_output=0.60,
            gemini_flash_input=0.30, gemini_flash_output=2.50,
        ),
        agents={
            "haiku":        AgentConfig("haiku",       "test-model", "Haiku", "cyan",   "persona"),
            "gpt4o_mini":   AgentConfig("gpt4o_mini",  "test-model", "Mini",  "green",  "persona"),
            "gemini_flash": AgentConfig("gemini_flash", "test-model", "Flash", "yellow", "persona"),
        },
    )


def _make_mock_agent(name: str, message: str = "Hello group.") -> MagicMock:
    """
    Build a mock Agent that returns a scripted AgentResponse from generate().

    Why: Real agents call external APIs. We replace them with MagicMocks so
    tests run offline and deterministically, focusing on ChatRoom's own logic.
    """
    agent = MagicMock(spec=Agent)
    agent.name = name
    agent.display_name = name.capitalize()
    agent.color = "cyan"
    agent.generate.return_value = AgentResponse(
        thinking=None,
        message=message,
        input_tokens=10,
        output_tokens=5,
        model="test-model",
        model_operation_ids=[f"operation-{name}"],
    )
    return agent


def _artifact_manifest(config: Config) -> RunManifest:
    """Build a produce-new manifest with the initial canonical JSON contract."""
    config.agents["haiku"].provider = "anthropic"
    config.agents["gpt4o_mini"].provider = "openai"
    config.agents["gemini_flash"].provider = "google"
    base = _build_run_manifest(config, "Maintain the spec.")
    task = replace(
        base.task,
        primary_artifact_role="primary_deliverable",
        expected_artifact_roles=["primary_deliverable"],
        artifact_media_type="application/json",
        artifact_serialization_version="canonical-json-1",
        resolved_prior_artifacts=None,
        context_hash=None,
    )
    context = render_task_context(base.identity, task, {})
    task = replace(
        task,
        resolved_prior_artifacts={},
        context_hash=task_context_sha256(context),
    )
    return replace(base, task=task)


def _reuse_manifest(config: Config, source, content: str) -> RunManifest:
    """Build a reuse task bound to one finalized predecessor artifact."""
    base = _artifact_manifest(config)
    logical_reference = "prior-primary-deliverable"
    binding = ResolvedArtifactBinding(
        logical_reference=logical_reference,
        source_run_id=source.run_id,
        source_task_instance_id=source.task_instance_id,
        source_artifact_id=source.artifact_id,
        artifact_role=source.role,
        sha256=source.sha256,
        media_type=source.media_type,
        serialization_version=source.serialization_version,
    )
    task = replace(
        base.task,
        semantic=TaskSemantic.REUSE_IF_VALID,
        prior_references=[logical_reference],
        prior_reference_hashes={logical_reference: source.sha256},
        prior_artifact_bindings=[binding],
        resolved_prior_artifacts=None,
        context_hash=None,
    )
    rendered = render_task_context(
        base.identity,
        task,
        {logical_reference: content},
    )
    return replace(
        base,
        task=replace(
            task,
            resolved_prior_artifacts={logical_reference: content},
            context_hash=task_context_sha256(rendered),
        ),
    )


def _finalize_source_recorder(recorder: RunBundleRecorder) -> None:
    """Finalize a source bundle whose test manifest requests no shutdown work."""
    finished_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": "consensus",
            "completed_rounds": 1,
            "final_goal": recorder.manifest.task.prompt,
        },
        timestamp=finished_at,
    )
    recorder.finalize(
        LifecycleSummary(
            state=RunState.FINISHED,
            started_at=recorder.manifest.lifecycle.started_at,
            finished_at=finished_at,
            completed_rounds=1,
            final_goal=recorder.manifest.task.prompt,
            termination_reason=ExperimentTerminationReason.CONSENSUS,
            requested_shutdown_stages=[],
            shutdown_stages=[],
        )
    )


def _make_room(
    agents=None,
    max_turns: int = 1,
    cap: int = 10000,
    memories: dict | None = None,
    recorder=None,
    task_context: str | None = None,
) -> ChatRoom:
    """Convenience builder for ChatRoom with sensible test defaults."""
    config = _make_config(max_turns=max_turns, cap=cap)
    if agents is None:
        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
    cost = CostController(config, [a.name for a in agents])
    return ChatRoom(
        agents=agents,
        cost_controller=cost,
        config=config,
        memories=memories or {},
        recorder=recorder,
        task_context=task_context,
    )


def test_room_uses_explicit_memory_and_log_roots(tmp_path):
    """Controlled execution should not depend on mutable module-level paths."""
    config = _make_config(max_turns=1)
    config.cost_controls.user_input_enabled = False
    config.cost_controls.log_phase = "isolated"
    agent = _make_mock_agent("haiku", "[COMPLETE]")
    memory_root = tmp_path / "pilot" / "memory"
    log_root = tmp_path / "pilot" / "logs"
    room = ChatRoom(
        agents=[agent],
        cost_controller=CostController(config, [agent.name]),
        config=config,
        memories={"personal": {"haiku": None}, "shared": None},
        memory_root=memory_root,
        log_root=log_root,
    )

    with (
        patch("village.chat_room.show_session_start"),
        patch("village.chat_room.show_session_summary"),
        patch("village.chat_room.show_autonomous_mode_notice"),
        patch("village.chat_room.show_turn"),
        patch("village.chat_room.show_info"),
    ):
        state = room.run("Test isolated roots.")

    assert state.termination_reason is TerminationReason.CONSENSUS
    assert (memory_root / "haiku.json").exists()
    assert list((log_root / "isolated").glob("session_*.jsonl"))
    assert not memory_module.MEMORY_DIR.exists()


def test_room_resolves_logical_prior_slot_to_bound_artifact_source(tmp_path):
    """Runtime lineage should use resolved source identity, not the logical slot."""
    config = _make_config()
    base = _artifact_manifest(config)
    logical_reference = "prior-primary-deliverable"
    content = '{"version":1}\n'
    digest = task_context_sha256(content)
    binding = ResolvedArtifactBinding(
        logical_reference=logical_reference,
        source_run_id="11111111-1111-4111-8111-111111111111",
        source_task_instance_id="scenario-a-step-1",
        source_artifact_id="22222222-2222-4222-8222-222222222222",
        artifact_role=ArtifactRole.PRIMARY_DELIVERABLE,
        sha256=digest,
        media_type="application/json",
        serialization_version="canonical-json-1",
    )
    task = replace(
        base.task,
        semantic=TaskSemantic.REVISE,
        prior_references=[logical_reference],
        prior_reference_hashes={logical_reference: digest},
        prior_artifact_bindings=[binding],
        resolved_prior_artifacts=None,
        context_hash=None,
    )
    rendered = render_task_context(
        base.identity,
        task,
        {logical_reference: content},
    )
    task = replace(
        task,
        resolved_prior_artifacts={logical_reference: content},
        context_hash=task_context_sha256(rendered),
    )
    recorder = RunBundleRecorder(tmp_path, replace(base, task=task))

    room = _make_room(
        agents=[_make_mock_agent("haiku")],
        recorder=recorder,
    )

    assert len(room._artifact_sources) == 1
    assert room._artifact_sources[0].run_id == binding.source_run_id
    assert room._artifact_sources[0].artifact_id == binding.source_artifact_id
    assert room._artifact_sources[0].sha256 == binding.sha256
    recorder.close()


class TestTurnLogging:
    """Tests for response-parser provenance in the JSONL turn schema."""

    def test_logs_response_format_and_raw_response(self, tmp_path):
        """A recovered provider envelope should remain inspectable on disk."""
        path = tmp_path / "turn.jsonl"
        raw = "[Thinking]: note [MESSAGE]: answer"
        with path.open("w", encoding="utf-8") as log_file:
            _log_turn(
                log_file=log_file,
                role="assistant",
                agent_name="haiku",
                content="answer",
                thinking="note",
                input_tokens=10,
                output_tokens=5,
                model="test-model",
                round_num=1,
                turn_num=1,
                response_format=ResponseFormat.RECOVERED.value,
                raw_response=raw,
            )

        entry = json.loads(path.read_text(encoding="utf-8"))
        assert entry["response_format"] == "recovered"
        assert entry["raw_response"] == raw


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestRoundRobinOrder:
    """Verify all agents are called in order each round."""

    @patch("village.chat_room.prompt_user", return_value="")      # user passes every round
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_all_agents_called_once_per_round(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """Each agent's generate() should be called exactly once per round."""
        # _open_session_log returns a (path, fake file handle) tuple
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
        room = _make_room(agents=agents, max_turns=1)
        room.run("Test goal.")

        # Verify each agent was called in the session loop by checking that
        # the first generate() call used the session goal (not shutdown goals).
        # Shutdown adds extra calls (summary, decision extraction, merger) which
        # we don't count here — this test is about round-robin ordering.
        for agent in agents:
            first_call = agent.generate.call_args_list[0]
            assert "Test goal." in str(first_call)

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_all_task_facing_agents_receive_one_identical_context(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """ChatRoom should distribute one pre-rendered contract without mutation."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        task_context = "TASK CONTRACT (AUTHORITATIVE)\nSEMANTIC: produce_new"
        agents = [_make_mock_agent("haiku"), _make_mock_agent("gpt4o_mini")]
        room = _make_room(
            agents=agents,
            max_turns=1,
            task_context=task_context,
        )

        room.run("Test goal.")

        for agent in agents:
            calls = agent.generate.call_args_list
            assert calls[0].kwargs["task_context"] == task_context
            assert all(
                call.kwargs["task_context"] is None for call in calls[1:]
            )

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_retry_attempts_are_numbered_without_retrying_recorder_failures(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """Transient provider retries should be numbered at the orchestration boundary."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        agent = _make_mock_agent("haiku", message="Done.\n[COMPLETE]")
        success = agent.generate.return_value
        agent.generate.side_effect = [RuntimeError("temporary"), success]
        room = _make_room(agents=[agent], max_turns=1)

        with patch.object(room, "_shutdown"):
            room.run("Test goal.")

        calls = agent.generate.call_args_list
        assert [item.kwargs["retry_attempt"] for item in calls] == [1, 2]
        assert all(
            item.kwargs["purpose"] is ModelOperationPurpose.CONVERSATION
            for item in calls
        )

        agent.reset_mock()
        agent.generate.side_effect = RecorderWriteError("recording failed")
        with pytest.raises(RecorderWriteError, match="recording failed"):
            room._run_loop(SessionState("Test goal."), MagicMock())
        agent.generate.assert_called_once()


class TestExperimentTurnRecording:
    """Verify that provider operations and shared-history commits stay distinct."""

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_run_records_opening_and_agent_commits_once(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """One visible model response should produce one assistant commit event."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        recorder = MagicMock()
        recorder.failed = False
        agent = _make_mock_agent("haiku", message="Done.\n[COMPLETE]")
        room = _make_room(agents=[agent], max_turns=1, recorder=recorder)

        with patch.object(room, "_shutdown"), patch.object(
            room, "_finish_experiment_record"
        ):
            room.run("Test goal.")

        commit_calls = [
            item
            for item in recorder.record_event.call_args_list
            if item.args[0] is EventType.TURN_COMMITTED
        ]
        assert len(commit_calls) == 2
        assistant = commit_calls[1]
        assert assistant.args[1]["agent_id"] == "haiku"
        assert assistant.args[1]["producing_model_operation_id"] == (
            "operation-haiku"
        )
        assert assistant.kwargs["operation_id"] == "operation-haiku"

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_strict_artifact_submission_is_captured_after_its_committed_turn(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt,
        tmp_path,
    ):
        """ChatRoom should persist canonical bytes with turn and model provenance."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=1)
        recorder = RunBundleRecorder(
            tmp_path / "runs", _artifact_manifest(config)
        )
        agent = _make_mock_agent(
            "haiku",
            message=(
                "[ARTIFACT_SUBMISSION]\n{\"z\":2,\"a\":1}\n"
                "[/ARTIFACT_SUBMISSION]\n[COMPLETE]"
            ),
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, ["haiku"]),
            config=config,
            memories={},
            recorder=recorder,
        )

        with patch.object(room, "_shutdown"), patch.object(
            room, "_finish_experiment_record"
        ):
            room.run("Maintain the spec.")

        events = [
            EventRecord.from_json(line)
            for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
        ]
        captured = next(
            event for event in events
            if event.event_type is EventType.ARTIFACT_CAPTURED
        )
        artifact = captured.payload["artifact"]
        assert artifact["producing_event_indices"] == [3]
        assert artifact["producing_model_operation_id"] == "operation-haiku"
        assert artifact["disposition"] == ArtifactDisposition.PRODUCED.value
        assert (recorder.bundle_path / artifact["relative_path"]).read_bytes() == (
            b'{"a":1,"z":2}\n'
        )
        assert not any(
            event.payload.get("failure_kind") == "missing_submission"
            for event in events
        )
        recorder.close()


class TestReuseArtifactControl:
    """Exercise attributed reuse through the normal artifact candidate lifecycle."""

    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_bound_reuse_request_copies_then_requires_candidate_approval(
        self,
        mock_log,
        mock_info,
        mock_summary,
        mock_start,
        mock_prompt,
        mock_show,
        tmp_path,
    ):
        """A reuse decision should create a candidate, not bypass completion safety."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        source_config = _make_config()
        source_manifest = _artifact_manifest(source_config)
        source_manifest = replace(
            source_manifest,
            lifecycle=replace(
                source_manifest.lifecycle,
                requested_shutdown_stages=[],
            ),
        )
        source_recorder = RunBundleRecorder(tmp_path / "runs", source_manifest)
        source_recorder.record_event(EventType.RUN_STARTED, {})
        source = capture_canonical_json_submission(
            source_recorder,
            '[ARTIFACT_SUBMISSION]\n{"valid":true}\n[/ARTIFACT_SUBMISSION]',
            role=ArtifactRole.PRIMARY_DELIVERABLE,
            semantic=TaskSemantic.PRODUCE_NEW,
            media_type="application/json",
            serialization_version="canonical-json-1",
            producing_event_index=1,
            operation_id="source-operation",
            actor_id="haiku",
        )
        assert source is not None
        source_content = (
            source_recorder.bundle_path / source.relative_path
        ).read_text(encoding="utf-8")
        _finalize_source_recorder(source_recorder)

        config = _make_config(max_turns=3)
        destination = RunBundleRecorder(
            tmp_path / "runs",
            _reuse_manifest(config, source, source_content),
        )
        agent = _make_mock_agent("haiku")
        calls = 0

        def generate(**kwargs):
            nonlocal calls
            calls += 1
            if calls <= 2:
                reuse_line = next(
                    line
                    for line in kwargs["task_context"].splitlines()
                    if line.startswith("[REUSE_ARTIFACT ")
                )
                message = reuse_line
            else:
                message = next(
                    line
                    for line in kwargs["task_context"].splitlines()
                    if line.startswith("[APPROVE ")
                )
            return AgentResponse(
                thinking=None,
                message=message,
                input_tokens=10,
                output_tokens=5,
                model="test-model",
                model_operation_ids=[f"operation-haiku-{calls}"],
            )

        agent.generate.side_effect = generate
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, ["haiku"]),
            config=config,
            memories={},
            recorder=destination,
        )

        with patch.object(room, "_shutdown"):
            state = room.run("Maintain the spec.")

        events = [
            EventRecord.from_json(line)
            for line in destination.events_path.read_text(encoding="utf-8").splitlines()
        ]
        captured_events = [
            event
            for event in events
            if event.event_type is EventType.ARTIFACT_CAPTURED
        ]
        captured = captured_events[0]
        first_turn = next(
            event
            for event in events
            if event.event_type is EventType.TURN_COMMITTED
            and event.actor_id == "haiku"
        )

        assert state.termination_reason is TerminationReason.CONSENSUS
        assert state.completed_rounds == 3
        assert len(captured_events) == 1
        assert captured.payload["artifact"]["disposition"] == "reused"
        assert captured.payload["artifact"]["producing_event_indices"] == [
            first_turn.event_index
        ]
        assert first_turn.payload["reuse_artifact_control"] == {
            "logical_reference": "prior-primary-deliverable",
            "artifact_id": source.artifact_id,
            "sha256": source.sha256,
        }
        assert len(
            [
                event
                for event in events
                if event.event_type is EventType.CANDIDATE_APPROVAL_RECORDED
            ]
        ) == 1


class TestCandidateBoundCompletion:
    """Exercise the minimal artifact candidate approval state machine."""

    @staticmethod
    def _response(message: str, agent_name: str) -> AgentResponse:
        """Build one deterministic provider response for a scripted candidate turn."""
        return AgentResponse(
            thinking=None,
            message=message,
            input_tokens=10,
            output_tokens=5,
            model="test-model",
            model_operation_ids=[f"operation-{agent_name}"],
        )

    @staticmethod
    def _approval_from_context(task_context: str) -> str:
        """Copy the runtime-issued approval line from authoritative prompt context."""
        return next(
            line for line in task_context.splitlines() if line.startswith("[APPROVE ")
        )

    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_approvals_persist_across_rounds_for_unchanged_candidate(
        self, mock_log, mock_info, mock_summary, mock_start, mock_prompt, mock_show, tmp_path
    ):
        """Two attributed approvals in different rounds should reach consensus."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=3)
        recorder = RunBundleRecorder(tmp_path / "runs", _artifact_manifest(config))
        haiku = _make_mock_agent("haiku")
        mini = _make_mock_agent("gpt4o_mini")
        haiku_calls = 0

        def haiku_generate(**kwargs):
            nonlocal haiku_calls
            haiku_calls += 1
            if haiku_calls == 1:
                return self._response(
                    "[ARTIFACT_SUBMISSION]\n{\"value\":1}\n"
                    "[/ARTIFACT_SUBMISSION]\n\n[COMPLETE]",
                    "haiku",
                )
            return self._response(
                self._approval_from_context(kwargs["task_context"]), "haiku"
            )

        mini.generate.side_effect = lambda **kwargs: self._response(
            (
                self._approval_from_context(kwargs["task_context"])
                if "Candidate artifact ID:" in kwargs["task_context"]
                else "Waiting for a candidate."
            ),
            "gpt4o_mini",
        )
        haiku.generate.side_effect = haiku_generate
        room = ChatRoom(
            agents=[haiku, mini],
            cost_controller=CostController(config, ["haiku", "gpt4o_mini"]),
            config=config,
            memories={},
            recorder=recorder,
        )

        with patch.object(room, "_shutdown"):
            state = room.run("Maintain the spec.")

        assert state.termination_reason is TerminationReason.CONSENSUS
        assert state.completed_rounds == 2
        approval_events = [
            EventRecord.from_json(line)
            for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
            if '"event_type":"candidate_approval_recorded"' in line
        ]
        assert {event.actor_id for event in approval_events} == {
            "haiku",
            "gpt4o_mini",
        }
        recorder.close()

    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_complete_marker_without_artifact_cannot_reach_formal_consensus(
        self, mock_log, mock_info, mock_summary, mock_start, mock_prompt, mock_show, tmp_path
    ):
        """Legacy completion syntax must not satisfy an artifact-bound task."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=1)
        recorder = RunBundleRecorder(tmp_path / "runs", _artifact_manifest(config))
        agent = _make_mock_agent("haiku", message="Done.\n[COMPLETE]")
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, ["haiku"]),
            config=config,
            memories={},
            recorder=recorder,
        )

        with patch.object(room, "_shutdown"):
            state = room.run("Maintain the spec.")

        assert state.termination_reason is TerminationReason.TURN_LIMIT
        assert agent.generate.call_args.kwargs["include_completion"] is False
        recorder.close()

    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_malformed_envelope_feedback_guides_next_attempt_then_clears(
        self, mock_log, mock_info, mock_summary, mock_start, mock_prompt, mock_show,
        tmp_path,
    ):
        """A rejected envelope should receive a final-position repair instruction."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=3)
        recorder = RunBundleRecorder(tmp_path / "runs", _artifact_manifest(config))
        agent = _make_mock_agent("haiku")
        call_count = 0

        def generate(**kwargs):
            nonlocal call_count
            call_count += 1
            context = kwargs["task_context"]
            instruction = kwargs["response_instruction"]
            if call_count == 1:
                assert "FORMAL TASK RESPONSE" in instruction
                assert "[ARTIFACT_SUBMISSION]" in instruction
                return self._response(
                    "Here is the artifact.\n"
                    "[ARTIFACT_SUBMISSION]\n{\"value\":1}\n"
                    "[/ARTIFACT_SUBMISSION]",
                    "haiku",
                )
            if call_count == 2:
                assert "ARTIFACT SUBMISSION FEEDBACK" not in context
                assert "previous artifact submission was NOT accepted" in instruction
                assert "No candidate was captured" in instruction
                assert "Resubmit the artifact now" in instruction
                return self._response(
                    "[ARTIFACT_SUBMISSION]\n{\"value\":1}\n"
                    "[/ARTIFACT_SUBMISSION]",
                    "haiku",
                )
            assert "exact APPROVE control" in instruction
            assert "ARTIFACT SUBMISSION FEEDBACK" not in instruction
            return self._response(self._approval_from_context(context), "haiku")

        agent.generate.side_effect = generate
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, ["haiku"]),
            config=config,
            memories={},
            recorder=recorder,
        )

        with patch.object(room, "_shutdown"):
            state = room.run("Maintain the spec.")

        events = [
            EventRecord.from_json(line)
            for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
        ]
        assert state.termination_reason is TerminationReason.CONSENSUS
        assert call_count == 3
        assert len(
            [event for event in events if event.event_type is EventType.ARTIFACT_CAPTURED]
        ) == 1
        assert [
            event.payload["failure_kind"]
            for event in events
            if event.event_type is EventType.ARTIFACT_CAPTURE_FAILED
        ] == ["malformed_submission"]
        recorder.close()

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_replacement_invalidates_approval_and_repair_rounds_are_bounded(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt,
        tmp_path,
    ):
        """A changed hash clears approval and cannot extend the repair window."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=5)
        recorder = RunBundleRecorder(tmp_path / "runs", _artifact_manifest(config))
        haiku = _make_mock_agent("haiku")
        mini = _make_mock_agent("gpt4o_mini")
        haiku_calls = 0
        mini_calls = 0

        def haiku_generate(**kwargs):
            nonlocal haiku_calls
            haiku_calls += 1
            if haiku_calls == 1:
                message = "[ARTIFACT_SUBMISSION]\n{\"value\":1}\n[/ARTIFACT_SUBMISSION]"
            elif haiku_calls == 2:
                message = "[ARTIFACT_SUBMISSION]\n{\"value\":2}\n[/ARTIFACT_SUBMISSION]"
            else:
                message = "Awaiting review."
            return self._response(message, "haiku")

        def mini_generate(**kwargs):
            nonlocal mini_calls
            mini_calls += 1
            message = (
                self._approval_from_context(kwargs["task_context"])
                if mini_calls == 1
                else "I have not approved the replacement."
            )
            return self._response(message, "gpt4o_mini")

        haiku.generate.side_effect = haiku_generate
        mini.generate.side_effect = mini_generate
        cost = CostController(config, ["haiku", "gpt4o_mini"])
        room = ChatRoom(
            agents=[haiku, mini],
            cost_controller=cost,
            config=config,
            memories={},
            recorder=recorder,
        )

        with patch.object(room, "_shutdown"):
            state = room.run("Maintain the spec.")

        assert state.termination_reason is TerminationReason.PROTOCOL_REPAIR_EXHAUSTED
        assert state.completed_rounds == 3
        assert cost.get_report().per_purpose[BudgetPurpose.INFERENCE].calls == 6
        events = [
            EventRecord.from_json(line)
            for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
        ]
        invalidation = next(
            event
            for event in events
            if event.event_type is EventType.CANDIDATE_APPROVALS_INVALIDATED
        )
        assert invalidation.payload["invalidated_agent_ids"] == ["gpt4o_mini"]
        recorder.close()


class TestPurposeAwareRuntimeBudgets:
    """Verify inference exhaustion cannot spend the reserved shutdown allowance."""

    def test_repair_instruction_matches_budget_measurement_and_generation(self):
        """ChatRoom must gate and generate from the same call-specific constraint."""
        config = _make_config(max_turns=1)
        budget = BudgetPlan(
            context_max_bytes_per_call=10_000,
            memory_max_bytes_per_call=1_000,
            memory_state_max_bytes=1_000,
            inference_max_calls=1,
            inference_max_tokens=100,
            inference_max_cost_usd=None,
            shutdown_max_calls=0,
            shutdown_max_tokens=0,
            shutdown_max_cost_usd=0.0,
            evaluation_max_calls=0,
            evaluation_max_tokens=0,
            evaluation_max_cost_usd=0.0,
            tool_max_calls=0,
            tool_max_result_bytes=0,
        )
        agent = _make_mock_agent("haiku")
        agent.measure_context_bytes.return_value = SimpleNamespace(
            total_bytes=500,
            fixed_instruction_bytes=300,
            task_context_bytes=0,
            history_bytes=100,
            memory_bytes=100,
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, ["haiku"], budget),
            config=config,
            memories={},
        )
        instruction = "ARTIFACT SUBMISSION FEEDBACK (AUTHORITATIVE)\nRepair it."
        room._artifact_submission_feedback = instruction

        response = room._generate_with_budget(
            agent,
            history=[],
            goal="Produce the artifact.",
        )

        assert response is agent.generate.return_value
        assert (
            agent.measure_context_bytes.call_args.kwargs["response_instruction"]
            == instruction
        )
        assert agent.generate.call_args.kwargs["response_instruction"] == instruction

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_shutdown_call_runs_after_inference_bucket_is_exhausted(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """One inference call at its cap should leave one reserved shutdown call."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=1)
        budget = BudgetPlan(
            context_max_bytes_per_call=10_000,
            memory_max_bytes_per_call=1_000,
            memory_state_max_bytes=1_000,
            inference_max_calls=1,
            inference_max_tokens=15,
            inference_max_cost_usd=None,
            shutdown_max_calls=1,
            shutdown_max_tokens=15,
            shutdown_max_cost_usd=None,
            evaluation_max_calls=0,
            evaluation_max_tokens=0,
            evaluation_max_cost_usd=0.0,
            tool_max_calls=0,
            tool_max_result_bytes=0,
        )
        agent = _make_mock_agent("haiku", message="Done.\n[COMPLETE]")
        agent.measure_context_bytes.return_value = SimpleNamespace(
            total_bytes=500,
            fixed_instruction_bytes=300,
            task_context_bytes=0,
            history_bytes=100,
            memory_bytes=100,
        )
        cost = CostController(config, ["haiku"], budget)
        room = ChatRoom(
            agents=[agent],
            cost_controller=cost,
            config=config,
            memories={},
        )

        room.run("Finish once.")

        purposes = [call.kwargs["purpose"] for call in agent.generate.call_args_list]
        assert purposes == [
            ModelOperationPurpose.CONVERSATION,
            ModelOperationPurpose.PERSONAL_SUMMARY,
        ]
        report = cost.get_report()
        assert report.per_purpose[BudgetPurpose.INFERENCE].total_tokens == 15
        assert report.per_purpose[BudgetPurpose.SHUTDOWN].total_tokens == 15
        assert report.total_input_tokens + report.total_output_tokens == 30

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_malformed_final_submission_records_malformed_and_missing_states(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt,
        tmp_path,
    ):
        """A completion vote cannot turn invalid artifact syntax into a capture."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=1)
        recorder = RunBundleRecorder(
            tmp_path / "runs", _artifact_manifest(config)
        )
        agent = _make_mock_agent(
            "haiku",
            message=(
                "[ARTIFACT_SUBMISSION]\nnot-json\n"
                "[/ARTIFACT_SUBMISSION]\n[COMPLETE]"
            ),
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, ["haiku"]),
            config=config,
            memories={},
            recorder=recorder,
        )

        with patch.object(room, "_shutdown"), patch.object(
            room, "_finish_experiment_record"
        ):
            room.run("Maintain the spec.")

        failure_kinds = [
            event.payload["failure_kind"]
            for event in (
                EventRecord.from_json(line)
                for line in recorder.events_path.read_text(
                    encoding="utf-8"
                ).splitlines()
            )
            if event.event_type is EventType.ARTIFACT_CAPTURE_FAILED
        ]
        assert failure_kinds == ["malformed_submission", "missing_submission"]
        assert list(recorder.artifacts_path.iterdir()) == []
        recorder.close()

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_artifact_write_failure_stops_later_agents_and_shutdown_calls(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt,
        tmp_path,
        monkeypatch,
    ):
        """A failed artifact write must prevent all later paid model operations."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        config = _make_config(max_turns=1)
        recorder = RunBundleRecorder(
            tmp_path / "runs", _artifact_manifest(config)
        )
        first = _make_mock_agent(
            "haiku",
            message=(
                "[ARTIFACT_SUBMISSION]\n{}\n[/ARTIFACT_SUBMISSION]"
            ),
        )
        second = _make_mock_agent("gpt4o_mini")
        room = ChatRoom(
            agents=[first, second],
            cost_controller=CostController(
                config, ["haiku", "gpt4o_mini"]
            ),
            config=config,
            memories={},
            recorder=recorder,
        )

        def fail_write(_path, _content):
            raise RecorderWriteError("simulated artifact failure")

        monkeypatch.setattr("experiment.recorder._exclusive_write_bytes", fail_write)
        with patch.object(room, "_shutdown") as shutdown:
            with pytest.raises(RecorderWriteError, match="artifact failure"):
                room.run("Maintain the spec.")

        first.generate.assert_called_once()
        second.generate.assert_not_called()
        shutdown.assert_not_called()
        assert recorder.failed is True

    @patch("village.agent.anthropic.Anthropic")
    def test_tool_round_trip_records_two_calls_and_one_committed_turn(
        self, mock_anthropic_cls, tmp_path
    ):
        """One visible tool-assisted answer should commit only its final response."""
        config = _make_config(max_turns=1, cap=10_000)
        config.cost_controls.web_search_enabled = True
        config.agents["haiku"].provider = "anthropic"
        config.agents["gpt4o_mini"].enabled = False
        config.agents["gemini_flash"].enabled = False
        cost = CostController(config, ["haiku"])
        recorder = RunBundleRecorder(
            tmp_path / "runs",
            _build_run_manifest(config, "Research a fact."),
        )

        tool_block = MagicMock()
        tool_block.type = "tool_use"
        tool_block.id = "tool-1"
        tool_block.name = "web_search"
        tool_block.input = {"query": "memory research"}
        first = MagicMock(stop_reason="tool_use", content=[tool_block])
        first.usage.input_tokens = 11
        first.usage.output_tokens = 4
        final = MagicMock(stop_reason="end_turn")
        final.content = [MagicMock(text="[MESSAGE] Answered.\n[COMPLETE]")]
        final.usage.input_tokens = 17
        final.usage.output_tokens = 6
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = [first, final]
        mock_anthropic_cls.return_value = mock_client
        agent = ClaudeAgent(
            config.agents["haiku"],
            thinking_enabled=False,
            web_search_enabled=True,
            recorder=recorder,
            cost_estimator=cost.estimate_cost,
            usage_recorder=cost.record,
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=cost,
            config=config,
            memories={},
            recorder=recorder,
        )
        log_path = tmp_path / "legacy.jsonl"

        with (
            patch(
                "village.chat_room._open_session_log",
                return_value=(log_path, log_path.open("w", encoding="utf-8")),
            ),
            patch("village.tools._execute_tool", return_value="tool result"),
            patch("village.display.show_tool_use"),
            patch.object(room, "_shutdown"),
            patch("village.chat_room.show_session_start"),
            patch("village.chat_room.show_session_summary"),
            patch("village.chat_room.show_info"),
            patch("village.chat_room.show_turn"),
            patch("village.chat_room.show_goal_complete"),
            patch("village.chat_room.show_completion_vote"),
        ):
            room.run("Research a fact.")

        events = [
            EventRecord.from_json(line)
            for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
        ]
        model_finishes = [
            event
            for event in events
            if event.event_type is EventType.MODEL_OPERATION_FINISHED
        ]
        assistant_commits = [
            event
            for event in events
            if event.event_type is EventType.TURN_COMMITTED
            and event.payload["role"] == "assistant"
        ]
        tool_finishes = [
            event
            for event in events
            if event.event_type is EventType.TOOL_OPERATION_FINISHED
        ]

        assert len(model_finishes) == 2
        assert len(tool_finishes) == 1
        assert len(assistant_commits) == 1
        assert assistant_commits[0].payload["producing_model_operation_id"] == (
            model_finishes[-1].operation_id
        )
        assert cost.get_report().total_input_tokens == 28
        assert cost.get_report().total_output_tokens == 10

    @patch("village.agent.anthropic.Anthropic")
    def test_real_bundle_reconciles_retries_shutdown_usage_and_commits(
        self, mock_anthropic_cls, tmp_path
    ):
        """One recorded run should reconcile every paid call with final totals."""
        config = _make_config(max_turns=1, cap=10_000)
        config.agents["haiku"].provider = "anthropic"
        config.agents["gpt4o_mini"].enabled = False
        config.agents["gemini_flash"].enabled = False
        cost = CostController(config, ["haiku"])
        manifest = _build_run_manifest(config, "Test goal.")
        recorder = RunBundleRecorder(tmp_path / "runs", manifest)

        def response(text):
            item = MagicMock()
            item.stop_reason = "end_turn"
            item.content = [MagicMock(text=text)]
            item.usage.input_tokens = 10
            item.usage.output_tokens = 5
            return item

        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.side_effect = [
            RuntimeError("temporary provider failure"),
            response("[MESSAGE] Done.\n[COMPLETE]"),
            response(
                "SUMMARY: Complete.\nMY_CONTRIBUTIONS: Finished.\n"
                "OPEN_QUESTIONS: none"
            ),
            response("DECISION: The task is complete."),
        ]
        agent = ClaudeAgent(
            config.agents["haiku"],
            thinking_enabled=False,
            recorder=recorder,
            cost_estimator=cost.estimate_cost,
            usage_recorder=cost.record,
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=cost,
            config=config,
            memories={},
            recorder=recorder,
        )
        log_path = tmp_path / "legacy.jsonl"

        with (
            patch(
                "village.chat_room._open_session_log",
                return_value=(log_path, log_path.open("w", encoding="utf-8")),
            ),
            patch("village.chat_room.show_session_start"),
            patch("village.chat_room.show_session_summary"),
            patch("village.chat_room.show_info"),
            patch("village.chat_room.show_turn"),
            patch("village.chat_room.show_goal_complete"),
            patch("village.chat_room.show_completion_vote"),
        ):
            room.run("Test goal.")

        events = [
            EventRecord.from_json(line)
            for line in recorder.events_path.read_text(encoding="utf-8").splitlines()
        ]
        starts = [
            event
            for event in events
            if event.event_type is EventType.MODEL_OPERATION_STARTED
        ]
        finished = [
            event
            for event in events
            if event.event_type is EventType.MODEL_OPERATION_FINISHED
        ]
        failed = [
            event
            for event in events
            if event.event_type is EventType.MODEL_OPERATION_FAILED
        ]
        assistant_commits = [
            event
            for event in events
            if event.event_type is EventType.TURN_COMMITTED
            and event.payload["role"] == "assistant"
        ]
        memory_writes = [
            event
            for event in events
            if event.event_type is EventType.MEMORY_OPERATION
            and event.payload["operation_type"] == "write"
        ]
        shutdown_events = [
            event
            for event in events
            if event.event_type is EventType.SHUTDOWN_STAGE
        ]
        report = cost.get_report()
        restored_manifest = RunManifest.from_json(
            recorder.manifest_path.read_text(encoding="utf-8")
        )

        assert [event.payload["retry_attempt"] for event in starts[:2]] == [1, 2]
        assert [event.payload["purpose"] for event in starts] == [
            "conversation",
            "conversation",
            "personal_summary",
            "decision_extraction",
        ]
        assert len(failed) == 1
        assert "input_tokens" not in failed[0].payload
        assert len(assistant_commits) == 1
        assert sum(event.payload["input_tokens"] for event in finished) == (
            report.total_input_tokens
        )
        assert sum(event.payload["output_tokens"] for event in finished) == (
            report.total_output_tokens
        )
        assert sum(event.payload["estimated_cost_usd"] for event in finished) == (
            pytest.approx(report.estimated_cost_usd)
        )
        assert len(memory_writes) == 2
        assert all(
            event.payload["related_model_operation_ids"]
            for event in memory_writes
        )
        assert all(
            "estimated_cost_usd" not in event.payload
            for event in memory_writes
        )
        assert len(shutdown_events) == 5
        assert restored_manifest.lifecycle.state is RunState.FINISHED
        lifecycle_results = {
            item.stage: item.status
            for item in restored_manifest.lifecycle.shutdown_stages
        }
        assert lifecycle_results == {
            ShutdownStage.PERSONAL_SUMMARY: ShutdownStageStatus.COMPLETED,
            ShutdownStage.DECISION_EXTRACTION: ShutdownStageStatus.COMPLETED,
            ShutdownStage.CONSENSUS_MERGE: ShutdownStageStatus.SKIPPED,
            ShutdownStage.PERSONAL_MEMORY_WRITE: ShutdownStageStatus.COMPLETED,
            ShutdownStage.SHARED_MEMORY_WRITE: ShutdownStageStatus.COMPLETED,
        }
        inspection = inspect_run_bundle(recorder.bundle_path)
        assert inspection.status is InspectionStatus.VALID
        assert inspection.issues == ()

    @patch("village.agent.anthropic.Anthropic")
    def test_budget_exhaustion_records_shared_output_as_skipped(
        self, mock_anthropic_cls, tmp_path
    ):
        """No shared output after the cap must be a skip, not empty success."""
        config = _make_config(max_turns=1, cap=15)
        config.agents["haiku"].provider = "anthropic"
        config.agents["gpt4o_mini"].enabled = False
        config.agents["gemini_flash"].enabled = False
        cost = CostController(config, ["haiku"])
        recorder = RunBundleRecorder(
            tmp_path / "runs",
            _build_run_manifest(config, "Finish once."),
        )
        response = MagicMock(stop_reason="end_turn")
        response.content = [MagicMock(text="[MESSAGE] Done.\n[COMPLETE]")]
        response.usage.input_tokens = 10
        response.usage.output_tokens = 5
        mock_client = MagicMock()
        mock_client.messages.create.return_value = response
        mock_anthropic_cls.return_value = mock_client
        agent = ClaudeAgent(
            config.agents["haiku"],
            thinking_enabled=False,
            recorder=recorder,
            cost_estimator=cost.estimate_cost,
            usage_recorder=cost.record,
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=cost,
            config=config,
            memories={},
            recorder=recorder,
        )
        log_path = tmp_path / "legacy.jsonl"

        with (
            patch(
                "village.chat_room._open_session_log",
                return_value=(log_path, log_path.open("w", encoding="utf-8")),
            ),
            patch("village.chat_room.show_session_start"),
            patch("village.chat_room.show_session_summary"),
            patch("village.chat_room.show_info"),
            patch("village.chat_room.show_turn"),
            patch("village.chat_room.show_goal_complete"),
            patch("village.chat_room.show_completion_vote"),
        ):
            room.run("Finish once.")

        manifest = RunManifest.from_json(
            recorder.manifest_path.read_text(encoding="utf-8")
        )
        shared_result = next(
            item
            for item in manifest.lifecycle.shutdown_stages
            if item.stage is ShutdownStage.SHARED_MEMORY_WRITE
        )
        assert shared_result.status is ShutdownStageStatus.SKIPPED
        assert shared_result.reason is not None
        assert mock_client.messages.create.call_count == 1
        assert memory_module.load_shared() is None
        inspection = inspect_run_bundle(recorder.bundle_path)
        assert inspection.status is InspectionStatus.VALID
        assert inspection.termination_reason == "budget_exhausted"

    @patch("village.agent.anthropic.Anthropic")
    def test_completion_record_failure_accounts_usage_and_stops_shutdown_calls(
        self, mock_anthropic_cls, tmp_path
    ):
        """A failed terminal write must preserve cost and stop later paid work."""
        config = _make_config(max_turns=1, cap=10_000)
        config.agents["haiku"].provider = "anthropic"
        cost = CostController(config, ["haiku"])
        recorder = MagicMock()
        recorder.failed = False

        def record_event(event_type, *_args, **_kwargs):
            if event_type is EventType.MODEL_OPERATION_FINISHED:
                raise RecorderWriteError("completion write failed")

        recorder.record_event.side_effect = record_event
        response = MagicMock(stop_reason="end_turn")
        response.content = [MagicMock(text="[MESSAGE] Done.")]
        response.usage.input_tokens = 12
        response.usage.output_tokens = 7
        mock_client = MagicMock()
        mock_client.messages.create.return_value = response
        mock_anthropic_cls.return_value = mock_client
        agent = ClaudeAgent(
            config.agents["haiku"],
            thinking_enabled=False,
            recorder=recorder,
            cost_estimator=cost.estimate_cost,
            usage_recorder=cost.record,
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=cost,
            config=config,
            memories={},
            recorder=recorder,
        )
        log_path = tmp_path / "legacy.jsonl"

        with (
            patch(
                "village.chat_room._open_session_log",
                return_value=(log_path, log_path.open("w", encoding="utf-8")),
            ),
            patch("village.chat_room.show_session_start"),
            patch("village.chat_room.show_session_summary"),
            patch("village.chat_room.show_info"),
            pytest.raises(RecorderWriteError, match="completion write failed"),
        ):
            room.run("Test goal.")

        assert mock_client.messages.create.call_count == 1
        usage = cost.get_usage("haiku")
        assert (usage.input_tokens, usage.output_tokens) == (12, 7)


class TestTokenBudgetEnforcement:
    """Verify silenced agents are skipped in the loop."""

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_agent_silenced")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_silenced_agent_skips_generate(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_silenced, mock_prompt
    ):
        """An agent that exceeds its cap before a turn should not have generate() called."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
        # Set cap to 0 so haiku is immediately silenced
        room = _make_room(agents=agents, max_turns=1, cap=0)

        # Pre-silence haiku manually (simulating it hit the cap in a prior turn)
        room._cost.silence("haiku")

        state = room.run("Test goal.")

        # haiku should not have had generate() called during the session loop.
        # A silenced agent is also blocked from shutdown model calls.
        session_loop_calls = [
            c for c in agents[0].generate.call_args_list
            if c.kwargs.get("goal") == "Test goal."
            or (c.args and len(c.args) > 1 and c.args[1] == "Test goal.")
        ]
        assert len(session_loop_calls) == 0
        agents[0].generate.assert_not_called()
        assert state.termination_reason is TerminationReason.AGENT_FAILURES


class TestHistoryAppend:
    """Verify agent messages are added to shared history correctly."""

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_agent_messages_appear_in_history(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show, mock_prompt
    ):
        """After a round, each agent's message should be in the shared history."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku",       message="Haiku says hi."),
            _make_mock_agent("gpt4o_mini",  message="Mini says hi."),
            _make_mock_agent("gemini_flash",message="Flash says hi."),
        ]
        room = _make_room(agents=agents, max_turns=1)
        room.run("Test goal.")

        # All three messages should be in history (role="assistant"), each
        # prefixed with the agent's display name for attribution.
        assistant_messages = [
            m["content"] for m in room._history if m["role"] == "assistant"
        ]
        # Check that each agent's message appears with its label
        assert any("[Haiku]: Haiku says hi." in m for m in assistant_messages)
        assert any("[Gpt4o_mini]: Mini says hi." in m for m in assistant_messages)
        assert any("[Gemini_flash]: Flash says hi." in m for m in assistant_messages)


class TestConsensusExtraction:
    """Tests for the structured summary parsing and decision extraction helpers.

    Why this matters: The shutdown process relies on parsing semi-structured
    LLM output (SUMMARY:, MY_CONTRIBUTIONS:, DECISION: lines). If parsing
    is brittle, agents lose memory. These tests verify resilience to
    imperfect LLM responses.
    """

    def test_parse_structured_summary_well_formed(self):
        """A well-formed response should parse all three fields correctly."""
        from village.chat_room import _parse_structured_summary
        raw = (
            "SUMMARY: We discussed the project architecture and decided on microservices.\n"
            "MY_CONTRIBUTIONS: I proposed using event-driven communication.\n"
            "OPEN_QUESTIONS: How to handle authentication, What database to use"
        )
        result = _parse_structured_summary(raw)
        assert "microservices" in result["summary"]
        assert "event-driven" in result["my_contributions"]
        assert len(result["open_questions"]) == 2
        assert "How to handle authentication" in result["open_questions"]

    def test_parse_structured_summary_fallback(self):
        """If the model ignores the format, the whole response becomes the summary."""
        from village.chat_room import _parse_structured_summary
        raw = "We had a great discussion about Python projects and tooling."
        result = _parse_structured_summary(raw)
        assert result["summary"] == raw.strip()
        assert result["my_contributions"] == "Not parsed from response."

    def test_parse_structured_summary_none_questions(self):
        """OPEN_QUESTIONS: none should produce an empty list."""
        from village.chat_room import _parse_structured_summary
        raw = (
            "SUMMARY: All resolved.\n"
            "MY_CONTRIBUTIONS: Led the decision.\n"
            "OPEN_QUESTIONS: none"
        )
        result = _parse_structured_summary(raw)
        assert result["open_questions"] == []

    def test_parse_structured_summary_cleans_historical_format_artifacts(self):
        """Markdown labels and a terminal completion vote should not enter memory."""
        from village.chat_room import _parse_structured_summary
        raw = (
            "**SUMMARY:** All resolved.\n"
            "- **MY_CONTRIBUTIONS:** Led the decision.\n"
            "**OPEN_QUESTIONS:** none  \n[COMPLETE]"
        )
        result = _parse_structured_summary(raw)
        assert result == {
            "summary": "All resolved.",
            "my_contributions": "Led the decision.",
            "open_questions": [],
        }

    def test_parse_structured_summary_discards_live_thinking_preamble(self):
        """A concatenated field block should exclude the preceding thinking text."""
        from village.chat_room import _parse_structured_summary

        raw = (
            "THINKING]\nI need to summarize the session and identify my role."
            "SUMMARY: The group confirmed that the task was complete.\n"
            "MY_CONTRIBUTIONS: I drove the group toward closure.\n"
            "OPEN_QUESTIONS: none"
        )

        assert _parse_structured_summary(raw) == {
            "summary": "The group confirmed that the task was complete.",
            "my_contributions": "I drove the group toward closure.",
            "open_questions": [],
        }

    def test_parse_structured_summary_treats_explained_none_as_empty(self):
        """The observed explanatory none variant should not become a question."""
        from village.chat_room import _parse_structured_summary

        raw = (
            "SUMMARY: The task was completed.\n"
            "MY_CONTRIBUTIONS: I confirmed the result.\n"
            "OPEN_QUESTIONS: None. Goal achieved and session complete."
        )

        assert _parse_structured_summary(raw)["open_questions"] == []

    def test_parse_decisions_well_formed(self):
        """DECISION: prefixed lines should be parsed into a list."""
        from village.chat_room import _parse_decisions
        raw = (
            "DECISION: Use Python 3.12 for the project.\n"
            "DECISION: Deploy on Cloudflare Pages.\n"
            "Some extra commentary here.\n"
            "DECISION: Use pytest for testing."
        )
        result = _parse_decisions(raw)
        assert len(result) == 3
        assert "Python 3.12" in result[0]

    def test_parse_decisions_none(self):
        """DECISION: none should return an empty list."""
        from village.chat_room import _parse_decisions
        result = _parse_decisions("DECISION: none")
        assert result == []

    def test_parse_decisions_empty(self):
        """A response with no DECISION: lines should return empty list."""
        from village.chat_room import _parse_decisions
        result = _parse_decisions("We didn't really decide anything concrete.")
        assert result == []

    def test_parse_decisions_handles_bullets_bold_and_terminal_markers(self):
        """Common presentation variants should yield clean decision text."""
        from village.chat_room import _parse_decisions
        raw = (
            "- **DECISION:** Use structured logs.\n"
            "* decision: Preserve raw failures. [/MESSAGE]\n"
            "**DECISION:** none [COMPLETE]"
        )
        assert _parse_decisions(raw) == [
            "Use structured logs.",
            "Preserve raw failures.",
        ]


class TestCompletionVoting:
    """Tests for the [COMPLETE] vote-based structured stopping mechanism.

    Why this matters: Post-decision looping was identified as the #2 ceiling in
    Phase 1 (30-54% of turns wasted). Structured stopping lets agents signal
    consensus and end the session early, saving tokens and producing cleaner output.
    """

    @patch("village.chat_room.show_completion_vote")
    @patch("village.chat_room.show_goal_complete")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_all_agents_vote_complete_ends_session(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show,
        mock_prompt, mock_goal_complete, mock_vote
    ):
        """When all agents include [COMPLETE], the session should end after that round."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        # All three agents vote [COMPLETE] in their messages
        agents = [
            _make_mock_agent("haiku",        message="Done!\n[COMPLETE]"),
            _make_mock_agent("gpt4o_mini",   message="Agreed.\n[COMPLETE]"),
            _make_mock_agent("gemini_flash",  message="All settled.\n[COMPLETE]"),
        ]
        # max_turns=5 so we can verify early exit (shouldn't reach round 2)
        room = _make_room(agents=agents, max_turns=5)
        state = room.run("Test goal.")

        # show_goal_complete should have been called exactly once
        mock_goal_complete.assert_called_once()
        assert state.termination_reason is TerminationReason.CONSENSUS
        assert state.completed_rounds == 1
        # Each agent should vote once in round 1, so 3 vote display calls
        assert mock_vote.call_count == 3
        # Verify only 1 session-loop call per agent (ended after round 1).
        # Shutdown adds extra calls (summary, decision extraction, merger)
        # but we only care that the loop exited early here.
        for agent in agents:
            session_loop_calls = [
                c for c in agent.generate.call_args_list
                if c.kwargs.get("goal") == "Test goal."
                or (c.args and len(c.args) > 1 and c.args[1] == "Test goal.")
            ]
            assert len(session_loop_calls) == 1

    @patch("village.chat_room.show_completion_vote")
    @patch("village.chat_room.show_goal_complete")
    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_partial_vote_does_not_end_session(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show,
        mock_prompt, mock_goal_complete, mock_vote
    ):
        """If only some agents vote [COMPLETE], the session continues normally."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        # Only haiku votes [COMPLETE]; others don't
        agents = [
            _make_mock_agent("haiku",        message="I think we're done.\n[COMPLETE]"),
            _make_mock_agent("gpt4o_mini",   message="I have more to discuss."),
            _make_mock_agent("gemini_flash",  message="Let's keep going."),
        ]
        room = _make_room(agents=agents, max_turns=2)
        room.run("Test goal.")

        # show_goal_complete should NOT have been called
        mock_goal_complete.assert_not_called()
        # Only haiku's vote should be displayed (once per round = 2 times for 2 rounds)
        assert mock_vote.call_count == 2

    @patch("village.chat_room.show_completion_vote")
    @patch("village.chat_room.show_goal_complete")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room._open_session_log")
    def test_silenced_agent_does_not_block_completion(
        self, mock_log, mock_info, mock_summary, mock_start, mock_show,
        mock_goal_complete, mock_vote
    ):
        """A silenced agent should not prevent the remaining active agents
        from reaching [COMPLETE] consensus."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())

        agents = [
            _make_mock_agent("haiku",        message="Done!\n[COMPLETE]"),
            _make_mock_agent("gpt4o_mini",   message="Agreed!\n[COMPLETE]"),
            _make_mock_agent("gemini_flash",  message="I won't respond."),
        ]
        # Use autonomous mode (no user prompt needed)
        config = _make_config(max_turns=5, cap=10000)
        config.cost_controls.user_input_enabled = False
        cost = CostController(config, [a.name for a in agents])
        room = ChatRoom(agents=agents, cost_controller=cost, config=config, memories={})

        # Pre-silence gemini_flash — simulating it was silenced by errors
        cost.silence("gemini_flash")

        room.run("Test goal.")

        # Session should end via [COMPLETE] consensus of the 2 active agents
        mock_goal_complete.assert_called_once()


class TestShutdownAccounting:
    """Verify that memory-maintenance calls share the session accounting boundary."""

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_final_report_includes_all_shutdown_calls(
        self, mock_log, mock_start, mock_show, mock_info, mock_summary, mock_prompt
    ):
        """Personal summary, extraction, and merger usage should appear in totals."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
        room = _make_room(agents=agents, max_turns=1, cap=10_000)

        room.run("Test goal.")

        report = mock_summary.call_args.args[0]
        # One conversation call each, one summary each, one extraction each,
        # then the first available agent performs the consensus merge.
        assert [agent.generate.call_count for agent in agents] == [4, 3, 3]
        assert report.total_input_tokens == 100
        assert report.total_output_tokens == 50
        assert report.per_agent["haiku"].turns_taken == 4
        assert report.per_agent["gpt4o_mini"].turns_taken == 3
        assert report.per_agent["gemini_flash"].turns_taken == 3
        mock_summary.assert_called_once()
        assert [
            item.kwargs["purpose"] for item in agents[0].generate.call_args_list
        ] == [
            ModelOperationPurpose.CONVERSATION,
            ModelOperationPurpose.PERSONAL_SUMMARY,
            ModelOperationPurpose.DECISION_EXTRACTION,
            ModelOperationPurpose.CONSENSUS_MERGE,
        ]

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_exhausted_agents_make_no_shutdown_calls(
        self, mock_log, mock_start, mock_show, mock_info, mock_summary, mock_prompt
    ):
        """A call that reaches the soft cap should prevent later memory calls."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        agents = [
            _make_mock_agent("haiku"),
            _make_mock_agent("gpt4o_mini"),
            _make_mock_agent("gemini_flash"),
        ]
        room = _make_room(agents=agents, max_turns=1, cap=15)

        room.run("Test goal.")

        report = mock_summary.call_args.args[0]
        assert [agent.generate.call_count for agent in agents] == [1, 1, 1]
        assert report.total_input_tokens == 30
        assert report.total_output_tokens == 15

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_error")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_summary_failure_saves_deterministic_fallback_memory(
        self,
        mock_log,
        mock_start,
        mock_show,
        mock_error,
        mock_info,
        mock_summary,
        mock_prompt,
    ):
        """A failed shutdown call should not break the cumulative session count."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        agent = _make_mock_agent("gemini_flash", message="Done.\n[COMPLETE]")
        conversation_response = agent.generate.return_value
        agent.generate.side_effect = [
            conversation_response,
            ValueError("Gemini returned no text content."),
        ]
        room = _make_room(agents=[agent], max_turns=1, cap=10_000)

        room.run("Test goal.")

        saved = memory_module.load_personal("gemini_flash")
        assert saved["session_count"] == 1
        reflection = saved["reflections"][-1]
        assert reflection["goal"] == "Test goal."
        assert "AUTO-GENERATED FALLBACK" in reflection["summary"]
        assert reflection["my_contributions"] == (
            "Agent was unavailable for memory generation."
        )
        mock_error.assert_called_once()


class TestSessionLifecycle:
    """Verify that shutdown receives an explicit, truthful session state."""

    @patch("village.chat_room.prompt_user", return_value="goal: Revised goal")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_final_goal_is_saved_after_user_update(
        self, mock_log, mock_start, mock_show, mock_info, mock_summary, mock_prompt
    ):
        """A final-round goal update must reach runtime state and personal memory."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        agents = [
            _make_mock_agent("haiku", message="DECISION: Keep the revised scope."),
            _make_mock_agent("gpt4o_mini", message="DECISION: Keep the revised scope."),
            _make_mock_agent("gemini_flash", message="DECISION: Keep the revised scope."),
        ]
        room = _make_room(agents=agents, max_turns=1)

        state = room.run("Initial goal")

        assert state.final_goal == "Revised goal"
        assert state.completed_rounds == 1
        assert state.termination_reason is TerminationReason.TURN_LIMIT
        for agent_name in ("haiku", "gpt4o_mini", "gemini_flash"):
            saved = memory_module.load_personal(agent_name)
            assert saved["reflections"][-1]["goal"] == "Revised goal"
        assert memory_module.load_shared()["decisions"][-1]["goal"] == "Revised goal"

    @patch("village.chat_room.prompt_user", return_value="")
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_session_number_uses_highest_active_memory_count(
        self, mock_log, mock_start, mock_show, mock_info, mock_summary, mock_prompt
    ):
        """A later agent's memory count must prevent duplicate session numbers."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        memories = {
            "personal": {
                "haiku": {"session_count": 2, "reflections": []},
                "gpt4o_mini": {"session_count": 7, "reflections": []},
                "gemini_flash": {"session_count": 4, "reflections": []},
            },
            "shared": {"session_count": 5, "decisions": []},
        }
        room = _make_room(max_turns=1, memories=memories)

        room.run("Test goal")

        for agent_name in ("haiku", "gpt4o_mini", "gemini_flash"):
            assert memory_module.load_personal(agent_name)["session_count"] == 8

    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_budget_exhaustion_records_actual_completed_rounds(
        self, mock_log, mock_start, mock_show, mock_info, mock_summary
    ):
        """Fallback memory should report one completed round, not the configured five."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        room = _make_room(max_turns=5, cap=15)

        state = room.run("Test goal")

        assert state.completed_rounds == 1
        assert state.termination_reason is TerminationReason.BUDGET_EXHAUSTED
        saved = memory_module.load_personal("haiku")
        assert "Session ran for 1 round." in saved["reflections"][-1]["summary"]
        assert "Session ran for 5 rounds." not in saved["reflections"][-1]["summary"]

    @pytest.mark.parametrize(
        ("error", "expected_reason"),
        [
            (KeyboardInterrupt(), TerminationReason.INTERRUPTED),
            (RuntimeError("loop failed"), TerminationReason.ERROR),
        ],
    )
    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_abnormal_termination_is_retained_after_cleanup(
        self, mock_log, mock_start, mock_info, mock_summary, error, expected_reason
    ):
        """Interruptions and failures should remain inspectable when run() re-raises."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        room = _make_room(max_turns=1)

        with patch.object(room, "_run_loop", side_effect=error), patch.object(
            room, "_shutdown"
        ):
            with pytest.raises(type(error)):
                room.run("Test goal")

        assert room.session_state is not None
        assert room.session_state.termination_reason is expected_reason
        assert room.session_state.completed_rounds == 0

    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_session_start")
    def test_interrupted_run_finalizes_an_inspectable_bundle(
        self,
        mock_start,
        mock_info,
        mock_summary,
        tmp_path,
    ):
        """A handled interrupt should remain a valid, reconstructable run bundle."""
        config = _make_config(max_turns=1)
        config.agents["haiku"].provider = "anthropic"
        config.agents["gpt4o_mini"].enabled = False
        config.agents["gemini_flash"].enabled = False
        agent = _make_mock_agent("haiku")
        recorder = RunBundleRecorder(
            tmp_path / "runs",
            _build_run_manifest(config, "Interrupt safely."),
        )
        room = ChatRoom(
            agents=[agent],
            cost_controller=CostController(config, [agent.name]),
            config=config,
            memories={},
            recorder=recorder,
        )
        log_path = tmp_path / "legacy.jsonl"

        with (
            patch(
                "village.chat_room._open_session_log",
                return_value=(log_path, log_path.open("w", encoding="utf-8")),
            ),
            patch.object(room, "_run_loop", side_effect=KeyboardInterrupt()),
            patch.object(room, "_shutdown"),
            pytest.raises(KeyboardInterrupt),
        ):
            room.run("Interrupt safely.")

        restored = RunManifest.from_json(
            recorder.manifest_path.read_text(encoding="utf-8")
        )
        report = inspect_run_bundle(recorder.bundle_path)
        assert restored.lifecycle.state is RunState.FINISHED
        assert (
            restored.lifecycle.termination_reason
            is ExperimentTerminationReason.INTERRUPTED
        )
        assert report.status is InspectionStatus.VALID
        assert report.termination_reason == "interrupted"
        assert not recorder.outcome_path.exists()

    @patch("village.chat_room.show_session_summary")
    @patch("village.chat_room.show_info")
    @patch("village.chat_room.show_turn")
    @patch("village.chat_room.show_session_start")
    @patch("village.chat_room._open_session_log")
    def test_shutdown_failure_marks_an_otherwise_normal_session_as_error(
        self, mock_log, mock_start, mock_show, mock_info, mock_summary
    ):
        """A cleanup exception must not leave a misleading normal termination state."""
        mock_log.return_value = (Path("/tmp/test.jsonl"), MagicMock())
        room = _make_room(max_turns=1)

        with patch.object(room, "_shutdown", side_effect=RuntimeError("cleanup failed")):
            with pytest.raises(RuntimeError, match="cleanup failed"):
                room.run("Test goal")

        assert room.session_state is not None
        assert room.session_state.termination_reason is TerminationReason.ERROR
        mock_summary.assert_called_once()
