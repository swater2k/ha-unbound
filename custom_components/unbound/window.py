"""Rollierende Zeitfenster über Unbound-Zähler.

Unbound zählt seit dem Start des Dienstes. Nach einem Neustart fallen die
Werte auf null zurück; der Tracker führt sie dennoch monoton fort, damit
Fensterwerte wie "Abfragen der letzten 5 Minuten" stimmen.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .protocol import Histogram


@dataclass(slots=True)
class CounterWindow:
    max_age: float
    _points: deque[tuple[float, float]] = field(default_factory=deque)
    _offset: float = 0.0
    _last_raw: float | None = None
    resets: int = 0

    def add(self, timestamp: float, raw_value: float) -> None:
        if self._last_raw is not None and raw_value < self._last_raw:
            self._offset += self._last_raw
            self.resets += 1
        self._last_raw = raw_value
        self._points.append((timestamp, self._offset + raw_value))
        while len(self._points) >= 2 and self._points[1][0] <= timestamp - self.max_age:
            self._points.popleft()

    def delta(self, window: float, now: float) -> float | None:
        if len(self._points) < 2:
            return None
        base = self._points[0][1]
        cutoff = now - window
        for ts, value in self._points:
            if ts <= cutoff:
                base = value
            else:
                break
        return max(self._points[-1][1] - base, 0.0)

    @property
    def covered_seconds(self) -> float:
        if len(self._points) < 2:
            return 0.0
        return self._points[-1][0] - self._points[0][0]


class HistogramWindow:
    """Antwortzeit-Histogramme über ein Zeitfenster."""

    def __init__(self, max_age: float) -> None:
        self.max_age = max_age
        self._points: deque[tuple[float, Histogram]] = deque()

    def add(self, timestamp: float, hist: Histogram) -> None:
        if self._points and hist.count < self._points[-1][1].count:
            self._points.clear()
        self._points.append((timestamp, hist))
        while len(self._points) >= 2 and self._points[1][0] <= timestamp - self.max_age:
            self._points.popleft()

    def over(self, window: float, now: float) -> Histogram | None:
        if len(self._points) < 2:
            return None
        base = self._points[0][1]
        for ts, hist in self._points:
            if ts <= now - window:
                base = hist
            else:
                break
        return self._points[-1][1].minus(base)
