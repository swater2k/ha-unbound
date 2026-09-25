"""DataUpdateCoordinator für Unbound."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, QUERY_TYPES, RCODES, WINDOW_1H, WINDOW_5M, WINDOW_24H
from .protocol import UnboundControlClient, UnboundError, UnboundStats, UnboundStatus
from .window import CounterWindow, HistogramWindow

_LOGGER = logging.getLogger(__name__)


def _ms(seconds: float | None) -> float | None:
    return None if seconds is None else round(seconds * 1000, 1)


@dataclass(slots=True)
class UnboundData:
    values: dict[str, Any]
    stats: UnboundStats
    status: UnboundStatus | None
    fetched_at: datetime
    window_coverage: float = 0.0
    resets: int = 0


class UnboundCoordinator(DataUpdateCoordinator[UnboundData]):
    """Fragt ``stats_noreset`` und ``status`` ab und leitet Fensterwerte ab."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: UnboundControlClient,
        interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
        )
        self.client = client
        self._queries = CounterWindow(WINDOW_1H)
        self._hits = CounterWindow(WINDOW_1H)
        self._servfail = CounterWindow(WINDOW_1H)
        self._bogus = CounterWindow(WINDOW_24H)
        self._histogram = HistogramWindow(WINDOW_1H)
        self._last_status: UnboundStatus | None = None

    async def _async_update_data(self) -> UnboundData:
        try:
            stats = await self.client.stats()
        except UnboundError as err:
            raise UpdateFailed(str(err)) from err

        # status liefert nur Version, Module und Threads. Scheitert er, etwa
        # während Unbound gerade neu lädt, reicht der letzte bekannte Stand –
        # die Statistik allein hält alle Sensoren am Leben.
        try:
            self._last_status = await self.client.status()
        except UnboundError as err:
            _LOGGER.debug("status fehlgeschlagen, nutze letzten Stand: %s", err)
        return self._process(stats, self._last_status, time.monotonic())

    def _process(
        self, stats: UnboundStats, status: UnboundStatus | None, now: float
    ) -> UnboundData:
        v: dict[str, Any] = {}
        get = stats.get

        # --- Abfragen und Cache ------------------------------------------- #
        v["queries_total"] = get("total.num.queries")
        v["cache_hits_total"] = get("total.num.cachehits")
        v["cache_miss_total"] = get("total.num.cachemiss")
        v["prefetch_total"] = get("total.num.prefetch")
        v["expired_total"] = get("total.num.expired")
        v["recursive_replies_total"] = get("total.num.recursivereplies")
        v["cache_hit_rate_total"] = stats.cache_hit_rate

        # --- Antwortcodes und DNSSEC -------------------------------------- #
        rcodes = stats.prefixed("num.answer.rcode.")
        for code in RCODES:
            v[f"rcode_{code.lower()}_total"] = rcodes.get(code, 0.0)
        v["dnssec_secure_total"] = get("num.answer.secure")
        v["dnssec_bogus_total"] = get("num.answer.bogus")
        v["rrset_bogus_total"] = get("num.rrset.bogus")

        # --- Abfragetypen und Transport ------------------------------------ #
        types = stats.prefixed("num.query.type.")
        for query_type in QUERY_TYPES:
            v[f"query_type_{query_type.lower()}_total"] = types.get(query_type, 0.0)
        v["query_types"] = {k: int(value) for k, value in sorted(types.items())}
        v["queries_tcp_total"] = get("num.query.tcp")
        v["queries_tls_total"] = get("num.query.tls")
        v["queries_ipv6_total"] = get("num.query.ipv6")
        v["queries_ratelimited_total"] = get("num.query.ratelimited")
        v["unwanted_queries_total"] = get("unwanted.queries")
        v["unwanted_replies_total"] = get("unwanted.replies")

        # --- Laufzeit ------------------------------------------------------ #
        v["recursion_time_avg"] = _ms(get("total.recursion.time.avg"))
        v["recursion_time_median"] = _ms(get("total.recursion.time.median"))
        v["requestlist_current"] = get("total.requestlist.current.all")
        v["requestlist_max"] = get("total.requestlist.max")
        v["requestlist_overwritten_total"] = get("total.requestlist.overwritten")
        v["requestlist_exceeded_total"] = get("total.requestlist.exceeded")

        # --- Caches und Speicher ------------------------------------------- #
        v["msg_cache_entries"] = get("msg.cache.count")
        v["rrset_cache_entries"] = get("rrset.cache.count")
        v["infra_cache_entries"] = get("infra.cache.count")
        v["key_cache_entries"] = get("key.cache.count")
        v["memory_total"] = stats.memory_total
        v["memory_rrset_cache"] = get("mem.cache.rrset")
        v["memory_message_cache"] = get("mem.cache.message")

        # --- Prozess -------------------------------------------------------- #
        started = None
        if (time_now := get("time.now")) is not None and (up := get("time.up")) is not None:
            started = datetime.fromtimestamp(time_now - up, tz=UTC)
        v["started"] = started
        v["version"] = status.version if status else None
        v["threads"] = status.threads if status else stats.threads
        v["modules"] = list(status.modules) if status else []

        # --- Fensterwerte --------------------------------------------------- #
        self._queries.add(now, v["queries_total"] or 0.0)
        self._hits.add(now, v["cache_hits_total"] or 0.0)
        self._servfail.add(now, v["rcode_servfail_total"] or 0.0)
        self._bogus.add(now, (v["dnssec_bogus_total"] or 0.0) + (v["rrset_bogus_total"] or 0.0))
        self._histogram.add(now, stats.histogram)

        queries_5m = self._queries.delta(WINDOW_5M, now)
        hits_5m = self._hits.delta(WINDOW_5M, now)
        v["queries_5m"] = queries_5m
        v["queries_1h"] = self._queries.delta(WINDOW_1H, now)
        v["servfail_1h"] = self._servfail.delta(WINDOW_1H, now)
        v["dnssec_bogus_24h"] = self._bogus.delta(WINDOW_24H, now)
        v["cache_hit_rate_5m"] = (
            round(hits_5m / queries_5m * 100, 1)
            if queries_5m and hits_5m is not None and queries_5m > 0
            else None
        )
        hist_1h = self._histogram.over(WINDOW_1H, now)
        v["response_time_median_1h"] = _ms(hist_1h.quantile(0.5)) if hist_1h else None
        v["response_time_p95_1h"] = _ms(hist_1h.quantile(0.95)) if hist_1h else None

        return UnboundData(
            values=v,
            stats=stats,
            status=status,
            fetched_at=datetime.now(UTC),
            window_coverage=self._queries.covered_seconds,
            resets=self._queries.resets,
        )

    async def async_send_command(self, command: str) -> str:
        """Steuerbefehl ausführen und anschließend neu einlesen."""
        result = await self.client.send(command)
        await self.async_request_refresh()
        return result
