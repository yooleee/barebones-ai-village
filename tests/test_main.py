"""Tests for configuration-driven application wiring in main.py."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import main as main_module
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.schema import (
    CodeState,
    RunManifest,
    RunState,
    ShutdownStageStatus,
    TaskSemantic,
    TerminationReason,
)
from village.config import ConfigError, load_config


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
        patch("builtins.input", return_value="Test goal"),
    ):
        main_module.main()

    mock_manifest.assert_called_once_with(config, "Test goal")
    mock_recorder.assert_called_once_with("data/runs", manifest)
    mock_build.assert_called_once_with(
        config,
        recorder=recorder,
        cost_estimator=mock_cost_controller.return_value.estimate_cost,
        usage_recorder=mock_cost_controller.return_value.record,
    )
    mock_load_memory.assert_called_once_with(agent_names, recorder=recorder)
    mock_cost_controller.assert_called_once_with(
        config=config,
        agent_names=agent_names,
    )
    mock_chat_room.assert_called_once_with(
        agents=agents,
        cost_controller=mock_cost_controller.return_value,
        config=config,
        memories=memories,
        recorder=recorder,
    )
    mock_chat_room.return_value.run.assert_called_once_with("Test goal")
    assert participant_message in capsys.readouterr().out


def test_main_creates_recorder_before_provider_adapters():
    """Durable run creation must precede construction of any provider client."""
    config = MagicMock(name="config")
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
        patch("builtins.input", return_value="Test goal"),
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
        "gpt4o_mini",
        "gemini_flash",
    ]
    assert first.memory.requested_sources == [
        "data/memory/haiku.json",
        "data/memory/gpt4o_mini.json",
        "data/memory/gemini_flash.json",
        "data/memory/shared.json",
    ]
    assert len(first.lifecycle.requested_shutdown_stages) == 5
    assert first.code_state == code_state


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
        patch("builtins.input", return_value="Test goal"),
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
