"""Alerts for the platform's own staff, in the admin console's bell.

Used when something needs a person on the platform side: a vendor key refused or out of credit, a
run or a worker pass that crashed, a server error. Each alert has a ``key``; a staff member gets
one notice per key, so a key that carries the day (or the hour) is repeated at most that often.
Raising an alert never fails the caller: it is logged and dropped if it cannot be written.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from outbound.db.identity import IdentityUnitOfWorkFactory
from outbound.db.types import utcnow
from outbound.domain.enums import NotificationKind, UserStatus
from outbound.logging import get_logger, mask_text

log = get_logger(__name__)

# What an error type usually means and what staff can do, by class name (the driver's or
# SQLAlchemy's, so this layer imports neither). Anything else is read as a bug.
_MEANINGS: dict[str, tuple[str, str]] = {
    "OperationalError": (
        "The database refused or dropped the connection, or a query ran too long.",
        "Usually a short database or pooler blip: the job runs again on the next pass. If it "
        "repeats, check the database's status and its connection limit (deployment.md).",
    ),
    "InterfaceError": (
        "The database connection was closed while it was in use.",
        "Usually a short database blip: the job runs again on the next pass. If it repeats, "
        "check the database's status.",
    ),
    "IntegrityError": (
        "A write broke a database rule, such as a duplicate or a missing row.",
        "A bug: send these details to engineering.",
    ),
    "ProgrammingError": (
        "A query does not fit the database, often because a migration has not run.",
        "Check that the latest migration ran (outbound db current), then send these details "
        "to engineering.",
    ),
    "DataError": (
        "A value did not fit its database column.",
        "A bug: send these details to engineering.",
    ),
    "ProviderError": (
        "A call to an outside vendor failed.",
        "Check the vendor's key and status in the admin console, under Vendors and keys.",
    ),
    "BudgetExceeded": (
        "A spending cap stopped the job.",
        "Check the vendor caps in the admin console.",
    ),
}
for _name in ("TimeoutError", "ReadTimeout", "ConnectTimeout", "ConnectError", "PoolTimeout"):
    _MEANINGS[_name] = (
        "A call to an outside service timed out or could not connect.",
        "Usually passes by itself: the job runs again on the next pass. If it repeats, check "
        "that service's status.",
    )
_BUG = (
    "An unexpected error in the code.",
    "A bug: send these details to engineering. The server log has the full trace.",
)
_LONGEST = 300


def error_message(error: BaseException) -> str:
    """The error's own words, on one line: the driver's message under SQLAlchemy's wrapper,
    without the SQL, its parameters or the help link, with emails and secrets masked."""
    inner = getattr(error, "orig", None) or error
    text = str(inner).split("[SQL:")[0].split("(Background on this error")[0]
    text = " ".join(text.split())
    text = mask_text(text)
    return text if len(text) <= _LONGEST else text[: _LONGEST - 1] + "…"


def code_location(error: BaseException) -> str | None:
    """The deepest line of our own code the error passed through: ``outbound/x.py, f(), line n``."""
    found = None
    tb = error.__traceback__
    while tb is not None:
        path = tb.tb_frame.f_code.co_filename.replace("\\", "/")
        if "/outbound/" in path:
            found = (path.rsplit("/outbound/", 1)[1], tb.tb_frame.f_code.co_name, tb.tb_lineno)
        tb = tb.tb_next
    if found is None:
        return None
    path, function, line = found
    return f"outbound/{path}, {function}(), line {line}"


class StaffAlerts:
    def __init__(
        self, identity: IdentityUnitOfWorkFactory, *, now: Callable[[], datetime] = utcnow
    ) -> None:
        self._identity = identity
        self._now = now

    def alert(
        self,
        key: str,
        title: str,
        text: str,
        *,
        link: str = "/admin",
        facts: list[list[str]] | None = None,
    ) -> int:
        """One notice per staff member for this ``key``; returns how many were written."""
        try:
            written = 0
            with self._identity() as ids:
                for user in ids.users.all():
                    if not user.platform_role or user.status is not UserStatus.ACTIVE:
                        continue
                    written += ids.notifications.upsert_unread(
                        user.id,
                        NotificationKind.PLATFORM_ALERT,
                        workspace_id=None,
                        data={
                            "key": key,
                            "title": title,
                            "text": text[:500],
                            "link": link,
                            **({"facts": facts} if facts else {}),
                        },
                        once=("key", key),
                    )
                ids.commit()
            return written
        except Exception as error:  # noqa: BLE001 — an alert must never break what raised it
            log.warning("staff_alert_failed", key=key[:120], error_type=type(error).__name__)
            return 0

    def error(self, where: str, error: BaseException, *, detail: str = "") -> int:
        """A crash staff should look at: at most one notice an hour per place and error type.

        The notice says what failed, what the error means, its own message, where in our code it
        happened and what to do, as ``facts`` the admin bell lists; ``text`` is the one line.
        """
        kind = type(error).__name__
        now = self._now()
        meaning, todo = _MEANINGS.get(kind, _BUG)
        facts = [
            ["What failed", where[:1].upper() + where[1:]],
            ["Error", kind],
            ["Message", error_message(error) or "(no message)"],
            ["In the code", code_location(error) or "(not in our code)"],
        ]
        if detail:
            facts.append(["Context", detail[:_LONGEST]])
        facts += [["When", f"{now:%d %b %Y, %H:%M} UTC"], ["What to do", todo]]
        return self.alert(
            f"error:{where}:{kind}:{now:%Y-%m-%dT%H}",
            f"Something broke: {where}",
            f"{meaning} ({kind})",
            facts=facts,
        )
