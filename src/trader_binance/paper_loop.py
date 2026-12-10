"""TB-011-D: offline paper-trading loop with kill switch (offline only).

One process that walks hourly candles (data up to 2024 only) and joins the
pieces of TB-011:

    candles -> strategy (or cash) -> RiskEngine -> SimulatedSpotBroker
            -> FinancialLedger -> risk audit + tick log + daily journal -> summary

Rules of the loop:

- The strategy is a pure function of COMPLETED daily bars (built from the
  hourly candles) and returns a target allocation that sums to <= 1; the rest
  is USDT. It is called only at the UTC daily close (00:00 tick); the order is
  filled by the simulated broker at the open of the next hourly bar. It never
  receives the risk engine, the broker or the ledger.
- Every order goes through `RiskEngine` first: entries are sized or refused by
  it (D-018 unchanged), exits are recorded by it, and each decision is written
  to the chained risk audit BEFORE the broker sees the order. The broker in
  turn refuses any order without a matching decision (TB-011-C).
- Intraday stop: the protective stop of the risk decision (2 x ATR(20) of the
  DAILY bars) is checked on every HOURLY close; a close at or below it exits at
  the next hourly open (the TB-007-A convention; no intrabar price invented).
- No pyramiding and no rebalancing of an open position (risk engine rule):
  a symbol is entered when flat and the target is > 0 and exited when the
  target is 0 or the stop is hit.
- Kill switch, latched until an operator clears it (`clear_kill_switch`):
  * MANUAL: a file named `KILL_SWITCH` in the run directory, read every tick;
  * DATA_STALE: a symbol has no closed hourly bar at the tick (gap or old data);
  * INTEGRITY: a ledger invariant fails or a file no longer matches its
    in-memory SHA-256 head. This one HALTS the loop (no more writes at all),
    because the state can no longer be trusted.
  While MANUAL or DATA_STALE is engaged only exits (strategy exit and stop)
  are allowed; new entries are skipped with the reason.
- Stop and resume: every file is append-only and written with fsync; the tick
  log line written last for each tick records the heads of all the other
  files and acts as the commit marker. Resuming rebuilds the state only from
  the files plus the same candles, and gives byte-identical files to a
  continuous run. No wall-clock time is written anywhere.

Limits: offline replay over historical public candles; availability is
ASSUMED at the bar close; filters and costs are DECLARED (TB-011-C). Exercise
strategies are not candidates (D4_MA50 is REJECTED, D-034). No network,
credentials, SDK or real orders.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal, localcontext
from pathlib import Path
from types import MappingProxyType
from typing import Iterable, Mapping, Protocol

from .entry_filters import ENTRY_FILTERS, FilterDecision
from .daily_journal import DailyRecord, DayOutcome, _line as _journal_line, verify_journal
from .ledger import FinancialLedger, Side
from .market import Candle, SpotSymbol
from .paper_broker import (
    NO_FAULTS, BrokerReason, DeclaredFilters, ExecutionBar, FaultInjection, OrderIntent,
    OrderStatus, SimulatedSpotBroker,
)
from .risk_engine import (
    GENESIS, EntryRequest, OpenPosition, RiskDecision, RiskEngine, RiskPolicy, RiskReason,
    RiskVerdict, _audit_line, stop_hit, verify_audit,
)

RUN_SCHEMA = "TB-PAPER-RUN/v1"
TICK_SCHEMA = "TB-PAPER-TICK-LOG/v1"
SUMMARY_SCHEMA = "TB-PAPER-SUMMARY/v1"
SEALED_FROM = datetime(2025, 1, 1, tzinfo=timezone.utc)  # D-036: 2025-2026 sealed
# TB-016-A forward window (D-050, D-052): ticks from 2026-11-01; the only
# earlier candles a FORWARD run may read are the 2026-09/10 warmup (D-052).
FORWARD_FROM = datetime(2026, 11, 1, tzinfo=timezone.utc)
SEEN_WARMUP_FROM = datetime(2026, 9, 1, tzinfo=timezone.utc)
WINDOWS = ("HISTORICAL", "FORWARD")
WARMUP_DATA = ("NONE", "SEEN_2026-09_2026-10_D-052")
SEGMENTS_FILE = "data_segments.jsonl"
SEGMENT_SCHEMA = "TB-PAPER-FORWARD-DATA-SEGMENT/v1"
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
PRECISION = 34
KILL_FILE = "KILL_SWITCH"
FILES = {"ledger": "ledger.jsonl", "orders": "orders.jsonl", "risk": "risk_audit.jsonl",
         "journal": "journal.jsonl", "ticks": "ticks.jsonl"}
_ZERO = Decimal(0)
_ONE = Decimal(1)
_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_TICK = timedelta(microseconds=1)
MINIMUM_BROKER_REASONS = frozenset({
    BrokerReason.NOTIONAL_MIN, BrokerReason.LOT_SIZE_MIN, BrokerReason.MARKET_LOT_SIZE_MIN})

# Codes used in the tick log and the daily journal (besides RISK_* / BROKER_*).
WARMUP = "WARMUP"
STRATEGY_TARGET_CASH = "STRATEGY_TARGET_CASH"
NO_NEW_ENTRY_INTENT = "NO_NEW_ENTRY_INTENT"
HOLDING = "HOLDING"
ORDER_PENDING = "ORDER_PENDING"
INVALID_TARGET = "INVALID_TARGET"
DATA_INCOMPLETE_DAY = "DATA_INCOMPLETE_DAY"
KILL_SWITCH_ACTIVE = "KILL_SWITCH_ACTIVE"
LAST_TICK_NO_ENTRY = "LAST_TICK_NO_ENTRY"
POSITION_BELOW_MINIMUM = "POSITION_BELOW_MINIMUM"
FILTER_VETO = "FILTER_VETO"  # TB-015-A: the entry filter vetoed an entry


class PaperIntegrityError(RuntimeError):
    """INTEGRITY kill switch: the loop halts and writes nothing more."""


def _stamp(t: datetime) -> str:
    return t.strftime(_FORMAT)


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


# --- daily bars and exercise strategies -----------------------------------------

@dataclass(frozen=True, slots=True)
class DailyBar:
    """A UTC day aggregated from its hourly candles (`hours` of 24 present)."""

    day: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    hours: int


class AllocationStrategy(Protocol):
    """Target allocation over the symbols; the remainder is USDT (cash is an
    explicit, valid target). Called once per completed UTC day with read-only
    daily history; returns None while it has no opinion yet (warmup)."""

    name: str
    status: str
    warmup_days: int

    def decide(self, history: Mapping[str, tuple[DailyBar, ...]]) -> Mapping[str, Decimal] | None:
        ...


@dataclass(frozen=True, slots=True)
class CashStrategy:
    """Default when no strategy is approved: never invests."""

    name: str = "CASH"
    status: str = "DEFAULT_NO_APPROVED_STRATEGY"
    warmup_days: int = 1

    def decide(self, history):
        return {}


@dataclass(frozen=True, slots=True)
class BuyHoldBtcStrategy:
    """Exercise/benchmark: always wants 100% BTC (the risk engine decides how much)."""

    name: str = "BUY_HOLD_BTC"
    status: str = "EXERCISE_BENCHMARK_NOT_A_CANDIDATE"
    warmup_days: int = 1

    def decide(self, history):
        return {"BTCUSDT": _ONE}


@dataclass(frozen=True, slots=True)
class D4Ma50Strategy:
    """D4 'BTC+ETH, MA 50, vol 50%' (D-033) reimplemented in stdlib, ONLY to
    exercise the loop. REJECTED by the gates (D-034); not a candidate.

    Per asset sleeve (1/2): hold while the daily close is above the simple
    mean of the last 50 daily closes (today included); exposure =
    min(1, 50% / annualized vol of the last 30 daily log returns), needs >= 10.
    """

    name: str = "D4_MA50"
    status: str = "REJECTED_D-034_EXERCISE_ONLY"
    warmup_days: int = 51
    assets: tuple[str, ...] = ("BTCUSDT", "ETHUSDT")
    sma_days: int = 50
    vol_target: Decimal = Decimal("0.50")
    vol_lookback: int = 30

    def decide(self, history):
        out: dict[str, Decimal] = {}
        sleeve = _ONE / len(self.assets)
        with localcontext() as ctx:
            ctx.prec = PRECISION
            for symbol in self.assets:
                bars = history.get(symbol, ())
                if len(bars) < self.sma_days + 1:
                    return None
                closes = [b.close for b in bars]
                sma = sum(closes[-self.sma_days:], _ZERO) / self.sma_days
                if closes[-1] <= sma:
                    out[symbol] = _ZERO
                    continue
                window = closes[-(self.vol_lookback + 1):]
                rets = [(b / a).ln() for a, b in zip(window, window[1:])]
                if len(rets) < 10:
                    return None
                mean = sum(rets, _ZERO) / len(rets)
                var = sum(((r - mean) ** 2 for r in rets), _ZERO) / (len(rets) - 1)
                vol = var.sqrt() * Decimal(365).sqrt()
                scale = min(_ONE, self.vol_target / vol) if vol > 0 else _ONE
                out[symbol] = +(scale * sleeve)
        return out


STRATEGIES: Mapping[str, AllocationStrategy] = MappingProxyType({
    s.name: s for s in (CashStrategy(), BuyHoldBtcStrategy(), D4Ma50Strategy())})


def check_target(target: object, symbols: tuple[str, ...]) -> dict[str, Decimal]:
    """A valid target: known symbols, finite weights in [0, 1], sum <= 1."""
    if not isinstance(target, Mapping):
        raise ValueError("target must be a mapping")
    out: dict[str, Decimal] = {}
    for symbol, weight in target.items():
        if symbol not in symbols:
            raise ValueError(f"unknown symbol in target: {symbol!r}")
        if not isinstance(weight, Decimal) or not weight.is_finite() or not 0 <= weight <= 1:
            raise ValueError(f"weight of {symbol} must be a Decimal in [0, 1]")
        out[symbol] = weight
    if sum(out.values(), _ZERO) > 1:
        raise ValueError("target weights sum above 1 (Spot, no leverage)")
    return out


# --- configuration ---------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class PaperConfig:
    strategy: str
    start: datetime
    end: datetime  # exclusive; the last tick is `end`
    capital: Decimal = Decimal("10000")
    symbols: tuple[str, ...] = ("BTCUSDT", "ETHUSDT")
    policy: RiskPolicy = field(default_factory=RiskPolicy)
    atr_days: int = 20
    entry_filter: str | None = None  # TB-015-A: veto-only filter (arm B of an A/B)
    window: str = "HISTORICAL"  # TB-016-A: "FORWARD" = public candles after the judge
    warmup_data: str = "NONE"  # FORWARD only: candles allowed before FORWARD_FROM

    def __post_init__(self) -> None:
        if self.strategy not in STRATEGIES:
            raise ValueError(f"strategy must be one of {sorted(STRATEGIES)}")
        if self.entry_filter is not None and self.entry_filter not in ENTRY_FILTERS:
            raise ValueError(f"entry_filter must be one of {sorted(ENTRY_FILTERS)}")
        for name in ("start", "end"):
            t = getattr(self, name)
            if not isinstance(t, datetime) or t.tzinfo is None:
                raise ValueError(f"{name} must be timezone-aware")
            t = t.astimezone(timezone.utc)
            if t != t.replace(hour=0, minute=0, second=0, microsecond=0):
                raise ValueError(f"{name} must be a UTC midnight")
            object.__setattr__(self, name, t)
        if not self.start < self.end:
            raise ValueError("start must be before end")
        if self.window not in WINDOWS:
            raise ValueError(f"window must be one of {WINDOWS}")
        if self.warmup_data not in WARMUP_DATA:
            raise ValueError(f"warmup_data must be one of {WARMUP_DATA}")
        if self.window == "HISTORICAL":
            if self.end > SEALED_FROM:
                raise ValueError("2025 onwards is SEALED (D-036); end must be <= 2025-01-01")
            if self.warmup_data != "NONE":
                raise ValueError("warmup_data is only for FORWARD runs")
        elif self.start < FORWARD_FROM:
            raise ValueError("a FORWARD run starts on or after 2026-11-01 (D-050)")
        if not isinstance(self.capital, Decimal) or not self.capital.is_finite() \
                or self.capital <= 0:
            raise ValueError("capital must be a positive Decimal")
        if not self.symbols or len(set(self.symbols)) != len(self.symbols):
            raise ValueError("symbols must be unique and non-empty")
        if self.policy.atr_period != self.atr_days:
            raise ValueError("atr_days must equal the policy ATR period")

    def payload(self, filters: DeclaredFilters) -> dict[str, object]:
        data: dict[str, object] = {
            "strategy": self.strategy, "strategy_status": STRATEGIES[self.strategy].status,
            "start_utc": _stamp(self.start), "end_utc_exclusive": _stamp(self.end),
            "capital_virtual_quote": str(self.capital), "symbols": list(self.symbols),
            "policy_sha256": self.policy.policy_sha256, "atr_timeframe": "1d",
            "atr_days": self.atr_days, "stop_check": "HOURLY_CLOSE_EXIT_NEXT_OPEN",
            "signal": "DAILY_CLOSE_UTC", "filters_sha256": filters.file_sha256,
            "fee_bps": str(filters.costs.taker_fee_bps),
            "slippage_bps": str(filters.costs.slippage_bps),
        }
        if self.window == "FORWARD":  # absent in HISTORICAL runs: their run_id is unchanged
            data["window"] = self.window
            data["warmup_data"] = self.warmup_data
        if self.entry_filter is not None:  # absent without a filter: arm A is unchanged
            data["entry_filter"] = self.entry_filter
            data["entry_filter_status"] = ENTRY_FILTERS[self.entry_filter].status
        return data

    def run_id(self, filters: DeclaredFilters) -> str:
        return "paper-" + _sha(_canonical(self.payload(filters)))[:16]


# --- chained append-only files ---------------------------------------------------

def _last_line_sha(path: Path) -> str:
    size = path.stat().st_size if path.exists() else 0
    if size == 0:
        return GENESIS
    with path.open("rb") as handle:
        handle.seek(max(0, size - 65536))
        tail = handle.read()
    if not tail.endswith(b"\n"):
        return "TRUNCATED"
    return hashlib.sha256(tail[:-1].rsplit(b"\n", 1)[-1]).hexdigest()


class _Chain:
    """Append-only JSONL file whose lines are built by the caller (they carry
    their own sequence and previous hash)."""

    def __init__(self, path: Path, head: str = GENESIS, count: int = 0) -> None:
        self.path, self.head, self.count = path, head, count

    def append(self, line: str) -> None:
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.head = _sha(line)
        self.count += 1


def _line_count(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("rb") as handle:
        return sum(1 for _ in handle)


def verify_tick_log(path: Path) -> str:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if text and not text.endswith("\n"):
        raise ValueError("tick log must end with a newline (truncated write?)")
    prev = GENESIS
    for number, line in enumerate(text.splitlines(), start=1):
        data = json.loads(line)
        if data.get("schema") != TICK_SCHEMA or data.get("sequence") != number:
            raise ValueError(f"tick log schema/sequence invalid at line {number}")
        if data.get("prev_sha256") != prev or _canonical(data) != line:
            raise ValueError(f"tick log line {number} broken")
        prev = _sha(line)
    return prev


# --- the loop ----------------------------------------------------------------------

@dataclass
class _DayAcc:
    entries: int = 0
    exits: int = 0
    ticks: int = 0
    reasons: set[str] = field(default_factory=set)


class PaperLoop:
    """One simulated account in `run_dir` (see module docstring)."""

    def __init__(self, config: PaperConfig, filters: DeclaredFilters,
                 candles: Mapping[str, tuple[Candle, ...]], run_dir: Path, *,
                 dataset_sha256: str = "", faults: FaultInjection = NO_FAULTS) -> None:
        if not isinstance(config, PaperConfig):
            raise ValueError("config must be PaperConfig")
        for symbol in config.symbols:
            if filters.get(symbol) is None:
                raise ValueError(f"{symbol} has no declared filters")
        self.config = config
        self.filters = filters
        self.strategy = STRATEGIES[config.strategy]
        self.entry_filter = None if config.entry_filter is None \
            else ENTRY_FILTERS[config.entry_filter]
        for symbol in getattr(self.strategy, "assets", ()):
            if symbol not in config.symbols:
                raise ValueError(f"{config.strategy} needs {symbol} in symbols")
        if config.strategy == "BUY_HOLD_BTC" and "BTCUSDT" not in config.symbols:
            raise ValueError("BUY_HOLD_BTC needs BTCUSDT in symbols")
        self.run_dir = Path(run_dir)
        self.run_id = config.run_id(filters)
        self.dataset_sha256 = dataset_sha256
        self.faults = faults
        self.engines = {s: RiskEngine(config.policy, filters.symbols[s].to_risk_rules())
                        for s in config.symbols}
        self._candles_in = candles
        earliest = None
        if config.window == "FORWARD":
            earliest = SEEN_WARMUP_FROM if config.warmup_data != "NONE" else FORWARD_FROM
        self._bars: dict[str, dict[datetime, Candle]] = {}
        first_close: datetime | None = None
        for symbol in config.symbols:
            series = candles.get(symbol, ())
            by_close: dict[datetime, Candle] = {}
            for c in series:
                if c.pair.symbol != symbol or c.timeframe != HOUR or not c.closed:
                    raise ValueError(f"{symbol}: candles must be closed 1h candles of the symbol")
                if earliest is not None and c.open_time < earliest:
                    raise ValueError(f"{symbol}: FORWARD run refuses candles before "
                                     f"{_stamp(earliest)} (D-050/D-052)")
                if c.close_time > config.end:
                    continue  # never read past the configured end
                if c.close_time in by_close:
                    raise ValueError(f"{symbol}: duplicate candle at {c.close_time}")
                by_close[c.close_time] = c
            if by_close:
                head = min(by_close)
                first_close = head if first_close is None else min(first_close, head)
            self._bars[symbol] = by_close
        if first_close is None or first_close > config.start + HOUR:
            raise ValueError("no candle data at or before the first trading tick")
        self._first_close = first_close
        # market state rebuilt from candles (identical on resume)
        self._last_close: dict[str, Decimal] = {}
        self._daily: dict[str, list[DailyBar]] = {s: [] for s in config.symbols}
        self._agg: dict[str, list] = {}
        self._atr: dict[str, Decimal | None] = {s: None for s in config.symbols}
        self._trs: dict[str, list[Decimal]] = {s: [] for s in config.symbols}
        # run state
        self.ledger: FinancialLedger
        self.broker: SimulatedSpotBroker
        self._risk: _Chain
        self._journal: _Chain
        self._ticks: _Chain
        self._kill: list[str] = []
        self._last_tick: datetime | None = None
        self._day: date | None = None
        self._acc = _DayAcc()

    # --- paths ------------------------------------------------------------------

    def _path(self, key: str) -> Path:
        return self.run_dir / FILES[key]

    @property
    def kill_switch(self) -> tuple[str, ...]:
        return tuple(self._kill)

    # --- open / create ------------------------------------------------------------

    def _run_payload(self) -> dict[str, object]:
        return {"schema": RUN_SCHEMA, "run_id": self.run_id,
                "config": self.config.payload(self.filters),
                "dataset_sha256": self.dataset_sha256,
                "filters_verified_against_exchange": self.filters.verified_against_exchange,
                "files": dict(FILES), "kill_switch_file": KILL_FILE,
                "notice": "OFFLINE SIMULATION ONLY. Virtual capital; no orders, no credentials."}

    def open(self) -> "PaperLoop":
        self.run_dir.mkdir(parents=True, exist_ok=True)
        run_file = self.run_dir / "run.json"
        payload = json.dumps(self._run_payload(), indent=2, sort_keys=True) + "\n"
        if not run_file.exists():
            if any(self._path(k).exists() for k in FILES):
                raise ValueError("run directory has files but no run.json")
            run_file.write_text(payload, encoding="utf-8", newline="\n")
            self.ledger = FinancialLedger.create(self.config.capital, self.config.start,
                                                 path=self._path("ledger"))
            self.broker = SimulatedSpotBroker(self.ledger, self.filters,
                                              path=self._path("orders"), faults=self.faults)
            for key in ("orders", "risk", "journal", "ticks"):
                self._path(key).touch()
            self._risk = _Chain(self._path("risk"))
            self._journal = _Chain(self._path("journal"))
            self._ticks = _Chain(self._path("ticks"))
            return self
        if run_file.read_text(encoding="utf-8") != payload:
            raise ValueError("run.json differs from this configuration or dataset; "
                             "use a new run directory")
        self.ledger = FinancialLedger.open(self._path("ledger"))
        self.broker = SimulatedSpotBroker.open(self._path("orders"), self.ledger, self.filters,
                                               faults=self.faults)
        self._risk = _Chain(self._path("risk"), verify_audit(self._path("risk")),
                            _line_count(self._path("risk")))
        self._journal = _Chain(self._path("journal"), verify_journal(self._path("journal")),
                               _line_count(self._path("journal")))
        self._ticks = _Chain(self._path("ticks"), verify_tick_log(self._path("ticks")),
                             _line_count(self._path("ticks")))
        lines = self._path("ticks").read_text(encoding="utf-8").splitlines()
        if not lines:
            if len(self.ledger.events) != 1 or self.broker.orders() or self._risk.count \
                    or self._journal.count:
                raise PaperIntegrityError("files written without a committed tick")
            return self
        last = json.loads(lines[-1])
        self._verify_segments()
        if last["heads"] != self._heads(include_ticks=False):
            raise PaperIntegrityError("run files do not match the last committed tick "
                                      "(interrupted mid-tick?); start a new run directory")
        self._last_tick = datetime.strptime(last["tick_utc"], _FORMAT).replace(
            tzinfo=timezone.utc)
        self._kill = list(last["kill_switch"])
        # rebuild the open day's accumulator from its committed ticks
        last_journal_day = None
        if self._journal.count:
            jl = self._path("journal").read_text(encoding="utf-8").splitlines()[-1]
            last_journal_day = date.fromisoformat(json.loads(jl)["day_utc"])
        for line in lines:
            data = json.loads(line)
            day = date.fromisoformat(data["day_utc"])
            if last_journal_day is not None and day <= last_journal_day:
                continue
            self._accumulate(day, data["entries"], data["exits"], data["reasons"])
        return self

    # --- forward data segments (TB-016-A) ---------------------------------------

    def _segment_digest(self, through: datetime) -> str:
        from .forward_public_data import candles_digest
        return candles_digest({s: tuple(self._candles_in.get(s, ()))
                               for s in self.config.symbols}, through)

    def _verify_segments(self) -> None:
        """FORWARD: the candles already processed must be byte-for-byte the
        same content as when they were processed; a revision upstream (or a
        swapped file) halts the run (INTEGRITY)."""
        path = self.run_dir / SEGMENTS_FILE
        if self.config.window != "FORWARD" or not path.exists():
            return
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            seg = json.loads(line)
            through = datetime.strptime(seg["through_tick_utc"], _FORMAT).replace(
                tzinfo=timezone.utc)
            if seg.get("schema") != SEGMENT_SCHEMA or seg.get("n") != n \
                    or self._segment_digest(through) != seg["candles_sha256"]:
                raise PaperIntegrityError(
                    f"forward candles through {seg['through_tick_utc']} changed since "
                    "they were processed; start a new run directory")

    def _append_segment(self) -> None:
        if self.config.window != "FORWARD" or self._last_tick is None:
            return
        path = self.run_dir / SEGMENTS_FILE
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        stamp = _stamp(self._last_tick)
        if lines and json.loads(lines[-1])["through_tick_utc"] == stamp:
            return
        seg = {"schema": SEGMENT_SCHEMA, "n": len(lines) + 1, "through_tick_utc": stamp,
               "candles_sha256": self._segment_digest(self._last_tick)}
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(_canonical(seg) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def _heads(self, *, include_ticks: bool = True) -> dict[str, str]:
        heads = {"ledger": self.ledger.head_sha256, "orders": self.broker.head_sha256,
                 "risk": self._risk.head, "journal": self._journal.head}
        if include_ticks:
            heads["ticks"] = self._ticks.head
        return heads

    def _check_integrity(self) -> None:
        for key, head in self._heads().items():
            if _last_line_sha(self._path(key)) != head:
                raise PaperIntegrityError(f"{FILES[key]} no longer matches its SHA-256 head")
        try:
            self.ledger.check_invariants()
        except ValueError as exc:
            raise PaperIntegrityError(f"ledger invariant broken: {exc}") from exc

    # --- market state -----------------------------------------------------------

    def _ingest(self, tick: datetime) -> dict[str, Candle]:
        present: dict[str, Candle] = {}
        for symbol in self.config.symbols:
            bar = self._bars[symbol].get(tick)
            if bar is None:
                continue
            present[symbol] = bar
            self._last_close[symbol] = bar.close
            day = bar.open_time.date()
            agg = self._agg.get(symbol)
            if agg is not None and agg[0] != day:
                self._finish_day(symbol)
                agg = None
            if agg is None:
                self._agg[symbol] = [day, bar.open, bar.high, bar.low, bar.close, 1]
            else:
                agg[2] = max(agg[2], bar.high)
                agg[3] = min(agg[3], bar.low)
                agg[4] = bar.close
                agg[5] += 1
        if tick.hour == 0:
            for symbol in self.config.symbols:
                agg = self._agg.get(symbol)
                if agg is not None and agg[0] == (tick - DAY).date():
                    self._finish_day(symbol)
        return present

    def _finish_day(self, symbol: str) -> None:
        day, o, h, low, c, hours = self._agg.pop(symbol)
        series = self._daily[symbol]
        with localcontext() as ctx:
            ctx.prec = PRECISION
            if series:
                prev = series[-1].close
                trs = self._trs[symbol]
                trs.append(max(h - low, abs(h - prev), abs(low - prev)))
                n = self.config.atr_days
                if len(trs) == n:
                    self._atr[symbol] = +(sum(trs, _ZERO) / n)
                elif len(trs) > n:
                    self._atr[symbol] = +((self._atr[symbol] * (n - 1) + trs[-1]) / n)
        series.append(DailyBar(day, o, h, low, c, hours))

    # --- running ------------------------------------------------------------------

    def run(self, *, until: datetime | None = None,
            clear_kill_switch: bool = False) -> dict[str, object]:
        """Process ticks after the last committed one up to `until` (inclusive,
        default the end). Returns the monitoring summary (also written)."""
        end = self.config.end if until is None else min(until.astimezone(timezone.utc),
                                                       self.config.end)
        cleared = False
        if clear_kill_switch:
            if (self.run_dir / KILL_FILE).exists():
                raise ValueError(f"remove {KILL_FILE} before clearing the kill switch")
            cleared = bool(self._kill)
        tick = self._first_close
        status = "PAUSED"
        try:
            while tick <= end:
                present = self._ingest(tick)
                if tick > self.config.start and (self._last_tick is None
                                                 or tick > self._last_tick):
                    self._process(tick, present, cleared)
                    cleared = False
                tick += HOUR
            if self._last_tick == self.config.end:
                status = "COMPLETE"
            self._append_segment()
        except PaperIntegrityError as exc:
            self._write_summary("HALTED_INTEGRITY", self._halt_summary(str(exc)))
            raise
        return self._write_summary(status)

    def _accumulate(self, day: date, entries: int, exits: int, reasons: Iterable[str]) -> None:
        if self._day != day:
            self._day, self._acc = day, _DayAcc()
        self._acc.entries += entries
        self._acc.exits += exits
        self._acc.ticks += 1
        self._acc.reasons.update(reasons)

    def _audit(self, decision: RiskDecision) -> None:
        self._risk.append(_audit_line(decision, self._risk.count + 1, self._risk.head))

    def _submit(self, decision: RiskDecision, side: Side, qty: Decimal, tick: datetime,
                bar_id: str, price: Decimal, reason: str) -> dict[str, object]:
        """The only path to the broker: the decision is audited first."""
        self._audit(decision)
        intent = OrderIntent.create(run_id=self.run_id, symbol=decision.symbol, side=side,
                                    quantity=qty, decided_at=tick, source_event_id=bar_id,
                                    reference_price=price, reason=reason)
        record = self.broker.submit(intent, decision)
        return {"order": record.client_order_id, "status": record.status.value,
                "broker_reason": record.reason.value}

    def _process(self, tick: datetime, present: dict[str, Candle], cleared: bool) -> None:
        cfg = self.config
        self._check_integrity()
        actions: list[dict[str, object]] = []
        reasons: set[str] = set()
        entries = exits = 0
        # 1. execute orders decided at the previous tick on this bar's open
        for symbol in cfg.symbols:
            bar = present.get(symbol)
            if bar is None:
                continue
            for rec in self.broker.on_bar(ExecutionBar.from_candle(bar)):
                actions.append({"type": "ORDER_UPDATE", "symbol": symbol,
                                "order": rec.client_order_id, "status": rec.status.value,
                                "broker_reason": rec.reason.value,
                                "fill_price": None if rec.fill_price is None
                                else str(rec.fill_price)})
        # 2. mark (every tick while holding, and at every daily close)
        held = self.ledger.positions
        if held or tick.hour == 0:
            self.ledger.mark(tick, {s: self._last_close[s] for s in held})
        self._check_integrity()
        # 3. kill switch
        if cleared:
            actions.append({"type": "KILL_SWITCH_CLEARED_BY_OPERATOR",
                            "causes": list(self._kill)})
            self._kill = []
        if (self.run_dir / KILL_FILE).exists() and "MANUAL" not in self._kill:
            self._kill.append("MANUAL")
        missing = [s for s in cfg.symbols if s not in present]
        if missing and "DATA_STALE" not in self._kill:
            self._kill.append("DATA_STALE")
        if missing:
            reasons.add("DATA_STALE")
        pending = {r.intent.symbol for r in self.broker.open_orders()}
        equity = self.ledger.equity
        exiting: set[str] = set()
        # 4. intraday stop on the hourly close. A position whose last sell was
        # refused by an exchange minimum (dust) is retried once a day, not hourly.
        dust = self._dust()
        for symbol, pos in sorted(self.ledger.positions.items()):
            bar = present.get(symbol)
            if bar is None or symbol in pending or not stop_hit(bar.close, pos.stop_price):
                continue
            if symbol in dust and tick.hour != 0:
                reasons.add(POSITION_BELOW_MINIMUM)
                continue
            decision = self.engines[symbol].record_exit(
                symbol=symbol, source_event_id=bar.source_event_id, decided_at=tick,
                reference_price=bar.close, quantity=pos.quantity, stop_hit=True,
                stop_price=pos.stop_price, equity_quote=equity)
            act = self._submit(decision, Side.SELL, pos.quantity, tick, bar.source_event_id,
                               bar.close, "STOP_EXIT")
            actions.append({"type": "STOP_EXIT", "symbol": symbol, **act})
            exiting.add(symbol)
            if act["status"] != OrderStatus.REJECTED.value:
                exits += 1
            else:
                reasons.add(f"BROKER_{act['broker_reason']}")
        # 5. daily decision
        if tick.hour == 0:
            self._daily_decision(tick, present, pending, exiting, actions, reasons)
            entries += sum(1 for a in actions if a["type"] == "ENTRY"
                           and a.get("status") not in (None, OrderStatus.REJECTED.value))
            exits += sum(1 for a in actions if a["type"] == "STRATEGY_EXIT"
                         and a.get("status") != OrderStatus.REJECTED.value)
        if self._kill:
            reasons.add(KILL_SWITCH_ACTIVE)
        if tick == cfg.end:
            for rec in self.broker.expire_pending(tick):
                actions.append({"type": "ORDER_UPDATE", "symbol": rec.intent.symbol,
                                "order": rec.client_order_id, "status": rec.status.value,
                                "broker_reason": rec.reason.value, "fill_price": None})
        # 6. commit: journal (day close), then the tick line
        day = (tick - _TICK).date()
        self._accumulate(day, entries, exits, reasons)
        if tick.hour == 0 or tick == cfg.end:
            self._write_journal_day()
        sorted_reasons = sorted(reasons)
        line = _canonical({
            "schema": TICK_SCHEMA, "sequence": self._ticks.count + 1,
            "prev_sha256": self._ticks.head, "run_id": self.run_id,
            "tick_utc": _stamp(tick), "day_utc": day.isoformat(),
            "bars": [[s, present[s].source_event_id, str(present[s].close)]
                     for s in cfg.symbols if s in present],
            "missing": missing, "kill_switch": list(self._kill), "actions": actions,
            "entries": entries, "exits": exits, "reasons": sorted_reasons,
            "cash": str(self.ledger.cash), "equity": str(self.ledger.equity),
            "heads": self._heads(include_ticks=False),
        })
        self._ticks.append(line)
        self._last_tick = tick

    def _daily_decision(self, tick: datetime, present: dict[str, Candle], pending: set[str],
                        exiting: set[str], actions: list, reasons: set[str]) -> None:
        cfg = self.config
        day = (tick - DAY).date()
        complete = all(self._daily[s] and self._daily[s][-1].day == day and s in present
                       for s in cfg.symbols)
        if not complete:
            reasons.add(DATA_INCOMPLETE_DAY)
            return
        history = MappingProxyType({s: tuple(self._daily[s]) for s in cfg.symbols})
        if min(len(v) for v in history.values()) < self.strategy.warmup_days:
            reasons.add(WARMUP)
            return
        try:
            raw = self.strategy.decide(history)
            target = None if raw is None else check_target(raw, cfg.symbols)
        except (ValueError, TypeError, ArithmeticError) as exc:
            reasons.add(INVALID_TARGET)
            actions.append({"type": "INVALID_TARGET", "detail": str(exc)[:200]})
            target = {}  # an invalid target is treated as cash
        if target is None:
            reasons.add(WARMUP)
            return
        actions.append({"type": "TARGET", "weights": [[s, str(target.get(s, _ZERO))]
                                                       for s in cfg.symbols]})
        if not any(target.values()):
            reasons.add(STRATEGY_TARGET_CASH)
        equity = self.ledger.equity
        positions = self.ledger.positions
        # exits first: target zero while holding
        for symbol in cfg.symbols:
            pos = positions.get(symbol)
            if pos is None or target.get(symbol, _ZERO) > 0 or symbol in exiting:
                continue
            if symbol in pending:
                reasons.add(ORDER_PENDING)
                continue
            bar = present[symbol]
            decision = self.engines[symbol].record_exit(
                symbol=symbol, source_event_id=bar.source_event_id, decided_at=tick,
                reference_price=bar.close, quantity=pos.quantity, stop_hit=False,
                stop_price=pos.stop_price, equity_quote=equity)
            act = self._submit(decision, Side.SELL, pos.quantity, tick, bar.source_event_id,
                               bar.close, "STRATEGY_EXIT")
            actions.append({"type": "STRATEGY_EXIT", "symbol": symbol, **act})
            exiting.add(symbol)
            if act["status"] == OrderStatus.REJECTED.value:
                reasons.add(f"BROKER_{act['broker_reason']}")
        # entries: flat symbols with a positive target
        extra: list[OpenPosition] = []
        for symbol in cfg.symbols:
            weight = target.get(symbol, _ZERO)
            if weight <= 0:
                continue
            if symbol in positions:
                reasons.add(HOLDING)
                continue
            if symbol in pending:
                reasons.add(ORDER_PENDING)
                continue
            if self._kill:
                actions.append({"type": "ENTRY_SKIPPED", "symbol": symbol,
                                "reason": KILL_SWITCH_ACTIVE})
                continue
            if tick == cfg.end:
                reasons.add(LAST_TICK_NO_ENTRY)
                continue
            if self.entry_filter is not None and not self._filter(symbol, history, actions):
                reasons.add(FILTER_VETO)
                actions.append({"type": "ENTRY_SKIPPED", "symbol": symbol,
                                "reason": FILTER_VETO})
                continue
            bar = present[symbol]
            rules = self.engines[symbol].rules
            with localcontext() as ctx:
                ctx.prec = PRECISION
                wanted = _floor(weight * equity / bar.close, rules.quantity_step)
            if wanted <= 0:
                reasons.add(f"RISK_{RiskReason.BELOW_EXCHANGE_MINIMUM.value}")
                actions.append({"type": "ENTRY_SKIPPED", "symbol": symbol,
                                "reason": "TARGET_BELOW_ONE_LOT_STEP"})
                continue
            snapshot = self.ledger.to_account_snapshot(
                exclude=exiting, extra=extra, daily=cfg.policy.daily is not None)
            decision = self.engines[symbol].evaluate_entry(EntryRequest(
                symbol, bar.source_event_id, tick, bar.close, self._atr[symbol], wanted,
                snapshot))
            if decision.verdict is RiskVerdict.REJECTED:
                self._audit(decision)
                reasons.update(f"RISK_{r.value}" for r in decision.reasons)
                actions.append({"type": "ENTRY", "symbol": symbol, "risk": "REJECTED",
                                "risk_reasons": [r.value for r in decision.reasons],
                                "wanted": str(wanted)})
                continue
            act = self._submit(decision, Side.BUY, decision.approved_quantity, tick,
                               bar.source_event_id, bar.close, "ENTRY")
            actions.append({"type": "ENTRY", "symbol": symbol, "risk": decision.verdict.value,
                            "risk_reasons": [r.value for r in decision.reasons],
                            "wanted": str(wanted), "quantity": str(decision.approved_quantity),
                            "stop_price": str(decision.stop_price), **act})
            if act["status"] == OrderStatus.REJECTED.value:
                reasons.add(f"BROKER_{act['broker_reason']}")
            else:
                extra.append(OpenPosition(symbol, decision.approved_quantity, bar.close,
                                          bar.close, decision.stop_price))
        if not any(a["type"] in ("ENTRY", "STRATEGY_EXIT") for a in actions):
            reasons.add(NO_NEW_ENTRY_INTENT)

    def _filter(self, symbol: str, history: Mapping[str, tuple[DailyBar, ...]],
                actions: list) -> bool:
        """Ask the entry filter; its decision and input hash go to the tick log.
        An exception or a malformed answer is a veto (fail closed)."""
        name = self.config.entry_filter
        try:
            verdict = self.entry_filter.decide(symbol, history)
            if not isinstance(verdict, FilterDecision):
                raise TypeError("filter must return FilterDecision")
            row = {"allow": verdict.allow, "reason": verdict.reason,
                   "input_sha256": verdict.input_sha256,
                   "input_summary": verdict.input_summary[:200]}
        except Exception as exc:  # any filter failure is a veto
            row = {"allow": False, "reason": "FILTER_ERROR", "input_sha256": None,
                   "input_summary": f"{type(exc).__name__}: {exc}"[:200]}
        actions.append({"type": "FILTER", "symbol": symbol, "filter": name, **row})
        return row["allow"]

    def _dust(self) -> set[str]:
        """Held symbols whose latest order is a SELL refused by a minimum filter."""
        last: dict[str, object] = {}
        for record in self.broker.orders():
            last[record.intent.symbol] = record
        return {s for s, r in last.items() if s in self.ledger.positions
                and r.intent.side is Side.SELL and r.status is OrderStatus.REJECTED
                and r.reason in MINIMUM_BROKER_REASONS}

    def _write_journal_day(self) -> None:
        acc = self._acc
        record = DailyRecord(
            self._day, "+".join(self.config.symbols),
            DayOutcome.TRADED if acc.entries + acc.exits else DayOutcome.NO_TRADE,
            acc.entries, acc.exits, acc.ticks, tuple(sorted(acc.reasons)),
            self.config.policy.policy_sha256)
        self._journal.append(_journal_line(record, self._journal.count + 1, self._journal.head))

    # --- monitoring ---------------------------------------------------------------

    def _halt_summary(self, detail: str) -> dict[str, object]:
        return {"schema": SUMMARY_SCHEMA, "run_id": self.run_id, "status": "HALTED_INTEGRITY",
                "detail": detail[:300], "strategy": self.config.strategy,
                "last_tick_utc": None if self._last_tick is None else _stamp(self._last_tick),
                "kill_switch": {"engaged": True, "causes": self._kill + ["INTEGRITY"],
                                "exits_only": False, "halted": True},
                "notice": "State can no longer be trusted; nothing more was written."}

    def summary(self, status: str) -> dict[str, object]:
        orders = self.broker.orders()
        by_status = Counter(r.status.value for r in orders)
        broker_rej = Counter(r.reason.value for r in orders
                             if r.status is OrderStatus.REJECTED)
        min_broker = sum(1 for r in orders if r.status is OrderStatus.REJECTED
                         and r.reason in MINIMUM_BROKER_REASONS)
        verdicts: Counter[str] = Counter()
        risk_rej: Counter[str] = Counter()
        actions: Counter[str] = Counter()
        text = self._path("risk").read_text(encoding="utf-8")
        for line in text.splitlines():
            data = json.loads(line)
            verdicts[data["verdict"]] += 1
            actions[data["action"]] += 1
            if data["verdict"] == RiskVerdict.REJECTED.value:
                risk_rej.update(data["reasons"])
        min_risk = risk_rej.get(RiskReason.BELOW_EXCHANGE_MINIMUM.value, 0)
        peak = self.ledger.deposit
        max_dd = _ZERO
        with localcontext() as ctx:
            ctx.prec = PRECISION
            for event in self.ledger.events:
                if event.kind.value != "MARK":
                    continue
                eq = Decimal(json.loads(event.line)["equity_after"])
                peak = max(peak, eq)
                max_dd = max(max_dd, (peak - eq) / peak)
            ret = self.ledger.equity / self.ledger.deposit - 1
        days = Counter()
        jtext = self._path("journal").read_text(encoding="utf-8")
        for line in jtext.splitlines():
            days[json.loads(line)["outcome"]] += 1
        btc = None
        start_btc = self._bars.get("BTCUSDT", {}).get(self.config.start)
        if start_btc is not None and self._last_tick is not None:
            last_btc = self._bars["BTCUSDT"].get(self._last_tick)
            if last_btc is not None:
                with localcontext() as ctx:
                    ctx.prec = PRECISION
                    btc = str(+(last_btc.close / start_btc.close - 1))
        data = {
            "schema": SUMMARY_SCHEMA, "run_id": self.run_id, "status": status,
            "strategy": self.config.strategy, "strategy_status": self.strategy.status,
            "capital_virtual_quote": str(self.config.capital),
            "last_tick_utc": None if self._last_tick is None else _stamp(self._last_tick),
            "equity_marked_quote": str(self.ledger.equity), "cash_quote": str(self.ledger.cash),
            "positions": [[s, str(p.quantity), str(p.average_price), None if p.stop_price
                           is None else str(p.stop_price)]
                          for s, p in sorted(self.ledger.positions.items())],
            "return_fraction": str(ret), "max_drawdown_fraction_marked": str(max_dd),
            "realized_pnl_quote": str(self.ledger.realized_pnl),
            "fees_paid_quote_estimated": str(self.ledger.fees_paid),
            "benchmarks": {"cash_return_fraction": "0",
                           "btc_price_return_fraction_no_costs": btc},
            "orders_by_status": dict(sorted(by_status.items())),
            "broker_rejections_by_reason": dict(sorted(broker_rej.items())),
            "risk_decisions_by_action": dict(sorted(actions.items())),
            "risk_decisions_by_verdict": dict(sorted(verdicts.items())),
            "risk_rejections_by_reason": dict(sorted(risk_rej.items())),
            "minimum_order_refusals": {"risk_below_exchange_minimum": min_risk,
                                       "broker_minimum_filters": min_broker,
                                       "total": min_risk + min_broker},
            "journal_days": dict(sorted(days.items())),
            "positions_below_exchange_minimum": sorted(self._dust()),
            "kill_switch": {"engaged": bool(self._kill), "causes": list(self._kill),
                            "exits_only": bool(self._kill)},
            "dataset_sha256": self.dataset_sha256, "filters_sha256": self.filters.file_sha256,
            "policy_sha256": self.config.policy.policy_sha256,
            "heads": self._heads(),
            "limits": ["OFFLINE_SIMULATION_ONLY", "DECLARED_FILTERS_UNVERIFIED",
                       "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED", "NO_PARTIAL_FILLS_NO_BOOK",
                       "EXERCISE_STRATEGIES_NOT_CANDIDATES", "NO_TRADING_AUTHORIZATION"],
        }
        if self.entry_filter is not None:
            data["entry_filter"] = {"name": self.config.entry_filter,
                                    "status": self.entry_filter.status,
                                    "decisions": dict(sorted(self._filter_counts().items()))}
        return data

    def _filter_counts(self) -> Counter:
        counts: Counter[str] = Counter()
        for line in self._path("ticks").read_text(encoding="utf-8").splitlines():
            for action in json.loads(line)["actions"]:
                if action["type"] == "FILTER":
                    counts["ALLOW" if action["allow"] else "VETO"] += 1
        return counts

    def _write_summary(self, status: str, data: dict[str, object] | None = None
                       ) -> dict[str, object]:
        data = self.summary(status) if data is None else data
        target = self.run_dir / "summary.json"
        tmp = self.run_dir / "summary.json.tmp"
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                       newline="\n")
        os.replace(tmp, target)
        return data


def run_paper(config: PaperConfig, filters: DeclaredFilters,
              candles: Mapping[str, tuple[Candle, ...]], run_dir: Path, *,
              until: datetime | None = None, clear_kill_switch: bool = False,
              dataset_sha256: str = "", faults: FaultInjection = NO_FAULTS
              ) -> dict[str, object]:
    """Create or resume the run in `run_dir` and process it up to `until`."""
    loop = PaperLoop(config, filters, candles, run_dir, dataset_sha256=dataset_sha256,
                     faults=faults).open()
    return loop.run(until=until, clear_kill_switch=clear_kill_switch)


# --- data (public 1h archives already collected, up to 2024) ---------------------

def load_hourly_candles(data_dir: Path, symbols: Iterable[tuple[str, str, str]],
                        first_month: str, last_month: str
                        ) -> tuple[dict[str, tuple[Candle, ...]], str]:
    """Read `data_dir/spot_1h/SYMBOL/SYMBOL-1h-YYYY-MM.zip` (+ .CHECKSUM) with
    the strict TB-010-A reader. `symbols` = (symbol, base, quote). Returns the
    candles and a dataset SHA-256 over the file names and ZIP digests. Months
    from 2025-01 on are refused (sealed). Local files only."""
    from .tb010_public_data import PublicFile, parse_hourly, plan_public_files

    out: dict[str, tuple[Candle, ...]] = {}
    digest = hashlib.sha256()
    for symbol, base, quote in symbols:
        pair = SpotSymbol("BINANCE", symbol, base, quote)
        series: list[Candle] = []
        for item in plan_public_files("spot_1h", symbol, first_month, last_month):
            assert isinstance(item, PublicFile)
            folder = Path(data_dir) / "spot_1h" / symbol
            zip_path = folder / item.zip_name
            if not zip_path.exists():
                raise ValueError(f"missing {zip_path}")
            raw = zip_path.read_bytes()
            digest.update(item.zip_name.encode())
            digest.update(hashlib.sha256(raw).digest())
            bars, _dropped = parse_hourly(item, zip_path,
                                          zip_path.with_name(item.zip_name + ".CHECKSUM"))
            for b in bars:
                opened = datetime.fromtimestamp(b.open_ms / 1000, tz=timezone.utc)
                series.append(Candle(pair, HOUR, opened, opened + HOUR, b.open, b.high, b.low,
                                     b.close, b.base_volume, b.quote_volume,
                                     "data.binance.vision/spot_1h",
                                     f"{symbol}:1h:{b.open_ms}", True))
        out[symbol] = tuple(series)
    return out, digest.hexdigest()

