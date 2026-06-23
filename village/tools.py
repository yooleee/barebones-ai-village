# =============================================================================
# village/tools.py
# -----------------------------------------------------------------------------
# Responsible for: Providing web search and URL reading capabilities to agents.
# Role in project: Called from the tool-use loop inside each provider's
#                  generate() method when an agent decides to search the web.
#                  This is Phase 2a's minimal tool layer — two functions, no
#                  registry. A proper tool registry is deferred to Phase 2b.
# Assumptions: TAVILY_API_KEY is set in .env for web_search().
#              JINA_API_KEY is optionally set in .env for read_url() (works
#              without it but has lower rate limits).
# Dependencies: tavily-python, requests
# =============================================================================

from __future__ import annotations

import os

import requests


def web_search(query: str, max_results: int = 3) -> str:
    """
    Search the web via Tavily and return formatted results as a string.

    Tavily is a search API purpose-built for LLM agents — it returns clean,
    pre-summarized text snippets rather than raw HTML. This makes the results
    immediately usable in a prompt without any post-processing.

    Args:
        query: The search query string.
        max_results: Maximum number of results to return (default 3).

    Returns:
        A formatted string with title, snippet, and URL for each result.
        If the API key is missing or an error occurs, returns an error message
        string (does not raise — the agent sees the error as context).

    Why:
        Returning a string (not a dict/list) keeps the interface simple for
        the tool-use loop — the result goes directly into the conversation
        as a tool_result message without any serialization step.
    """
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        return "[web_search error] TAVILY_API_KEY not set in environment."

    try:
        # Import here to avoid ImportError when tavily-python is not installed
        # but web_search is disabled in config. This lazy import pattern means
        # the dependency is only required when the feature is actually used.
        from tavily import TavilyClient

        client = TavilyClient(api_key=api_key)
        response = client.search(query=query, max_results=max_results)

        results = response.get("results", [])
        if not results:
            return f"[web_search] No results found for: {query}"

        # Format each result as a compact block the agent can reason about
        formatted = []
        for i, r in enumerate(results, 1):
            title = r.get("title", "No title")
            content = r.get("content", "No snippet available.")
            url = r.get("url", "")
            formatted.append(f"[{i}] {title}\n    {content}\n    URL: {url}")

        return "\n\n".join(formatted)

    except Exception as e:
        return f"[web_search error] {type(e).__name__}: {e}"


def read_url(url: str) -> str:
    """
    Fetch and return the full content of a URL as clean Markdown via Jina Reader.

    Jina Reader is a URL-to-Markdown converter: prepend https://r.jina.ai/ to
    any URL and it returns the page content as clean Markdown text, stripping
    navigation, ads, and boilerplate. No pip install needed — it's a pure
    HTTP GET call.

    Args:
        url: The full URL to read (e.g., "https://example.com/article").

    Returns:
        The page content as a Markdown string, truncated to ~4000 chars to
        avoid overwhelming the agent's context window. Returns an error
        message string on failure (does not raise).

    Why:
        4000 chars is roughly ~1000 tokens — enough for the agent to extract
        key information from an article without consuming a disproportionate
        share of the context window. The full article is available via the URL
        if the agent wants to reference it.
    """
    try:
        # Jina Reader API: prepend r.jina.ai to the URL
        jina_url = f"https://r.jina.ai/{url}"

        headers = {
            "Accept": "text/markdown",
        }
        # Include API key if available (increases rate limits from 20 to 200 RPM)
        jina_key = os.environ.get("JINA_API_KEY")
        if jina_key:
            headers["Authorization"] = f"Bearer {jina_key}"

        response = requests.get(jina_url, headers=headers, timeout=15)
        response.raise_for_status()

        content = response.text

        # Truncate to ~4000 chars to avoid context window bloat.
        # Add an ellipsis marker so the agent knows content was trimmed.
        max_chars = 4000
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n[... content truncated]"

        return content

    except Exception as e:
        return f"[read_url error] {type(e).__name__}: {e}"


# ---------------------------------------------------------------------------
# Tool definitions for each provider's API format
# ---------------------------------------------------------------------------
# These are the JSON schemas that tell each provider what tools the agent has.
# They are defined here (not in agent.py) so tool definitions stay with the
# tool implementations. Each provider needs a slightly different format.

ANTHROPIC_TOOLS = [
    {
        "name": "web_search",
        "description": (
            "Search the web for current information. Use when the discussion "
            "would benefit from up-to-date facts, evidence, or data you don't "
            "have from memory. Returns titles, snippets, and URLs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to look up.",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_url",
        "description": (
            "Read the full content of a web page. Use after web_search when "
            "you need more detail from a specific result. Returns the page "
            "content as clean Markdown text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to read.",
                },
            },
            "required": ["url"],
        },
    },
]

OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web for current information. Use when the discussion "
                "would benefit from up-to-date facts, evidence, or data you don't "
                "have from memory. Returns titles, snippets, and URLs."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query to look up.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_url",
            "description": (
                "Read the full content of a web page. Use after web_search when "
                "you need more detail from a specific result. Returns the page "
                "content as clean Markdown text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The full URL to read.",
                    },
                },
                "required": ["url"],
            },
        },
    },
]


def _execute_tool(tool_name: str, tool_args: dict) -> str:
    """
    Dispatch a tool call to the appropriate function.

    Args:
        tool_name: The name of the tool to call ("web_search" or "read_url").
        tool_args: Dict of arguments to pass to the tool function.

    Returns:
        The tool result as a string.

    Why:
        A single dispatch point keeps the tool-use loop in each provider's
        generate() method clean — it calls _execute_tool() instead of
        duplicating if/elif chains for each tool name.
    """
    if tool_name == "web_search":
        return web_search(query=tool_args.get("query", ""), max_results=tool_args.get("max_results", 3))
    elif tool_name == "read_url":
        return read_url(url=tool_args.get("url", ""))
    else:
        return f"[tool error] Unknown tool: {tool_name}"
