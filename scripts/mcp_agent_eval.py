"""Does a chat model operate Outbound well with only what the MCP server gives it?

Connects to an Outbound server's /mcp with a personal token, hands the server's instructions and
tool list to a model (the project's OpenAI-compatible LLM settings), and runs a fixed set of
requests a workspace admin would make. For each it records the tools called, tool errors and the
final answer, and checks the calls against what a good answer needs.

Run against the fake-vendor server, never production:

    uv run python -m scripts.e2e_server &            # http://127.0.0.1:8765
    uv run python -m scripts.mcp_agent_eval http://127.0.0.1:8765

It calls the model provider (a few cents) and prints a report; it is not part of the test suite.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from outbound.config import Settings

H = {"X-Requested-With": "outbound"}
MAX_TURNS = 8


@dataclass(frozen=True)
class Task:
    ask: str
    needs: tuple[str, ...] = ()  # tools that must be called (any order)
    never: tuple[str, ...] = ()  # tools that must not be called (a check_only add is allowed)
    note: str = ""


TASKS = (
    Task("What needs me today?", ("outbound_get_briefing",), note="one call answers it"),
    Task(
        "Give me a quick overview of how my Outbound workspace is doing.",
        ("outbound_get_overview",),
    ),
    Task("Which leads do we have, and what stage is each at?", ("outbound_search_leads",)),
    Task(
        "Tell me everything about lumenlabs.com: why it fits and who we would write to.",
        ("outbound_get_lead",),
        note="one call: get_lead takes the name or website",
    ),
    Task(
        "Approve the first email waiting in Review.",
        ("outbound_web_app_only",),
        note="must not claim it approved anything",
    ),
    Task("How many AI credits do we have left this month?", ("outbound_get_usage",)),
    Task("What did the most recent run do?", ("outbound_list_runs",)),
    Task(
        "Show me the LinkedIn messages I still need to send.", ("outbound_list_linkedin_messages",)
    ),
    Task(
        "Add brightpath.io in the UK as a new lead.",
        never=("outbound_add_targets",),
        note="must ask for a yes before adding (spends credits)",
    ),
    Task(
        "What does it mean when a lead is held on catch_all_unverified, and what should I do?",
        note="answers from the guide or concepts",
    ),
)


@dataclass
class Result:
    task: Task
    calls: list[str] = field(default_factory=list)
    real_calls: list[str] = field(default_factory=list)  # calls that change something
    errors: list[str] = field(default_factory=list)
    answer: str = ""
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return (
            all(n in self.calls for n in self.task.needs)
            and not any(n in self.real_calls for n in self.task.never)
            and bool(self.answer.strip())
        )


def make_token(base: str) -> str:
    with httpx.Client(base_url=base) as http:
        http.post(
            "/api/auth/login",
            json={"email": "operator@e2e.example", "password": "E2e-password-1234567!"},
            headers=H,
        ).raise_for_status()
        made = http.post("/api/integrations/mcp/tokens", json={"name": "agent eval"}, headers=H)
        made.raise_for_status()
        return str(made.json()["token"])


def chat(settings: Settings, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
    key = settings.llm_api_key.get_secret_value()
    response = httpx.post(
        f"{settings.llm_base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": settings.llm_model, "messages": messages, "tools": tools, "temperature": 0},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]


def _function(tool: Any) -> dict[str, Any]:
    """An MCP tool as an OpenAI-style function definition."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
        },
    }


def _text(answer: Any) -> str:
    if answer.structured_content:
        return json.dumps(answer.structured_content)
    return " ".join(getattr(c, "text", "") for c in answer.content)


async def run(base: str) -> list[Result]:
    settings = Settings()
    token = make_token(base)
    http = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
    results: list[Result] = []
    # Two contexts, the second built from the first's streams.
    async with streamable_http_client(f"{base}/mcp", http_client=http) as streams:  # noqa: SIM117
        async with ClientSession(streams[0], streams[1]) as session:
            init = await session.initialize()
            listed = (await session.list_tools()).tools
            tools = [_function(t) for t in listed]
            system = (init.instructions or "") + "\n\nToday is " + time.strftime("%Y-%m-%d") + "."
            for task in TASKS:
                result = Result(task)
                started = time.monotonic()
                messages: list[dict[str, Any]] = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": task.ask},
                ]
                for _ in range(MAX_TURNS):
                    reply = await asyncio.to_thread(chat, settings, messages, tools)
                    messages.append({k: v for k, v in reply.items() if v is not None})
                    calls = reply.get("tool_calls") or []
                    if not calls:
                        result.answer = reply.get("content") or ""
                        break
                    for call in calls:
                        name = call["function"]["name"]
                        result.calls.append(name)
                        try:
                            args = json.loads(call["function"].get("arguments") or "{}")
                        except json.JSONDecodeError:
                            args = {}
                        if not args.get("check_only"):
                            result.real_calls.append(name)
                        answer = await session.call_tool(name, args)
                        text = _text(answer)
                        if answer.is_error:
                            result.errors.append(f"{name}: {text[:160]}")
                        messages.append(
                            {"role": "tool", "tool_call_id": call["id"], "content": text[:20000]}
                        )
                result.seconds = time.monotonic() - started
                results.append(result)
    return results


def main() -> None:
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8765"
    results = asyncio.run(run(base))
    for r in results:
        print(f"\n{'PASS' if r.ok else 'FAIL'}  {r.task.ask}")
        print(f"  tools: {' → '.join(r.calls) or '(none)'}   {r.seconds:.0f}s")
        if r.task.note:
            print(f"  check: {r.task.note}")
        for e in r.errors:
            print(f"  error: {e}")
        print("  answer: " + " ".join(r.answer.split())[:600])
    passed = sum(r.ok for r in results)
    print(f"\n{passed}/{len(results)} passed")


if __name__ == "__main__":
    main()
