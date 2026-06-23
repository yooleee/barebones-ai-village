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

import sys
from dotenv import load_dotenv  # python-dotenv: loads .env into os.environ

from village.config import load_config
from village.agent import build_agents
from village.cost_controller import CostController
from village.chat_room import ChatRoom
from village.display import show_error, show_info
import village.memory as memory_module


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
    except (FileNotFoundError, KeyError) as e:
        show_error(f"Failed to load config: {e}")
        sys.exit(1)

    # Load structured memory for all agents (personal reflections + shared decisions).
    # Returns {"personal": {name: dict|None, ...}, "shared": dict|None}
    agent_names = list(config.agents.keys())
    memories = memory_module.load_all(agent_names)

    # Build the three provider agent adapters
    thinking_enabled = config.cost_controls.thinking_enabled
    user_input_enabled = config.cost_controls.user_input_enabled
    try:
        web_search_enabled = config.cost_controls.web_search_enabled
        agents = build_agents(config, thinking_enabled, user_input_enabled, web_search_enabled)
    except Exception as e:
        show_error(f"Failed to initialize agents: {e}")
        sys.exit(1)

    # Initialize cost controller with per-agent token caps
    cost_controller = CostController(config=config, agent_names=agent_names)

    # Prompt the user for a starting goal
    print()
    print("Welcome to the AI Village.")
    print("Three agents will collaborate toward your goal.")
    print()
    goal = input("What is the goal for this session? > ").strip()
    if not goal:
        goal = "Have an open-ended discussion about ideas for a Python side project."
        show_info(f"No goal entered — using default: {goal}")

    # Hand off to ChatRoom — this blocks until the session completes
    room = ChatRoom(
        agents=agents,
        cost_controller=cost_controller,
        config=config,
        memories=memories,
    )
    room.run(goal)


if __name__ == "__main__":
    main()
