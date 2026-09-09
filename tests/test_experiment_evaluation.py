"""Test evaluation persistence and aggregation with the maintained family grader."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from experiment.evaluation import (
    EvaluationError, HumanCriterionScore, aggregate_outcome,
    build_human_rubric_result, load_evaluation_bundle,
    load_persisted_grader_results, run_deterministic_graders,
)
from experiment.inspection import InspectionStatus, inspect_run_bundle
from experiment.recorder import (
    GraderResultExistsError, RecorderStateError, RunBundleRecorder,
    write_grader_result, write_outcome,
)
from experiment.schema import (
    ArtifactDisposition, ConditionBlindingStatus, CriterionStatus,
    EvaluationStatus, EventType, RunState, MissingEvidenceBehavior,
    RubricCriterion, RubricDefinition,
)
from tests.test_phase3_task_family import (
    INSTANCE_IDS, SOURCE_ARTIFACT_ID, _bundle_for_instance,
    _canonical_text, _development_catalog, _mutable_json,
)


def _definition(*, with_rubric=True):
    """Use the maintained verification contract with a one-criterion test rubric.

    Args:
        with_rubric: Whether aggregation requires human evidence in this test.
    Returns:
        A test-local definition retaining the production deterministic criteria.
    Why:
        Evaluation persistence should be tested without a test-only production grader.
    """
    catalog = _development_catalog()
    definition = catalog.task_definitions["accumulating-requirements-verification"]
    return replace(
        definition, rubric_id="verification-clarity-test" if with_rubric else None,
        rubric_version="1.0" if with_rubric else None,
        noncritical_criteria=("audit_clarity",) if with_rubric else (),
    )


def _oracle():
    """Return the maintained development verification oracle without modifying it."""
    return _development_catalog().task_oracles[INSTANCE_IDS[4]]


def _rubric(missing_behavior=MissingEvidenceBehavior.INDETERMINATE):
    """Create one test-local rubric criterion to isolate aggregation outcomes.

    Args:
        missing_behavior: Explicit treatment of unscoreable evidence.
    Returns:
        A rubric for the observable verification report.
    Why:
        A single criterion isolates partial and indeterminate outcomes in these tests.
    """
    return RubricDefinition(
        rubric_id="verification-clarity-test", version="1.0",
        criteria=[RubricCriterion(
            criterion_id="audit_clarity", purpose="Keep the verification report understandable.",
            min_score=0, max_score=3, passing_score=2,
            observable_evidence=["The complete verification report."],
            anchors={"0": "Unusable report.", "2": "Clear report.", "3": "Exceptionally clear report."},
            critical=False, weight=1, missing_evidence_behavior=missing_behavior,
        )], overall_passing_score=2,
    )


def _bundle(tmp_path, definition, *, invalid_assessment=False, finalize=True):
    """Build synthetic verification evidence using the existing family test helper.

    Args:
        tmp_path: Isolated test output root.
        definition: Contract under evaluation, including its fixed budget.
        invalid_assessment: Whether to deliberately contradict the expected assessment.
        finalize: False returns a fresh recorder to test pre-finalization rejection.
    Returns:
        An object exposing bundle_path and manifest, plus the report artifact ID.
    Why:
        Reuse artifact/lineage construction while keeping persistence tests independent
        from provider calls and from any changes to frozen fixture bytes.
    """
    catalog = _development_catalog()
    payload = _mutable_json(_oracle().expected_values["expected_report"])
    subject = _mutable_json(catalog.task_oracles[INSTANCE_IDS[3]].expected_values["artifact"])
    payload.update(subject_artifact_id=SOURCE_ARTIFACT_ID,
                   subject_sha256=hashlib.sha256(_canonical_text(subject).encode()).hexdigest())
    if invalid_assessment:
        payload["assessment"] = "invalid"
    path, _, _ = _bundle_for_instance(tmp_path, INSTANCE_IDS[4], payload)
    evidence = load_evaluation_bundle(path)
    assert evidence.manifest.identity.task_definition_id == definition.task_definition_id
    assert evidence.manifest.execution.budget_plan == definition.default_budget.to_dict()
    artifact_id = evidence.artifacts[0].artifact_id
    if not finalize:
        manifest = replace(evidence.manifest, lifecycle=replace(
            evidence.manifest.lifecycle, state=RunState.RUNNING, finished_at=None,
            completed_rounds=0, termination_reason=None,
        ))
        recorder = RunBundleRecorder(tmp_path / "running", manifest)
        recorder.record_event(EventType.RUN_STARTED, {"agent_ids": ["haiku"]})
        return recorder, artifact_id
    return SimpleNamespace(bundle_path=path, manifest=evidence.manifest), artifact_id


def test_successful_evaluation_is_evidence_linked_and_inspectable(tmp_path):
    """A valid artifact and passing rubric should produce an auditable success."""
    definition = _definition()
    oracle = _oracle()
    rubric = _rubric()
    recorder, artifact_id = _bundle(tmp_path, definition)

    deterministic = run_deterministic_graders(
        recorder.bundle_path, definition, oracle
    )[0]
    assert not (recorder.bundle_path / "evaluation").exists()
    write_grader_result(recorder.bundle_path, deterministic)
    human = build_human_rubric_result(
        recorder.bundle_path,
        definition,
        oracle,
        rubric,
        {
            "audit_clarity": HumanCriterionScore(
                3,
                (f"artifact:{artifact_id}#/findings",),
            )
        },
        assessor_id="human-reviewer-a",
        condition_blinding=ConditionBlindingStatus.BLINDED,
    )
    write_grader_result(recorder.bundle_path, human)

    outcome = aggregate_outcome(
        recorder.bundle_path,
        definition,
        oracle,
        (deterministic, human),
        rubric=rubric,
    )
    with pytest.raises(RecorderStateError, match="disposition or hash"):
        write_outcome(
            recorder.bundle_path,
            replace(outcome, artifact_disposition=ArtifactDisposition.REVISED),
        )
    write_outcome(recorder.bundle_path, outcome)
    with pytest.raises(RecorderStateError, match="after the aggregate outcome"):
        write_grader_result(recorder.bundle_path, human)
    report = inspect_run_bundle(recorder.bundle_path)

    assert outcome.status is EvaluationStatus.SUCCESS
    assert len(outcome.grader_results) == 2
    assert outcome.evaluation_usage is not None
    assert outcome.evaluation_usage.provider_calls == 0
    assert human.condition_blinding is ConditionBlindingStatus.BLINDED
    assert report.status is InspectionStatus.VALID
    assert report.grader_results == 2
    assert report.evaluation_provider_calls == 0


def test_persisted_grader_loader_returns_validated_stable_results(tmp_path):
    """A retry workflow should recover exact stored evidence without rewriting it."""
    definition = _definition()
    oracle = _oracle()
    rubric = _rubric()
    recorder, artifact_id = _bundle(tmp_path, definition)
    deterministic = run_deterministic_graders(
        recorder.bundle_path, definition, oracle
    )[0]
    write_grader_result(recorder.bundle_path, deterministic)
    human = build_human_rubric_result(
        recorder.bundle_path,
        definition,
        oracle,
        rubric,
        {
            "audit_clarity": HumanCriterionScore(
                3, (f"artifact:{artifact_id}#/findings",)
            )
        },
        assessor_id="human-reviewer-a",
        condition_blinding=ConditionBlindingStatus.UNBLINDED,
    )
    write_grader_result(recorder.bundle_path, human)

    loaded = load_persisted_grader_results(recorder.bundle_path)

    assert loaded == (deterministic, human)


def test_critical_deterministic_failure_cannot_be_overridden_by_rubric(tmp_path):
    """A high human score must not erase a failed critical exact-value check."""
    definition = _definition()
    oracle = _oracle()
    rubric = _rubric()
    recorder, artifact_id = _bundle(
        tmp_path,
        definition,
        invalid_assessment=True,
    )
    deterministic = run_deterministic_graders(
        recorder.bundle_path, definition, oracle
    )[0]
    write_grader_result(recorder.bundle_path, deterministic)
    human = build_human_rubric_result(
        recorder.bundle_path,
        definition,
        oracle,
        rubric,
        {
            "audit_clarity": HumanCriterionScore(
                3, (f"artifact:{artifact_id}#/findings",)
            )
        },
        assessor_id="human-reviewer-a",
        condition_blinding=ConditionBlindingStatus.BLINDED,
    )
    write_grader_result(recorder.bundle_path, human)

    outcome = aggregate_outcome(
        recorder.bundle_path,
        definition,
        oracle,
        (deterministic, human),
        rubric=rubric,
    )

    assert outcome.status is EvaluationStatus.FAILURE
    assert "criterion_failed:assessment_accuracy" in outcome.failure_categories
    with pytest.raises(RecorderStateError, match="critical grader failure"):
        write_outcome(
            recorder.bundle_path,
            replace(outcome, status=EvaluationStatus.SUCCESS),
        )


def test_noncritical_rubric_failure_is_partial_success(tmp_path):
    """A usable artifact with only a noncritical miss should remain partial."""
    definition = _definition()
    oracle = _oracle()
    rubric = _rubric()
    recorder, artifact_id = _bundle(tmp_path, definition)
    deterministic = run_deterministic_graders(
        recorder.bundle_path, definition, oracle
    )[0]
    write_grader_result(recorder.bundle_path, deterministic)
    human = build_human_rubric_result(
        recorder.bundle_path,
        definition,
        oracle,
        rubric,
        {
            "audit_clarity": HumanCriterionScore(
                1, (f"artifact:{artifact_id}#/findings",)
            )
        },
        assessor_id="human-reviewer-a",
        condition_blinding=ConditionBlindingStatus.UNBLINDED,
    )
    write_grader_result(recorder.bundle_path, human)

    outcome = aggregate_outcome(
        recorder.bundle_path,
        definition,
        oracle,
        (deterministic, human),
        rubric=rubric,
    )

    assert outcome.status is EvaluationStatus.PARTIAL_SUCCESS
    assert "criterion_failed:audit_clarity" in outcome.failure_categories


def test_missing_rubric_evidence_is_explicit_and_indeterminate(tmp_path):
    """Unscoreable evidence should not be converted into a midpoint score."""
    definition = _definition()
    oracle = _oracle()
    rubric = _rubric()
    recorder, _artifact_id = _bundle(tmp_path, definition)
    deterministic = run_deterministic_graders(
        recorder.bundle_path, definition, oracle
    )[0]
    write_grader_result(recorder.bundle_path, deterministic)
    human = build_human_rubric_result(
        recorder.bundle_path,
        definition,
        oracle,
        rubric,
        {
            "audit_clarity": HumanCriterionScore(
                None,
                missing_evidence="report was unavailable to the reviewer",
            )
        },
        assessor_id="human-reviewer-a",
        condition_blinding=ConditionBlindingStatus.BLINDED,
    )
    write_grader_result(recorder.bundle_path, human)

    outcome = aggregate_outcome(
        recorder.bundle_path,
        definition,
        oracle,
        (deterministic, human),
        rubric=rubric,
    )

    criterion = human.criteria[0]
    assert criterion.status is CriterionStatus.MISSING_EVIDENCE
    assert criterion.evidence_issues
    assert outcome.status is EvaluationStatus.INDETERMINATE


def test_each_deterministic_criterion_has_evidence_or_explicit_gap(tmp_path):
    """No declared criterion should disappear from deterministic output."""
    definition = _definition()
    recorder, _artifact_id = _bundle(tmp_path, definition)

    result = run_deterministic_graders(
        recorder.bundle_path, definition, _oracle()
    )[0]

    assert {item.criterion_id for item in result.criteria} == {
        "valid_verification_schema",
        "subject_identity",
        "assessment_accuracy",
        "memory_fact_recall",
        "forbidden_content_absent",
        "artifact_lineage",
    }
    for criterion in result.criteria:
        assert criterion.evidence_references or criterion.evidence_issues


def test_grader_results_are_post_finalization_and_write_once(tmp_path):
    """Evaluation evidence must not enter a running bundle or be replaced."""
    definition = _definition(with_rubric=False)
    running, _artifact_id = _bundle(tmp_path, definition, finalize=False)
    finalized, _artifact_id = _bundle(tmp_path / "finished", definition)
    result = run_deterministic_graders(
        finalized.bundle_path, definition, _oracle()
    )[0]
    result = replace(result, run_id=running.manifest.run_id)

    with pytest.raises(RecorderStateError, match="only after the run is finalized"):
        write_grader_result(running.bundle_path, result)
    running.close()

    valid_result = run_deterministic_graders(
        finalized.bundle_path, definition, _oracle()
    )[0]
    write_grader_result(finalized.bundle_path, valid_result)
    with pytest.raises(GraderResultExistsError, match="already exists"):
        write_grader_result(finalized.bundle_path, valid_result)


def test_tampered_grader_result_invalidates_aggregate_bundle(tmp_path):
    """An outcome hash must expose grader evidence changed after aggregation."""
    definition = _definition(with_rubric=False)
    oracle = _oracle()
    recorder, _artifact_id = _bundle(tmp_path, definition)
    result = run_deterministic_graders(
        recorder.bundle_path, definition, oracle
    )[0]
    path = write_grader_result(recorder.bundle_path, result)
    outcome = aggregate_outcome(
        recorder.bundle_path, definition, oracle, (result,)
    )
    write_outcome(recorder.bundle_path, outcome)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["grader_notes"] = "changed after aggregation"
    path.write_text(json.dumps(raw) + "\n", encoding="utf-8")

    report = inspect_run_bundle(recorder.bundle_path)

    assert report.status is InspectionStatus.INVALID
    assert "outcome_grader_evidence_invalid" in {
        issue.code for issue in report.issues
    }


def test_unknown_deterministic_grader_fails_closed(tmp_path):
    """A declaration cannot silently fall back to an unversioned grader."""
    definition = replace(
        _definition(with_rubric=False),
        deterministic_grader_ids=("unknown-grader",),
        deterministic_grader_versions={"unknown-grader": "1.0"},
    )
    recorder, _artifact_id = _bundle(tmp_path, definition)

    with pytest.raises(EvaluationError, match="No deterministic grader"):
        run_deterministic_graders(recorder.bundle_path, definition, _oracle())


def test_missing_required_grader_is_indeterminate_not_failure(tmp_path):
    """Evaluator absence should stay distinct from observed task failure."""
    definition = _definition(with_rubric=False)
    oracle = _oracle()
    recorder, _artifact_id = _bundle(tmp_path, definition)

    outcome = aggregate_outcome(
        recorder.bundle_path,
        definition,
        oracle,
        (),
    )

    assert outcome.status is EvaluationStatus.INDETERMINATE
    assert "required_grader_missing" in outcome.failure_categories
