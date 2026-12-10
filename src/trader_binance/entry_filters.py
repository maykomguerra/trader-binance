"""TB-015-A: entry filters for the offline paper loop (offline only).

An entry filter is a second opinion on an ENTRY the strategy already wants.
It can only VETO that entry; it never adds an entry, never touches an exit or
a stop, and never sees the risk engine, the broker or the ledger (TB-ARCH-002:
layers only restrict; risk stays independent). The paper loop calls it at the
daily close, for a flat symbol with a positive target, after the kill-switch
check and before the risk engine sizes the order. Its decision, the reason
and the SHA-256 of the exact input it read are written to the tick log.

A filter is a pure function of the read-only COMPLETED daily bars. If it
raises, the loop treats it as a veto (fail closed, reason FILTER_ERROR).

Built-in filters are controls and an engineering demo, not candidates:

- PASS_ALL: never vetoes (control; arm B must equal arm A).
- VETO_ALL: vetoes every entry (control; arm B must equal cash).
- D4_SMA50: allows an entry only while the symbol's daily close is above the
  simple mean of its last 50 daily closes (today included). This is the D4
  trend rule, REJECTED by D-034, used only to prove the A/B tool on 2024.

No AI model, network, credentials or orders here. An AI filter (e.g. Kronos)
needs its own pre-registration and runs only forward (TB-RES-008).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, localcontext
from types import MappingProxyType
from typing import Mapping, Protocol, Sequence

PRECISION = 34
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class FilterDecision:
    """`allow` False is a veto. `input_sha256` identifies the exact data read."""

    allow: bool
    reason: str
    input_sha256: str
    input_summary: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.allow, bool):
            raise ValueError("allow must be a bool")
        if not isinstance(self.reason, str) or not self.reason:
            raise ValueError("reason required")
        if not isinstance(self.input_sha256, str) or len(self.input_sha256) != 64:
            raise ValueError("input_sha256 must be a SHA-256 hex digest")
        if not isinstance(self.input_summary, str):
            raise ValueError("input_summary must be a string")


class EntryFilter(Protocol):
    name: str
    status: str

    def decide(self, symbol: str, history: Mapping[str, Sequence]) -> FilterDecision:
        ...


def bars_input_sha256(symbol: str, bars: Sequence) -> str:
    """SHA-256 of the daily bars a filter read (day, OHLC, hours present)."""
    rows = [[b.day.isoformat(), str(b.open), str(b.high), str(b.low), str(b.close), b.hours]
            for b in bars]
    text = json.dumps({"symbol": symbol, "daily_bars": rows}, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class PassAllFilter:
    name: str = "PASS_ALL"
    status: str = "CONTROL_NEVER_VETOES"

    def decide(self, symbol, history):
        bars = history.get(symbol, ())[-1:]
        return FilterDecision(True, "PASS_ALL", bars_input_sha256(symbol, bars))


@dataclass(frozen=True, slots=True)
class VetoAllFilter:
    name: str = "VETO_ALL"
    status: str = "CONTROL_VETOES_EVERYTHING"

    def decide(self, symbol, history):
        bars = history.get(symbol, ())[-1:]
        return FilterDecision(False, "VETO_ALL", bars_input_sha256(symbol, bars))


@dataclass(frozen=True, slots=True)
class Sma50TrendFilter:
    """D4 trend rule as a veto (REJECTED, D-034): engineering demo only."""

    name: str = "D4_SMA50"
    status: str = "REJECTED_D-034_ENGINEERING_DEMO_ONLY"
    days: int = 50

    def decide(self, symbol, history):
        bars = tuple(history.get(symbol, ())[-self.days:])
        digest = bars_input_sha256(symbol, bars)
        if len(bars) < self.days:
            return FilterDecision(False, "INSUFFICIENT_INPUT", digest,
                                  f"{len(bars)} of {self.days} daily bars")
        with localcontext() as ctx:
            ctx.prec = PRECISION
            sma = +(sum((b.close for b in bars), _ZERO) / self.days)
        close = bars[-1].close
        summary = f"close={close} sma{self.days}={sma.quantize(Decimal('0.01'))}"
        if close > sma:
            return FilterDecision(True, f"CLOSE_ABOVE_SMA{self.days}", digest, summary)
        return FilterDecision(False, f"CLOSE_AT_OR_BELOW_SMA{self.days}", digest, summary)


ENTRY_FILTERS: Mapping[str, EntryFilter] = MappingProxyType({
    f.name: f for f in (PassAllFilter(), VetoAllFilter(), Sma50TrendFilter())})
