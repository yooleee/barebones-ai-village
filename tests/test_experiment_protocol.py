"""Tests for Phase 3 task, sequence, condition, and run-plan contracts."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from experiment.protocol import (
    SUPPORTED_TASK_PROTOCOL_SCHEMA_VERSIONS,
    TASK_PROTOCOL_SCHEMA_NAME,
    TASK_PROTOCOL_SCHEMA_VERSION,
    BudgetPlan,
    ConditionSpec,
    PriorArtifactSlot,
    ProtocolValidationError,
    RunPlan,
    SequenceSpec,
    TaskDefinition,
    TaskInstance,
    TaskOracle,
    TaskSplit,
    canonical_json_sha256,
    validate_matched_run_plans,
    validate_sequence,
    validate_task_instance,
)
from experiment.schema import ArtifactRole, ResolvedArtifactBinding, TaskSemantic


RUN_A = "6c717c23-7c56-4f27-ac8f-8d72e4d304ab"
RUN_B = "8bd2e4fc-aaab-4ed5-a764-ec4f04b3ee19"
SOURCE_RUN_A = "11111111-1111-4111-8111-111111111111"
SOURCE_RUN_B = "33333333-3333-4333-8333-333333333333"
SOURCE_ARTIFACT_A = "22222222-2222-4222-8222-222222222222"
SOURCE_ARTIFACT_B = "44444444-4444-4444-8444-444444444444"
FIXTURE_HASH = "a" * 64


def _budget() -> BudgetPlan:
    """Return one representative budget with separate lifecycle allowances."""
    return BudgetPlan(
        context_max_bytes_per_call=32_000,
        memory_max_bytes_per_call=4_000,
        memory_state_max_bytes=24_000,
        inference_max_calls=18,
        inference_max_tokens=14_000,
        inference_max_cost_usd=0.15,
        shutdown_max_calls=4,
        shutdown_max_tokens=6_000,
        shutdown_max_cost_usd=0.05,
        evaluation_max_calls=0,
        evaluation_max_tokens=0,
        evaluation_max_cost_usd=0.0,
        tool_max_calls=0,
        tool_max_result_bytes=0,
    )


def _definition() -> TaskDefinition:
    """Return the initial structured specification task definition."""
    return TaskDefinition(
        task_definition_id="requirements-specification-v1",
        version="1.0",
        task_family="accumulating-requirements-specification",
        description="Maintain a canonical project specification.",
        prompt_template="Apply {{requirements}} to the current specification.",
        allowed_semantics=(
            TaskSemantic.PRODUCE_NEW,
            TaskSemantic.CONTINUE,
            TaskSemantic.REVISE,
            TaskSemantic.REUSE_IF_VALID,
            TaskSemantic.VERIFY,
        ),
        input_schema={"requirements": {"type": "array"}},
        artifact_roles=("primary_deliverable", "verification_report"),
        primary_artifact_role="primary_deliverable",
        artifact_media_type="application/json",
        artifact_serialization_version="canonical-json-1",
        deterministic_grader_ids=("requirements-specification-v1",),
        deterministic_grader_versions={"requirements-specification-v1": "1.0"},
        rubric_id="specification-clarity-v1",
        rubric_version="1.0",
        critical_criteria=("valid_schema", "active_requirements"),
        noncritical_criteria=("concise_notes",),
        default_budget=_budget(),
        required_tools=(),
    )


def _instance(
    *,
    instance_id: str = "scenario-a-step-1",
    split: TaskSplit = TaskSplit.DEVELOPMENT,
    semantic: TaskSemantic = TaskSemantic.PRODUCE_NEW,
    position: int = 1,
    predecessors: tuple[str, ...] = (),
    prior_artifacts: tuple[str, ...] = (),
    prior_slots: tuple[PriorArtifactSlot, ...] | None = None,
) -> TaskInstance:
    """Return a concrete task instance with model-visible fields only."""
    if prior_slots is None:
        prior_slots = tuple(
            PriorArtifactSlot(
                logical_reference=reference,
                source_task_instance_id=predecessors[-1],
                artifact_role=ArtifactRole.PRIMARY_DELIVERABLE,
            )
            for reference in prior_artifacts
            if predecessors
        )
    return TaskInstance(
        task_instance_id=instance_id,
        task_definition_id="requirements-specification-v1",
        task_definition_version="1.0",
        scenario_id="scenario-a",
        split=split,
        inputs={"requirements": ["R1: use SQLite"]},
        prompt="Create the first project specification.",
        semantic=semantic,
        prior_artifact_references=prior_artifacts,
        sequence_id="scenario-a-sequence",
        sequence_position=position,
        predecessor_task_instance_ids=predecessors,
        expected_artifact_roles=("primary_deliverable",),
        instance_seed=17,
        source_fixture_hash=FIXTURE_HASH,
        prior_artifact_slots=prior_slots,
    )


def _binding(
    *,
    logical_reference: str = "artifact-step-1",
    source_run_id: str = SOURCE_RUN_A,
    source_artifact_id: str = SOURCE_ARTIFACT_A,
    source_task_instance_id: str = "scenario-a-step-1",
    artifact_role: ArtifactRole = ArtifactRole.PRIMARY_DELIVERABLE,
) -> ResolvedArtifactBinding:
    """Resolve one logical source slot to immutable artifact evidence."""
    return ResolvedArtifactBinding(
        logical_reference=logical_reference,
        source_run_id=source_run_id,
        source_task_instance_id=source_task_instance_id,
        source_artifact_id=source_artifact_id,
        artifact_role=artifact_role,
        sha256="f" * 64,
        media_type="application/json",
        serialization_version="canonical-json-1",
    )


def _oracle(
    *, split: TaskSplit = TaskSplit.DEVELOPMENT
) -> TaskOracle:
    """Return evaluator-only expected values for the representative instance."""
    return TaskOracle(
        task_instance_id="scenario-a-step-1",
        task_definition_id="requirements-specification-v1",
        scenario_id="scenario-a",
        split=split,
        expected_values={"active_requirements": {"R1": "use SQLite"}},
        expected_artifact_roles=("primary_deliverable",),
        oracle_version="1.0",
        source_fixture_hash="b" * 64,
    )


def _condition(condition_id: str = "structured-current") -> ConditionSpec:
    """Return one fully declared current-memory condition."""
    uses_structured_memory = condition_id == "structured-current"
    return ConditionSpec(
        condition_id=condition_id,
        memory_policy_name=(
            "phase2a-structured" if uses_structured_memory else condition_id
        ),
        memory_policy_version="1.0",
        memory_parameters={"history_window": 3} if uses_structured_memory else {},
        agent_ids=("haiku",),
        model_ids={"haiku": "claude-haiku-test"},
        persona_hashes={"haiku": "c" * 64},
        prompt_template_version="2.0",
        prompt_template_hash="d" * 64,
        generation_settings={
            "haiku": {"max_output_tokens": 1024, "temperature": 0.0}
        },
        context_rules={
            "history_order": "chronological",
            "memory_placement": "before_history",
        },
        tools=(),
        budget=_budget(),
    )


def _plan(
    *,
    run_id: str = RUN_A,
    condition: ConditionSpec | None = None,
    definition: TaskDefinition | None = None,
    instance: TaskInstance | None = None,
    trial_id: str = "trial-1",
    prior_artifact_bindings: tuple[ResolvedArtifactBinding, ...] = (),
) -> RunPlan:
    """Return one resolved run plan joining definition, instance, and condition."""
    return RunPlan(
        experiment_id="phase3-development",
        run_id=run_id,
        trial_id=trial_id,
        task_definition=definition or _definition(),
        task_instance=instance or _instance(),
        condition=condition or _condition(),
        prior_artifact_bindings=prior_artifact_bindings,
    )


@pytest.mark.parametrize(
    ("record", "record_type"),
    [
        (_budget(), BudgetPlan),
        (_definition(), TaskDefinition),
        (
            PriorArtifactSlot(
                logical_reference="artifact-step-1",
                source_task_instance_id="scenario-a-step-1",
                artifact_role=ArtifactRole.PRIMARY_DELIVERABLE,
            ),
            PriorArtifactSlot,
        ),
        (_instance(), TaskInstance),
        (_oracle(), TaskOracle),
        (
            SequenceSpec(
                sequence_id="scenario-a-sequence",
                scenario_id="scenario-a",
                split=TaskSplit.DEVELOPMENT,
                task_instance_ids=("scenario-a-step-1",),
                reset_before=True,
                artifact_availability={"scenario-a-step-1": ()},
                memory_only_fact_ids=("fact-1",),
                restart_policy="new_run_only",
            ),
            SequenceSpec,
        ),
        (_condition(), ConditionSpec),
        (_plan(), RunPlan),
    ],
)
def test_protocol_records_round_trip_through_canonical_json(record, record_type):
    """Every public protocol record should preserve nested values through JSON."""
    restored = record_type.from_json(record.to_json())

    assert restored == record
    assert json.loads(record.to_json())["schema_version"] == TASK_PROTOCOL_SCHEMA_VERSION


def test_protocol_schema_identity_is_explicit():
    """Task records should not reuse the experiment bundle schema identity."""
    assert TASK_PROTOCOL_SCHEMA_NAME == "ai-village-task-protocol"
    assert TASK_PROTOCOL_SCHEMA_VERSION == "1.1.0"
    assert SUPPORTED_TASK_PROTOCOL_SCHEMA_VERSIONS == {"1.0.0", "1.1.0"}


def test_canonical_hash_ignores_mapping_insertion_order():
    """Content identity should depend on JSON meaning rather than dict order."""
    left = {"b": [2, 3], "a": {"nested": True}}
    right = {"a": {"nested": True}, "b": [2, 3]}

    assert canonical_json_sha256(left) == canonical_json_sha256(right)
    assert len(canonical_json_sha256(left)) == 64


def test_records_snapshot_nested_mutable_inputs():
    """Caller mutation must not silently change a validated record or its hash."""
    source = {"requirements": ["R1: use SQLite"]}
    instance = replace(_instance(), inputs=source)
    digest = canonical_json_sha256(instance)

    source["requirements"].append("R2: add migrations")

    assert instance.to_dict()["inputs"] == {
        "requirements": ["R1: use SQLite"]
    }
    assert canonical_json_sha256(instance) == digest
    with pytest.raises(TypeError):
        instance.inputs["requirements"] = ()


def test_definition_requires_a_version_for_every_deterministic_grader():
    """Grader identity must include explicit version evidence."""
    with pytest.raises(ProtocolValidationError, match="cover exactly"):
        replace(_definition(), deterministic_grader_versions={})


def test_task_definition_and_instance_identities_cannot_collapse():
    """A stable definition must remain distinct from one concrete request."""
    with pytest.raises(ProtocolValidationError, match="must be distinct"):
        replace(_instance(), task_instance_id="requirements-specification-v1")


def test_continuation_semantics_require_prior_artifacts_and_predecessors():
    """A continuation cannot depend on unspecified earlier work."""
    with pytest.raises(ProtocolValidationError, match="prior_artifact_references"):
        _instance(
            instance_id="scenario-a-step-2",
            semantic=TaskSemantic.CONTINUE,
            position=2,
            predecessors=("scenario-a-step-1",),
        )

    with pytest.raises(ProtocolValidationError, match="predecessor_task_instance_ids"):
        _instance(
            instance_id="scenario-a-step-2",
            semantic=TaskSemantic.CONTINUE,
            position=2,
            prior_artifacts=("artifact-step-1",),
        )


def test_task_instance_and_oracle_keep_expected_values_separate():
    """Model-visible task JSON must not embed evaluator-only expected answers."""
    instance = _instance()
    oracle = _oracle()

    assert "expected_values" not in instance.to_dict()
    assert oracle.expected_values["active_requirements"]["R1"] == "use SQLite"
    validate_task_instance(_definition(), instance, oracle)


def test_task_instance_must_use_an_allowed_semantic():
    """A definition controls which task relationships its instances may request."""
    definition = replace(
        _definition(), allowed_semantics=(TaskSemantic.PRODUCE_NEW,)
    )
    instance = _instance(
        instance_id="scenario-a-step-2",
        semantic=TaskSemantic.VERIFY,
        position=2,
        prior_artifacts=("artifact-step-1",),
        predecessors=("scenario-a-step-1",),
    )

    with pytest.raises(ProtocolValidationError, match="allowed_semantics"):
        validate_task_instance(definition, instance)


def test_task_instance_roles_must_be_declared_by_definition():
    """An instance cannot silently request an artifact role absent from its definition."""
    instance = replace(_instance(), expected_artifact_roles=("undeclared",))

    with pytest.raises(ProtocolValidationError, match="artifact role"):
        validate_task_instance(_definition(), instance)


def test_oracle_identity_and_split_must_match_visible_instance():
    """Expected answers cannot be joined across unrelated tasks or splits."""
    with pytest.raises(ProtocolValidationError, match="oracle split"):
        validate_task_instance(
            _definition(), _instance(), _oracle(split=TaskSplit.HELD_OUT)
        )


def test_sequence_accepts_ordered_instances_with_prior_only_predecessors():
    """A valid sequence should make dependencies and positions reconstructable."""
    first = _instance()
    second = _instance(
        instance_id="scenario-a-step-2",
        semantic=TaskSemantic.CONTINUE,
        position=2,
        predecessors=(first.task_instance_id,),
        prior_artifacts=("artifact-step-1",),
    )
    sequence = SequenceSpec(
        sequence_id="scenario-a-sequence",
        scenario_id="scenario-a",
        split=TaskSplit.DEVELOPMENT,
        task_instance_ids=(first.task_instance_id, second.task_instance_id),
        reset_before=True,
        artifact_availability={
            first.task_instance_id: (),
            second.task_instance_id: (first.task_instance_id,),
        },
        memory_only_fact_ids=("fact-1",),
        restart_policy="new_run_only",
    )

    validate_sequence(sequence, [first, second])


@pytest.mark.parametrize("failure", ["split", "position", "forward_predecessor"])
def test_sequence_rejects_cross_split_positions_and_forward_dependencies(failure):
    """A sequence must not leak splits or depend on future task instances."""
    first = _instance()
    second = _instance(
        instance_id="scenario-a-step-2",
        semantic=TaskSemantic.CONTINUE,
        position=2,
        predecessors=(first.task_instance_id,),
        prior_artifacts=("artifact-step-1",),
    )
    sequence = SequenceSpec(
        sequence_id="scenario-a-sequence",
        scenario_id="scenario-a",
        split=TaskSplit.DEVELOPMENT,
        task_instance_ids=(first.task_instance_id, second.task_instance_id),
        reset_before=True,
        artifact_availability={
            first.task_instance_id: (),
            second.task_instance_id: (first.task_instance_id,),
        },
        memory_only_fact_ids=(),
        restart_policy="new_run_only",
    )

    if failure == "split":
        second = replace(second, split=TaskSplit.CALIBRATION)
        message = "split"
    elif failure == "position":
        second = replace(second, sequence_position=3)
        message = "sequence_position"
    else:
        first = replace(
            first, predecessor_task_instance_ids=(second.task_instance_id,)
        )
        message = "earlier"

    with pytest.raises(ProtocolValidationError, match=message):
        validate_sequence(sequence, [first, second])


def test_condition_roster_keys_must_match_ordered_agent_ids():
    """Model, persona, and generation settings must cover exactly the active roster."""
    with pytest.raises(ProtocolValidationError, match="model_ids"):
        replace(_condition(), model_ids={"other": "claude-test"})


def test_memory_context_budget_cannot_exceed_total_context():
    """A component allowance cannot be larger than its enclosing prompt allowance."""
    with pytest.raises(ProtocolValidationError, match="memory_max_bytes_per_call"):
        replace(_budget(), memory_max_bytes_per_call=40_000)


@pytest.mark.parametrize(
    "changes",
    [
        {"inference_max_calls": 0},
        {"shutdown_max_tokens": 0},
        {"evaluation_max_tokens": 1},
        {"tool_max_result_bytes": 1},
    ],
)
def test_budget_disables_calls_and_capacity_together(changes):
    """A disabled operation category cannot retain unusable capacity."""
    with pytest.raises(ProtocolValidationError, match="both be"):
        replace(_budget(), **changes)


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_budget_counts_reject_negative_boolean_and_fractional_values(value):
    """Budget counts need exact nonnegative integer semantics."""
    with pytest.raises(ProtocolValidationError, match="evaluation_max_calls"):
        replace(_budget(), evaluation_max_calls=value)


def test_protocol_repair_requires_at_least_one_additional_round():
    """A formal artifact run must leave a possible post-submission approval turn."""
    with pytest.raises(ProtocolValidationError, match="protocol_repair_max_rounds"):
        replace(_budget(), protocol_repair_max_rounds=0)


def test_run_plan_validates_definition_instance_and_condition_join():
    """A resolved plan should expose stable component hashes before execution."""
    plan = _plan()

    assert plan.task_definition_hash == canonical_json_sha256(plan.task_definition)
    assert plan.task_instance_hash == canonical_json_sha256(plan.task_instance)
    assert plan.condition_hash == canonical_json_sha256(plan.condition)

    with pytest.raises(ProtocolValidationError, match="task_definition_id"):
        _plan(
            instance=replace(_instance(), task_definition_id="different-definition")
        )

    with pytest.raises(ProtocolValidationError, match="required tool"):
        _plan(definition=replace(_definition(), required_tools=("python",)))


def test_run_plan_keeps_sequence_and_trial_identities_distinct():
    """Matched repetition identity must not double as sequence identity."""
    with pytest.raises(ProtocolValidationError, match="trial_id and sequence_id"):
        _plan(trial_id="scenario-a-sequence")


def test_current_continuation_requires_a_binding_for_each_logical_slot():
    """Every logical dependency must resolve before a current plan can execute."""
    instance = _instance(
        instance_id="scenario-a-step-2",
        semantic=TaskSemantic.CONTINUE,
        position=2,
        predecessors=("scenario-a-step-1",),
        prior_artifacts=("artifact-step-1",),
    )

    with pytest.raises(ProtocolValidationError, match="cover exactly"):
        _plan(instance=instance)

    with pytest.raises(ProtocolValidationError, match="does not match"):
        _plan(
            instance=instance,
            prior_artifact_bindings=(
                _binding(source_task_instance_id="different-step"),
            ),
        )


def test_resolved_bindings_vary_by_condition_without_changing_task_identity():
    """Matched conditions may resolve distinct artifacts for one logical task slot."""
    instance = _instance(
        instance_id="scenario-a-step-2",
        semantic=TaskSemantic.CONTINUE,
        position=2,
        predecessors=("scenario-a-step-1",),
        prior_artifacts=("artifact-step-1",),
    )
    first = _plan(
        instance=instance,
        prior_artifact_bindings=(_binding(),),
    )
    second = _plan(
        run_id=RUN_B,
        condition=_condition("no-persistent-memory"),
        instance=instance,
        prior_artifact_bindings=(
            _binding(
                source_run_id=SOURCE_RUN_B,
                source_artifact_id=SOURCE_ARTIFACT_B,
            ),
        ),
    )

    validate_matched_run_plans([first, second])

    assert first.task_instance_hash == second.task_instance_hash
    assert first.prior_artifact_bindings != second.prior_artifact_bindings
    assert canonical_json_sha256(first) != canonical_json_sha256(second)


def test_protocol_1_0_plan_remains_readable_without_slots_or_bindings():
    """Historical plans retain unknown binding evidence instead of invented facts."""
    data = _plan().to_dict()
    data["schema_version"] = "1.0.0"
    data.pop("prior_artifact_bindings")
    data["task_definition"]["schema_version"] = "1.0.0"
    data["task_definition"]["default_budget"]["schema_version"] = "1.0.0"
    data["task_instance"]["schema_version"] = "1.0.0"
    data["task_instance"].pop("prior_artifact_slots")
    data["condition"]["schema_version"] = "1.0.0"
    data["condition"]["budget"]["schema_version"] = "1.0.0"
    data.pop("task_definition_hash")
    data.pop("task_instance_hash")
    data.pop("condition_hash")

    restored = RunPlan.from_dict(data)

    assert restored.schema_version == "1.0.0"
    assert restored.task_instance.prior_artifact_slots == ()
    assert restored.prior_artifact_bindings == ()


def test_matched_plans_share_task_and_trial_but_keep_runs_and_conditions_unique():
    """The same concrete request should be schedulable under distinct conditions."""
    first = _plan()
    second = _plan(
        run_id=RUN_B,
        condition=_condition("no-persistent-memory"),
    )

    validate_matched_run_plans([first, second])

    with pytest.raises(ProtocolValidationError, match="run_id"):
        validate_matched_run_plans([first, replace(second, run_id=RUN_A)])
    with pytest.raises(ProtocolValidationError, match="condition_id"):
        validate_matched_run_plans(
            [
                first,
                _plan(
                    run_id=RUN_B,
                    condition=_condition(first.condition.condition_id),
                ),
            ]
        )
    with pytest.raises(ProtocolValidationError, match="trial_id"):
        validate_matched_run_plans([first, replace(second, trial_id="trial-2")])


def test_matched_plans_hold_nonmemory_execution_controls_fixed():
    """A memory comparison cannot vary generation or context construction rules."""
    first = _plan()
    unfair_condition = replace(
        _condition("no-persistent-memory"),
        generation_settings={
            "haiku": {"max_output_tokens": 1024, "temperature": 0.2}
        },
    )
    second = _plan(run_id=RUN_B, condition=unfair_condition)

    with pytest.raises(
        ProtocolValidationError, match="condition.generation_settings"
    ):
        validate_matched_run_plans([first, second])


def test_matched_plans_reject_duplicate_memory_arms_with_different_labels():
    """Renaming one memory configuration must not create a fake comparison arm."""
    first = _plan()
    duplicate_arm = replace(
        _condition("structured-alias"),
        memory_policy_name=first.condition.memory_policy_name,
        memory_policy_version=first.condition.memory_policy_version,
        memory_parameters=first.condition.memory_parameters,
    )
    second = _plan(run_id=RUN_B, condition=duplicate_arm)

    with pytest.raises(ProtocolValidationError, match="same memory arm"):
        validate_matched_run_plans([first, second])


def test_fixture_split_indexes_keep_authored_scenarios_separate():
    """Every populated split must retain distinct scenario identities."""
    root = Path(__file__).resolve().parents[1] / "tasks" / "phase3"

    development = json.loads(
        (root / TaskSplit.DEVELOPMENT.value / "index.json").read_text()
    )
    assert development["schema_name"] == "ai-village-task-fixture-index"
    assert development["schema_version"] == "1.1.0"
    assert development["split"] == TaskSplit.DEVELOPMENT.value
    assert development["task_definitions"]
    assert development["scenarios"]

    calibration = json.loads((root / "calibration" / "index.json").read_text())
    assert calibration["split"] == TaskSplit.CALIBRATION.value
    assert {item["scenario_id"] for item in calibration["scenarios"]}.isdisjoint(
        item["scenario_id"] for item in development["scenarios"]
    )
    held_out = json.loads((root / "held_out" / "index.json").read_text())
    assert held_out["split"] == TaskSplit.HELD_OUT.value
    assert len(held_out["scenarios"]) == 2
    assert {item["scenario_id"] for item in held_out["scenarios"]}.isdisjoint(
        item["scenario_id"]
        for catalog in (development, calibration)
        for item in catalog["scenarios"]
    )
