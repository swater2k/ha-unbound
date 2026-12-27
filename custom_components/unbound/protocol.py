"""Client und Parser für das Protokoll von ``unbound-control``.

Unbound hat keine HTTP-API. Der Client sendet die Zeile ``UBCT1 <befehl>`` und liest, bis der
Server die Verbindung schließt.

Dieses Modul importiert Home Assistant nicht. Deshalb sind Tests ohne Home Assistant möglich.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import os
import re
import ssl
import tempfile
from typing import Any

PROTOCOL_MAGIC = "UBCT1"
DEFAULT_PORT = 8953
DEFAULT_TIMEOUT = 10

# Alle anderen Befehle ändern den laufenden Dienst.
READ_ONLY_COMMANDS = frozenset({"stats", "stats_noreset", "status", "list_forwards", "list_stubs"})


class UnboundError(Exception):
    pass


class UnboundConnectionError(UnboundError):
    pass


class UnboundCommandError(UnboundError):
    pass


def create_ssl_context(
    server_cert_pem: str, client_cert_pem: str, client_key_pem: str
) -> ssl.SSLContext:
    """SSL-Kontext wie bei ``unbound-control``, ohne Prüfung des Hostnamens.

    Die Zertifikate von ``unbound-control-setup`` gelten für den Namen ``unbound``, nicht für die
    IP-Adresse. Der Client prüft deshalb, ob der Server genau das hinterlegte Zertifikat sendet.
    Die Funktion blockiert. Home Assistant muss sie im Executor aufrufen.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=server_cert_pem)

    # load_cert_chain liest nur Dateien. Deshalb sind temporäre Dateien nötig.
    directory = tempfile.mkdtemp(prefix="unbound-control-")
    cert_path = os.path.join(directory, "client.pem")
    key_path = os.path.join(directory, "client.key")
    try:
        for path, content in ((cert_path, client_cert_pem), (key_path, client_key_pem)):
            with open(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600), "w", encoding="utf-8") as fh:
                fh.write(content if content.endswith("\n") else f"{content}\n")
        context.load_cert_chain(cert_path, key_path)
    finally:
        for path in (cert_path, key_path):
            with suppress(OSError):
                os.unlink(path)
        with suppress(OSError):
            os.rmdir(directory)
    return context


class UnboundControlClient:
    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        ssl_context: ssl.SSLContext | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = port
        self._ssl = ssl_context
        self._timeout = timeout

    async def send(self, command: str) -> str:
        try:
            async with asyncio.timeout(self._timeout):
                reader, writer = await asyncio.open_connection(
                    self.host, self.port, ssl=self._ssl
                )
                try:
                    writer.write(f"{PROTOCOL_MAGIC} {command}\n".encode())
                    await writer.drain()
                    payload = await reader.read()
                finally:
                    writer.close()
                    with suppress(Exception):
                        await writer.wait_closed()
        except TimeoutError as err:
            raise UnboundConnectionError(
                f"Zeitüberschreitung bei {self.host}:{self.port}"
            ) from err
        except ssl.SSLError as err:
            raise UnboundConnectionError(f"TLS-Fehler: {err}") from err
        except OSError as err:
            raise UnboundConnectionError(
                f"Die Verbindung zu {self.host}:{self.port} ist fehlgeschlagen: {err}"
            ) from err

        text = payload.decode("utf-8", errors="replace")
        first = text.strip().splitlines()[0] if text.strip() else ""
        if first.startswith("error"):
            raise UnboundCommandError(first.removeprefix("error").strip(" :"))
        return text

    async def stats(self, reset: bool = False) -> UnboundStats:
        """``stats_noreset`` ändert die Zähler nicht."""
        return UnboundStats.from_text(await self.send("stats" if reset else "stats_noreset"))

    async def status(self) -> UnboundStatus:
        return UnboundStatus.from_text(await self.send("status"))


def parse_stats(text: str) -> dict[str, float]:
    """Ignoriert Zeilen, die nicht lesbar sind."""
    values: dict[str, float] = {}
    for line in text.splitlines():
        key, sep, raw = line.strip().partition("=")
        if not sep:
            continue
        try:
            values[key] = float(raw)
        except ValueError:
            continue
    return values


