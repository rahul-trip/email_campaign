"""A pooled connection is pinged at checkout only after it sat idle, and a dead one is replaced."""

from __future__ import annotations

from sqlalchemy import create_engine, text

from outbound.db.session import ping_if_idle


def _engine(after: float):  # type: ignore[no-untyped-def]
    engine = create_engine("sqlite://")
    pings: list[int] = []
    real = engine.dialect.do_ping

    def counting(connection):  # type: ignore[no-untyped-def]
        pings.append(1)
        return real(connection)

    engine.dialect.do_ping = counting  # type: ignore[method-assign]
    ping_if_idle(engine, after=after)
    return engine, pings


def test_a_connection_used_a_moment_ago_is_not_pinged() -> None:
    engine, pings = _engine(after=60)
    for _ in range(5):
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    assert pings == []


def test_an_idle_connection_is_pinged_and_a_dead_one_replaced() -> None:
    engine, pings = _engine(after=-1)  # every returned connection counts as idle
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    assert len(pings) >= 1

    def dead(_connection):  # type: ignore[no-untyped-def]
        raise RuntimeError("closed by the pooler")

    engine.dialect.do_ping = dead
    with engine.connect() as connection:  # the pool drops the dead connection and opens another
        assert connection.execute(text("SELECT 1")).scalar() == 1
