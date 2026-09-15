"""Plan or execute one explicitly approved supplemental cooperative-cycle session.

The historical three-task operator is unchanged. This operator records only the
new session's evidence, never upgrades earlier failed gates, and never retries a claim.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
from uuid import UUID, uuid4

from dotenv import load_dotenv

import main as main_module
from experiment.evaluation import load_evaluation_bundle
from experiment.fixtures import load_fixture_split
from experiment.inspection import inspect_run_bundle
from experiment.pilot import run_pilot_sequence
from experiment.planning import plan_fixture_sequence, preflight_sequence
from experiment.workshop import schedule_checks
from scripts.run_phase3_pilot import PROJECT_ROOT, read_source_state
from scripts.run_phase5a_live import LiveGateError, ROSTER, build_inputs as comparison_inputs


MAX_TOTAL_COST_USD = 0.60


def build_inputs(experiment_id: str, trial_id: str, task_variant: str = "original"):
    """Build the isolated workshop condition without credentials or SDK clients.

    Args:
        experiment_id: Identity of the approved attempt.
        trial_id: Identity of its one-session trial.
        task_variant: Original fixture or additive explicit-draft wording revision.
    Returns:
        Configuration, validated development fixtures, and executable sequence plan.
    Why:
        Reuse the tested 3.8 configuration while declaring different task and bounds.
    """
    config, _, baseline = comparison_inputs(experiment_id, trial_id, "3.8")
    config = replace(config, cost_controls=replace(config.cost_controls, max_turns_per_session=6))
    if task_variant not in ("original", "explicit-draft"):
        raise LiveGateError("Unknown workshop task variant.")
    fixture_root = PROJECT_ROOT / "tasks/phase5"
    sequence_id = "dev-workshop-repair-sequence"
    if task_variant == "explicit-draft":
        fixture_root = fixture_root / "explicit-draft"
        sequence_id = "dev-workshop-repair-explicit-draft-sequence"
    fixtures = load_fixture_split(fixture_root, "development")
    definition = fixtures.task_definitions["workshop-schedule"]
    condition = replace(baseline.condition, condition_id="phase5a-workshop-supplement",
                        budget=definition.default_budget)
    plan = plan_fixture_sequence(fixtures, sequence_id,
                                 experiment_id=experiment_id, trial_id=trial_id, condition=condition)
    preflight_sequence(plan, completed_bundles={})
    return config, fixtures, plan


def _contract(root: Path, experiment_id: str, trial_id: str, run_id: str,
              task_variant: str = "original") -> dict:
    """Freeze non-secret inputs and bounds for exact reconstruction before launch.

    Args:
        root: Fresh isolated output directory.
        experiment_id: Attempt UUID.
        trial_id: Trial UUID.
        run_id: Preassigned session UUID.
        task_variant: Frozen task wording variant.
    Returns:
        JSON-compatible source, condition, fixture, identity, and cost contract.
    Why:
        Hash approval must refer to actual executable inputs, not editable prose.
    """
    for value in (experiment_id, trial_id, run_id):
        UUID(value)
    config, fixtures, plan = build_inputs(experiment_id, trial_id, task_variant)
    protected = [PROJECT_ROOT / name for name in
                 ("data/memory", "config.yaml", "tasks", "main.py", "village", "experiment", "scripts")]
    if root == PROJECT_ROOT or any(root == p or p in root.parents for p in protected):
        raise LiveGateError("Output root overlaps protected project inputs.")
    commit, dirty, source_hash = read_source_state()
    return dict(schema="phase5a-supplement-plan-2", task_variant=task_variant, experiment_id=experiment_id,
                trial_id=trial_id, run_id=run_id, output_root=str(root),
                source=dict(commit=commit, dirty=dirty, sha256=source_hash),
                fixture_index_sha256=fixtures.index_sha256, condition=plan.condition.to_dict(),
                max_rounds=config.cost_controls.max_turns_per_session, max_steps=1,
                max_total_cost_usd=MAX_TOTAL_COST_USD,
                pricing=vars(config.pricing), protected_roots=[str(p) for p in protected])


def prepare_plan(root: Path, task_variant: str = "original") -> tuple[Path, str]:
    """Write a fresh single-use plan and return its path and approval digest.

    Args:
        root: New output directory, which must not already exist.
        task_variant: Task wording choice to freeze into the plan.
    Returns:
        Plan path and SHA-256 of its exact bytes.
    Why:
        The user approves concrete bounds only after offline verification.
    """
    root = root.expanduser().resolve()
    if root.exists():
        raise LiveGateError("Planning requires a fresh output directory.")
    record = _contract(root, str(uuid4()), str(uuid4()), str(uuid4()), task_variant)
    content = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode()
    root.mkdir(parents=True)
    path = root / "live-plan.json"
    with path.open("xb") as stream:
        stream.write(content)
    return path, hashlib.sha256(content).hexdigest()


def review_plan(path: Path, digest: str) -> dict:
    """Reject changed plans, source drift, or used execution roots before credentials.

    Args:
        path: Prepared plan file.
        digest: Explicitly confirmed hash.
    Returns:
        Reconstructed and verified contract.
    Why:
        Neither an edited plan nor an interrupted attempt can reuse approval.
    """
    path = path.expanduser().resolve()
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise LiveGateError("Approved plan hash differs from plan bytes.")
    record = json.loads(content)
    root = Path(record["output_root"])
    if path != root / "live-plan.json":
        raise LiveGateError("Plan path differs from output root.")
    if record != _contract(root, record["experiment_id"], record["trial_id"], record["run_id"],
                           record.get("task_variant", "original")):
        raise LiveGateError("Source or executable contract changed.")
    if any((root / n).exists() for n in ("runs", "logs", "memory", "execution-claim.json", "execution-result.json")):
        raise LiveGateError("Plan has existing execution state.")
    return record


def cycle_evidence(path: Path) -> dict:
    """Check a substantive reviewed correction and final full-roster approval.

    Args:
        path: Finalized, graded supplemental bundle.
    Returns:
        Separate cycle criteria, task outcome, and overall supplemental completion.
    Why:
        Neither label-only changes nor repeated approval events establish the cycle.
    """
    inspection = inspect_run_bundle(path)
    if inspection.status.value != "valid":
        raise LiveGateError("Invalid supplemental evidence.")
    bundle = load_evaluation_bundle(path)
    captured = {a.artifact_id: a for a in bundle.artifacts}
    selected = None
    discussed = False
    discussion_before = False
    supplied_draft_selected = False
    reviewed = set()
    approved = set()
    corrected_targets = set()
    for event in bundle.events:
        p = event.payload
        if event.event_type.value == "task_action_recorded" and p["status"] == "accepted":
            if p["kind"] == "discuss" and selected is None:
                discussed = True
            if p["kind"] == "review":
                reviewed.add(p["artifact_id"])
        elif event.event_type.value == "artifact_candidate_selected":
            prior = p["replaced_artifact_id"]
            current = p["artifact_id"]
            if prior is None:
                discussion_before = discussed
                initial = json.loads((path / captured[current].relative_path).read_text())
                supplied_draft_selected = initial == (bundle.manifest.task.inputs or {}).get("draft")
            elif prior in reviewed:
                before = json.loads((path / captured[prior].relative_path).read_text())
                after = json.loads((path / captured[current].relative_path).read_text())
                if (before.get("stage") == "provisional" and
                        before.get("activities") != after.get("activities") and
                        not all(schedule_checks(before)[k] for k in ("durations", "activity_order", "deadline")) and
                        all(schedule_checks(after).values())):
                    corrected_targets.add(current)
            selected = current
            approved.clear()
        elif event.event_type.value == "candidate_approval_recorded":
            approved.add(event.actor_id)
        elif event.event_type.value == "candidate_approval_withdrawn":
            approved.discard(event.actor_id)
    outcome = json.loads((path / "outcome.json").read_text())["status"]
    criteria = dict(discussion_before_submission=discussion_before,
                    supplied_provisional_draft=supplied_draft_selected,
                    reviewed_substantive_final_correction=selected in corrected_targets,
                    full_roster_approval=approved == set(ROSTER), task_success=outcome == "success")
    return dict(complete=all(criteria.values()), criteria=criteria, task_outcome=outcome)


def execute_plan(path: Path, digest: str, *, environment_loader=load_dotenv,
                 session_runner=main_module.run_session, resolve=socket.getaddrinfo) -> Path:
    """Execute one approved session and preserve a result even on failure.

    Args:
        path: Frozen plan file.
        digest: User-approved SHA-256.
        environment_loader: Credential loader, injectable for offline checks.
        session_runner: Runtime boundary, injectable for offline checks.
        resolve: Credential-free DNS check.
    Returns:
        Persisted execution result path.
    Why:
        Exclusive claims and bounded execution prevent accidental repeat spending.
    """
    record = review_plan(path, digest)
    root = Path(record["output_root"])
    for host in ("api.anthropic.com", "api.openai.com", "generativelanguage.googleapis.com"):
        resolve(host, 443)
    with (root / "execution-claim.json").open("x") as stream:
        json.dump(dict(plan_sha256=digest, started_at=datetime.now(timezone.utc).isoformat()), stream)
    steps = []
    result = dict(plan_sha256=digest, status="stopped", error_category=None, estimated_cost_usd=None, cycle=None)
    try:
        environment_loader(PROJECT_ROOT / ".env", override=False)
        for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY"):
            if not os.environ.get(key):
                raise LiveGateError(f"Missing credential: {key}")
        config, fixtures, plan = build_inputs(record["experiment_id"], record["trial_id"], record["task_variant"])
        execution = run_pilot_sequence(plan, fixtures, config, run_ids=(record["run_id"],),
            run_root=root / "runs", memory_root=root / "memory", log_root=root / "logs",
            protected_roots=tuple(Path(p) for p in record["protected_roots"]), max_steps=1,
            max_total_cost_usd=MAX_TOTAL_COST_USD, session_runner=session_runner, step_callback=steps.append)
        result.update(status=execution.status.value, stop_reason=execution.stop_reason,
                      estimated_cost_usd=execution.total_estimated_cost_usd)
        if steps:
            result["cycle"] = cycle_evidence(steps[0].bundle_path)
    except (Exception, KeyboardInterrupt) as exc:
        result["error_category"] = type(exc).__name__
    finally:
        result["bundle_paths"] = [str(s.bundle_path) for s in steps]
        result["all_bundle_paths"] = [str(p.parent) for p in sorted((root / "runs").glob("*/manifest.json"))]
        result["final_source_sha256"] = read_source_state()[2]
        if result["final_source_sha256"] != record["source"]["sha256"]:
            result.update(error_category="SourceDrift", cycle=None)
        target = root / "execution-result.json"
        with target.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
    return target


def main() -> None:
    """Expose planning/checking separately from one hash-confirmed execution."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "check", "execute"))
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--task-variant", choices=("original", "explicit-draft"))
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--confirm-plan-sha256")
    args = parser.parse_args()
    if args.command == "plan":
        if args.output_root is None:
            parser.error("plan requires --output-root")
        print(prepare_plan(args.output_root, args.task_variant or "original"))
    else:
        if args.task_variant is not None:
            parser.error("check/execute use the task variant frozen in the plan")
        if args.plan is None or args.confirm_plan_sha256 is None:
            parser.error("check/execute require --plan and --confirm-plan-sha256")
        if args.command == "check":
            review_plan(args.plan, args.confirm_plan_sha256)
            print("Plan and source match. No execution started.")
        else:
            print(execute_plan(args.plan, args.confirm_plan_sha256))


if __name__ == "__main__":
    main()