_HISTOGRAM_RE = re.compile(
    r"^histogram\.(?P<lo_s>\d+)\.(?P<lo_us>\d+)\.to\.(?P<hi_s>\d+)\.(?P<hi_us>\d+)$"
)


@dataclass(frozen=True, slots=True)
class Histogram:
    """Jede Klasse enthält (obere Grenze in Sekunden, Anzahl)."""

    buckets: tuple[tuple[float, float], ...]

    @property
    def count(self) -> float:
        return sum(count for _, count in self.buckets)

    def quantile(self, q: float) -> float | None:
        """Schätzt das Quantil mit Interpolation innerhalb der Klasse."""
        total = self.count
        if total <= 0:
            return None
        rank = q * total
        cumulative = 0.0
        lower = 0.0
        for upper, count in self.buckets:
            if count and cumulative + count >= rank:
                share = (rank - cumulative) / count
                return lower + (upper - lower) * share
            cumulative += count
            lower = upper
        return lower

    def minus(self, older: Histogram) -> Histogram | None:
        """Liefert None, wenn die Zähler zwischen den Ständen neu begonnen haben."""
        old = dict(older.buckets)
        diff: list[tuple[float, float]] = []
        for upper, count in self.buckets:
            delta = count - old.get(upper, 0.0)
            if delta < 0:
                return None
            diff.append((upper, delta))
        return Histogram(tuple(diff))


class UnboundStats:
    def __init__(self, values: dict[str, float]) -> None:
        self.values = values

    @classmethod
    def from_text(cls, text: str) -> UnboundStats:
        values = parse_stats(text)
        if "total.num.queries" not in values:
            raise UnboundCommandError("Die Antwort enthält keine Statistik von Unbound")
        return cls(values)

    def get(self, key: str, default: float | None = None) -> float | None:
        return self.values.get(key, default)

    def prefixed(self, prefix: str) -> dict[str, float]:
        return {
            key[len(prefix) :]: value
            for key, value in self.values.items()
            if key.startswith(prefix)
        }

    @property
    def threads(self) -> int:
        return len({key.split(".")[0] for key in self.values if key.startswith("thread")})

    @property
    def cache_hit_rate(self) -> float | None:
        queries = self.get("total.num.queries") or 0
        if queries <= 0:
            return None
        return round((self.get("total.num.cachehits") or 0) / queries * 100, 1)

    @property
    def histogram(self) -> Histogram:
        buckets: list[tuple[float, float]] = []
        for key, count in self.values.items():
            if (match := _HISTOGRAM_RE.match(key)) is None:
                continue
            upper = int(match["hi_s"]) + int(match["hi_us"]) / 1_000_000
            buckets.append((upper, count))
        return Histogram(tuple(sorted(buckets)))

    @property
    def memory_total(self) -> float:
        return sum(value for key, value in self.values.items() if key.startswith("mem."))


_STATUS_LINE = re.compile(r"^(?P<key>[a-z ]+):\s*(?P<value>.+)$")


@dataclass(frozen=True, slots=True)
class UnboundStatus:
    version: str | None
    verbosity: int | None
    threads: int | None
    modules: tuple[str, ...]
    uptime: float | None
    options: tuple[str, ...]
    pid: int | None
    running: bool

    @classmethod
    def from_text(cls, text: str) -> UnboundStatus:
        fields: dict[str, str] = {}
        pid: int | None = None
        running = False
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if (match := re.search(r"\(pid (?P<pid>\d+)\) is running", line)) is not None:
                pid, running = int(match["pid"]), True
                continue
            if (match := _STATUS_LINE.match(line)) is not None:
                fields[match["key"].strip()] = match["value"].strip()

        modules = fields.get("modules", "")
        module_names = tuple(re.findall(r"[a-z_]+", modules.partition("[")[2]))
        uptime = fields.get("uptime", "")
        return cls(
            version=fields.get("version"),
            verbosity=_int(fields.get("verbosity")),
            threads=_int(fields.get("threads")),
            modules=module_names,
            uptime=float(uptime.split()[0]) if uptime[:1].isdigit() else None,
            options=tuple(fields.get("options", "").split()),
            pid=pid,
            running=running,
        )


def _int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None
