"""Conversations between people and the platform staff: the plain words for a title, and the
small, safe shape of a feedback note's context. Pure: no I/O.

Nothing here keeps a message's text in a log or an activity event: titles name the kind and the
page only."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Final

from outbound.domain.enums import ConversationKind

MAX_BODY: Final = 4000
MAX_SCREENSHOT_BYTES: Final = 1_500_000  # 1.5 MB
SCREENSHOT_MIMES: Final[tuple[str, ...]] = ("image/webp", "image/jpeg", "image/png")
SCREENSHOT_KEEP_DAYS: Final = 180

_MAX_ERRORS = 10
_SLUG = re.compile(r"^/w/[^/]+/?")


def page_path(raw: str) -> str:
    """The page's path only: no query string or fragment (they can carry tokens)."""
    path = raw.strip().split("?", 1)[0].split("#", 1)[0]
    return path[:200]


def page_name(path: str) -> str:
    """A page as a person says it: ``/w/acme/review`` is "Review"."""
    inside = _SLUG.sub("/", path.strip()).strip("/")
    first = inside.split("/", 1)[0] if inside else ""
    return first.replace("-", " ").replace("_", " ").capitalize() if first else "Home"


def chip_label(chip: str | None) -> str:
    """A chip as words: ``something_is_wrong`` is "Something is wrong"."""
    words = (chip or "").replace("_", " ").replace("-", " ").strip()
    return words[:1].upper() + words[1:] if words else ""


def title(kind: ConversationKind, data: Mapping[str, Any]) -> str:
    """The conversation's title, as the staff and the person read it."""
    if kind is ConversationKind.FEEDBACK:
        page = page_name(str(data.get("page") or ""))
        chip = chip_label(data.get("chip"))
        return f"Feedback on {page}" + (f": {chip}" if chip else "")
    if kind is ConversationKind.CREDITS:
        amount = data.get("credits")
        if isinstance(amount, int) and amount > 0:
            return f"Asked for {amount:,} more AI credits"
        return "Asked for more AI credits"
    if kind is ConversationKind.MORE_TIME:
        return "Asked for more time"
    if kind is ConversationKind.NEW_WORKSPACE:
        return "Asked for a new workspace"
    return "Asked a question"


def staff_alert_title(kind: ConversationKind, data: Mapping[str, Any], *, reply: bool) -> str:
    """One line for the staff's bell: names no person and quotes no message."""
    if reply:
        return "A customer replied to the team"
    if kind is ConversationKind.FEEDBACK:
        return f"New feedback ({page_name(str(data.get('page') or ''))} page)"
    if kind is ConversationKind.CREDITS:
        return "A customer asked for more credits"
    if kind is ConversationKind.MORE_TIME:
        return "A customer asked for more time"
    if kind is ConversationKind.NEW_WORKSPACE:
        return "Someone asked for a new workspace"
    return "A customer asked a question"


def feedback_data(
    *,
    chip: str | None,
    page: str,
    context: Mapping[str, Any],
    highlight: Mapping[str, float] | None,
) -> dict[str, Any]:
    """What a feedback note keeps beside its words: the page, a short chip, the app version, the
    browser and window, the recent failed requests (ids and codes only) and the highlight box."""
    errors = []
    for item in list(context.get("errors") or [])[:_MAX_ERRORS]:
        if not isinstance(item, Mapping):
            continue
        request_id, status = item.get("request_id"), item.get("status")
        if isinstance(status, int) and not isinstance(status, bool):
            errors.append({"request_id": str(request_id or "")[:64], "status": status})
    data: dict[str, Any] = {
        "chip": (chip or "").strip()[:40] or None,
        "page": page_path(page),
        "app_version": str(context.get("app_version") or "")[:40],
        "browser": str(context.get("browser") or "")[:200],
        "viewport": str(context.get("viewport") or "")[:20],
        "errors": errors,
    }
    if highlight:
        data["highlight"] = {k: float(highlight[k]) for k in ("x", "y", "w", "h")}
    return data
