# =============================================================================
# main.py
# -----------------------------------------------------------------------------
# Responsible for: Entry point — loading config, initializing all components,
#                  prompting the user for a goal, and starting the session.
# Role in project: The only file that imports from all village modules. Wires
#                  everything together and hands off to ChatRoom.run().
# Assumptions: .env file exists in the project root with API keys.
#              config.yaml exists in the project root.
# =============================================================================

import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from typing import Mapping
from uuid import uuid4

from dotenv import load_dotenv  # python-dotenv: loads .env into os.environ

from experiment.protocol import (
    ProtocolValidationError,
    RunPlan,
    canonical_json_sha256,
)
from experiment.recorder import RecorderError, RunBundleRecorder, content_sha256
from experiment.readable import export_readable_transcript
from experiment.schema import (
    AgentSpec,
    CodeState,
    EventType,
    ExecutionConfig,
    ExperimentalIdentity,
    LifecycleSummary,
    MemoryCondition,
    ModelPrice,
    PricingSnapshot,
    RunManifest,
    RunState,
    SchemaValidationError,
    ShutdownStage,
    ShutdownStageResult,
    ShutdownStageStatus,
    TaskContract,
    TaskSemantic,
    TerminationReason,
    render_task_context,
    task_context_sha256,
)
from village.agent import Agent, build_agents, get_prompt_template_hash
from village.chat_room import ChatRoom, SessionState
from village.config import AgentConfig, Config, ConfigError, load_config
from village.cost_controller import CostController, UsageReport
from village.display import show_error, show_info
import village.memory as memory_module


REQUESTED_SHUTDOWN_STAGES = [
    ShutdownStage.PERSONAL_SUMMARY,
    ShutdownStage.DECISION_EXTRACTION,
    ShutdownStage.CONSENSUS_MERGE,
    ShutdownStage.PERSONAL_MEMORY_WRITE,
    ShutdownStage.SHARED_MEMORY_WRITE,
]


