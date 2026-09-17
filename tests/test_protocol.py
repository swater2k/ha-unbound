"""Parser und Client des unbound-control-Protokolls."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.unbound.protocol import (
    Histogram,
    UnboundCommandError,
    UnboundConnectionError,
    UnboundControlClient,
    UnboundStats,
    UnboundStatus,
    parse_stats,
)

from .conftest import REAL_STATS, STATUS_TEXT


@pytest.fixture
def stats() -> UnboundStats:
    return UnboundStats.from_text(REAL_STATS)


def test_parse_ignores_junk() -> None:
    values = parse_stats("total.num.queries=5\nkaputt\nfoo=bar\n\n  total.num.cachehits=2 \n")
    assert values == {"total.num.queries": 5.0, "total.num.cachehits": 2.0}


def test_real_stats(stats: UnboundStats) -> None:
    assert stats.get("total.num.queries") == 129
    assert stats.get("total.num.cachehits") == 7
    assert stats.get("num.answer.rcode.SERVFAIL") == 5
    assert stats.get("num.answer.secure") == 7
    assert stats.get("num.answer.bogus") == 0
    assert stats.get("msg.cache.count") == 2911
    assert stats.get("gibt.es.nicht") is None
    assert stats.threads == 1
    assert stats.cache_hit_rate == pytest.approx(5.4, abs=0.05)


def test_query_types_and_rcodes(stats: UnboundStats) -> None:
    assert stats.prefixed("num.query.type.") == {"A": 115.0, "AAAA": 14.0}
    rcodes = stats.prefixed("num.answer.rcode.")
    assert rcodes["NOERROR"] == 117 and rcodes["NXDOMAIN"] == 7 and rcodes["nodata"] == 5


def test_memory_and_caches(stats: UnboundStats) -> None:
    assert stats.get("mem.cache.rrset") == 1072097
    assert stats.memory_total == pytest.approx(1072097 + 910357 + 16748 + 202538)


def test_histogram(stats: UnboundStats) -> None:
    hist = stats.histogram
    assert hist.count == 122  # entspricht den rekursiven Antworten
    median = hist.quantile(0.5)
    assert 0.032768 <= median <= 0.065536
    p95 = hist.quantile(0.95)
    assert p95 is not None and p95 > median
    assert Histogram(()).quantile(0.5) is None


def test_histogram_diff_and_reset(stats: UnboundStats) -> None:
    newer = stats.histogram
    older = UnboundStats.from_text(
        REAL_STATS.replace("histogram.000000.032768.to.000000.065536=27", "histogram.000000.032768.to.000000.065536=20")
    ).histogram
    diff = newer.minus(older)
    assert diff is not None and diff.count == 7
    assert older.minus(newer) is None


def test_stats_requires_unbound_payload() -> None:
    with pytest.raises(UnboundCommandError):
        UnboundStats.from_text("irgendwas=1\n")


def test_status() -> None:
    status = UnboundStatus.from_text(STATUS_TEXT)
    assert status.version == "1.22.0"
    assert status.threads == 1
    assert status.modules == ("validator", "iterator")
    assert status.uptime == 257
    assert status.running is True and status.pid == 6243
    assert "control(ssl)" in status.options


# --------------------------------------------------------------------------- #
# Client gegen einen lokalen Testserver (Klartext, wie control-use-cert: no)
# --------------------------------------------------------------------------- #

pytestmark = pytest.mark.usefixtures("socket_enabled")  # echte Sockets für den Testserver


async def _serve(response: str, received: list[str]):
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        received.append((await reader.readline()).decode().strip())
        writer.write(response.encode())
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def test_client_stats_and_handshake() -> None:
    received: list[str] = []
    server, port = await _serve(REAL_STATS, received)
    async with server:
        client = UnboundControlClient("127.0.0.1", port)
        stats = await client.stats()
        assert stats.get("total.num.queries") == 129
        assert received == ["UBCT1 stats_noreset"]


async def test_client_status_and_reset_command() -> None:
    received: list[str] = []
    server, port = await _serve(STATUS_TEXT, received)
    async with server:
        status = await UnboundControlClient("127.0.0.1", port).status()
        assert status.running is True
        assert received == ["UBCT1 status"]

    received.clear()
    server, port = await _serve(REAL_STATS, received)
    async with server:
        await UnboundControlClient("127.0.0.1", port).stats(reset=True)
        assert received == ["UBCT1 stats"]


async def test_client_error_response() -> None:
    server, port = await _serve("error unknown command\n", [])
    async with server:
        with pytest.raises(UnboundCommandError, match="unknown command"):
            await UnboundControlClient("127.0.0.1", port).send("quatsch")


async def test_client_unreachable() -> None:
    client = UnboundControlClient("127.0.0.1", 1, timeout=2)
    with pytest.raises(UnboundConnectionError):
        await client.stats()
