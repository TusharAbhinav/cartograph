from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    RateLimitEvent,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    create_sdk_mcp_server,
    query,
    tool,
)

from src.cartograph.agent.budget import (
    UsageLimitReached,
    is_usage_limit_error,
    parse_reset_time,
)
from src.cartograph.agent.groundedness import GroundednessResult, check_groundedness
from src.cartograph.agent.steps import EventCallback, StepTracker
from src.cartograph.agent.tools import CodeTools, tool_specs
from src.cartograph.config import settings
from src.cartograph.models import Answer, Citation
from src.cartograph.prompts import (
    CHAT_SYSTEM_PROMPT,
    FINAL_ANSWER_TOOL,
    WIKI_SYSTEM_PROMPT,
)
from src.cartograph.prompts import repair_prompt as build_repair_prompt

SERVER_NAME = "cartograph"

# Built-in SDK tools left available alongside our 5 custom ones — read-only,
# for the things our index doesn't cover (non-code files, docs, the web).
# No Bash/Write/Edit: cartograph investigates, it doesn't execute or modify.
BUILTIN_TOOLS = ["Read", "Grep", "Glob", "WebFetch", "WebSearch"]


class AgentRunner:
    # Wraps the Claude Agent SDK: registers the CodeTools, detects
    # subscription usage-limit conditions, and returns a grounded Answer.

    def __init__(
        self,
        tools: CodeTools,
        valid_files: set[str],
        file_line_counts: dict[str, int],
        known_symbols: set[str],
        repo_path: str = ".",
    ):
        self.tools = tools
        self.valid_files = valid_files
        self.file_line_counts = file_line_counts
        self.known_symbols = known_symbols
        # Scopes the SDK's built-in file tools (see cwd in _investigate) —
        # without it they resolve against the server's own working directory.
        self.repo_path = str(Path(repo_path).resolve())

    def _dispatch(self, tool_name: str, args: dict) -> dict:
        tool_map = {
            "search_semantic": self.tools.search_semantic,
            "find_definition": self.tools.find_definition,
            "find_references": self.tools.find_references,
            "read_chunk": self.tools.read_chunk,
            "list_structure": self.tools.list_structure,
        }
        if tool_name not in tool_map:
            raise ValueError(f"Unknown tool: {tool_name}")
        return tool_map[tool_name](**args)

    def _navigation_mcp_tools(self):
        # A factory function per tool avoids the late-binding closure bug
        # you'd get defining these handlers directly inside the loop below.
        def make_handler(name: str):
            async def handler(args: dict) -> dict:
                result = self._dispatch(name, args)
                return {"content": [{"type": "text", "text": json.dumps(result)}]}
            return handler

        mcp_tools = []
        for spec in tool_specs():
            handler = make_handler(spec["name"])
            # tool(...) is a decorator factory: it returns a decorator, and
            # calling that decorator with `handler` wraps it into an SdkMcpTool.
            as_mcp_tool = tool(spec["name"], spec["description"], spec["input_schema"])
            mcp_tools.append(as_mcp_tool(handler))
        return mcp_tools

    def _submit_answer_mcp_tool(self, final_answer: dict):
        # The model's terminal action — its args ARE the structured answer.
        async def handler(args: dict) -> dict:
            final_answer.update(args)
            return {"content": [{"type": "text", "text": "Answer recorded."}]}
        return tool(FINAL_ANSWER_TOOL["name"], FINAL_ANSWER_TOOL["description"],
                     FINAL_ANSWER_TOOL["input_schema"])(handler)

    def _check(self, final_answer: dict) -> GroundednessResult:
        citations = [Citation(**c) for c in final_answer.get("citations", [])]
        referenced_symbols = final_answer.get("referenced_symbols", [])
        # Default True (not False) if the model omits it — a chit-chat
        # exemption must be something the model explicitly claims, not
        # something a missing field silently grants to a real code answer.
        needs_citations = final_answer.get("needs_citations", True)
        return check_groundedness(
            citations, referenced_symbols,
            self.valid_files, self.file_line_counts, self.known_symbols,
            needs_citations=needs_citations,
            cited_text=self._cited_text(citations),
        )

    def _cited_text(self, citations: list[Citation]) -> str:
        # Whole files, not just cited ranges: a symbol declared elsewhere in
        # the same file shouldn't be flagged invented for citing the reference.
        root = Path(self.repo_path)
        parts = []
        for path in {c.file_path for c in citations}:
            candidate = root / path
            try:
                parts.append(candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
        return "\n".join(parts)

    async def _investigate(self, prompt: str, tracker: StepTracker,
                           system_prompt: str = CHAT_SYSTEM_PROMPT) -> dict:
        # One query() run: register tools as an in-process MCP server, stream
        # the conversation, return whatever submit_answer was called with.
        # Resource limits (max_turns/max_budget_usd) are the SDK's own job.
        final_answer: dict = {}
        mcp_tools = self._navigation_mcp_tools() + [self._submit_answer_mcp_tool(final_answer)]
        server = create_sdk_mcp_server(SERVER_NAME, tools=mcp_tools)
        # Our tools are auto-allowed (no prompting); built-ins are available
        # as a fallback but still get named explicitly so nothing beyond this
        # read-only set (no Bash/Write/Edit) is reachable.
        allowed_tools = [f"mcp__{SERVER_NAME}__{t.name}" for t in mcp_tools] + BUILTIN_TOOLS

        options = ClaudeAgentOptions(
            system_prompt=system_prompt,
            tools=BUILTIN_TOOLS,  # base built-in set: read-only, no Bash/Write/Edit
            mcp_servers={SERVER_NAME: server},
            allowed_tools=allowed_tools,
            strict_mcp_config=True,
            model=settings.agent_model,
            max_turns=settings.agent_max_turns,
            max_budget_usd=settings.agent_max_budget_usd,
            # Scope built-in file tools to the indexed repo, or they resolve
            # against the API server's own working directory instead.
            cwd=self.repo_path,
        )

        tokens_used = 0
        # Raising out of this loop logs a cosmetic asyncgen warning during
        # shutdown; do NOT wrap it in contextlib.aclosing() to "fix" that —
        # it can let a cleanup RuntimeError replace the real UsageLimitReached.
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, RateLimitEvent):
                info = message.rate_limit_info
                if info.status == "rejected":
                    reset_at = datetime.fromtimestamp(info.resets_at) if info.resets_at else None
                    raise UsageLimitReached(
                        f"usage limit reached ({info.rate_limit_type})", reset_at,
                    )
            elif isinstance(message, AssistantMessage):
                if message.error == "rate_limit":
                    raise UsageLimitReached("usage limit reached (rate_limit)")
                if message.usage:
                    tokens_used += message.usage.get("input_tokens", 0) + message.usage.get("output_tokens", 0)
                for block in message.content:
                    if isinstance(block, ToolUseBlock):
                        tracker.tool_start(block.id, block.name, block.input)
                    elif isinstance(block, ThinkingBlock):
                        tracker.thinking(block.thinking)
            elif isinstance(message, UserMessage):
                blocks = message.content if isinstance(message.content, list) else []
                for block in blocks:
                    if isinstance(block, ToolResultBlock):
                        tracker.tool_end(block.tool_use_id, block.content, bool(block.is_error))
            elif isinstance(message, ResultMessage) and message.total_cost_usd is not None:
                final_answer["cost_usd"] = message.total_cost_usd

        tracker.close()
        final_answer["tokens_used"] = tokens_used
        return final_answer

    async def _run(self, question: str, on_event: EventCallback | None = None,
                   system_prompt: str = CHAT_SYSTEM_PROMPT) -> Answer:
        tracker = StepTracker(on_event, self.repo_path)
        final_answer = await self._investigate(question, tracker, system_prompt)
        ground = self._check(final_answer)

        if not ground.grounded:
            repair_prompt = build_repair_prompt(question, ground)
            repair_answer = await self._investigate(repair_prompt, tracker, system_prompt)
            final_answer["text"] = repair_answer.get("text", final_answer.get("text", ""))
            final_answer["citations"] = repair_answer.get("citations", [])
            final_answer["referenced_symbols"] = repair_answer.get("referenced_symbols", [])
            final_answer["tokens_used"] = final_answer.get("tokens_used", 0) + repair_answer.get("tokens_used", 0)
            if "cost_usd" in repair_answer:
                final_answer["cost_usd"] = repair_answer["cost_usd"]
            ground = self._check(final_answer)

        return Answer(
            text=final_answer.get("text", ""),
            citations=ground.citations,
            grounded=ground.grounded,
            tokens_used=final_answer.get("tokens_used", 0),
            cost_usd=final_answer.get("cost_usd", 0.0),
            trace=tracker.trace(),
            steps=tracker.steps,
        )

    def ask(self, question: str, on_event: EventCallback | None = None,
           system_prompt: str = CHAT_SYSTEM_PROMPT) -> Answer:
        # Structured rate-limit signals raise UsageLimitReached inside
        # _investigate; this is the fallback for a generic exception whose
        # message still indicates a usage limit (is_usage_limit_error).
        # `system_prompt` defaults to the short chat prompt (Ask-panel
        # questions); wiki page generation passes WIKI_SYSTEM_PROMPT
        # explicitly — the two calls need very different instructions and
        # sharing one prompt buried the chit-chat gate under ~1000 lines of
        # page-writing rules, so the model stopped reliably taking it.
        try:
            return asyncio.run(self._run(question, on_event, system_prompt))
        except UsageLimitReached:
            raise
        except Exception as e:
            if is_usage_limit_error(e):
                raise UsageLimitReached(str(e), parse_reset_time(str(e))) from e
            raise


