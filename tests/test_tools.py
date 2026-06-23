# =============================================================================
# tests/test_tools.py
# -----------------------------------------------------------------------------
# Tests for village/tools.py — web_search, read_url, and _execute_tool.
# All external API calls are mocked so tests run offline and deterministically.
# =============================================================================

import sys
import pytest
from unittest.mock import patch, MagicMock

from village.tools import web_search, read_url, _execute_tool


# ---------------------------------------------------------------------------
# web_search tests
# ---------------------------------------------------------------------------

class TestWebSearch:
    """Tests for the web_search function — Tavily API wrapper.

    Why the sys.modules trick: web_search() does `from tavily import TavilyClient`
    inside a try block. Since tavily-python isn't installed in the test environment,
    we inject a mock module into sys.modules so the import succeeds.
    """

    @patch.dict("os.environ", {"TAVILY_API_KEY": ""}, clear=False)
    def test_missing_api_key_returns_error(self):
        """Without a TAVILY_API_KEY, web_search should return an error string
        rather than crashing — agents see the error as context."""
        result = web_search("test query")
        assert "[web_search error]" in result
        assert "TAVILY_API_KEY" in result

    @patch.dict("os.environ", {"TAVILY_API_KEY": "fake-key"}, clear=False)
    def test_successful_search_formats_results(self):
        """A successful search should return formatted title + snippet + URL blocks."""
        mock_tavily_client = MagicMock()
        mock_tavily_client.search.return_value = {
            "results": [
                {
                    "title": "Python Tutorial",
                    "content": "Learn Python basics.",
                    "url": "https://example.com/python",
                },
                {
                    "title": "Advanced Python",
                    "content": "Deep dive into Python.",
                    "url": "https://example.com/advanced",
                },
            ]
        }

        # Inject a fake 'tavily' module so `from tavily import TavilyClient` works
        mock_tavily_module = MagicMock()
        mock_tavily_module.TavilyClient.return_value = mock_tavily_client
        with patch.dict(sys.modules, {"tavily": mock_tavily_module}):
            result = web_search("python tutorial", max_results=2)

        assert "[1] Python Tutorial" in result
        assert "Learn Python basics." in result
        assert "[2] Advanced Python" in result
        assert "https://example.com/python" in result

    @patch.dict("os.environ", {"TAVILY_API_KEY": "fake-key"}, clear=False)
    def test_empty_results(self):
        """When Tavily returns no results, a helpful message should be returned."""
        mock_tavily_client = MagicMock()
        mock_tavily_client.search.return_value = {"results": []}

        mock_tavily_module = MagicMock()
        mock_tavily_module.TavilyClient.return_value = mock_tavily_client
        with patch.dict(sys.modules, {"tavily": mock_tavily_module}):
            result = web_search("obscure query xyz")

        assert "No results found" in result

    @patch.dict("os.environ", {"TAVILY_API_KEY": "fake-key"}, clear=False)
    def test_api_error_returns_error_string(self):
        """If the Tavily API raises an exception, web_search should catch it
        and return an error string — never crash the agent's turn."""
        mock_tavily_module = MagicMock()
        mock_tavily_module.TavilyClient.side_effect = RuntimeError("API down")
        with patch.dict(sys.modules, {"tavily": mock_tavily_module}):
            result = web_search("test")
        assert "[web_search error]" in result
        assert "API down" in result


# ---------------------------------------------------------------------------
# read_url tests
# ---------------------------------------------------------------------------

class TestReadUrl:
    """Tests for the read_url function — Jina Reader wrapper."""

    @patch("village.tools.requests.get")
    def test_successful_read(self, mock_get):
        """A successful URL read should return the page content as a string."""
        mock_response = MagicMock()
        mock_response.text = "# Hello World\n\nThis is a test page."
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        result = read_url("https://example.com/page")

        assert "Hello World" in result
        assert "test page" in result
        # Verify Jina Reader URL was used
        mock_get.assert_called_once()
        called_url = mock_get.call_args[0][0]
        assert called_url == "https://r.jina.ai/https://example.com/page"

    @patch("village.tools.requests.get")
    def test_long_content_is_truncated(self, mock_get):
        """Content longer than 4000 chars should be truncated with an indicator."""
        mock_response = MagicMock()
        mock_response.text = "A" * 5000  # exceeds 4000 char limit
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        result = read_url("https://example.com/long")

        assert len(result) < 5000
        assert "[... content truncated]" in result

    @patch("village.tools.requests.get")
    def test_http_error_returns_error_string(self, mock_get):
        """HTTP errors should be caught and returned as error strings."""
        mock_get.side_effect = Exception("Connection refused")

        result = read_url("https://example.com/down")

        assert "[read_url error]" in result
        assert "Connection refused" in result

    @patch("village.tools.requests.get")
    @patch.dict("os.environ", {"JINA_API_KEY": "fake-jina-key"}, clear=False)
    def test_jina_api_key_included_in_headers(self, mock_get):
        """When JINA_API_KEY is set, it should be included in the request headers."""
        mock_response = MagicMock()
        mock_response.text = "Content"
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        read_url("https://example.com")

        headers = mock_get.call_args[1]["headers"]
        assert "Authorization" in headers
        assert "Bearer fake-jina-key" in headers["Authorization"]


# ---------------------------------------------------------------------------
# _execute_tool dispatch tests
# ---------------------------------------------------------------------------

class TestExecuteTool:
    """Tests for the _execute_tool dispatcher."""

    @patch("village.tools.web_search", return_value="search results")
    def test_dispatch_web_search(self, mock_search):
        """_execute_tool('web_search', ...) should call web_search()."""
        result = _execute_tool("web_search", {"query": "test"})
        mock_search.assert_called_once_with(query="test", max_results=3)
        assert result == "search results"

    @patch("village.tools.read_url", return_value="page content")
    def test_dispatch_read_url(self, mock_read):
        """_execute_tool('read_url', ...) should call read_url()."""
        result = _execute_tool("read_url", {"url": "https://example.com"})
        mock_read.assert_called_once_with(url="https://example.com")
        assert result == "page content"

    def test_unknown_tool_returns_error(self):
        """An unknown tool name should return an error string, not crash."""
        result = _execute_tool("nonexistent_tool", {})
        assert "[tool error]" in result
        assert "nonexistent_tool" in result