def _utc_now() -> str:
    """Return a timezone-aware ISO 8601 UTC timestamp for run records."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _read_code_state() -> CodeState:
    """Inspect the local Git revision without failing startup outside Git.

    Returns:
        Conservative CodeState. An unavailable status is treated as dirty because
        reproducibility has not been established.

    Why:
        A commit alone does not identify the code used when local changes exist.
        Recording both facts keeps that limitation visible in every manifest.
    """
    try:
        commit_result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        status_result = subprocess.run(
            ["git", "status", "--porcelain"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return CodeState(
            git_commit=None,
            dirty_worktree=True,
            source_state_hash=None,
        )
    return CodeState(
        git_commit=commit_result.stdout.strip(),
        dirty_worktree=bool(status_result.stdout.strip()),
        source_state_hash=None,
    )


def _model_prices(
    config: Config, active_configs: list[AgentConfig]
) -> list[ModelPrice]:
    """Build one deduplicated price record for each active provider model.

    Args:
        config: Validated top-level runtime configuration.
        active_configs: Enabled AgentConfig values in turn order.

    Returns:
        ModelPrice records derived from the same fields as CostController.

    Why:
        The manifest needs exact model rates for later recomputation, including
        configurations where multiple agents use the same provider model.
    """
    unique: dict[tuple[str, str], ModelPrice] = {}
    for agent_config in active_configs:
        input_rate, output_rate = config.pricing.rates_for(agent_config)
        key = (agent_config.provider, agent_config.model)
        unique[key] = ModelPrice(
            provider=agent_config.provider,
            model_id=agent_config.model,
            input_usd_per_million=input_rate,
            output_usd_per_million=output_rate,
        )
    return list(unique.values())


def _generation_settings(
    config: Config,
    active_configs: list[AgentConfig],
) -> dict[str, dict[str, bool | int | str]]:
    """Return model-call and prompt-mode settings that affect agent output."""
    settings = {
        agent.name: {
            "max_output_tokens": 1024,
            "temperature": "provider_default",
            "thinking_enabled": config.cost_controls.thinking_enabled,
            "user_input_enabled": config.cost_controls.user_input_enabled,
        }
        for agent in active_configs
    }

    for agent in active_configs:
        if agent.provider == "anthropic":
            settings[agent.name]["max_output_tokens"] = agent.anthropic_max_output_tokens
            if agent.anthropic_thinking_budget is not None:
                settings[agent.name]["anthropic_thinking_budget"] = agent.anthropic_thinking_budget
                settings[agent.name]["anthropic_thinking_type"] = "enabled"
        if agent.model == "gpt-5.6-luna":
            settings[agent.name].update(
                max_output_tokens=agent.openai_max_completion_tokens,
                max_completion_tokens=agent.openai_max_completion_tokens,
                reasoning_effort=agent.openai_reasoning_effort,
            )
        if agent.gemini_request_profile != "legacy":
            settings[agent.name].update(
                max_output_tokens=agent.gemini_max_output_tokens,
                gemini_request_profile=agent.gemini_request_profile,
            )
            if agent.gemini_thinking_budget is not None:
                settings[agent.name]["gemini_thinking_budget"] = agent.gemini_thinking_budget
            else:
                settings[agent.name]["gemini_thinking_level"] = agent.gemini_thinking_level
    return settings


def _enabled_tools(config: Config) -> list[str]:
    """Return the ordered tool names exposed by the current runtime config."""
    return (
        ["web_search", "read_url"]
        if config.cost_controls.web_search_enabled
        else []
    )


def _validate_run_plan_against_config(config: Config, run_plan: RunPlan) -> None:
    """Require a planned run to match every Unit 2 runtime control it can express.

    Args:
        config: Loaded configuration that will construct the actual runtime.
        run_plan: Validated Phase 3 plan requesting preassigned identities.

    Returns:
        None when task, roster, prompt, tools, generation, and memory controls agree.

    Why:
        A plan must not lend its identity to a materially different execution.
        Purpose-aware budget enforcement remains Unit 5, so this check covers only
        controls already implemented by the current runtime.
    """
    active = [agent for agent in config.agents.values() if agent.enabled]
    condition = run_plan.condition
    experiment = config.experiment
    checks = {
        "task_definition_id": (
            run_plan.task_definition.task_definition_id,
            experiment.task_definition_id,
        ),
        "task_definition_version": (
            run_plan.task_definition.version,
            experiment.task_definition_version,
        ),
        "condition_id": (condition.condition_id, experiment.condition_id),
        "task_semantic": (
            run_plan.task_instance.semantic.value,
            experiment.task_semantic,
        ),
        "prior_references": (
            tuple(run_plan.task_instance.prior_artifact_references),
            tuple(experiment.prior_references),
        ),
        "agent_ids": (condition.agent_ids, tuple(agent.name for agent in active)),
        "model_ids": (
            dict(condition.model_ids),
            {agent.name: agent.model for agent in active},
        ),
        "persona_hashes": (
            dict(condition.persona_hashes),
            {agent.name: content_sha256(agent.persona) for agent in active},
        ),
        "prompt_template_version": (
            condition.prompt_template_version,
            experiment.prompt_template_version,
        ),
        "prompt_template_hash": (
            condition.prompt_template_hash,
            get_prompt_template_hash(),
        ),
        "generation_settings": (
            condition.to_dict()["generation_settings"],
            _generation_settings(config, active),
        ),
        "tools": (condition.tools, tuple(_enabled_tools(config))),
        "memory_policy_name": (
            condition.memory_policy_name,
            experiment.memory_policy_name,
        ),
        "memory_policy_version": (
            condition.memory_policy_version,
            experiment.memory_policy_version,
        ),
        "memory_parameters": (
            condition.to_dict()["memory_parameters"],
            {"history_window": config.cost_controls.memory_history_window},
        ),
    }
    if experiment.experiment_id is not None:
        checks["experiment_id"] = (
            run_plan.experiment_id,
            experiment.experiment_id,
        )
    for field_name, (planned, configured) in checks.items():
        if planned != configured:
            raise ProtocolValidationError(
                f"Run plan {field_name} does not match the active configuration."
            )


def _build_run_manifest(
    config: Config,
    goal: str,
    *,
    run_plan: RunPlan | None = None,
    resolved_prior_artifacts: Mapping[str, str] | None = None,
    memory_root: str | Path | None = None,
) -> RunManifest:
    """Build the initial run manifest entirely before provider construction.

    Args:
        config: Validated application and experiment configuration.
        goal: Exact interactive task prompt for this run.
        run_plan: Optional resolved plan carrying controlled run identities.
        resolved_prior_artifacts: Exact prior text keyed by logical reference.
        memory_root: Optional root used to declare requested memory sources.

    Returns:
        A valid running RunManifest with fresh interactive identities or the exact
        identities declared by a resolved run plan.

    Why:
        Constructing identity and provenance before clients exist makes recorder
        creation a genuine precondition for every possible paid provider call.
    """
    active_configs = [agent for agent in config.agents.values() if agent.enabled]
    now = _utc_now()
    controls = config.cost_controls
    experiment = config.experiment
    if run_plan is not None:
        _validate_run_plan_against_config(config, run_plan)
        if goal != run_plan.task_instance.prompt:
            raise ProtocolValidationError(
                "Run plan task prompt does not match the requested goal."
            )
        run_id = run_plan.run_id
        identity = ExperimentalIdentity(
            experiment_id=run_plan.experiment_id,
            task_definition_id=run_plan.task_definition.task_definition_id,
            task_instance_id=run_plan.task_instance.task_instance_id,
            condition_id=run_plan.condition.condition_id,
            trial_id=run_plan.trial_id,
            task_definition_version=run_plan.task_definition.version,
            sequence_id=run_plan.task_instance.sequence_id,
            sequence_position=run_plan.task_instance.sequence_position,
        )
        semantic = run_plan.task_instance.semantic
        prior_references = list(run_plan.task_instance.prior_artifact_references)
        primary_artifact_role = run_plan.task_definition.primary_artifact_role
        expected_artifact_roles = list(
            run_plan.task_instance.expected_artifact_roles
        )
        artifact_media_type = run_plan.task_definition.artifact_media_type
        artifact_serialization_version = (
            run_plan.task_definition.artifact_serialization_version
        )
        task_inputs = run_plan.task_instance.to_dict()["inputs"]
        prior_artifact_bindings = list(run_plan.prior_artifact_bindings)
        run_plan_hash = canonical_json_sha256(run_plan)
    else:
        run_id = str(uuid4())
        identity = ExperimentalIdentity(
            experiment_id=experiment.experiment_id,
            task_definition_id=experiment.task_definition_id,
            task_instance_id=str(uuid4()),
            condition_id=experiment.condition_id,
            trial_id=str(uuid4()),
            task_definition_version=experiment.task_definition_version,
        )
        semantic = TaskSemantic(experiment.task_semantic)
        prior_references = list(experiment.prior_references)
        primary_artifact_role = None
        expected_artifact_roles = []
        artifact_media_type = None
        artifact_serialization_version = None
        task_inputs = None
        prior_artifact_bindings = None
        run_plan_hash = None

    resolved = dict(resolved_prior_artifacts or {})
    task = TaskContract(
        prompt=goal,
        semantic=semantic,
        context_format="conversation-v1" if run_plan is None else None,
        prior_references=prior_references,
        primary_artifact_role=primary_artifact_role,
        expected_artifact_roles=expected_artifact_roles,
        artifact_media_type=artifact_media_type,
        artifact_serialization_version=artifact_serialization_version,
        inputs=task_inputs,
        prior_artifact_bindings=prior_artifact_bindings,
        prior_reference_hashes={
            reference: task_context_sha256(content)
            for reference, content in resolved.items()
        },
    )
    rendered_context = render_task_context(identity, task, resolved)
    task = replace(
        task,
        resolved_prior_artifacts=resolved,
        context_hash=task_context_sha256(rendered_context),
    )
    return RunManifest(
        schema_version="1.9.0",
        run_id=run_id,
        created_at=now,
        identity=identity,
        task=task,
        execution=ExecutionConfig(
            run_mode="collaborative",
            agents=[
                AgentSpec(
                    agent_id=agent.name,
                    provider=agent.provider,
                    model_id=agent.model,
                    persona_text=agent.persona,
                )
                for agent in active_configs
            ],
            prompt_template_version=experiment.prompt_template_version,
            prompt_template_hash=get_prompt_template_hash(),
            generation_settings=_generation_settings(config, active_configs),
            tools=_enabled_tools(config),
            context_token_limit=None,
            per_agent_token_cap=controls.per_agent_token_cap,
            memory_token_budgets=(
                dict(controls.memory_token_budgets)
                if run_plan is None and controls.memory_token_budgets is not None else None
            ),
            max_rounds=controls.max_turns_per_session,
            max_cost_usd=None,
            budget_plan=(
                run_plan.condition.budget.to_dict()
                if run_plan is not None
                else None
            ),
        ),
        memory=MemoryCondition(
            evidence_version="1.1",
            policy_name=experiment.memory_policy_name,
            policy_version=experiment.memory_policy_version,
            parameters={"history_window": controls.memory_history_window},
            requested_sources=memory_module.resolve_memory_policy(
                experiment.memory_policy_name, experiment.memory_policy_version,
            ).requested_sources(
                [agent.name for agent in active_configs],
                memory_root=memory_root,
            ),
        ),
        pricing=PricingSnapshot(
            prices=_model_prices(config, active_configs),
            verification_date=experiment.pricing_verification_date,
            source_version=None,
            limitations=["Application estimate, not a provider invoice."],
        ),
        code_state=_read_code_state(),
        lifecycle=LifecycleSummary(
            state=RunState.RUNNING,
            started_at=now,
            finished_at=None,
            completed_rounds=0,
            final_goal=goal,
            termination_reason=None,
            requested_shutdown_stages=list(REQUESTED_SHUTDOWN_STAGES),
            shutdown_stages=[],
        ),
        run_plan_hash=run_plan_hash,
    )


def _memory_startup_message(error: Exception) -> str:
    """Describe a memory startup failure without exposing source contents.

    Args:
        error: Exception raised during memory loading or validation.
    Returns:
        Generic failure text plus a safe source diagnostic when available.
    Why:
        Operators need file locations, but arbitrary exception text may contain memory.
    """
    message = "Memory startup validation or loading failed."
    if isinstance(error, memory_module.MemorySourceError):
        message += f" {error}"
    return message


def _finalize_startup_failure(
    recorder: RunBundleRecorder, error: Exception, *,
    stage: str = "provider", termination_reason: TerminationReason = TerminationReason.PROVIDER_FAILURE,
) -> None:
    """Record classified startup failure without attempting conversation or shutdown.

    Args:
        recorder: Active recorder created before provider construction.
        error: Startup exception, with bounded messages for memory errors.
        stage: Memory or provider setup, recorded separately from runtime termination.
        termination_reason: Honest classification for the failed startup stage.

    Returns:
        None.

    Why:
        A created bundle should not remain ambiguously running when startup exits
        through a known memory or provider initialization failure.
    """
    message = _memory_startup_message(error) if stage == "memory" else str(error)[:500]
    if stage == "memory":
        for shutdown_stage in recorder.manifest.lifecycle.requested_shutdown_stages:
            recorder.record_event(
                EventType.SHUTDOWN_STAGE,
                {"stage": shutdown_stage.value, "status": ShutdownStageStatus.SKIPPED.value,
                 "reason": "Memory startup failed before shutdown.",
                 "related_model_operation_ids": []},
            )
    finished_at = _utc_now()
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": termination_reason.value,
            "exception_category": type(error).__name__,
            "safe_message": message,
            "failure_stage": stage,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "estimated_cost_usd": 0.0,
            "completed_rounds": 0,
        },
        timestamp=finished_at,
    )
    initial = recorder.manifest.lifecycle
    recorder.finalize(
        LifecycleSummary(
            state=RunState.FINISHED,
            started_at=initial.started_at,
            finished_at=finished_at,
            completed_rounds=0,
            final_goal=initial.final_goal,
            termination_reason=termination_reason,
            requested_shutdown_stages=initial.requested_shutdown_stages,
            shutdown_stages=[
                ShutdownStageResult(
                    stage=shutdown_stage,
                    status=ShutdownStageStatus.SKIPPED,
                    reason=f"Run ended before shutdown because {stage} setup failed.",
                )
                for shutdown_stage in initial.requested_shutdown_stages
            ],
            error_summary=f"{type(error).__name__}: {message}",
        )
    )


class SessionStartupError(RuntimeError):
    """Report a controlled pre-conversation failure to programmatic callers.

    Why:
        The interactive wrapper converts this failure to a friendly process exit,
        while pilot orchestration can catch it and retain control of the process.
    """


@dataclass(frozen=True)
class SessionRunResult:
    """Return completed runtime state, bundle location, and final usage.

    Why:
        These are the minimum outputs a later pilot controller needs to inspect a
        run without rediscovering paths or reconstructing runtime accounting.
    """

    state: SessionState
    bundle_path: Path
    usage: UsageReport


AgentBuilder = Callable[..., list[Agent]]


def _save_readable_companion(bundle_path: Path, log_root: str | Path | None) -> None:
    """Export derived HTML after recording without changing runtime success or errors.

    Args:
        bundle_path: The durable bundle, possibly incomplete after an interruption.
        log_root: Caller-owned log root or None for the ordinary logs directory.

    Returns:
        None. Reports the output path or a bounded warning to the operator.

    Why:
        A convenience export must never hide the original session exception or
        rewrite its termination. The same bundle can be exported again offline.
    """
    try:
        output = export_readable_transcript(bundle_path, Path(log_root or "logs") / "readable")
        show_info(f"Readable transcript saved to {output}")
    except Exception as exc:
        show_error(
            f"Readable transcript export failed ({type(exc).__name__}). "
            "Session records are unchanged. Retry with scripts/export_readable_transcript.py."
        )


def run_session(
    config: Config,
    goal: str,
    *,
    run_plan: RunPlan | None = None,
    resolved_prior_artifacts: Mapping[str, str] | None = None,
    memory_root: str | Path | None = None,
    log_root: str | Path | None = None,
    agent_builder: AgentBuilder | None = None,
) -> SessionRunResult:
    """Execute one configured session without loading files or exiting the process.

    Args:
        config: Fully validated in-memory runtime configuration.
        goal: Exact task prompt for this session.
        run_plan: Optional Phase 3 plan carrying preassigned identities.
        resolved_prior_artifacts: Exact prior text keyed by logical reference.
        memory_root: Optional isolated root for every memory read and write.
        log_root: Optional isolated root for JSONL logs and readable companions.
        agent_builder: Optional constructor seam for deterministic offline tests.

    Returns:
        Final session state, run-bundle path, and reconciled usage report.

    Why:
        Pilot orchestration needs explicit paths and ordinary exceptions. Keeping
        YAML loading, terminal prompting, and ``sys.exit`` in ``main`` preserves
        the interactive interface while making controlled execution composable.
    """
    try:
        context_type = memory_module.resolve_memory_policy(
            config.experiment.memory_policy_name, config.experiment.memory_policy_version,
        )
    except memory_module.MemoryContextError as exc:
        raise SessionStartupError("Unsupported memory policy configuration.") from exc
    active_configs = [agent for agent in config.agents.values() if agent.enabled]
    agent_names = [agent.name for agent in active_configs]
    cost_controller = CostController(
        config=config,
        agent_names=agent_names,
        budget_plan=(run_plan.condition.budget if run_plan is not None else None),
    )
    manifest_kwargs = {}
    if run_plan is not None or resolved_prior_artifacts is not None:
        manifest_kwargs["run_plan"] = run_plan
        manifest_kwargs["resolved_prior_artifacts"] = resolved_prior_artifacts
    if memory_root is not None:
        manifest_kwargs["memory_root"] = memory_root
    manifest = _build_run_manifest(config, goal, **manifest_kwargs)
    try:
        recorder = RunBundleRecorder(config.experiment.run_root, manifest)
    except RecorderError as exc:
        raise SessionStartupError(
            f"Failed to initialize experiment recorder: {exc}"
        ) from exc

    try:
        try:
            memory_context = context_type.load(
                agent_names, window=config.cost_controls.memory_history_window,
                memory_root=memory_root, allow_migration=run_plan is None, recorder=recorder,
            )
        except RecorderError as exc:
            raise SessionStartupError(f"Failed to record startup memory: {exc}") from exc
        except Exception as exc:
            try:
                _finalize_startup_failure(
                    recorder, exc, stage="memory", termination_reason=TerminationReason.RUNTIME_ERROR,
                )
            except RecorderError as recorder_error:
                raise SessionStartupError("Failed to record memory startup failure.") from recorder_error
            raise SessionStartupError(_memory_startup_message(exc)) from exc

        builder = agent_builder or build_agents
        try:
            builder_kwargs = {
                "recorder": recorder,
                "cost_estimator": cost_controller.estimate_cost,
                "usage_recorder": cost_controller.record,
                "tool_budget_gate": cost_controller.tool_budget_remaining,
                "tool_usage_recorder": cost_controller.record_tool,
                "model_budget_gate": cost_controller.budget_remaining,
                "context_budget_gate": cost_controller.context_within_budget,
            }
            if memory_root is not None:
                builder_kwargs["memory_root"] = memory_root
            agents = builder(config, **builder_kwargs)
        except Exception as exc:
            try:
                _finalize_startup_failure(recorder, exc)
            except RecorderError as recorder_error:
                raise SessionStartupError(
                    "Failed to record agent initialization error: "
                    f"{recorder_error}"
                ) from recorder_error
            raise SessionStartupError(f"Failed to initialize agents: {exc}") from exc

        room_kwargs = {
            "agents": agents,
            "cost_controller": cost_controller,
            "config": config,
            "memory_context": memory_context,
            "recorder": recorder,
        }
        if memory_root is not None:
            room_kwargs["memory_root"] = memory_root
        if log_root is not None:
            room_kwargs["log_root"] = log_root
        room = ChatRoom(**room_kwargs)
        state = room.run(goal)
        return SessionRunResult(
            state=state,
            bundle_path=recorder.bundle_path,
            usage=cost_controller.get_report(),
        )
    finally:
        _save_readable_companion(recorder.bundle_path, log_root)



def read_session_goal() -> str | None:
    """Collect and confirm a multiline goal from terminal input.

    Returns:
        The complete goal, preserving line breaks, or None when cancelled.

    Why:
        Pasted newlines must not start paid work or leave prompt fragments for
        the shell. A separate submit command and preview make the launch explicit.
    """
    print("Paste or type your goal. Blank lines are allowed.")
    print("Enter /submit on its own line to review, or /cancel to cancel.")
    lines: list[str] = []
    try:
        while True:
            line = input("> ")
            if line == "/cancel":
                return None
            if line != "/submit":
                lines.append(line)
                continue
            goal = "\n".join(lines)
            if not goal.strip():
                print("The goal is empty. Enter a goal before submitting.")
                lines.clear()
                continue
            print("\n--- Complete session goal ---")
            print(goal)
            print("--- End of session goal ---\n")
            if input("Start session with this goal? Type yes to start: ").strip().lower() == "yes":
                return goal
            return None
    except (EOFError, KeyboardInterrupt):
        return None


def main(
    *,
    run_plan: RunPlan | None = None,
    resolved_prior_artifacts: Mapping[str, str] | None = None,
) -> None:
    """
    Load configuration, initialize all components, and start the village session.

    Args:
        run_plan: Optional validated Phase 3 plan for a controlled execution.
        resolved_prior_artifacts: Exact prior text keyed by declared reference.

    Returns:
        None.

    Why:
        Keeping main() as a thin wiring function makes each component independently
        testable — tests can import and construct components directly without going
        through this entry point.
    """
    # Load API keys from .env into environment variables BEFORE any Agent is constructed.
    # load_dotenv() is a no-op if .env doesn't exist, so it won't crash in CI environments
    # where keys are injected differently.
    load_dotenv()

    # Load and validate all config from config.yaml
    try:
        config = load_config("config.yaml")
    except (FileNotFoundError, ConfigError) as e:
        show_error(f"Failed to load config: {e}")
        sys.exit(1)

    # Prompt the user for a starting goal
    active_configs = [agent for agent in config.agents.values() if agent.enabled]
    print()
    print("Welcome to the AI Village.")
    if len(active_configs) == 1:
        print("One agent will work toward your goal.")
    else:
        print(f"{len(active_configs)} agents will collaborate toward your goal.")
    print()
    if run_plan is None:
        goal = read_session_goal()
        if goal is None:
            show_info("Session cancelled. No provider calls were made.")
            return
    else:
        goal = run_plan.task_instance.prompt

    try:
        run_session(
            config,
            goal,
            run_plan=run_plan,
            resolved_prior_artifacts=resolved_prior_artifacts,
        )
    except (ProtocolValidationError, SchemaValidationError) as e:
        show_error(f"Failed to resolve task context: {e}")
        sys.exit(1)
    except SessionStartupError as e:
        show_error(str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
