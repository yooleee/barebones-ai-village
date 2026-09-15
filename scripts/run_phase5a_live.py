"""Freeze, check, or execute one three-model Phase 5A development prefix.

Planning never loads credentials or constructs providers. Execution requires the
exact reviewed plan hash and consumes a single-use claim before any provider setup.
Historical fixture bytes, ordinary configuration, and project memory are untouched.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import os
import socket
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import load_dotenv

import main as main_module
from experiment.evaluation import load_evaluation_bundle
from experiment.fixtures import load_fixture_split
from experiment.pilot import planned_cost_ceiling, run_pilot_sequence
from experiment.planning import plan_fixture_sequence, preflight_sequence
from experiment.protocol import ConditionSpec, TaskSplit
from experiment.recorder import content_sha256
from scripts.run_phase3_pilot import PROJECT_ROOT, SEQUENCE_ID, read_source_state
from village.agent import get_prompt_template_hash
from village.config import load_config

MAX_STEPS = 3
MAX_TOTAL_COST_USD = 0.90
ROSTER = ("haiku", "gpt4o_mini", "gemini_flash")


class LiveGateError(ValueError):
    """Reject changed inputs, repeated execution, or incomplete launch evidence."""


def build_inputs(experiment_id: str, trial_id: str, gemini_variant: str = "legacy"):
    """Reconstruct the declared group condition using unchanged development fixtures.

    Args:
        experiment_id: Identity for this single live integration attempt.
        trial_id: Identity shared by its three task instances.
        gemini_variant: Legacy configuration or an explicit 2.5/3.8 comparison arm.
    Returns:
        The runtime configuration, development catalog, and provider-free sequence.
    Why:
        Budget overrides belong in the reviewed condition rather than fixture edits.
    """
    config = load_config(PROJECT_ROOT / "config.yaml")
    if tuple(a.name for a in config.agents.values() if a.enabled) != ROSTER:
        raise LiveGateError("Phase 5A requires the configured lightweight three-model roster.")
    if config.experiment.memory_policy_name != "phase2a-structured":
        raise LiveGateError("This plan requires the declared structured-memory policy.")
    config = replace(config, cost_controls=replace(config.cost_controls,
        max_turns_per_session=4, thinking_enabled=False, user_input_enabled=False,
        web_search_enabled=False), experiment=replace(config.experiment,
        pricing_verification_date="2026-09-11"))
    if gemini_variant not in ("legacy", "2.5", "3.8"):
        raise LiveGateError("Unknown Gemini comparison variant.")
    if gemini_variant != "legacy":
        agents = dict(config.agents)
        agents["gemini_flash"] = replace(
            agents["gemini_flash"], model=f"gemini-{gemini_variant}-flash",
            gemini_request_profile="cooperative-text-v1", gemini_max_output_tokens=1024,
            gemini_thinking_level="low" if gemini_variant == "3.8" else None,
            gemini_thinking_budget=-1 if gemini_variant == "2.5" else None,
        )
        config = replace(config, agents=agents, pricing=replace(
            config.pricing,
            gemini_flash_input=0.75 if gemini_variant == "3.8" else 0.30,
            gemini_flash_output=3.75 if gemini_variant == "3.8" else 2.50,
        ))
    fixtures = load_fixture_split(PROJECT_ROOT / "tasks" / "phase3", TaskSplit.DEVELOPMENT)
    definition = fixtures.task_definitions["accumulating-requirements-maintenance"]
    budget = replace(definition.default_budget,
        inference_max_calls=12, inference_max_tokens=36_000, inference_max_cost_usd=0.20,
        shutdown_max_calls=9, shutdown_max_tokens=9_000, shutdown_max_cost_usd=0.05)
    agents = [config.agents[name] for name in ROSTER]
    condition = ConditionSpec(
        condition_id="phase5a-live-structured-three-models" + (f"-gemini-{gemini_variant}" if gemini_variant != "legacy" else ""),
        memory_policy_name=config.experiment.memory_policy_name,
        memory_policy_version=config.experiment.memory_policy_version,
        memory_parameters={"history_window": config.cost_controls.memory_history_window},
        agent_ids=ROSTER, model_ids={a.name: a.model for a in agents},
        persona_hashes={a.name: content_sha256(a.persona) for a in agents},
        prompt_template_version=config.experiment.prompt_template_version,
        prompt_template_hash=get_prompt_template_hash(),
        generation_settings=main_module._generation_settings(config, agents),
        context_rules={"memory_precedence": "after_task_contract"}, tools=(), budget=budget,
    )
    plan = plan_fixture_sequence(fixtures, SEQUENCE_ID, experiment_id=experiment_id,
                                trial_id=trial_id, condition=condition,
                                allow_budget_override=True)
    preflight_sequence(plan, completed_bundles={})
    return config, fixtures, plan


def _contract(root: Path, experiment_id: str, trial_id: str, run_ids: list[str], gemini_variant: str = "legacy") -> dict:
    """Build the complete reviewable contract from current non-secret inputs.

    Args:
        root: Isolated parent of all outputs for this attempt.
        experiment_id: Attempt identity.
        trial_id: Sequence trial identity.
        run_ids: Preassigned identities, including two unscheduled dependency slots.
        gemini_variant: Explicit comparison arm, or the historical default.
    Returns:
        A JSON-compatible plan whose full equality is checked before launch.
    Why:
        Rebuilding prevents a hash-confirmed but inconsistent plan from changing scope.
    """
    if len(run_ids) != 5 or len(set(run_ids)) != 5:
        raise LiveGateError("The inherited five-step sequence requires five distinct run IDs.")
    for value in [experiment_id, trial_id, *run_ids]:
        UUID(value)
    config, fixtures, plan = build_inputs(experiment_id, trial_id, gemini_variant)
    commit, dirty, source_hash = read_source_state()
    protected = [PROJECT_ROOT / name for name in
                 ("data/memory", "config.yaml", "tasks", "main.py", "village", "experiment", "scripts")]
    if root == PROJECT_ROOT or PROJECT_ROOT in root.parents and any(
            root == path or path in root.parents for path in protected):
        raise LiveGateError("Output root overlaps protected project inputs.")
    return {
        "schema": "phase5a-live-plan-1", "experiment_id": experiment_id,
        "gemini_variant": gemini_variant,
        "gemini_prices": {"input": config.pricing.gemini_flash_input, "output": config.pricing.gemini_flash_output},
        "trial_id": trial_id, "run_ids": run_ids,
        "project_root": str(PROJECT_ROOT), "output_root": str(root),
        "source": {"commit": commit, "dirty": dirty, "sha256": source_hash},
        "config_sha256": hashlib.sha256((PROJECT_ROOT / "config.yaml").read_bytes()).hexdigest(),
        "fixture_index_sha256": fixtures.index_sha256,
        "condition": plan.condition.to_dict(), "max_rounds": config.cost_controls.max_turns_per_session,
        "task_instance_ids": [s.task_instance.task_instance_id for s in plan.steps[:MAX_STEPS]],
        "max_steps": MAX_STEPS, "scheduled_cost_gates_usd": planned_cost_ceiling(plan, max_steps=MAX_STEPS),
        "max_total_cost_usd": MAX_TOTAL_COST_USD,
        "protected_roots": [str(path) for path in protected],
        "pricing_verified": "2026-09-11",
    }


def prepare_plan(root: Path, gemini_variant: str = "legacy") -> tuple[Path, str]:
    """Write one immutable provider-free plan in a fresh isolated output directory.

    Args:
        root: New directory containing the plan and eventual run evidence.
        gemini_variant: Explicit comparison arm, or the historical default.
    Returns:
        Plan path and SHA-256 for explicit execution approval.
    Why:
        Source and budget choices must be concrete before permission to spend.
    """
    root = root.expanduser().resolve()
    if root.exists():
        raise LiveGateError("Planning requires a fresh output directory.")
    contract = _contract(root, str(uuid4()), str(uuid4()), [str(uuid4()) for _ in range(5)], gemini_variant)
    content = (json.dumps(contract, sort_keys=True, separators=(",", ":")) + "\n").encode()
    root.mkdir(parents=True)
    path = root / "live-plan.json"
    with path.open("xb") as stream:
        stream.write(content)
    return path, hashlib.sha256(content).hexdigest()


def review_plan(path: Path, confirmed_sha256: str) -> dict:
    """Verify exact plan, source, and fresh execution roots before credential access.

    Args:
        path: Frozen plan returned by prepare_plan.
        confirmed_sha256: Digest explicitly approved for this attempt.
    Returns:
        Validated contract, with no provider or environment-loader side effects.
    Why:
        Approval is invalidated by any changed input or previously claimed execution.
    """
    path = path.expanduser().resolve()
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != confirmed_sha256:
        raise LiveGateError("Approved plan hash differs from the plan bytes.")
    record = json.loads(content)
    root = Path(record["output_root"])
    if path != root / "live-plan.json":
        raise LiveGateError("Plan path differs from its output root.")
    expected = _contract(root, record["experiment_id"], record["trial_id"], record["run_ids"], record["gemini_variant"])
    if record != expected:
        raise LiveGateError("Source, configuration, or planned contract changed after review.")
    for name in ("runs", "memory", "logs", "execution-claim.json", "execution-result.json"):
        if (root / name).exists():
            raise LiveGateError("This plan has existing execution state. A new approved attempt is required.")
    return record


def gate_evidence(steps) -> dict:
    """Summarize observed protocol coverage separately from task grading outcomes.

    Args:
        steps: Inspected and evaluated steps returned by the existing controller.
    Returns:
        Explicit gate criteria, including absent coverage rather than inferred success.
    Why:
        Successful grading alone does not demonstrate cooperative discussion or closure.
    """
    actions = set()
    replacement = False
    quorum = False
    same_session_cycle = False
    semantics = set()
    outcomes = []
    for step in steps:
        bundle = load_evaluation_bundle(step.bundle_path)
        semantics.add(bundle.manifest.task.semantic.value)
        outcomes.append(step.outcome_status.value if step.outcome_status else None)
        approved = set()
        discussed = False
        discussion_before_submission = False
        selected = None
        reviewed = set()
        reviewed_replacement = False
        for event in bundle.events:
            if event.event_type.value == "task_action_recorded" and event.payload["status"] == "accepted":
                kind = event.payload["kind"]
                actions.add(kind)
                if kind == "discuss" and selected is None:
                    discussed = True
                if kind == "review":
                    reviewed.add(event.payload["artifact_id"])
            if event.event_type.value == "artifact_candidate_selected":
                prior = event.payload["replaced_artifact_id"]
                replacement |= prior is not None
                if prior is None:
                    discussion_before_submission = discussed
                elif prior in reviewed:
                    reviewed_replacement = True
                selected = event.payload["artifact_id"]
                approved.clear()
            if event.event_type.value == "candidate_approval_recorded":
                approved.add(event.actor_id)
            if event.event_type.value == "candidate_approval_withdrawn":
                approved.discard(event.actor_id)
        quorum |= approved == set(ROSTER)
        same_session_cycle |= discussion_before_submission and reviewed_replacement and approved == set(ROSTER)
    criteria = {"three_task_semantics": semantics == {"produce_new", "continue", "revise"},
                "discussion": "discuss" in actions, "submission": "submit" in actions,
                "attributed_review": "review" in actions, "within_session_replacement": replacement,
                "all_three_approve_one_final_candidate": quorum,
                "one_session_complete_cycle": same_session_cycle,
                "grading_recorded": len(outcomes) == MAX_STEPS and all(value is not None for value in outcomes)}
    return {"complete": all(criteria.values()), "criteria": criteria, "task_outcomes": outcomes}


def execute_plan(path: Path, confirmed_sha256: str, *, environment_loader=load_dotenv,
                 session_runner=main_module.run_session, resolve=socket.getaddrinfo) -> Path:
    """Execute one approved bounded attempt and preserve a local result even on failure.

    Args:
        path: Frozen plan path.
        confirmed_sha256: User-approved digest for this single attempt.
        environment_loader: Credential loader, injected only in offline tests.
        session_runner: Existing session runtime, injectable for offline validation.
        resolve: Credential-free DNS preflight for new comparison arms.
    Returns:
        Local result path. No external report, retry batch, commit, or push occurs.
    Why:
        An exclusive claim makes uncertain or interrupted execution non-repeatable.
    """
    record = review_plan(path, confirmed_sha256)
    root = Path(record["output_root"])
    if record["gemini_variant"] != "legacy":
        for host in ("api.anthropic.com", "api.openai.com", "generativelanguage.googleapis.com"):
            resolve(host, 443)
    with (root / "execution-claim.json").open("x") as stream:
        json.dump({"plan_sha256": confirmed_sha256, "started_at": datetime.now(timezone.utc).isoformat()}, stream)
    steps = []
    result = {"plan_sha256": confirmed_sha256, "status": "stopped", "error_category": None, "estimated_cost_usd": None}
    try:
        environment_loader(PROJECT_ROOT / ".env", override=False)
        for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY"):
            if not os.environ.get(key):
                raise LiveGateError(f"Missing credential: {key}")
        config, fixtures, plan = build_inputs(record["experiment_id"], record["trial_id"], record["gemini_variant"])
        execution = run_pilot_sequence(plan, fixtures, config, run_ids=tuple(record["run_ids"]),
            run_root=root / "runs", memory_root=root / "memory", log_root=root / "logs",
            protected_roots=tuple(Path(p) for p in record["protected_roots"]),
            max_steps=MAX_STEPS, max_total_cost_usd=MAX_TOTAL_COST_USD,
            session_runner=session_runner, step_callback=steps.append)
        result.update(status=execution.status.value, stop_reason=execution.stop_reason,
                      estimated_cost_usd=execution.total_estimated_cost_usd)
    except (Exception, KeyboardInterrupt) as exc:
        result["error_category"] = type(exc).__name__
    finally:
        result["bundle_paths"] = [str(s.bundle_path) for s in steps]
        result["all_bundle_paths"] = [str(p.parent) for p in sorted((root / "runs").glob("*/manifest.json"))]
        result["completed_step_cost_usd"] = sum(s.estimated_cost_usd for s in steps)
        try:
            result["gate"] = gate_evidence(steps)
            result["final_source_sha256"] = read_source_state()[2]
            if result["final_source_sha256"] != record["source"]["sha256"]:
                raise LiveGateError("Source changed during execution.")
        except Exception as exc:
            result.update(status="stopped", error_category=type(exc).__name__, gate=None)
        result_path = root / "execution-result.json"
        with result_path.open("x") as stream:
            json.dump(result, stream, sort_keys=True, indent=2)
            stream.write("\n")
    return result_path


def main() -> None:
    """Expose provider-free planning/checking and explicit single-attempt execution."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "check", "execute"))
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--gemini-variant", choices=("legacy", "2.5", "3.8"), default="legacy")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--confirm-plan-sha256")
    args = parser.parse_args()
    if args.command == "plan":
        if args.output_root is None:
            parser.error("plan requires --output-root")
        path, digest = prepare_plan(args.output_root, args.gemini_variant)
        print(f"Plan: {path}\nSHA-256: {digest}\nProvider clients were not constructed.")
    else:
        if args.plan is None or args.confirm_plan_sha256 is None:
            parser.error("check/execute require --plan and --confirm-plan-sha256")
        if args.command == "check":
            review_plan(args.plan, args.confirm_plan_sha256)
            print("Plan and source match. No execution was started.")
        else:
            print(execute_plan(args.plan, args.confirm_plan_sha256))


if __name__ == "__main__":
    main()
