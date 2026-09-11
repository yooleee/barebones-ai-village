"""Tests for the provider-free Phase 3 pilot operator plan."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.evaluation import load_persisted_grader_results
from experiment.pilot import (
    PilotSequenceResult,
    PilotStatus,
    PilotStepResult,
    run_pilot_sequence,
)
from experiment.schema import EvaluationStatus, GraderType
from scripts import run_phase3_pilot as pilot_script
from tests.test_experiment_pilot import _scripted_agent_builder
from village.chat_room import TerminationReason


def _prepare(tmp_path: Path):
    """Create one complete provider-free plan beneath a temporary root."""
    return pilot_script.prepare_pilot_plan(
        agent_id="haiku",
        max_total_cost_usd=1.0,
        output_root=tmp_path / "pilot",
    )


def test_plan_freezes_exact_condition_without_pro_or_provider_calls(
    tmp_path,
    monkeypatch,
):
    """Planning should persist reviewable inputs without entering the runtime."""
    run_session = MagicMock(side_effect=AssertionError("provider path reached"))
    monkeypatch.setattr(pilot_script.main_module, "run_session", run_session)

    prepared = _prepare(tmp_path)
    record = prepared.record
    raw = prepared.path.read_bytes()
    payload = json.loads(raw)

    run_session.assert_not_called()
    assert hashlib.sha256(raw).hexdigest() == prepared.sha256
    assert record.agent_id == "haiku"
    assert record.condition.agent_ids == ("haiku",)
    settings = record.condition.generation_settings["haiku"]
    assert settings["thinking_enabled"] is False
    assert settings["user_input_enabled"] is False
    assert record.condition.memory_parameters["history_window"] == 4
    assert record.condition.tools == ()
    assert len(record.run_ids) == 5
    assert record.planned_cost_ceiling_usd == pytest.approx(0.8)
    assert record.expected_final_status == "awaiting_human_review"
    assert Path(record.run_root) == tmp_path / "pilot" / "runs"
    assert Path(record.memory_root) == tmp_path / "pilot" / "memory"
    assert Path(record.log_root) == tmp_path / "pilot" / "logs"
    rendered = json.dumps(payload)
    assert "expected_values" not in rendered
    assert "task_oracles" not in rendered
    assert "API_KEY" not in rendered


def test_plan_record_round_trips_and_is_frozen(tmp_path):
    """The reviewed JSON bytes should reconstruct the same immutable contract."""
    prepared = _prepare(tmp_path)
    payload = json.loads(prepared.path.read_text(encoding="utf-8"))

    restored = pilot_script.PilotPlanRecord.from_dict(payload)

    assert restored == prepared.record
    with pytest.raises(FrozenInstanceError):
        restored.agent_id = "another-agent"
    payload["unexpected"] = True
    with pytest.raises(pilot_script.PilotPlanError, match="fields differ"):
        pilot_script.PilotPlanRecord.from_dict(payload)


def test_plan_refuses_existing_output_before_writing(tmp_path):
    """Operator evidence must not mix with any existing pilot directory."""
    output_root = tmp_path / "existing"
    output_root.mkdir()
    marker = output_root / "keep.txt"
    marker.write_text("preserve\n", encoding="utf-8")

    with pytest.raises(pilot_script.PilotPlanError, match="must not already exist"):
        pilot_script.prepare_pilot_plan(
            agent_id="haiku",
            max_total_cost_usd=1.0,
            output_root=output_root,
        )

    assert marker.read_text(encoding="utf-8") == "preserve\n"


def test_plan_rejects_unknown_agent_and_inadequate_cost_ceiling(tmp_path):
    """Roster and maximum-cost failures must occur before plan publication."""
    with pytest.raises(pilot_script.PilotPlanError, match="agent.*unavailable"):
        pilot_script.prepare_pilot_plan(
            agent_id="missing-agent",
            max_total_cost_usd=1.0,
            output_root=tmp_path / "unknown",
        )
    with pytest.raises(pilot_script.PilotPlanError, match="declared maximum"):
        pilot_script.prepare_pilot_plan(
            agent_id="haiku",
            max_total_cost_usd=0.79,
            output_root=tmp_path / "under-budget",
        )

    assert not (tmp_path / "unknown").exists()
    assert not (tmp_path / "under-budget").exists()


def test_source_state_fingerprint_is_stable_and_marks_current_dirty_tree():
    """Repeated reads should identify the same unchanged development source state."""
    first = pilot_script.read_source_state()
    second = pilot_script.read_source_state()

    assert first == second
    commit, dirty, digest = first
    assert commit
    assert isinstance(dirty, bool)
    assert len(digest) == 64


def test_plan_rejects_unignored_in_project_output_root():
    """Plan publication must not make its own source fingerprint stale."""
    output_root = pilot_script.PROJECT_ROOT / "unignored-pilot-output"

    with pytest.raises(pilot_script.PilotPlanError, match="gitignored data/runs"):
        pilot_script.prepare_pilot_plan(
            agent_id="haiku",
            max_total_cost_usd=1.0,
            output_root=output_root,
        )

    assert not output_root.exists()


def test_cli_help_is_read_only(capsys):
    """Discovering the planning interface must not create operator evidence."""
    parser = pilot_script._build_parser()

    with pytest.raises(SystemExit) as stopped:
        parser.parse_args(["--help"])

    assert stopped.value.code == 0
    assert "plan" in capsys.readouterr().out


def _successful_controller(record):
    """Return a controller double that reports one completed observed step."""
    step = PilotStepResult(
        task_instance_id="dev-garden-planning-step-1",
        sequence_position=1,
        run_id=record.run_ids[0],
        bundle_path=Path(record.run_root) / record.run_ids[0],
        runtime_termination=TerminationReason.CONSENSUS,
        inspection_status=InspectionStatus.VALID,
        outcome_status=EvaluationStatus.SUCCESS,
        estimated_cost_usd=0.01,
    )

    def run(*_args, **kwargs):
        kwargs["step_callback"](step)
        return PilotSequenceResult(
            status=PilotStatus.AWAITING_HUMAN_REVIEW,
            steps=(step,),
            total_estimated_cost_usd=0.01,
            stop_reason="The final task requires human rubric evidence.",
        )

    return MagicMock(side_effect=run)


def _execute_offline_pilot(prepared, environment_loader):
    """Execute all five real runtime steps with scripted, provider-free agents."""
    def offline_controller(plan, fixtures, config, **kwargs):
        test_config = replace(
            config,
            cost_controls=replace(
                config.cost_controls,
                inter_turn_delay_seconds=0.0,
            ),
        )
        return run_pilot_sequence(
            plan,
            fixtures,
            test_config,
            agent_builder=_scripted_agent_builder(fixtures),
            **kwargs,
        )

    return pilot_script.execute_pilot_plan(
        prepared.path,
        confirmed_sha256=prepared.sha256,
        environment_loader=environment_loader,
        controller=offline_controller,
        session_runner=pilot_script.main_module.run_session,
    )


def test_execute_requires_exact_hash_before_environment_or_controller(tmp_path):
    """A generic live request must not authorize different plan bytes."""
    prepared = _prepare(tmp_path)
    environment_loader = MagicMock()
    controller = MagicMock()

    with pytest.raises(pilot_script.PilotLaunchError, match="does not match"):
        pilot_script.execute_pilot_plan(
            prepared.path,
            confirmed_sha256="0" * 64,
            environment_loader=environment_loader,
            controller=controller,
        )

    environment_loader.assert_not_called()
    controller.assert_not_called()
    assert not (prepared.path.parent / "pilot-result.json").exists()


def test_execute_reconstructs_plan_then_records_controller_result(
    tmp_path,
    monkeypatch,
):
    """A matching reviewed plan should reach exactly one controlled launch."""
    prepared = _prepare(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only-placeholder")
    environment_loader = MagicMock()
    controller = _successful_controller(prepared.record)
    session_runner = MagicMock()

    executed = pilot_script.execute_pilot_plan(
        prepared.path,
        confirmed_sha256=prepared.sha256,
        environment_loader=environment_loader,
        controller=controller,
        session_runner=session_runner,
    )

    environment_loader.assert_called_once()
    controller.assert_called_once()
    call = controller.call_args
    assert call.args[0].condition == prepared.record.condition
    assert call.kwargs["run_ids"] == prepared.record.run_ids
    assert call.kwargs["session_runner"] is session_runner
    assert "agent_builder" not in call.kwargs
    assert executed.record.status == "awaiting_human_review"
    assert executed.record.error_category is None
    assert len(executed.record.steps) == 1
    payload = json.loads(executed.path.read_text(encoding="utf-8"))
    assert payload["plan_sha256"] == prepared.sha256
    assert payload["steps"][0]["runtime_termination"] == "consensus"


def test_execute_checks_only_selected_provider_key_before_controller(
    tmp_path,
    monkeypatch,
):
    """Missing active credentials should stop safely without exposing values."""
    prepared = _prepare(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    controller = MagicMock()

    with pytest.raises(pilot_script.PilotLaunchError, match="ANTHROPIC_API_KEY"):
        pilot_script.execute_pilot_plan(
            prepared.path,
            confirmed_sha256=prepared.sha256,
            environment_loader=MagicMock(),
            controller=controller,
        )

    controller.assert_not_called()
    assert not (prepared.path.parent / "pilot-result.json").exists()


def test_execute_rejects_configuration_and_source_drift_before_environment(
    tmp_path,
    monkeypatch,
):
    """Reviewed config and source identities must remain exact until launch."""
    config_copy = tmp_path / "config.yaml"
    config_copy.write_bytes((pilot_script.PROJECT_ROOT / "config.yaml").read_bytes())
    prepared = pilot_script.prepare_pilot_plan(
        agent_id="haiku",
        max_total_cost_usd=1.0,
        output_root=tmp_path / "config-drift-pilot",
        config_path=config_copy,
    )
    config_copy.write_text(
        config_copy.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )
    loader = MagicMock()

    with pytest.raises(pilot_script.PilotLaunchError, match="Configuration bytes"):
        pilot_script.review_pilot_plan(
            prepared.path,
            confirmed_sha256=prepared.sha256,
        )

    config_copy.write_bytes((pilot_script.PROJECT_ROOT / "config.yaml").read_bytes())
    original_state = pilot_script.read_source_state()
    monkeypatch.setattr(
        pilot_script,
        "read_source_state",
        MagicMock(return_value=(original_state[0], original_state[1], "f" * 64)),
    )
    with pytest.raises(pilot_script.PilotLaunchError, match="source state changed"):
        pilot_script.execute_pilot_plan(
            prepared.path,
            confirmed_sha256=prepared.sha256,
            environment_loader=loader,
        )
    loader.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "expected_status", "expected_category"),
    [
        (RuntimeError("synthetic failure"), "stopped", "RuntimeError"),
        (KeyboardInterrupt(), "interrupted", "KeyboardInterrupt"),
    ],
)
def test_execute_records_controlled_failure_without_raw_exception_text(
    tmp_path,
    monkeypatch,
    failure,
    expected_status,
    expected_category,
):
    """An attempted launch should leave bounded status even when it cannot finish."""
    prepared = _prepare(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only-placeholder")
    controller = MagicMock(side_effect=failure)

    executed = pilot_script.execute_pilot_plan(
        prepared.path,
        confirmed_sha256=prepared.sha256,
        environment_loader=MagicMock(),
        controller=controller,
    )

    assert executed.record.status == expected_status
    assert executed.record.error_category == expected_category
    assert executed.record.total_estimated_cost_usd is None
    assert executed.record.completed_step_cost_usd == 0.0
    rendered = executed.path.read_text(encoding="utf-8")
    assert "synthetic failure" not in rendered
    assert "test-only-placeholder" not in rendered


def test_human_review_is_exact_provider_free_and_retryable(tmp_path, monkeypatch):
    """The real offline pilot should support one hash-bound recoverable review."""
    prepared = _prepare(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only-placeholder")
    environment_loader = MagicMock()

    executed = _execute_offline_pilot(prepared, environment_loader)
    review = pilot_script.prepare_human_review(executed.path)
    assessment = json.loads(review.path.read_text(encoding="utf-8"))

    environment_loader.assert_called_once()
    assert assessment["condition_blinding"] == "unblinded"
    assert assessment["assessor_id"] == ""
    assert len(assessment["review_artifacts"]) == 2
    assert "expected_values" not in review.path.read_text(encoding="utf-8")
    assert not (review.context.final_bundle / "outcome.json").exists()
    assert len(load_persisted_grader_results(review.context.final_bundle)) == 1

    assessment["assessor_id"] = "phase3-development-reviewer-a"
    assessment["latency_ms"] = 1250.0
    for criterion in assessment["criteria"].values():
        criterion["score"] = 2
    invalid_assessment = deepcopy(assessment)
    invalid_assessment["criteria"]["audit_clarity"][
        "evidence_references"
    ].append("oracle:expected-values")
    with pytest.raises(pilot_script.PilotReviewError, match="outside the review set"):
        pilot_script._human_scores_from_assessment(
            invalid_assessment,
            review.context,
        )
    review.path.write_bytes(pilot_script._canonical_json_bytes(assessment))
    assessment_sha256 = hashlib.sha256(review.path.read_bytes()).hexdigest()

    with pytest.raises(pilot_script.PilotReviewError, match="does not match"):
        pilot_script.finalize_human_review(
            executed.path,
            review.path,
            confirmed_sha256="0" * 64,
        )
    assert len(load_persisted_grader_results(review.context.final_bundle)) == 1

    real_write_outcome = pilot_script.write_outcome
    monkeypatch.setattr(
        pilot_script,
        "write_outcome",
        MagicMock(side_effect=pilot_script.RecorderError("synthetic interruption")),
    )
    with pytest.raises(pilot_script.PilotReviewError, match="synthetic interruption"):
        pilot_script.finalize_human_review(
            executed.path,
            review.path,
            confirmed_sha256=assessment_sha256,
        )
    stored_after_interruption = load_persisted_grader_results(
        review.context.final_bundle
    )
    assert [item.grader_type for item in stored_after_interruption] == [
        GraderType.DETERMINISTIC,
        GraderType.HUMAN_RUBRIC,
    ]
    assert not (review.context.final_bundle / "outcome.json").exists()

    monkeypatch.setattr(pilot_script, "write_outcome", real_write_outcome)
    finalized = pilot_script.finalize_human_review(
        executed.path,
        review.path,
        confirmed_sha256=assessment_sha256,
    )

    assert finalized.outcome.status is EvaluationStatus.SUCCESS
    assert finalized.human_result.condition_blinding.value == "unblinded"
    assert finalized.human_result.metrics["assessment_sha256"] == assessment_sha256
    assert finalized.path.exists()
    assert (
        inspect_run_bundle(review.context.final_bundle).status
        is InspectionStatus.VALID
    )
    with pytest.raises(pilot_script.PilotReviewError, match="already exists"):
        pilot_script.finalize_human_review(
            executed.path,
            review.path,
            confirmed_sha256=assessment_sha256,
        )


@pytest.mark.parametrize(
    ("score", "missing_evidence", "expected_status"),
    [
        (1, None, EvaluationStatus.PARTIAL_SUCCESS),
        (None, "review evidence was not scoreable", EvaluationStatus.INDETERMINATE),
    ],
)
def test_human_review_preserves_partial_and_indeterminate_outcomes(
    tmp_path,
    monkeypatch,
    score,
    missing_evidence,
    expected_status,
):
    """Human review must not collapse weak and missing evidence into failure."""
    prepared = _prepare(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only-placeholder")
    executed = _execute_offline_pilot(prepared, MagicMock())
    review = pilot_script.prepare_human_review(executed.path)
    assessment = json.loads(review.path.read_text(encoding="utf-8"))
    assessment["assessor_id"] = "phase3-development-reviewer-a"
    for criterion in assessment["criteria"].values():
        criterion["score"] = score
        criterion["missing_evidence"] = missing_evidence
    review.path.write_bytes(pilot_script._canonical_json_bytes(assessment))
    digest = hashlib.sha256(review.path.read_bytes()).hexdigest()

    finalized = pilot_script.finalize_human_review(
        executed.path,
        review.path,
        confirmed_sha256=digest,
    )

    assert finalized.outcome.status is expected_status


def test_provider_free_planning_rejects_unimplemented_policy(tmp_path):
    # A real config file with an unsupported identity cannot yield an executable plan.
    import yaml
    config = yaml.safe_load((pilot_script.PROJECT_ROOT / "config.yaml").read_text())
    config["experiment"]["memory_policy_name"] = "unimplemented"
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config))
    output = tmp_path / "plan"
    with pytest.raises(pilot_script.PilotPlanError, match="Unsupported memory policy"):
        pilot_script.prepare_pilot_plan(
            agent_id="haiku", max_total_cost_usd=1.0, output_root=output, config_path=path,
        )
    assert not output.exists()