# ── Plain, tool-free model call ───────────────────────────────
# For callers (the wiki planner) that just need JSON back, not a grounded
# investigation — routing through AgentRunner.ask() would force citations.

async def _plain_query(prompt: str) -> str:
    options = ClaudeAgentOptions(
        tools=[],                 # no built-ins: this is a pure text task
        model=settings.agent_model,
        max_turns=1,
    )
    parts: list[str] = []
    # Deliberately a plain `async for` — see the note in _investigate about
    # why aclosing() is the wrong tool here.
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, RateLimitEvent):
            info = message.rate_limit_info
            if info.status == "rejected":
                reset_at = datetime.fromtimestamp(info.resets_at) if info.resets_at else None
                raise UsageLimitReached(
                    f"usage limit reached ({info.rate_limit_type})", reset_at,
                )
        elif isinstance(message, AssistantMessage):
            if message.error == "rate_limit":
                raise UsageLimitReached("usage limit reached (rate_limit)")
            parts.extend(b.text for b in message.content if isinstance(b, TextBlock))
    return "".join(parts)


def plain_invoke(prompt: str) -> str:
    try:
        return asyncio.run(_plain_query(prompt))
    except UsageLimitReached:
        raise
    except Exception as e:
        if is_usage_limit_error(e):
            raise UsageLimitReached(str(e), parse_reset_time(str(e))) from e
        raise
