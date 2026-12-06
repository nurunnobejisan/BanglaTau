"""Pluggable agent adapters for external runtimes, MCP, and OpenAI-HTTP endpoints."""

from __future__ import annotations

from banglatau.adapters.base import AgentAdapter
from banglatau.adapters.litellm_adapter import LiteLLMAdapter
from banglatau.adapters.mcp_adapter import MCPAgentAdapter, MCPStdioClient
from banglatau.adapters.openai_http import OpenAIHTTPAdapter, OpenAIHTTPChatModel

__all__ = [
    "AgentAdapter",
    "LiteLLMAdapter",
    "MCPAgentAdapter",
    "MCPStdioClient",
    "OpenAIHTTPAdapter",
    "OpenAIHTTPChatModel",
]
