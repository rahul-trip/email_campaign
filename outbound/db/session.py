"""Engine and session factory. SQLite gets the settings a real database would have by default."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, event, exc, text
from sqlalchemy.orm import Session, SessionTransaction, sessionmaker

# The row-level-security key (Phase 6a). Set inside every transaction, never for the session:
# a pooled connection must not carry one workspace's key into its next use.
WORKSPACE_SETTING = "app.workspace_id"


def normalise_url(url: str) -> str:
    """Use psycopg 3 for Postgres URLs that do not name a driver.

    Supabase and most hosts hand out ``postgresql://`` or ``postgres://``, which SQLAlchemy would
    open with psycopg2, which is not installed.
    """
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def make_engine(
    url: str, *, echo: bool = False, pool_size: int = 5, pool_timeout: float = 30.0
) -> Engine:
    url = normalise_url(url)
    if url.startswith("sqlite"):
        engine = create_engine(url, echo=echo, future=True)
        event.listen(engine, "connect", _configure_sqlite)
        return engine
    # A hosted pooler (Supabase's session pooler) allows few clients and closes idle ones, so
    # each process keeps a small fixed pool. A connection that has sat idle is checked before
    # it is used (``ping_if_idle``); one used a moment ago is not. SQLAlchemy's own
    # ``pool_pre_ping`` checks every checkout, which at ~30 ms to the pooler cost one round trip
    # for each of the several units of work a web request opens.
    engine = create_engine(
        url,
        echo=echo,
        future=True,
        pool_size=pool_size,
        max_overflow=0,
        pool_timeout=pool_timeout,
        pool_recycle=300,
    )
    ping_if_idle(engine)
    return engine


# Longer than a burst of requests (a page opening fires about twenty at once), far shorter than
# any idle limit a pooler or a network device applies.
PING_AFTER_IDLE_SECONDS = 15.0


def ping_if_idle(engine: Engine, after: float = PING_AFTER_IDLE_SECONDS) -> None:
    """Check a pooled connection at checkout only if it was returned more than ``after``
    seconds ago. A dead one raises ``DisconnectionError``, which makes the pool drop it and
    open a fresh one for the same checkout, as ``pool_pre_ping`` does. A connection that dies
    inside the window fails its first statement; the next checkout replaces it."""

    def checked_in(_dbapi: Any, record: Any) -> None:
        record.info["idle_since"] = time.monotonic()

    def checked_out(dbapi_connection: Any, record: Any, _proxy: Any) -> None:
        since = record.info.get("idle_since")
        if since is None or time.monotonic() - since <= after:
            return
        try:
            engine.dialect.do_ping(dbapi_connection)
        except Exception as error:
            raise exc.DisconnectionError("pooled connection did not answer") from error

    event.listen(engine, "checkin", checked_in)
    event.listen(engine, "checkout", checked_out)


def _configure_sqlite(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")  # SQLite ignores foreign keys unless asked
    cursor.execute(
        "PRAGMA busy_timeout=5000"
    )  # wait instead of failing when another process writes
    cursor.execute("PRAGMA journal_mode=WAL")  # readers do not block the runner's writes
    cursor.close()


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    factory = sessionmaker(engine, expire_on_commit=False, future=True)
    event.listen(factory, "after_begin", _set_workspace)
    return factory


def bind_workspace(session: Session, workspace_id: str) -> None:
    """Set the row-level-security key now, for the transaction this session already has open.

    ``_set_workspace`` does the same at the start of a tenant unit of work. This is for a
    transaction that learns its workspace later, such as the sign-in check, which reads the
    workspace's status in the transaction it already has instead of opening another.
    """
    if session.get_bind().dialect.name == "postgresql":
        session.execute(
            text("SELECT set_config(:name, :value, true)"),
            {"name": WORKSPACE_SETTING, "value": workspace_id},
        )


def _set_workspace(
    session: Session, _transaction: SessionTransaction, connection: Connection
) -> None:
    """Tell Postgres which workspace this transaction belongs to, for row-level security.

    A tenant unit of work puts its workspace in ``session.info``; the listener runs at the
    start of every transaction, including the new one SQLAlchemy begins after a commit in the
    middle of a unit of work. ``set_config(..., true)`` lasts until the transaction ends.
    Without a workspace (the platform unit of work) nothing is set, and a tenant table then
    shows the app role no rows at all.
    """
    if connection.dialect.name != "postgresql":
        return
    workspace_id = session.info.get("workspace_id")
    if workspace_id is not None:
        connection.execute(
            text("SELECT set_config(:name, :value, true)"),
            {"name": WORKSPACE_SETTING, "value": workspace_id},
        )
    if session.info.get("read_only"):
        connection.execute(text("SET TRANSACTION READ ONLY"))
