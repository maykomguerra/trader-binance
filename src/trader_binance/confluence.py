"""TB-009: confluence decision funnel as a StrategySpec plugin (offline only).

Implements layers C1-C4 of TB-ARCH-002 (D-021); C5 is the unchanged
independent `RiskEngine` (TB-007-A + TB-009-A daily stop/target), applied by
the evaluator, never seen by this module.

    C1 regime   -> RegimeSeries label known at the decision (else NO_TRADE)
    C2 setup    -> first declared setup that fires, with invalidation/target
    C3 votes    -> equal votes (+1/0/-1) of <= 5 fixed components; enter only
                   if sum >= k AND expected reward:risk after costs >= minimum
    C4 context  -> declared event calendar: VETO or REDUCE, never a trigger

NO_TRADE is the default and every decision carries its reason. Layers only
restrict: a later layer can never turn an earlier NO_TRADE into an entry.
The funnel does not see the daily target or stop, so a bad day never makes it
"try harder". Spot long/flat only (D-001).

Every decision reads only the last `lookback_bars` admitted candles, so its
cost is bounded and its result does not depend on how much older history the
caller happens to hold (anchor-independent). Nothing here claims an edge:
each component, the combination and the timeframe must pass the
pre-registered tests (TB-009-D) before any use, with 2025 sealed.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from enum import Enum
from pathlib import Path
from typing import Protocol, runtime_checkable

from .indicators import atr_wilder, sma_close
from .market import Candle, _decimal, _utc
from .market_structure import (
    PivotKind, StructureTrend, breaks_last_low, confirmed_pivots, dow_trend,
    last_pivot, last_up_swing, nearest_touched_level,
)
from .regime import Direction, RegimeSeries, dmi_no_trend, dmi_series
from .risk_engine import RiskAction, RiskVerdict
from .strategy_plugin import DecisionState, StrategyComparison

_PRECISION = 34
_ZERO = Decimal(0)
_ONE = Decimal(1)
_HALF = Decimal("0.5")
_BPS = Decimal(10_000)
MAX_COMPONENTS = 5
GENESIS = "0" * 64
_SCHEMA = "TB-DECISION-RECORD/v1"
_FIB_RATIOS = (Decimal("0.382"), Decimal("0.5"), Decimal("0.618"))
FIB_PLACEBO_RATIOS = (Decimal("0.45"), Decimal("0.55"))


def _int(value: int, name: str, low: int, high: int = 1000) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be integer in [{low}, {high}]")
    return value


def _ema_series(values: list[Decimal], period: int) -> list[Decimal | None]:
    """SMA-seeded EMA of a value list (same rule as `ema_close`)."""
    out: list[Decimal | None] = [None] * len(values)
    if len(values) < period:
        return out
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        alpha = Decimal(2) / Decimal(period + 1)
        ema = sum(values[:period], _ZERO) / Decimal(period)
        out[period - 1] = +ema
        for i in range(period, len(values)):
            ema = alpha * values[i] + (_ONE - alpha) * ema
            out[i] = +ema
    return out


# --- C3 components: each returns +1 (for), 0 (neutral) or -1 (against) ------


@dataclass(frozen=True, slots=True)
class Vote:
    component: str
    value: int
    detail: str


@runtime_checkable
class Component(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def warmup_bars(self) -> int: ...

    def vote(self, bars: tuple[Candle, ...]) -> Vote: ...


@dataclass(frozen=True, slots=True)
class DowStructureVote:
    """Dow: +1 higher highs and lows, -1 lower highs and lows, else 0."""

    pivot_k: int = 3

    def __post_init__(self) -> None:
        _int(self.pivot_k, "pivot_k", 1, 50)

    name = property(lambda self: f"dow_k{self.pivot_k}")
    warmup_bars = property(lambda self: 4 * self.pivot_k + 4)

    def vote(self, bars: tuple[Candle, ...]) -> Vote:
        trend = dow_trend(confirmed_pivots(bars, self.pivot_k, as_of=bars[-1].close_time))
        value = {StructureTrend.UP: 1, StructureTrend.DOWN: -1}.get(trend, 0)
        return Vote(self.name, value, trend.value)


@dataclass(frozen=True, slots=True)
class SmaTrendVote:
    """Close above the SMA(period) -> +1, below -> -1 (Faber/Brock style)."""

    period: int = 50

    def __post_init__(self) -> None:
        _int(self.period, "period", 2)

    name = property(lambda self: f"sma{self.period}")
    warmup_bars = property(lambda self: self.period)

    def vote(self, bars: tuple[Candle, ...]) -> Vote:
        sma = sma_close(bars, self.period, as_of=bars[-1].close_time).value
        close = bars[-1].close
        return Vote(self.name, 1 if close > sma else -1 if close < sma else 0, str(sma))


@dataclass(frozen=True, slots=True)
class ImpulseVote:
    """Elder Impulse (G2): EMA and MACD histogram both rising -> +1, both
    falling -> -1 (the classic "no buying" veto), otherwise 0."""

    ema_period: int = 13
    fast: int = 12
    slow: int = 26
    signal: int = 9

    def __post_init__(self) -> None:
        _int(self.ema_period, "ema_period", 2)
        _int(self.fast, "fast", 2)
        _int(self.slow, "slow", 3)
        _int(self.signal, "signal", 2)
        if self.fast >= self.slow:
            raise ValueError("fast must be shorter than slow")

    name = property(lambda self: f"impulse{self.ema_period}")
    warmup_bars = property(lambda self: max(self.ema_period, self.slow + self.signal) + 1)

    def vote(self, bars: tuple[Candle, ...]) -> Vote:
        closes = [b.close for b in bars]
        ema = _ema_series(closes, self.ema_period)
        fast, slow = _ema_series(closes, self.fast), _ema_series(closes, self.slow)
        macd = [f - s for f, s in zip(fast, slow) if f is not None and s is not None]
        sig = _ema_series(macd, self.signal)
        if len(macd) < self.signal + 1 or ema[-2] is None or sig[-2] is None:
            return Vote(self.name, 0, "WARMUP")
        hist_now, hist_prev = macd[-1] - sig[-1], macd[-2] - sig[-2]
        ema_up, ema_down = ema[-1] > ema[-2], ema[-1] < ema[-2]
        if ema_up and hist_now > hist_prev:
            return Vote(self.name, 1, "GREEN")
        if ema_down and hist_now < hist_prev:
            return Vote(self.name, -1, "RED")
        return Vote(self.name, 0, "BLUE")


@dataclass(frozen=True, slots=True)
class DmiTrendVote:
    """DMI (G3): trending and DI+ > DI- -> +1; trending and DI- > DI+ -> -1;
    no trend -> 0."""

    period: int = 14

    def __post_init__(self) -> None:
        _int(self.period, "period", 2)

    name = property(lambda self: f"dmi{self.period}")
    warmup_bars = property(lambda self: 2 * self.period + 2)

    def vote(self, bars: tuple[Candle, ...]) -> Vote:
        value = dmi_series(bars, self.period)[-1]
        if value is None or dmi_no_trend(value):
            return Vote(self.name, 0, "NO_TREND")
        if value.plus_di > value.minus_di:
            return Vote(self.name, 1, "TREND_UP")
        if value.minus_di > value.plus_di:
            return Vote(self.name, -1, "TREND_DOWN")
        return Vote(self.name, 0, "TIE")


# --- C2 setups: why enter and where the idea is invalidated ------------------


@dataclass(frozen=True, slots=True)
class SetupSignal:
    setup_id: str
    as_of: datetime
    reference_price: Decimal
    invalidation_price: Decimal
    target_price: Decimal
    detail: str


@runtime_checkable
class Setup(Protocol):
    @property
    def setup_id(self) -> str: ...

    @property
    def warmup_bars(self) -> int: ...

    def signal(self, bars: tuple[Candle, ...]) -> SetupSignal | None: ...


@dataclass(frozen=True, slots=True)
class FibPullbackSetup:
    """Pullback in the last confirmed up-swing that touches a Fibonacci level
    and closes back above it. Invalidation: the swing low. Target: extension
    L + e x (H - L). With `FIB_PLACEBO_RATIOS` it is the mandatory placebo."""

    pivot_k: int = 3
    ratios: tuple[Decimal, ...] = _FIB_RATIOS
    tolerance_atr: Decimal = Decimal("0.25")
    atr_period: int = 14
    target_extension: Decimal = Decimal("1.272")
    label: str = "fib_pullback"

    def __post_init__(self) -> None:
        _int(self.pivot_k, "pivot_k", 1, 50)
        _int(self.atr_period, "atr_period", 1)
        _decimal(self.tolerance_atr, "tolerance_atr", positive=False)
        _decimal(self.target_extension, "target_extension", positive=True)
        if self.target_extension <= _ONE:
            raise ValueError("target_extension must be > 1")
        if not self.ratios or not all(isinstance(r, Decimal) and 0 < r < 1 for r in self.ratios):
            raise ValueError("ratios must be Decimals in (0, 1)")

    setup_id = property(lambda self: self.label)
    warmup_bars = property(lambda self: max(4 * self.pivot_k + 4, self.atr_period + 1))

    def signal(self, bars: tuple[Candle, ...]) -> SetupSignal | None:
        bar = bars[-1]
        swing = last_up_swing(confirmed_pivots(bars, self.pivot_k, as_of=bar.close_time))
        if swing is None or not swing.low.price < bar.close < swing.high.price:
            return None
        if len(bars) < self.atr_period + 1:
            return None
        atr = atr_wilder(bars, self.atr_period, as_of=bar.close_time).value
        ratio = nearest_touched_level(bar, swing, self.ratios, atr, self.tolerance_atr)
        if ratio is None:
            return None
        return SetupSignal(self.setup_id, bar.close_time, bar.close, swing.low.price,
                           swing.extension(self.target_extension), f"fib{ratio}")


@dataclass(frozen=True, slots=True)
class BreakoutSetup:
    """Close crosses above the last confirmed HIGH (Dow continuation).
    Invalidation: last confirmed LOW. Target: measured move H + (H - L)."""

    pivot_k: int = 3

    def __post_init__(self) -> None:
        _int(self.pivot_k, "pivot_k", 1, 50)

    setup_id = property(lambda self: "breakout")
    warmup_bars = property(lambda self: 4 * self.pivot_k + 4)

    def signal(self, bars: tuple[Candle, ...]) -> SetupSignal | None:
        if len(bars) < 2:
            return None
        bar, prev = bars[-1], bars[-2]
        pivots = confirmed_pivots(bars, self.pivot_k, as_of=bar.close_time)
        high, low = last_pivot(pivots, PivotKind.HIGH), last_pivot(pivots, PivotKind.LOW)
        if high is None or low is None or not prev.close <= high.price < bar.close:
            return None
        if low.price >= bar.close or low.price >= high.price:
            return None
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            target = +(high.price + (high.price - low.price))
        if target <= bar.close:
            return None
        return SetupSignal(self.setup_id, bar.close_time, bar.close, low.price, target,
                           f"above {high.price}")


# --- C4 context: declared events, point in time ------------------------------


class ContextEffect(str, Enum):
    NONE = "NONE"
    REDUCE = "REDUCE"
    VETO = "VETO"


@dataclass(frozen=True, slots=True)
class EventWindow:
    """A known event (e.g. FOMC). It may only act once it was published."""

    kind: str
    source: str
    published_at: datetime
    start: datetime
    end: datetime
    effect: ContextEffect

    def __post_init__(self) -> None:
        for name in ("kind", "source"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} required")
        for name in ("published_at", "start", "end"):
            object.__setattr__(self, name, _utc(getattr(self, name), name))
        if self.end <= self.start:
            raise ValueError("event window must have positive duration")
        if not isinstance(self.effect, ContextEffect) or self.effect is ContextEffect.NONE:
            raise ValueError("effect must be REDUCE or VETO")


@dataclass(frozen=True, slots=True)
class ContextAssessment:
    effect: ContextEffect
    events: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EventCalendar:
    events: tuple[EventWindow, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.events, tuple) or not all(
                isinstance(e, EventWindow) for e in self.events):
            raise ValueError("events must be a tuple of EventWindow")

    def assess(self, decided_at: datetime) -> ContextAssessment:
        when = _utc(decided_at, "decided_at")
        active = [e for e in self.events
                  if e.published_at <= when and e.start <= when < e.end]
        if any(e.effect is ContextEffect.VETO for e in active):
            effect = ContextEffect.VETO
        elif active:
            effect = ContextEffect.REDUCE
        else:
            effect = ContextEffect.NONE
        return ContextAssessment(effect, tuple(sorted(e.kind for e in active)))


# --- The funnel ---------------------------------------------------------------


class Stage(str, Enum):
    WARMUP = "WARMUP"
    REGIME = "C1_REGIME"
    SETUP = "C2_SETUP"
    CONFLUENCE = "C3_CONFLUENCE"
    CONTEXT = "C4_CONTEXT"
    RISK = "C5_RISK"
    CANDIDATE = "CANDIDATE"      # passed C1-C4; C5 still decides
    HOLDING = "HOLDING"
    NOT_ADMITTED = "NOT_ADMITTED"
    RISK_STOP = "RISK_STOP"


class Verdict(str, Enum):
    ENTER = "ENTER"
    NO_TRADE = "NO_TRADE"
    HOLD = "HOLD"
    EXIT = "EXIT"


@dataclass(frozen=True, slots=True)
class FunnelDecision:
    decided_at: datetime
    stage: Stage
    verdict: Verdict
    reasons: tuple[str, ...]
    exposure: Decimal
    regime: str | None = None
    setup: SetupSignal | None = None
    votes: tuple[Vote, ...] = ()
    score: int | None = None
    expected_rr: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ConfluenceFunnel:
    """The funnel as one pre-registrable variant (hashable StrategySpec)."""

    variant_label: str
    setups: tuple[Setup, ...]
    components: tuple[Component, ...]
    min_score: int
    min_reward_risk: Decimal
    cost_bps_per_side: Decimal
    base_quantity: Decimal
    regime: RegimeSeries | None = None
    allowed_directions: frozenset[Direction] = frozenset({Direction.UP})
    require_trending: bool = False
    context: EventCalendar | None = None
    exit_pivot_k: int = 3
    lookback_bars: int = 300

    def __post_init__(self) -> None:
        if not isinstance(self.variant_label, str) or not self.variant_label.strip():
            raise ValueError("variant_label required")
        if (not isinstance(self.setups, tuple) or not self.setups
                or not all(isinstance(s, Setup) for s in self.setups)):
            raise ValueError("setups must be a non-empty tuple of Setup")
        if (not isinstance(self.components, tuple)
                or len(self.components) > MAX_COMPONENTS
                or not all(isinstance(c, Component) for c in self.components)):
            raise ValueError(f"components must be a tuple of <= {MAX_COMPONENTS} Component")
        if len({c.name for c in self.components}) != len(self.components):
            raise ValueError("component names must be unique")
        _int(self.min_score, "min_score", 0, MAX_COMPONENTS)
        if self.min_score > len(self.components):
            raise ValueError("min_score cannot exceed the number of components")
        _decimal(self.min_reward_risk, "min_reward_risk", positive=False)
        _decimal(self.cost_bps_per_side, "cost_bps_per_side", positive=False)
        _decimal(self.base_quantity, "base_quantity", positive=True)
        if self.regime is not None and not isinstance(self.regime, RegimeSeries):
            raise ValueError("regime must be RegimeSeries or None")
        if (not isinstance(self.allowed_directions, frozenset) or not self.allowed_directions
                or not all(isinstance(d, Direction) for d in self.allowed_directions)):
            raise ValueError("allowed_directions must be a non-empty frozenset of Direction")
        if Direction.DOWN in self.allowed_directions:
            raise ValueError("Spot long-only funnel cannot allow a DOWN regime")
        if not isinstance(self.require_trending, bool):
            raise ValueError("require_trending must be bool")
        if self.context is not None and not isinstance(self.context, EventCalendar):
            raise ValueError("context must be EventCalendar or None")
        _int(self.exit_pivot_k, "exit_pivot_k", 1, 50)
        _int(self.lookback_bars, "lookback_bars", 2, 1000)
        needed = max([s.warmup_bars for s in self.setups]
                     + [c.warmup_bars for c in self.components] + [4 * self.exit_pivot_k + 4])
        if needed > self.lookback_bars:
            raise ValueError("lookback_bars is shorter than a setup/component warmup")

    family = property(lambda self: "confluence")
    variant_id = property(lambda self: self.variant_label)
    warmup_bars = property(lambda self: self.lookback_bars)

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        return (
            ("setups", ",".join(s.setup_id for s in self.setups)),
            ("components", ",".join(c.name for c in self.components)),
            ("min_score", str(self.min_score)),
            ("min_reward_risk", str(self.min_reward_risk)),
            ("cost_bps_per_side", str(self.cost_bps_per_side)),
            ("regime", "off" if self.regime is None else
             (self.regime.labels[0].thresholds_sha256 if self.regime.labels else "empty")),
            ("allowed_directions", ",".join(sorted(d.value for d in self.allowed_directions))),
            ("require_trending", str(self.require_trending)),
            ("context_events", "off" if self.context is None else str(len(self.context.events))),
            ("exit_pivot_k", str(self.exit_pivot_k)),
            ("lookback_bars", str(self.lookback_bars)),
        )

    def _window(self, admitted: tuple[Candle, ...]) -> tuple[Candle, ...]:
        return admitted[-self.lookback_bars:]

    def _expected_rr(self, sig: SetupSignal) -> Decimal | None:
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            c = self.cost_bps_per_side / _BPS
            entry = sig.reference_price * (_ONE + c)
            reward = sig.target_price * (_ONE - c) - entry
            risk = entry - sig.invalidation_price * (_ONE - c)
            if risk <= 0:
                return None
            return +(reward / risk)

    def decide(self, admitted: tuple[Candle, ...]) -> FunnelDecision:
        """Entry decision for a FLAT position at the last admitted close."""
        bars = self._window(admitted)
        at = bars[-1].close_time

        def no(stage: Stage, *reasons: str, **kw) -> FunnelDecision:
            return FunnelDecision(at, stage, Verdict.NO_TRADE, reasons, _ZERO, **kw)

        if len(bars) < self.lookback_bars:
            return no(Stage.WARMUP, "WARMUP")
        regime_text = None
        if self.regime is not None:  # C1
            label = self.regime.at(at)
            if label is None:
                return no(Stage.REGIME, "REGIME_UNAVAILABLE")
            regime_text = f"{label.direction.value}/{label.volatility.value}" + (
                "/TREND" if label.trending else "/NO_TREND")
            if label.direction not in self.allowed_directions:
                return no(Stage.REGIME, f"REGIME_{label.direction.value}", regime=regime_text)
            if self.require_trending and not label.trending:
                return no(Stage.REGIME, "REGIME_NO_TREND", regime=regime_text)
        sig = None  # C2
        for setup in self.setups:
            sig = setup.signal(bars)
            if sig is not None:
                break
        if sig is None:
            return no(Stage.SETUP, "NO_SETUP", regime=regime_text)
        votes = tuple(c.vote(bars) for c in self.components)  # C3
        score = sum(v.value for v in votes)
        rr = self._expected_rr(sig)
        common = {"regime": regime_text, "setup": sig, "votes": votes, "score": score,
                  "expected_rr": rr}
        if score < self.min_score:
            return no(Stage.CONFLUENCE, f"SCORE_{score}_BELOW_{self.min_score}", **common)
        if rr is None:
            return no(Stage.CONFLUENCE, "INVALIDATION_NOT_BELOW_ENTRY", **common)
        if rr < self.min_reward_risk:
            return no(Stage.CONFLUENCE, "REWARD_RISK_BELOW_MINIMUM", **common)
        exposure, reasons = _ONE, ("CONFLUENCE_OK",)
        if self.context is not None:  # C4
            ctx = self.context.assess(at)
            if ctx.effect is ContextEffect.VETO:
                return no(Stage.CONTEXT, *(f"CONTEXT_VETO_{k}" for k in ctx.events), **common)
            if ctx.effect is ContextEffect.REDUCE:
                exposure, reasons = _HALF, tuple(f"CONTEXT_REDUCE_{k}" for k in ctx.events)
        return FunnelDecision(at, Stage.CANDIDATE, Verdict.ENTER, reasons, exposure, **common)

    def hold_or_exit(self, admitted: tuple[Candle, ...]) -> FunnelDecision:
        """While holding: exit on a close below the last confirmed LOW."""
        bars = self._window(admitted)
        pivots = confirmed_pivots(bars, self.exit_pivot_k, as_of=bars[-1].close_time)
        if breaks_last_low(bars[-1].close, pivots):
            return FunnelDecision(bars[-1].close_time, Stage.HOLDING, Verdict.EXIT,
                                  ("STRUCTURE_BREAK",), _ZERO)
        return FunnelDecision(bars[-1].close_time, Stage.HOLDING, Verdict.HOLD,
                              ("HOLD",), _ONE)

    def target_exposure(self, admitted: tuple[Candle, ...],
                        previous: Decimal | None) -> Decimal | None:
        if previous is not None and previous > 0:
            decision = self.hold_or_exit(admitted)
            return None if decision.verdict is Verdict.HOLD else _ZERO
        return self.decide(admitted).exposure


# --- Auditable decision records (every NO_TRADE with its reason) -------------


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    decided_at: datetime
    source_event_id: str
    symbol: str
    stage: Stage
    verdict: Verdict
    reasons: tuple[str, ...]
    regime: str | None
    setup_id: str | None
    score: int | None
    expected_rr: Decimal | None
    variant_id: str
    policy_sha256: str


def build_decision_records(
    spec: ConfluenceFunnel, bars: tuple[Candle, ...], result: StrategyComparison,
    symbol: str,
) -> tuple[DecisionRecord, ...]:
    """Replay the funnel over the evaluator's observations (pure, causal).

    `bars` must be the admitted candles the evaluation used (context + window,
    all received). Each record joins the funnel stage with the risk engine's
    verdict for the same bar, so a CANDIDATE refused by C5 is recorded as
    NO_TRADE at C5_RISK with the RISK_* reasons.
    """
    if not isinstance(spec, ConfluenceFunnel) or result.spec != spec:
        raise ValueError("result must come from evaluating this ConfluenceFunnel")
    index = {b.source_event_id: i for i, b in enumerate(bars)}
    risk = {d.source_event_id: d for d in result.risk_decisions
            if d.action is RiskAction.ENTRY}
    policy = next((d.policy_sha256 for d in result.risk_decisions), "")
    previous: Decimal | None = None
    out: list[DecisionRecord] = []

    def add(obs_id: str, at: datetime, d: FunnelDecision | None, stage: Stage,
            verdict: Verdict, reasons: tuple[str, ...]) -> None:
        out.append(DecisionRecord(
            at, obs_id, symbol, stage, verdict, reasons,
            d.regime if d else None, d.setup.setup_id if d and d.setup else None,
            d.score if d else None, d.expected_rr if d else None, spec.variant_id, policy,
        ))

    for obs in result.observations:
        if obs.state is DecisionState.WARMUP:
            add(obs.source_event_id, obs.at, None, Stage.WARMUP, Verdict.NO_TRADE, ("WARMUP",))
            continue
        if obs.state is DecisionState.NOT_ADMITTED:
            previous = None
            add(obs.source_event_id, obs.at, None, Stage.NOT_ADMITTED, Verdict.NO_TRADE,
                ("NOT_ADMITTED",))
            continue
        if obs.state is DecisionState.RISK_STOP:
            previous = _ZERO
            add(obs.source_event_id, obs.at, None, Stage.RISK_STOP, Verdict.EXIT, ("RISK_STOP",))
            continue
        i = index.get(obs.source_event_id)
        if i is None:
            raise ValueError("bars do not contain an evaluated candle")
        prefix = bars[:i + 1]
        if previous is not None and previous > 0:
            d = spec.hold_or_exit(prefix)
            add(obs.source_event_id, obs.at, d, d.stage, d.verdict, d.reasons)
        else:
            d = spec.decide(prefix)
            r = risk.get(obs.source_event_id)
            if d.verdict is Verdict.ENTER and r is not None and r.verdict is RiskVerdict.REJECTED:
                add(obs.source_event_id, obs.at, d, Stage.RISK, Verdict.NO_TRADE,
                    tuple(f"RISK_{x.value}" for x in r.reasons))
            else:
                add(obs.source_event_id, obs.at, d, d.stage, d.verdict, d.reasons)
        previous = obs.target_exposure
    return tuple(out)


def _payload(record: DecisionRecord, sequence: int, prev: str) -> str:
    return json.dumps({
        "schema": _SCHEMA, "sequence": sequence, "prev_sha256": prev,
        "decided_at": record.decided_at.isoformat(),
        "source_event_id": record.source_event_id, "symbol": record.symbol,
        "stage": record.stage.value, "verdict": record.verdict.value,
        "reasons": list(record.reasons), "regime": record.regime,
        "setup_id": record.setup_id, "score": record.score,
        "expected_rr": None if record.expected_rr is None else str(record.expected_rr),
        "variant_id": record.variant_id, "policy_sha256": record.policy_sha256,
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write_decision_records(path: Path, records: tuple[DecisionRecord, ...]) -> str:
    """Append-only style file, SHA-256 chained; returns the verified head."""
    lines, prev = [], GENESIS
    for n, record in enumerate(records, start=1):
        line = _payload(record, n, prev)
        lines.append(line)
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    path.write_text("".join(x + "\n" for x in lines), encoding="utf-8", newline="\n")
    return verify_decision_records(path)


def verify_decision_records(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        raise ValueError("decision records must end with a newline")
    prev = GENESIS
    for number, line in enumerate(text.splitlines(), start=1):
        data = json.loads(line)
        if data.get("schema") != _SCHEMA or data.get("sequence") != number:
            raise ValueError(f"schema/sequence invalid at line {number}")
        if data.get("prev_sha256") != prev:
            raise ValueError(f"hash chain broken at line {number}")
        if json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False) != line:
            raise ValueError(f"line {number} is not canonical")
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return prev


def ablation_variants(funnel: ConfluenceFunnel) -> tuple[ConfluenceFunnel, ...]:
    """Funnel minus one component at a time (k capped to what remains), for
    the TB-ARCH-002 4.2 parsimony test. Labels get "-minus-<component>"."""
    from dataclasses import replace
    out = []
    for comp in funnel.components:
        rest = tuple(c for c in funnel.components if c is not comp)
        out.append(replace(funnel, variant_label=f"{funnel.variant_label}-minus-{comp.name}",
                           components=rest, min_score=min(funnel.min_score, len(rest))))
    return tuple(out)
