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
from datetime import datetime, timezone
from uuid import uuid4

from dotenv import load_dotenv  # python-dotenv: loads .env into os.environ

from experiment.recorder import RecorderError, RunBundleRecorder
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
    ShutdownStage,
    ShutdownStageResult,
    ShutdownStageStatus,
    TaskContract,
    TaskSemantic,
    TerminationReason,
)
from village.agent import build_agents, get_prompt_template_hash
from village.chat_room import ChatRoom
from village.config import AgentConfig, Config, ConfigError, load_config
from village.cost_controller import CostController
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
    rates = {
        "anthropic": (
            config.pricing.claude_haiku_input,
            config.pricing.claude_haiku_output,
        ),
        "openai": (
            config.pricing.gpt4o_mini_input,
            config.pricing.gpt4o_mini_output,
        ),
        "google": (
            config.pricing.gemini_flash_input,
            config.pricing.gemini_flash_output,
        ),
    }
    unique: dict[tuple[str, str], ModelPrice] = {}
    for agent_config in active_configs:
        input_rate, output_rate = rates[agent_config.provider]
        key = (agent_config.provider, agent_config.model)
        unique[key] = ModelPrice(
            provider=agent_config.provider,
            model_id=agent_config.model,
            input_usd_per_million=input_rate,
            output_usd_per_million=output_rate,
        )
    return list(unique.values())


def _build_run_manifest(config: Config, goal: str) -> RunManifest:
    """Build the initial run manifest entirely before provider construction.

    Args:
        config: Validated application and experiment configuration.
        goal: Exact interactive task prompt for this run.

    Returns:
        A valid running RunManifest with fresh run, task-instance, and trial IDs.

    Why:
        Constructing identity and provenance before clients exist makes recorder
        creation a genuine precondition for every possible paid provider call.
    """
    active_configs = [agent for agent in config.agents.values() if agent.enabled]
    now = _utc_now()
    controls = config.cost_controls
    experiment = config.experiment
    return RunManifest(
        run_id=str(uuid4()),
        created_at=now,
        identity=ExperimentalIdentity(
            experiment_id=experiment.experiment_id,
            task_definition_id=experiment.task_definition_id,
            task_instance_id=str(uuid4()),
            condition_id=experiment.condition_id,
            trial_id=str(uuid4()),
        ),
        task=TaskContract(
            prompt=goal,
            semantic=TaskSemantic(experiment.task_semantic),
            prior_references=list(experiment.prior_references),
        ),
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
            generation_settings={
                agent.name: {
                    "max_output_tokens": 1024,
                    "temperature": "provider_default",
                }
                for agent in active_configs
            },
            tools=(
                ["web_search", "read_url"]
                if controls.web_search_enabled
                else []
            ),
            context_token_limit=None,
            per_agent_token_cap=controls.per_agent_token_cap,
            max_rounds=controls.max_turns_per_session,
            max_cost_usd=None,
        ),
        memory=MemoryCondition(
            policy_name=experiment.memory_policy_name,
            policy_version=experiment.memory_policy_version,
            parameters={"history_window": controls.memory_history_window},
            requested_sources=memory_module.memory_source_paths(
                [agent.name for agent in active_configs]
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
    )


def _finalize_startup_failure(recorder: RunBundleRecorder, error: Exception) -> None:
    """Record provider-construction failure without attempting conversation.

    Args:
        recorder: Active recorder created before provider construction.
        error: Exception raised while constructing the configured adapters.

    Returns:
        None.

    Why:
        A created bundle should not remain ambiguously running when startup exits
        through a known provider initialization failure.
    """
    finished_at = _utc_now()
    recorder.record_event(
        EventType.RUN_FINISHED,
        {
            "termination_reason": TerminationReason.PROVIDER_FAILURE.value,
            "exception_category": type(error).__name__,
            "safe_message": str(error)[:500],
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
            termination_reason=TerminationReason.PROVIDER_FAILURE,
            requested_shutdown_stages=initial.requested_shutdown_stages,
            shutdown_stages=[
                ShutdownStageResult(
                    stage=stage,
                    status=ShutdownStageStatus.SKIPPED,
                    reason="Run ended before shutdown because provider setup failed.",
                )
                for stage in initial.requested_shutdown_stages
            ],
            error_summary=f"{type(error).__name__}: {str(error)[:500]}",
        )
    )


def main() -> None:
    """
    Load configuration, initialize all components, and start the village session.

    Args:
        None. Goal is collected interactively from stdin.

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
    goal = input("What is the goal for this session? > ").strip()
    if not goal:
        goal = "Have an open-ended discussion about ideas for a Python side project."
        show_info(f"No goal entered — using default: {goal}")

    agent_names = [agent.name for agent in active_configs]
    cost_controller = CostController(config=config, agent_names=agent_names)
    manifest = _build_run_manifest(config, goal)
    try:
        recorder = RunBundleRecorder(config.experiment.run_root, manifest)
    except RecorderError as e:
        show_error(f"Failed to initialize experiment recorder: {e}")
        sys.exit(1)

    # Memory reads and any legacy migration are recorded before provider clients
    # exist, so an observation failure cannot be followed by a paid call.
    try:
        memories = memory_module.load_all(agent_names, recorder=recorder)
    except RecorderError as e:
        show_error(f"Failed to record startup memory: {e}")
        sys.exit(1)

    # Provider clients are constructed only after the durable bundle exists.
    try:
        agents = build_agents(
            config,
            recorder=recorder,
            cost_estimator=cost_controller.estimate_cost,
            usage_recorder=cost_controller.record,
        )
    except Exception as e:
        try:
            _finalize_startup_failure(recorder, e)
        except RecorderError as recorder_error:
            show_error(f"Failed to record agent initialization error: {recorder_error}")
        show_error(f"Failed to initialize agents: {e}")
        sys.exit(1)

    # Hand off to ChatRoom — this blocks until the session completes
    room = ChatRoom(
        agents=agents,
        cost_controller=cost_controller,
        config=config,
        memories=memories,
        recorder=recorder,
    )
    room.run(goal)


if __name__ == "__main__":
    main()
