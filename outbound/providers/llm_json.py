"""Reading JSON out of a model's reply.

Models wrap JSON in code fences or add a sentence of commentary even when told not to, so the
parser takes the outermost ``{...}`` and nothing else. A reply that is broken, the wrong shape or
cut off is asked for once more, with a reminder, because the second try usually works and a
failed lead costs a whole stage to retry.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

import structlog
from pydantic import BaseModel, ValidationError

from outbound.domain.platform_issues import IssueKind, ReplyIssue
from outbound.logging import get_logger
from outbound.providers.errors import ProviderError
from outbound.providers.ports import LlmClient

log = get_logger(__name__)


def parse_json_object(provider: str, text: str) -> dict[str, Any]:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        raise ProviderError(provider, "the model's reply contained no JSON object")
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderError(provider, f"the model's reply was not valid JSON: {exc.msg}") from None
    if not isinstance(parsed, dict):
        raise ProviderError(provider, "the model's reply was JSON but not an object")
    return parsed


_REMINDER = (
    "\n\nYour last reply could not be used ({why}). Reply again with only the JSON object, as"
    " briefly as you can: no commentary and no long reasoning."
)
_CUT_OFF = "cut off at the token limit"


# Told about every reply that had to be asked for again. Set once at start-up by the container
# (the providers layer may not import services or the database); a failure never reaches the
# caller. It receives names and numbers only, never a prompt or a reply.
_issue_sink: Callable[[ReplyIssue], None] | None = None


def set_issue_sink(sink: Callable[[ReplyIssue], None] | None) -> None:
    global _issue_sink
    _issue_sink = sink


def _step() -> str:
    """The pipeline stage that is asking, else the module and function of the caller."""
    bound = structlog.contextvars.get_contextvars().get("stage")
    if bound:
        return str(bound)
    frame = sys._getframe(1)
    while frame is not None and frame.f_globals.get("__name__") == __name__:
        frame = frame.f_back  # type: ignore[assignment]
    if frame is None:
        return ""
    return f"{str(frame.f_globals.get('__name__', '')).rsplit('.', 1)[-1]}.{frame.f_code.co_name}"


def _report(llm: LlmClient, error: ProviderError) -> None:
    if _issue_sink is None:
        return
    try:
        limit = getattr(llm, "max_tokens", None)
        workspace = structlog.contextvars.get_contextvars().get("workspace_id")
        _issue_sink(
            ReplyIssue(
                kind=IssueKind.REPLY_CUT_OFF
                if _CUT_OFF in str(error)
                else IssueKind.REPLY_MISSHAPED,
                model=str(getattr(llm, "model", "")),
                step=_step() + (f" [{slot} model]" if (slot := getattr(llm, "slot", "")) else ""),
                max_tokens=limit if isinstance(limit, int) else None,
                workspace_id=str(workspace) if workspace else None,
            )
        )
    except Exception:  # telemetry must never break the model call
        log.warning("reply_issue_report_failed", exc_info=True)


def _ask[T](
    llm: LlmClient, system: str, user: str, temperature: float | None, read: Callable[[str], T]
) -> T:
    """One model call whose reply ``read`` turns into a value, asked a second time with a
    reminder when the first reply was broken, mis-shaped or cut off. ``read`` raises
    ``ProviderError`` for a reply it cannot use. Rate limits and other errors are not retried
    here, because the shared HTTP client already handles those."""

    def once(prompt: str) -> T:
        text = llm.complete(system, prompt, json_mode=True, temperature=temperature).text
        try:
            return read(text)
        except ProviderError:
            # A reusable reply the caller could not use must not be replayed (MeteredLlm).
            discard = getattr(llm, "discard_last", None)
            if discard is not None:
                discard()
            raise

    try:
        return once(user)
    except ProviderError as error:
        if error.retryable or not _worth_asking_again(str(error)):
            raise
        _report(llm, error)
        why = "it was cut off" if _CUT_OFF in str(error) else str(error).split(": ", 1)[-1][:120]
        return once(user + _REMINDER.format(why=why))


def ask_object(
    llm: LlmClient, system: str, user: str, *, temperature: float | None = None
) -> dict[str, Any]:
    """A model call whose reply must be a JSON object, of any shape. The reply is not capped
    here: the model's configured limit applies, because a reasoning model spends tokens
    thinking first and a cap chosen for the answer alone cuts the answer off."""
    return _ask(llm, system, user, temperature, lambda text: parse_json_object(llm.name, text))


def ask_json[M: BaseModel](
    llm: LlmClient,
    system: str,
    user: str,
    model: type[M],
    *,
    temperature: float | None = None,
) -> M:
    """A model call whose reply must be a JSON object of the given shape.

    ``temperature`` overrides the configured one (extraction wants it low). A broken, mis-shaped
    or cut-off reply is asked for once more (``ask_object`` explains why).
    """

    def read(text: str) -> M:
        try:
            return model.model_validate(parse_json_object(llm.name, text))
        except ValidationError as error:
            message = f"the reply did not have the expected shape: {error}"
            raise ProviderError(llm.name, message) from None

    return _ask(llm, system, user, temperature, read)


def _worth_asking_again(message: str) -> bool:
    return any(
        part in message
        for part in (
            "not valid JSON",
            "no JSON object",
            "not an object",
            "expected shape",
            _CUT_OFF,
            "empty reply",
        )
    )
