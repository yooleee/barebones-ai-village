"""Tests for configuration-driven application wiring in main.py."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, MagicMock, patch
from uuid import uuid4

import pytest

import main as main_module
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.protocol import (
    BudgetPlan,
    ConditionSpec,
    PriorArtifactSlot,
    ProtocolValidationError,
    RunPlan,
    TaskDefinition,
    TaskInstance,
    TaskSplit,
    canonical_json_sha256,
)
from experiment.recorder import content_sha256
from experiment.schema import (
    ArtifactRole,
    CodeState,
    ResolvedArtifactBinding,
    RunManifest,
    RunState,
    ShutdownStageStatus,
    TaskSemantic,
    TerminationReason,
)
from village.config import ConfigError, load_config


def test_run_session_accepts_explicit_roots_and_injected_agent_builder(tmp_path):
    """Programmatic execution should use caller-owned paths without loading YAML."""
    config = MagicMock(name="config")
    config.experiment.memory_policy_name = "phase2a-structured"
    config.experiment.memory_policy_version = "1.0"
    config.cost_controls.memory_history_window = 3
    config.agents = {
        "haiku": SimpleNamespace(name="haiku", enabled=True),
    }
    config.experiment.run_root = str(tmp_path / "runs")
    manifest = MagicMock(name="manifest")
    recorder = MagicMock(name="recorder")
    recorder.bundle_path = tmp_path / "runs" / "run-one"
    agents = [SimpleNamespace(name="haiku")]
    memories = {"personal": {"haiku": None}, "shared": None}
    state = SimpleNamespace(termination_reason="consensus")
    builder = MagicMock(return_value=agents)
    memory_root = tmp_path / "memory"
    log_root = tmp_path / "logs"

    with (
        patch.object(main_module, "_build_run_manifest", return_value=manifest),
        patch.object(main_module, "RunBundleRecorder", return_value=recorder),
        patch.object(
            main_module.memory_module, "load_all", return_value=memories
        ) as mock_load_memory,
        patch.object(main_module, "CostController") as mock_cost_controller,
        patch.object(main_module, "ChatRoom") as mock_chat_room,
    ):
        mock_chat_room.return_value.run.return_value = state
        result = main_module.run_session(
            config,
            "Test goal",
            memory_root=memory_root,
            log_root=log_root,
            agent_builder=builder,
        )

    mock_load_memory.assert_called_once_with(
        ["haiku"], recorder=recorder, memory_root=memory_root, allow_migration=True
    )
    mock_chat_room.assert_called_once_with(
        agents=agents,
        cost_controller=mock_cost_controller.return_value,
        config=config,
        memory_context=ANY,
        recorder=recorder,
        memory_root=memory_root,
        log_root=log_root,
    )
    assert result.state is state
    assert result.bundle_path == recorder.bundle_path
    assert result.usage is mock_cost_controller.return_value.get_report.return_value
    assert Path(config.experiment.run_root) == tmp_path / "runs"


def _phase3_run_plan(config, prompt: str) -> RunPlan:
    """Build a resolved plan that exactly matches the checked-in runtime config."""
    controls = config.cost_controls
    active = [agent for agent in config.agents.values() if agent.enabled]
    budget = BudgetPlan(
        context_max_bytes_per_call=64_000,
        memory_max_bytes_per_call=16_000,
        memory_state_max_bytes=64_000,
        inference_max_calls=30,
        inference_max_tokens=controls.per_agent_token_cap,
        inference_max_cost_usd=None,
        shutdown_max_calls=9,
        shutdown_max_tokens=8_000,
        shutdown_max_cost_usd=None,
        evaluation_max_calls=0,
        evaluation_max_tokens=0,
        evaluation_max_cost_usd=0.0,
        tool_max_calls=0,
        tool_max_result_bytes=0,
    )
    definition = TaskDefinition(
        task_definition_id=config.experiment.task_definition_id,
        version=config.experiment.task_definition_version,
        task_family="unit-2-test",
        description="Exercise resolved identity and semantic prompting.",
        prompt_template="{{prompt}}",
        allowed_semantics=(TaskSemantic.PRODUCE_NEW,),
        input_schema={"prompt": {"type": "string"}},
        artifact_roles=("primary_deliverable",),
        primary_artifact_role="primary_deliverable",
        artifact_media_type="application/json",
        artifact_serialization_version="canonical-json-1",
        deterministic_grader_ids=("schema-check",),
        deterministic_grader_versions={"schema-check": "1.0"},
        rubric_id=None,
        rubric_version=None,
        critical_criteria=("valid_schema",),
        noncritical_criteria=(),
        default_budget=budget,
        required_tools=tuple(main_module._enabled_tools(config)),
    )
    instance = TaskInstance(
        task_instance_id="scenario-unit-2-step-1",
        task_definition_id=definition.task_definition_id,
        task_definition_version=definition.version,
        scenario_id="scenario-unit-2",
        split=TaskSplit.DEVELOPMENT,
        inputs={"prompt": prompt},
        prompt=prompt,
        semantic=TaskSemantic.PRODUCE_NEW,
        prior_artifact_references=(),
        sequence_id="scenario-unit-2-sequence",
        sequence_position=1,
        predecessor_task_instance_ids=(),
        expected_artifact_roles=("primary_deliverable",),
        instance_seed=11,
        source_fixture_hash="e" * 64,
    )
    condition = ConditionSpec(
        condition_id=config.experiment.condition_id,
        memory_policy_name=config.experiment.memory_policy_name,
        memory_policy_version=config.experiment.memory_policy_version,
        memory_parameters={"history_window": controls.memory_history_window},
        agent_ids=tuple(agent.name for agent in active),
        model_ids={agent.name: agent.model for agent in active},
        persona_hashes={
            agent.name: content_sha256(agent.persona) for agent in active
        },
        prompt_template_version=config.experiment.prompt_template_version,
        prompt_template_hash=main_module.get_prompt_template_hash(),
        generation_settings=main_module._generation_settings(config, active),
        context_rules={"memory_precedence": "after_task_contract"},
        tools=tuple(main_module._enabled_tools(config)),
        budget=budget,
    )
    return RunPlan(
        experiment_id="phase3-development",
        run_id=str(uuid4()),
        trial_id="trial-unit-2",
        task_definition=definition,
        task_instance=instance,
        condition=condition,
    )


@pytest.mark.parametrize(
    ("agent_names", "participant_message"),
    [
        (["haiku"], "One agent will work toward your goal."),
        (["haiku", "gpt4o_mini"], "2 agents will collaborate toward your goal."),
    ],
)
def test_main_wires_memory_and_cost_to_active_agents(
    capsys, agent_names, participant_message
):
    """Only agents returned by the configured builder should receive runtime state."""
    config = MagicMock(name="config")
    config.experiment.memory_policy_name = "phase2a-structured"
    config.experiment.memory_policy_version = "1.0"
    config.cost_controls.memory_history_window = 3
    config.agents = {
        name: SimpleNamespace(name=name, enabled=True) for name in agent_names
    }
    config.experiment.run_root = "data/runs"
    agents = [SimpleNamespace(name=name) for name in agent_names]
    memories = {"personal": {name: None for name in agent_names}, "shared": None}
    manifest = MagicMock(name="manifest")
    recorder = MagicMock(name="recorder")

    with (
        patch.object(main_module, "load_dotenv"),
        patch.object(main_module, "load_config", return_value=config),
        patch.object(main_module, "build_agents", return_value=agents) as mock_build,
        patch.object(
            main_module.memory_module, "load_all", return_value=memories
        ) as mock_load_memory,
        patch.object(main_module, "CostController") as mock_cost_controller,
        patch.object(
            main_module, "_build_run_manifest", return_value=manifest
        ) as mock_manifest,
        patch.object(
            main_module, "RunBundleRecorder", return_value=recorder
        ) as mock_recorder,
        patch.object(main_module, "ChatRoom") as mock_chat_room,
        patch("builtins.input", side_effect=["Test goal", "/submit", "yes"]),
    ):
        main_module.main()

    mock_manifest.assert_called_once_with(config, "Test goal")
    mock_recorder.assert_called_once_with("data/runs", manifest)
    mock_build.assert_called_once_with(
        config,
        recorder=recorder,
        cost_estimator=mock_cost_controller.return_value.estimate_cost,
        usage_recorder=mock_cost_controller.return_value.record,
        tool_budget_gate=mock_cost_controller.return_value.tool_budget_remaining,
        tool_usage_recorder=mock_cost_controller.return_value.record_tool,
        model_budget_gate=mock_cost_controller.return_value.budget_remaining,
        context_budget_gate=mock_cost_controller.return_value.context_within_budget,
    )
    mock_load_memory.assert_called_once_with(
        agent_names, recorder=recorder, memory_root=None, allow_migration=True
    )
    mock_cost_controller.assert_called_once_with(
        config=config,
        agent_names=agent_names,
        budget_plan=None,
    )
    mock_chat_room.assert_called_once_with(
        agents=agents,
        cost_controller=mock_cost_controller.return_value,
        config=config,
        memory_context=ANY,
        recorder=recorder,
    )
    mock_chat_room.return_value.run.assert_called_once_with("Test goal")
    assert participant_message in capsys.readouterr().out


def test_main_creates_recorder_before_provider_adapters():
    """Durable run creation must precede construction of any provider client."""
    config = MagicMock(name="config")
    config.experiment.memory_policy_name = "phase2a-structured"
    config.experiment.memory_policy_version = "1.0"
    config.cost_controls.memory_history_window = 3
    config.agents = {
        "haiku": SimpleNamespace(name="haiku", enabled=True)
    }
    config.experiment.run_root = "data/runs"
    order = []
    recorder = MagicMock(name="recorder")
    agent = SimpleNamespace(name="haiku")

    def create_recorder(*_args, **_kwargs):
        order.append("recorder")
        return recorder

    def create_agents(*_args, **_kwargs):
        order.append("agents")
        return [agent]

    def load_memory(*_args, **_kwargs):
        order.append("memory")
        return {}

    with (
        patch.object(main_module, "load_dotenv"),
        patch.object(main_module, "load_config", return_value=config),
        patch.object(main_module, "_build_run_manifest", return_value=MagicMock()),
        patch.object(main_module, "RunBundleRecorder", side_effect=create_recorder),
        patch.object(main_module, "build_agents", side_effect=create_agents),
        patch.object(
            main_module.memory_module, "load_all", side_effect=load_memory
        ),
        patch.object(main_module, "CostController"),
        patch.object(main_module, "ChatRoom"),
        patch("builtins.input", side_effect=["Test goal", "/submit", "yes"]),
    ):
        main_module.main()

    assert order == ["recorder", "memory", "agents"]


def test_manifest_builder_captures_current_configuration_with_fresh_ids():
    """Startup should turn one validated condition into unique run identities."""
    config = load_config("config.yaml")
    code_state = CodeState("a" * 40, True, None)

    with patch.object(main_module, "_read_code_state", return_value=code_state):
        first = main_module._build_run_manifest(config, "Write a new poem.")
        second = main_module._build_run_manifest(config, "Write a new poem.")

    assert first.lifecycle.state is RunState.RUNNING
    assert first.task.prompt == "Write a new poem."
    assert first.task.semantic is TaskSemantic.PRODUCE_NEW
    assert first.run_id != second.run_id
    assert first.identity.task_instance_id != second.identity.task_instance_id
    assert first.identity.trial_id != second.identity.trial_id
    assert [agent.agent_id for agent in first.execution.agents] == [
        "haiku",
        "luna",
        "gemini_36_flash",
    ]
    assert first.memory.requested_sources == [
        "data/memory/haiku.json",
        "data/memory/luna.json",
        "data/memory/gemini_36_flash.json",
        "data/memory/shared.json",
    ]
    assert len(first.lifecycle.requested_shutdown_stages) == 5
    assert first.code_state == code_state
    assert first.execution.generation_settings["haiku"] == {
        "max_output_tokens": 4096,
        "anthropic_thinking_budget": 1024,
        "anthropic_thinking_type": "enabled",
        "temperature": "provider_default",
        "thinking_enabled": config.cost_controls.thinking_enabled,
        "user_input_enabled": config.cost_controls.user_input_enabled,
    }


def test_manifest_builder_records_explicit_memory_sources(tmp_path):
    """Manifest provenance should name the same isolated root used at runtime."""
    config = load_config("config.yaml")
    memory_root = tmp_path / "trial-memory"

    manifest = main_module._build_run_manifest(
        config,
        "Write a new poem.",
        memory_root=memory_root,
    )

    assert manifest.memory.requested_sources == [
        str(memory_root / "haiku.json"),
        str(memory_root / "luna.json"),
        str(memory_root / "gemini_36_flash.json"),
        str(memory_root / "shared.json"),
    ]


def test_manifest_builder_preserves_resolved_plan_identities_and_task_context():
    """A controlled run must not replace matched identities with fresh UUIDs."""
    config = load_config("config.yaml")
    prompt = "Produce the requested canonical specification."
    plan = _phase3_run_plan(config, prompt)

    manifest = main_module._build_run_manifest(
        config,
        prompt,
        run_plan=plan,
        resolved_prior_artifacts={},
    )

    assert manifest.run_id == plan.run_id
    assert manifest.identity.task_instance_id == plan.task_instance.task_instance_id
    assert manifest.identity.trial_id == plan.trial_id
    assert manifest.identity.sequence_id == plan.task_instance.sequence_id
    assert manifest.identity.sequence_position == plan.task_instance.sequence_position
    assert manifest.task.semantic is TaskSemantic.PRODUCE_NEW
    assert manifest.task.expected_artifact_roles == ["primary_deliverable"]
    assert manifest.task.artifact_media_type == "application/json"
    assert manifest.task.artifact_serialization_version == "canonical-json-1"
    assert manifest.task.inputs == plan.task_instance.to_dict()["inputs"]
    rendered_context = main_module.render_task_context(
        manifest.identity,
        manifest.task,
        manifest.task.resolved_prior_artifacts,
    )
    assert "SEMANTIC: produce_new" in rendered_context
    assert "earlier completion claim does not fulfill" in rendered_context
    assert "STRUCTURED INPUTS (AUTHORITATIVE JSON):" in rendered_context
    assert f'{{"prompt":"{prompt}"}}' in rendered_context
    assert "make the entire message exactly the [ARTIFACT_SUBMISSION] line" in (
        rendered_context
    )
    assert "[ARTIFACT_SUBMISSION]" in rendered_context
    assert manifest.run_plan_hash == canonical_json_sha256(plan)
    assert manifest.execution.budget_plan == plan.condition.budget.to_dict()


def test_manifest_hashes_prior_artifact_as_exact_utf8_bytes():
    """Lineage hashes must match stored artifact bytes, not a JSON string wrapper."""
    config = load_config("config.yaml")
    base = _phase3_run_plan(config, "Revise the canonical specification.")
    logical_reference = "prior-primary-deliverable"
    source_run_id = "11111111-1111-4111-8111-111111111111"
    source_artifact_id = "22222222-2222-4222-8222-222222222222"
    source_task_instance_id = "scenario-unit-2-step-0"
    content = '{"version":1}\n'
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    definition = replace(
        base.task_definition,
        allowed_semantics=(TaskSemantic.PRODUCE_NEW, TaskSemantic.REVISE),
    )
    instance = replace(
        base.task_instance,
        semantic=TaskSemantic.REVISE,
        prior_artifact_references=(logical_reference,),
        sequence_position=2,
        predecessor_task_instance_ids=(source_task_instance_id,),
        prior_artifact_slots=(
            PriorArtifactSlot(
                logical_reference=logical_reference,
                source_task_instance_id=source_task_instance_id,
                artifact_role=ArtifactRole.PRIMARY_DELIVERABLE,
            ),
        ),
    )
    binding = ResolvedArtifactBinding(
        logical_reference=logical_reference,
        source_run_id=source_run_id,
        source_task_instance_id=source_task_instance_id,
        source_artifact_id=source_artifact_id,
        artifact_role=ArtifactRole.PRIMARY_DELIVERABLE,
        sha256=digest,
        media_type="application/json",
        serialization_version="canonical-json-1",
    )
    plan = replace(
        base,
        task_definition=definition,
        task_instance=instance,
        prior_artifact_bindings=(binding,),
        task_definition_hash=None,
        task_instance_hash=None,
    )
    config.experiment.task_semantic = "revise"
    config.experiment.prior_references = [logical_reference]

    manifest = main_module._build_run_manifest(
        config,
        instance.prompt,
        run_plan=plan,
        resolved_prior_artifacts={logical_reference: content},
    )

    assert manifest.task.prior_reference_hashes == {
        logical_reference: digest
    }
    assert manifest.task.prior_artifact_bindings == [binding]
    rendered = main_module.render_task_context(
        manifest.identity,
        manifest.task,
        manifest.task.resolved_prior_artifacts,
    )
    assert (
        f"SOURCE ARTIFACT: artifact://{source_run_id}/{source_artifact_id}"
        in rendered
    )


def test_manifest_builder_rejects_a_plan_for_different_runtime_controls():
    """Resolved identities cannot be attached to a differently configured model."""
    config = load_config("config.yaml")
    plan = _phase3_run_plan(config, "Produce a specification.")
    config.agents["haiku"] = replace(
        config.agents["haiku"], model="different-model",
        anthropic_thinking_budget=None, anthropic_max_output_tokens=1024
    )

    with pytest.raises(ProtocolValidationError, match="model_ids"):
        main_module._build_run_manifest(
            config,
            plan.task_instance.prompt,
            run_plan=plan,
        )


def test_main_stops_unresolved_prior_references_before_provider_construction():
    """A continuation-like task cannot create adapters without exact prior content."""
    config = load_config("config.yaml")
    config.experiment.task_semantic = "revise"
    config.experiment.prior_references = ["artifact-1"]

    with (
        patch.object(main_module, "load_dotenv"),
        patch.object(main_module, "load_config", return_value=config),
        patch.object(main_module, "show_error") as mock_show_error,
        patch.object(main_module, "RunBundleRecorder") as mock_recorder,
        patch.object(main_module, "build_agents") as mock_build,
        patch("builtins.input", side_effect=["Revise the prior artifact.", "/submit", "yes"]),
        pytest.raises(SystemExit) as exit_info,
    ):
        main_module.main()

    assert exit_info.value.code == 1
    assert "prior_reference_hashes" in mock_show_error.call_args.args[0]
    mock_recorder.assert_not_called()
    mock_build.assert_not_called()


def test_main_reports_configuration_validation_errors():
    """Invalid configuration should exit cleanly before any client is constructed."""
    error = ConfigError("Configuration field 'agents.haiku.enabled' must be a boolean.")

    with (
        patch.object(main_module, "load_dotenv"),
        patch.object(main_module, "load_config", side_effect=error),
        patch.object(main_module, "show_error") as mock_show_error,
        patch.object(main_module, "build_agents") as mock_build,
        pytest.raises(SystemExit) as exit_info,
    ):
        main_module.main()

    assert exit_info.value.code == 1
    mock_show_error.assert_called_once_with(f"Failed to load config: {error}")
    mock_build.assert_not_called()


def test_provider_setup_failure_finalizes_all_shutdown_stages(tmp_path):
    """A pre-run provider failure should leave a complete, honest lifecycle."""
    config = load_config("config.yaml")
    config.experiment.run_root = str(tmp_path / "runs")

    with (
        patch.object(main_module, "load_dotenv"),
        patch.object(main_module, "load_config", return_value=config),
        patch.object(main_module.memory_module, "load_all", return_value={}),
        patch.object(
            main_module,
            "build_agents",
            side_effect=RuntimeError("client setup failed"),
        ),
        patch.object(main_module, "show_error"),
        patch("builtins.input", side_effect=["Test goal", "/submit", "yes"]),
        pytest.raises(SystemExit) as exit_info,
    ):
        main_module.main()

    assert exit_info.value.code == 1
    bundle = next((tmp_path / "runs").iterdir())
    manifest = RunManifest.from_json(
        (bundle / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest.lifecycle.state is RunState.FINISHED
    assert manifest.lifecycle.termination_reason is TerminationReason.PROVIDER_FAILURE
    assert len(manifest.lifecycle.shutdown_stages) == 5
    assert all(
        item.status is ShutdownStageStatus.SKIPPED
        for item in manifest.lifecycle.shutdown_stages
    )
    inspection = inspect_run_bundle(bundle)
    assert inspection.status is InspectionStatus.VALID
    assert inspection.termination_reason == "provider_failure"


def test_run_session_raises_startup_error_without_exiting(tmp_path):
    """Programmatic callers should receive an exception and an inspectable bundle."""
    config = load_config("config.yaml")
    config.experiment.run_root = str(tmp_path / "runs")

    with (
        patch.object(main_module.memory_module, "load_all", return_value={}),
        pytest.raises(main_module.SessionStartupError, match="client setup failed"),
    ):
        main_module.run_session(
            config,
            "Test goal",
            agent_builder=MagicMock(
                side_effect=RuntimeError("client setup failed")
            ),
        )

    bundle = next((tmp_path / "runs").iterdir())
    inspection = inspect_run_bundle(bundle)
    assert inspection.status is InspectionStatus.VALID
    assert inspection.termination_reason == "provider_failure"


def test_memory_startup_failure_finalizes_before_provider_construction(tmp_path):
    # Invalid disk state must produce terminal evidence, not an open run or provider failure.
    config = load_config("config.yaml")
    config.experiment.run_root = str(tmp_path / "runs")
    root = tmp_path / "memory"
    root.mkdir()
    source = root / "haiku.json"
    source.write_text('{"reflections": "invalid"}')
    before = source.read_bytes()
    builder = MagicMock()
    with pytest.raises(main_module.SessionStartupError):
        main_module.run_session(config, "G", memory_root=root, agent_builder=builder)
    builder.assert_not_called()
    assert source.read_bytes() == before
    bundle = next((tmp_path / "runs").iterdir())
    manifest = RunManifest.from_json((bundle / "manifest.json").read_text())
    assert manifest.lifecycle.termination_reason is TerminationReason.RUNTIME_ERROR
    assert all(stage.status is ShutdownStageStatus.SKIPPED for stage in manifest.lifecycle.shutdown_stages)
    assert all("memory setup failed" in stage.reason for stage in manifest.lifecycle.shutdown_stages)
    report = inspect_run_bundle(bundle)
    assert report.status is InspectionStatus.VALID, report.issues


def test_unsupported_policy_stops_before_run_creation_and_memory_access(tmp_path):
    # Pure identity rejection must not create a run or touch a deliberately invalid source.
    config = load_config("config.yaml")
    config.experiment.memory_policy_name = "unimplemented"
    config.experiment.run_root = str(tmp_path / "runs")
    root = tmp_path / "source"
    root.mkdir()
    (root / "haiku.json").write_text("invalid")
    builder = MagicMock()
    with pytest.raises(main_module.SessionStartupError, match="Unsupported"):
        main_module.run_session(config, "G", memory_root=root, agent_builder=builder)
    builder.assert_not_called()
    assert not (tmp_path / "runs").exists()
    assert (root / "haiku.json").read_text() == "invalid"


@pytest.mark.parametrize("legacy", [False, True])
def test_controlled_memory_startup_rejection_is_inspectable(tmp_path, legacy):
    # Missing isolation and legacy input are configuration/data failures, never provider failures.
    config = load_config("config.yaml")
    config.experiment.run_root = str(tmp_path / "runs")
    plan = _phase3_run_plan(config, "G")
    root = None
    if legacy:
        root = tmp_path / "isolated"
        root.mkdir()
        (root / "haiku.json").write_text('{"summary": "old"}')
    builder = MagicMock()
    with pytest.raises(main_module.SessionStartupError, match="Memory startup"):
        main_module.run_session(config, "G", run_plan=plan, memory_root=root, agent_builder=builder)
    builder.assert_not_called()
    bundle = next((tmp_path / "runs").iterdir())
    report = inspect_run_bundle(bundle)
    assert report.status is InspectionStatus.VALID, report.issues
    assert report.termination_reason == "runtime_error"
    if legacy:
        assert (root / "haiku.json").read_text() == '{"summary": "old"}'


def test_malformed_memory_startup_reports_location_without_contents(tmp_path):
    # The console-facing exception must identify the bad file, never quote its contents.
    config = load_config('config.yaml')
    config.experiment.run_root = str(tmp_path / 'runs')
    root = tmp_path / 'memory'
    root.mkdir()
    source = root / 'haiku.json'
    source.write_text('{\n "summary": "PRIVATE_SENTINEL\n}')
    before = source.read_bytes()
    builder = MagicMock()
    with pytest.raises(main_module.SessionStartupError) as caught:
        main_module.run_session(config, 'Test', memory_root=root, agent_builder=builder)
    message = str(caught.value)
    assert str(source) in message
    assert 'line 2' in message and 'column 30' in message
    assert 'PRIVATE_SENTINEL' not in message
    builder.assert_not_called()
    assert source.read_bytes() == before
    events = next((tmp_path / 'runs').glob('*/events.jsonl')).read_text()
    assert 'PRIVATE_SENTINEL' not in events
    assert 'line 2' in events


def test_unclassified_memory_errors_do_not_expose_exception_text():
    # Unexpected exception text can contain stored content and must stay private.
    message = main_module._memory_startup_message(ValueError('PRIVATE_SENTINEL'))
    assert message == 'Memory startup validation or loading failed.'


def test_multiline_goal_preserves_paragraphs_and_previews_before_confirmation(capsys):
    # A pasted prompt includes blank lines and Markdown, none of which submits it.
    lines = iter(['First paragraph.', '', '> Quoted requirement.', '/submit'])

    def terminal_input(prompt=''):
        if prompt.startswith('Start session'):
            assert 'First paragraph.\n\n> Quoted requirement.' in capsys.readouterr().out
            return 'yes'
        return next(lines)

    with patch('builtins.input', side_effect=terminal_input):
        goal = main_module.read_session_goal()
    assert goal == 'First paragraph.\n\n> Quoted requirement.'


@pytest.mark.parametrize('entries', [
    ['Partial paste', EOFError()],
    ['Partial paste', KeyboardInterrupt()],
    ['Partial paste', '/cancel'],
    ['Full prompt', '/submit', 'no'],
    ['Full prompt', '/submit', ''],
    ['Full prompt', '/submit', EOFError()],
    ['Full prompt', '/submit', KeyboardInterrupt()],
    ['', '   ', '/submit', EOFError()],
])
def test_cancelled_or_unsubmitted_goal_does_not_start_runtime(tmp_path, entries):
    # Terminal interruption and declined confirmation must never construct providers
    # or record a run. Only configuration and external input are substituted.
    config = load_config('config.yaml')
    config.experiment.run_root = str(tmp_path / 'runs')
    with (
        patch.object(main_module, 'load_dotenv'),
        patch.object(main_module, 'load_config', return_value=config),
        patch('builtins.input', side_effect=entries),
        patch.object(main_module, 'build_agents') as providers,
    ):
        main_module.main()
    providers.assert_not_called()
    assert not (tmp_path / 'runs').exists()


def test_empty_submission_can_be_followed_by_a_complete_goal():
    # Empty input must not silently substitute and run a default task.
    with patch('builtins.input', side_effect=[
        '', ' ', '/submit', 'Actual goal', '/submit', 'yes',
    ]):
        assert main_module.read_session_goal() == 'Actual goal'
