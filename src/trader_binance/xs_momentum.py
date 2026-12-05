"""TB-006-F: P4 cross-sectional momentum on a multi-symbol Spot portfolio.

Implements EXACTLY the rules pre-registered in
docs/research/TB-006-F-P4-XS-MOMENTUM-PREREGISTRATION.md (D-020):

- point-in-time universe every Sunday close: the 20 eligible `*USDT` symbols
  with the highest 30-day mean quote volume (eligible = >= 90 bars in the
  current listing epoch and the last 30 daily bars all present);
- listing epochs: a gap of >= 7 missing days starts a new epoch (reused
  tickers never mix);
- signal R_F = close(t) / close(t - F) - 1; target = first K with R_F > 0;
- execution at Monday open: sells first, kept positions are not re-weighted,
  new entries ask min(equity/K, cash available / new entries) and go through
  the independent TB-007-A risk engine (2%/2xATR(20), 6% monthly, drawdown
  cut, BTC+ETH <= 50%), which may only reduce or refuse;
- risk stops checked at every daily close, executed at the next open;
- no candle at the execution open: forced sale at the last close with an
  extra 200 bps cost;
- 91-day segments ending 2024-12-30, 200 USDT fresh cash each, daily marks;
- benchmarks: BTCUSDT buy-and-hold and the weekly universe equal-weighted.

Offline research only: no network, credentials or orders. A PASS on every
computable gate is still NOT a trading authorization.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_FLOOR, Decimal, localcontext

from .offline_backtest import CostAssumptions
from .overfitting import (
    SharpeStats, annualized_sharpe, deflated_sharpe, probabilistic_sharpe,
    probability_of_backtest_overfitting, sharpe_stats,
)
from .risk_engine import (
    AccountSnapshot, EntryRequest, OpenPosition, RiskDecision, RiskEngine, RiskPolicy,
    RiskVerdict, SymbolRules,
)
from .xs_data import DailyBar

FAMILY = "xs_momentum"
_PRECISION = 34
_BPS = Decimal("10000")
_ZERO = Decimal(0)
_ONE = Decimal(1)

# --- Pre-registered constants (TB-006-F). Changing any of them is a new trial.
UNIVERSE_SIZE = 20
VOLUME_DAYS = 30
MIN_EPOCH_BARS = 90
EPOCH_GAP_DAYS = 7
SEGMENT_DAYS = 91
STUDY_END = date(2024, 12, 30)  # Monday, exclusive; 2025 SEALED
EARLIEST_START = date(2018, 1, 1)
INITIAL_CASH = Decimal("200")
DELISTING_PENALTY_BPS = Decimal("200")
MIN_NOTIONAL = Decimal("10")
QUANTITY_STEP = Decimal("0.00000001")
BTC = "BTCUSDT"
COSTS = CostAssumptions(Decimal("10"), Decimal("5"))
STRESS = (("adverse", CostAssumptions(Decimal("20"), Decimal("15"))),
          ("severe", CostAssumptions(Decimal("40"), Decimal("35"))))
REGIMES = {"bull": (2020, 2021), "bear": (2022,), "range": (2019, 2023)}
GRID = tuple((f, k) for f in (7, 14, 28) for k in (3, 5))
PRIOR_TRIALS_BEFORE_P4 = 22


@dataclass(frozen=True, slots=True)
class XsVariant:
    formation_days: int
    top_k: int

    @property
    def variant_id(self) -> str:
        return f"xsmom_f{self.formation_days}_k{self.top_k}"

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        return (("formation_days", str(self.formation_days)), ("top_k", str(self.top_k)),
                ("universe", str(UNIVERSE_SIZE)), ("rebalance", "weekly_sunday_close"))


VARIANTS = tuple(XsVariant(f, k) for f, k in GRID)
VARIANT_KEYS = frozenset((FAMILY, v.variant_id) for v in VARIANTS)


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


# --- Market panel: epochs, eligibility, ATR ---------------------------------

@dataclass(frozen=True, slots=True)
class _Symbol:
    bars: tuple[DailyBar, ...]
    index: dict[date, int]
    epoch_start: tuple[int, ...]
    volume_prefix: tuple[Decimal, ...]
    atr: tuple[Decimal | None, ...]


def _prepare(bars: tuple[DailyBar, ...], atr_period: int) -> _Symbol:
    starts: list[int] = []
    prefix = [_ZERO]
    atr: list[Decimal | None] = []
    start = 0
    tr_sum = _ZERO
    current: Decimal | None = None
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for i, bar in enumerate(bars):
            if i and (bar.day - bars[i - 1].day).days - 1 >= EPOCH_GAP_DAYS:
                start, tr_sum, current = i, _ZERO, None
            starts.append(start)
            prefix.append(prefix[-1] + bar.quote_volume)
            n = i - start  # true ranges available in this epoch
            if n >= 1:
                prev = bars[i - 1].close
                tr = max(bar.high - bar.low, abs(bar.high - prev), abs(bar.low - prev))
                if n <= atr_period:
                    tr_sum += tr
                    if n == atr_period:
                        current = tr_sum / atr_period
                else:
                    current = (current * (atr_period - 1) + tr) / atr_period
            atr.append(current)
    return _Symbol(bars, {b.day: i for i, b in enumerate(bars)}, tuple(starts),
                   tuple(prefix), tuple(atr))


@dataclass(frozen=True, slots=True)
class UniverseMember:
    symbol: str
    mean_quote_volume: Decimal
    returns: tuple[tuple[int, Decimal], ...]  # (F, R_F)

    def ret(self, formation: int) -> Decimal:
        return dict(self.returns)[formation]


class MarketPanel:
    """Read-only, causal view of all symbols' daily bars."""

    def __init__(self, series: dict[str, tuple[DailyBar, ...]], *, atr_period: int = 20,
                 formations: tuple[int, ...] = (7, 14, 28)) -> None:
        if max(formations) >= VOLUME_DAYS:
            raise ValueError("formation must fit inside the 30-bar completeness window")
        self.formations = formations
        self.symbols = {s: _prepare(b, atr_period) for s, b in sorted(series.items()) if b}
        self._weekly: dict[date, tuple[tuple[UniverseMember, ...], int]] = {}

    def bar(self, symbol: str, day: date) -> DailyBar | None:
        data = self.symbols.get(symbol)
        if data is None:
            return None
        i = data.index.get(day)
        return None if i is None else data.bars[i]

    def atr(self, symbol: str, day: date) -> Decimal | None:
        data = self.symbols[symbol]
        i = data.index.get(day)
        return None if i is None else data.atr[i]

    def last_close(self, symbol: str, day: date) -> Decimal:
        """Last close at or before `day` (for marks and forced exits)."""
        data = self.symbols[symbol]
        for back in range(0, 4000):
            i = data.index.get(day - timedelta(days=back))
            if i is not None:
                return data.bars[i].close
        raise ValueError(f"no close for {symbol} at or before {day}")

    def universe(self, sunday: date) -> tuple[tuple[UniverseMember, ...], int]:
        """(top-20 members by 30-day mean quote volume, number of eligible)."""
        if sunday in self._weekly:
            return self._weekly[sunday]
        eligible: list[UniverseMember] = []
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            for symbol, data in self.symbols.items():
                i = data.index.get(sunday)
                if i is None:
                    continue
                s = data.epoch_start[i]
                first = i - (VOLUME_DAYS - 1)
                if i - s + 1 < MIN_EPOCH_BARS or first < s:
                    continue
                if (sunday - data.bars[first].day).days != VOLUME_DAYS - 1:
                    continue  # a missing day inside the last 30
                mean = (data.volume_prefix[i + 1] - data.volume_prefix[first]) / VOLUME_DAYS
                close = data.bars[i].close
                rets = tuple((f, close / data.bars[i - f].close - 1) for f in self.formations)
                eligible.append(UniverseMember(symbol, mean, rets))
        eligible.sort(key=lambda m: (-m.mean_quote_volume, m.symbol))
        result = (tuple(eligible[:UNIVERSE_SIZE]), len(eligible))
        self._weekly[sunday] = result
        return result


# --- Portfolio simulator ----------------------------------------------------

@dataclass(slots=True)
class _Position:
    quantity: Decimal
    entry_price: Decimal
    stop_price: Decimal | None


@dataclass(frozen=True, slots=True)
class Order:
    symbol: str
    side: str  # BUY | SELL
    quantity: Decimal
    reason: str  # REBALANCE_ENTRY | REBALANCE_EXIT | RISK_STOP | EW_REBALANCE
    stop_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class PortfolioFill:
    day: date
    symbol: str
    side: str
    quantity: Decimal
    price: Decimal
    fee: Decimal
    reason: str
    forced_no_bar: bool


@dataclass(slots=True)
class SegmentRun:
    start: date
    end: date
    equity: list[tuple[date, Decimal]] = field(default_factory=list)
    fills: list[PortfolioFill] = field(default_factory=list)
    rejected: dict[str, int] = field(default_factory=dict)
    risk_decisions: list[RiskDecision] = field(default_factory=list)
    reduced_by_risk: int = 0

    @property
    def net_change(self) -> Decimal:
        return self.equity[-1][1] - INITIAL_CASH

    def returns(self) -> list[float]:
        out, prev = [], INITIAL_CASH
        for _, value in self.equity:
            out.append(float(value / prev - 1))
            prev = value
        return out

    def max_drawdown_pct(self) -> Decimal:
        peak, worst = INITIAL_CASH, _ZERO
        for _, value in self.equity:
            peak = max(peak, value)
            worst = max(worst, (peak - value) * 100 / peak)
        return worst


class _Portfolio:
    def __init__(self, panel: MarketPanel, costs: CostAssumptions, run: SegmentRun) -> None:
        self.panel, self.costs, self.run = panel, costs, run
        self.cash = INITIAL_CASH
        self.positions: dict[str, _Position] = {}
        self.pending: list[Order] = []
        self.equity = INITIAL_CASH
        self.peak = INITIAL_CASH
        self.month_start = INITIAL_CASH
        self.month = (run.start.year, run.start.month)

    def _reject(self, reason: str) -> None:
        self.run.rejected[reason] = self.run.rejected.get(reason, 0) + 1

    def execute(self, day: date) -> None:
        fee_rate = self.costs.taker_fee_bps / _BPS
        slip = self.costs.slippage_bps / _BPS
        orders, self.pending = self.pending, []
        for order in [o for o in orders if o.side == "SELL"]:
            pos = self.positions.pop(order.symbol, None)
            if pos is None:
                continue
            bar = self.panel.bar(order.symbol, day)
            if bar is None:  # delisted or gap: last close, extra penalty
                price = self.panel.last_close(order.symbol, day) * (
                    1 - slip - DELISTING_PENALTY_BPS / _BPS)
            else:
                price = bar.open * (1 - slip)
            qty = pos.quantity if order.quantity >= pos.quantity else order.quantity
            gross = qty * price
            fee = gross * fee_rate
            self.cash += gross - fee
            if qty < pos.quantity:
                self.positions[order.symbol] = _Position(
                    pos.quantity - qty, pos.entry_price, pos.stop_price)
            self.run.fills.append(PortfolioFill(day, order.symbol, "SELL", qty, price, fee,
                                                order.reason, bar is None))
        for order in [o for o in orders if o.side == "BUY"]:
            bar = self.panel.bar(order.symbol, day)
            if bar is None:
                self._reject("NO_BAR_AT_ENTRY_OPEN")
                continue
            price = bar.open * (1 + slip)
            qty = order.quantity
            if qty * price * (1 + fee_rate) > self.cash:
                qty = _floor(self.cash / (price * (1 + fee_rate)), QUANTITY_STEP)
            # The equal-weight control is scale-free: no exchange minimum.
            minimum = _ZERO if order.reason == "EW_REBALANCE" else MIN_NOTIONAL
            if qty <= 0 or qty * price < minimum:
                self._reject("INSUFFICIENT_CASH_OR_BELOW_MIN_NOTIONAL")
                continue
            gross = qty * price
            fee = gross * fee_rate
            self.cash -= gross + fee
            pos = self.positions.get(order.symbol)
            if pos is None:
                self.positions[order.symbol] = _Position(qty, price, order.stop_price)
            else:  # equal-weight benchmark top-up (no risk stop there)
                total = pos.quantity + qty
                avg = (pos.quantity * pos.entry_price + gross) / total
                self.positions[order.symbol] = _Position(total, avg, pos.stop_price)
            self.run.fills.append(PortfolioFill(day, order.symbol, "BUY", qty, price, fee,
                                                order.reason, False))

    def mark(self, day: date) -> None:
        if (day.year, day.month) != self.month:
            self.month = (day.year, day.month)
            self.month_start = self.equity  # equity at the previous close
        value = self.cash + sum((p.quantity * self.panel.last_close(s, day)
                                 for s, p in self.positions.items()), _ZERO)
        self.equity = value
        self.peak = max(self.peak, value)
        self.run.equity.append((day, value))

    def value_at(self, symbol: str, day: date) -> Decimal:
        return self.positions[symbol].quantity * self.panel.last_close(symbol, day)

    def snapshot(self, day: date, extra: list[OpenPosition]) -> AccountSnapshot:
        held = [OpenPosition(s, p.quantity, p.entry_price, self.panel.last_close(s, day),
                             p.stop_price if p.stop_price is not None else _ZERO)
                for s, p in self.positions.items()
                if not any(o.symbol == s and o.side == "SELL" for o in self.pending)]
        return AccountSnapshot(max(self.equity, _ZERO), self.peak, self.month_start,
                               tuple(held + extra))


def _decided_at(day: date) -> datetime:
    """Close of the daily candle that opened on `day`."""
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(days=1)


def _momentum_rebalance(book: _Portfolio, panel: MarketPanel, variant: XsVariant,
                        sunday: date, engines: dict[str, RiskEngine],
                        policy: RiskPolicy) -> None:
    members, _ = panel.universe(sunday)
    ranked = sorted(members, key=lambda m: (-m.ret(variant.formation_days), m.symbol))
    target = [m.symbol for m in ranked if m.ret(variant.formation_days) > 0][: variant.top_k]
    stopping = {o.symbol for o in book.pending if o.side == "SELL"}
    held = [s for s in book.positions if s not in stopping]
    exits = [s for s in held if s not in target]
    fee_slip = (book.costs.taker_fee_bps + book.costs.slippage_bps) / _BPS
    available = book.cash
    for symbol in exits + sorted(stopping):
        if symbol in book.positions:
            available += book.value_at(symbol, sunday) * (1 - fee_slip)
    for symbol in exits:
        pos = book.positions[symbol]
        book.pending.append(Order(symbol, "SELL", pos.quantity, "REBALANCE_EXIT"))
        book.run.risk_decisions.append(engines_for(engines, policy, symbol).record_exit(
            symbol=symbol, source_event_id=f"{symbol}:{sunday}:exit",
            decided_at=_decided_at(sunday), reference_price=panel.last_close(symbol, sunday),
            quantity=pos.quantity, stop_hit=False, stop_price=pos.stop_price,
            equity_quote=book.equity))
    entries = [s for s in target if s not in book.positions and s not in stopping]
    if not entries:
        return
    budget = min(book.equity / variant.top_k, available / len(entries))
    added: list[OpenPosition] = []
    for symbol in entries:
        close = panel.bar(symbol, sunday).close
        wanted = _floor(budget / close, QUANTITY_STEP)
        if wanted <= 0:
            book._reject("ZERO_WANTED_QUANTITY")
            continue
        decision = engines_for(engines, policy, symbol).evaluate_entry(EntryRequest(
            symbol, f"{symbol}:{sunday}:entry", _decided_at(sunday), close,
            panel.atr(symbol, sunday), wanted, book.snapshot(sunday, added)))
        book.run.risk_decisions.append(decision)
        if decision.verdict is RiskVerdict.REJECTED:
            book._reject("RISK_" + decision.reasons[0].value)
            continue
        if decision.verdict is RiskVerdict.REDUCED:
            book.run.reduced_by_risk += 1
        book.pending.append(Order(symbol, "BUY", decision.approved_quantity,
                                  "REBALANCE_ENTRY", decision.stop_price))
        added.append(OpenPosition(symbol, decision.approved_quantity, close, close,
                                  decision.stop_price))


def engines_for(engines: dict[str, RiskEngine], policy: RiskPolicy, symbol: str) -> RiskEngine:
    if symbol not in engines:
        engines[symbol] = RiskEngine(policy, SymbolRules(symbol, QUANTITY_STEP, _ZERO, MIN_NOTIONAL))
    return engines[symbol]


def _check_stops(book: _Portfolio, panel: MarketPanel, day: date,
                 engines: dict[str, RiskEngine], policy: RiskPolicy) -> None:
    for symbol, pos in list(book.positions.items()):
        bar = panel.bar(symbol, day)
        if bar is None or pos.stop_price is None or bar.close > pos.stop_price:
            continue
        book.pending.append(Order(symbol, "SELL", pos.quantity, "RISK_STOP"))
        book.run.risk_decisions.append(engines_for(engines, policy, symbol).record_exit(
            symbol=symbol, source_event_id=f"{symbol}:{day}:stop", decided_at=_decided_at(day),
            reference_price=bar.close, quantity=pos.quantity, stop_hit=True,
            stop_price=pos.stop_price, equity_quote=book.equity))


def _ew_rebalance(book: _Portfolio, panel: MarketPanel, sunday: date) -> None:
    members, _ = panel.universe(sunday)
    symbols = [m.symbol for m in members]
    if not symbols:
        return
    # Exact 1/n weekly (benchmark control, no exchange minimum); target net
    # of one-way costs so the last buy is not starved of cash.
    fee_slip = (book.costs.taker_fee_bps + book.costs.slippage_bps) / _BPS
    target = book.equity * (1 - fee_slip) / len(symbols)
    for symbol in list(book.positions):
        value = book.value_at(symbol, sunday)
        close = panel.last_close(symbol, sunday)
        if symbol not in symbols:
            book.pending.append(Order(symbol, "SELL", book.positions[symbol].quantity,
                                      "EW_REBALANCE"))
        elif value > target:
            book.pending.append(Order(symbol, "SELL", _floor((value - target) / close,
                                                             QUANTITY_STEP), "EW_REBALANCE"))
    for symbol in symbols:
        have = book.value_at(symbol, sunday) if symbol in book.positions else _ZERO
        if target > have:
            close = panel.bar(symbol, sunday).close
            book.pending.append(Order(symbol, "BUY", _floor((target - have) / close,
                                                            QUANTITY_STEP), "EW_REBALANCE"))


def simulate_segment(panel: MarketPanel, start: date, end: date, costs: CostAssumptions,
                     strategy: XsVariant | str, policy: RiskPolicy | None = None) -> SegmentRun:
    """One segment from fresh cash. `strategy` is an XsVariant, "BTC_BUY_HOLD"
    or "EQUAL_WEIGHT_UNIVERSE". Decisions at a close execute at the next open."""
    if start.weekday() != 0 or (end - start).days % 7:
        raise ValueError("segments start on Monday and span whole weeks")
    policy = policy or RiskPolicy()
    run = SegmentRun(start, end)
    engines: dict[str, RiskEngine] = {}
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        book = _Portfolio(panel, costs, run)
        day = start - timedelta(days=1)  # Sunday before the segment
        if strategy == "BTC_BUY_HOLD":
            close = panel.bar(BTC, day).close
            fee_slip = (costs.taker_fee_bps + costs.slippage_bps) / _BPS
            book.pending.append(Order(BTC, "BUY", _floor(
                INITIAL_CASH / (close * (1 + fee_slip)), QUANTITY_STEP), "BUY_HOLD"))
        elif strategy == "EQUAL_WEIGHT_UNIVERSE":
            _ew_rebalance(book, panel, day)
        elif isinstance(strategy, XsVariant):
            _momentum_rebalance(book, panel, strategy, day, engines, policy)
        else:
            raise ValueError("unknown strategy")
        day = start
        while day < end:
            book.execute(day)
            book.mark(day)
            if isinstance(strategy, XsVariant):
                _check_stops(book, panel, day, engines, policy)
            if day.weekday() == 6 and day + timedelta(days=1) < end:
                if isinstance(strategy, XsVariant):
                    _momentum_rebalance(book, panel, strategy, day, engines, policy)
                elif strategy == "EQUAL_WEIGHT_UNIVERSE":
                    _ew_rebalance(book, panel, day)
            day += timedelta(days=1)
    return run


# --- Study ------------------------------------------------------------------

def plan_segments(panel: MarketPanel, end: date = STUDY_END) -> tuple[tuple[date, date], ...]:
    """Pre-registered: first Monday >= 2018-01-01 with >= 20 eligible symbols;
    91-day segments counted backwards from 2024-12-30 (exclusive). `end` other
    than STUDY_END exists only for synthetic tests and may not pass 2025."""
    if end > STUDY_END or end.weekday() != 0:
        raise ValueError("end must be a Monday not after 2024-12-30 (2025 SEALED)")
    until = end
    monday = EARLIEST_START + timedelta(days=(7 - EARLIEST_START.weekday()) % 7)
    while monday < until:
        if panel.universe(monday - timedelta(days=1))[1] >= UNIVERSE_SIZE:
            break
        monday += timedelta(days=7)
    count = (until - monday).days // SEGMENT_DAYS
    if count < 2:
        raise ValueError("fewer than 2 segments with a full universe")
    first = until - timedelta(days=SEGMENT_DAYS * count)
    return tuple((first + timedelta(days=SEGMENT_DAYS * k),
                  first + timedelta(days=SEGMENT_DAYS * (k + 1))) for k in range(count))


def _f(value: float) -> str:
    return f"{value:.6f}"


def _gate(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def run_xs_momentum_study(
    panel: MarketPanel, *, prior_variant_keys: frozenset[tuple[str, str]],
    variants: tuple[XsVariant, ...] = VARIANTS,
    segments: tuple[tuple[date, date], ...] | None = None,
    policy: RiskPolicy | None = None,
) -> tuple[dict[str, object], dict[str, tuple[RiskDecision, ...]]]:
    """Run all variants and benchmarks; return (JSON-able report, risk audits)."""
    if BTC not in panel.symbols:
        raise ValueError("BTCUSDT required for the benchmark")
    segments = segments or plan_segments(panel)
    policy = policy or RiskPolicy()
    trials = len(prior_variant_keys | {(FAMILY, v.variant_id) for v in variants})
    bars_per_year = 365.25

    def bench(name: str) -> tuple[list[SegmentRun], SharpeStats]:
        runs = [simulate_segment(panel, a, b, COSTS, name) for a, b in segments]
        return runs, sharpe_stats([r for run in runs for r in run.returns()])

    btc_runs, btc_stats = bench("BTC_BUY_HOLD")
    ew_runs, ew_stats = bench("EQUAL_WEIGHT_UNIVERSE")

    per: list[tuple[XsVariant, list[SegmentRun], dict[str, Decimal], list[float]]] = []
    audits: dict[str, tuple[RiskDecision, ...]] = {}
    for v in variants:
        base = [simulate_segment(panel, a, b, COSTS, v, policy) for a, b in segments]
        stress = {label: sum((simulate_segment(panel, a, b, c, v, policy).net_change
                              for a, b in segments), _ZERO) for label, c in STRESS}
        rets = [r for run in base for r in run.returns()]
        per.append((v, base, stress, rets))
        audits[v.variant_id] = tuple(d for run in base for d in run.risk_decisions)

    stats_all = [sharpe_stats(r) for *_, r in per]
    trial_sharpes = [s.sharpe for s in stats_all]
    pbo = None
    if len(per) >= 2:
        pbo = probability_of_backtest_overfitting(tuple(zip(*(r for *_, r in per))), 16).pbo
    sums = {v.variant_id: sum((run.net_change for run in base), _ZERO) for v, base, _, _ in per}

    rows = []
    for (v, base, stress, rets), stats in zip(per, stats_all):
        total = sums[v.variant_id]
        dsr = deflated_sharpe(stats, trial_sharpes, trials)
        regime: dict[str, Decimal] = {}
        for name, years in REGIMES.items():
            vals = [run.net_change for run in base
                    if (run.start + (run.end - run.start) / 2).year in years]
            if vals:
                regime[name] = sum(vals, _ZERO)
        buys = sum(1 for run in base for f in run.fills if f.side == "BUY")
        gates = {
            "1_data_before_sealed_2025": "PASS",
            "2_fixed_parameter_oos_segments": "PASS",
            "3_costs_and_adverse_stress": _gate(total > 0 and stress["adverse"] > 0),
            "4_beats_btc_and_equal_weight_sharpe": _gate(
                stats.sharpe > btc_stats.sharpe and stats.sharpe > ew_stats.sharpe),
            "5_deflated_sharpe_ge_0.95": _gate(dsr >= 0.95),
            "6_pbo_lt_0.25": "NOT_EVALUATED" if pbo is None else _gate(pbo < 0.25),
            "7_positive_in_2_of_3_regimes": ("NOT_EVALUATED" if len(regime) < 3
                                             else _gate(sum(x > 0 for x in regime.values()) >= 2)),
            "8_at_least_30_oos_buys": _gate(buys >= 30),
            "9_all_grid_neighbors_positive": ("NOT_EVALUATED" if len(per) < 2
                                              else _gate(all(x > 0 for x in sums.values()))),
            "10_sealed_2025_holdout": "NOT_EVALUATED",
        }
        rejected: dict[str, int] = {}
        for run in base:
            for k, n in run.rejected.items():
                rejected[k] = rejected.get(k, 0) + n
        traded = sum((f.quantity * f.price for run in base for f in run.fills), _ZERO)
        rows.append({
            "family": FAMILY, "variant_id": v.variant_id, "params": dict(v.params),
            "sum_net_change_quote": str(+total),
            "stress_sum_net_change_quote": {k: str(+x) for k, x in stress.items()},
            "positive_segments": sum(run.net_change > 0 for run in base),
            "segments": len(base),
            "worst_segment_drawdown_pct": str(+max(run.max_drawdown_pct() for run in base)),
            "buys": buys,
            "sells": sum(1 for run in base for f in run.fills if f.side == "SELL"),
            "risk_stop_exits": sum(1 for run in base for f in run.fills if f.reason == "RISK_STOP"),
            "forced_no_bar_exits": sum(1 for run in base for f in run.fills if f.forced_no_bar),
            "entries_reduced_by_risk": sum(run.reduced_by_risk for run in base),
            "entries_not_executed": rejected,
            "turnover_x_initial_cash_per_segment": _f(float(traded / INITIAL_CASH / len(base))),
            "fees_quote": str(+sum((f.fee for run in base for f in run.fills), _ZERO)),
            "sharpe_annualized": _f(annualized_sharpe(stats, bars_per_year)),
            "probabilistic_sharpe": _f(probabilistic_sharpe(stats)),
            "deflated_sharpe": _f(dsr),
            "regime_sums_quote": {k: str(+x) for k, x in regime.items()},
            "gates": gates,
            "verdict": "REJECTED" if "FAIL" in gates.values() else "PENDING_SEALED_HOLDOUT",
        })
    first_universe = panel.universe(segments[0][0] - timedelta(days=1))
    report = {
        "schema": "TB-006-F-XS-MOMENTUM-STUDY/v1",
        "status": "COMPLETE_OFFLINE_RESEARCH_NOT_AUTHORIZATION",
        "study_start_utc": segments[0][0].isoformat(),
        "end_utc_exclusive": segments[-1][1].isoformat(),
        "segments": len(segments), "segment_days": SEGMENT_DAYS,
        "symbols_in_panel": len(panel.symbols),
        "eligible_at_first_rebalance": first_universe[1],
        "virtual_cash_per_segment_quote": str(INITIAL_CASH),
        "costs_bps": {"fee": "10", "slippage": "5"},
        "risk_policy_sha256": policy.policy_sha256,
        "trials_for_deflation": trials,
        "pbo": None if pbo is None else _f(pbo),
        "benchmarks": {
            "btc_buy_and_hold": {
                "sum_net_change_quote": str(+sum((r.net_change for r in btc_runs), _ZERO)),
                "sharpe_annualized": _f(annualized_sharpe(btc_stats, bars_per_year))},
            "equal_weight_universe": {
                "sum_net_change_quote": str(+sum((r.net_change for r in ew_runs), _ZERO)),
                "sharpe_annualized": _f(annualized_sharpe(ew_stats, bars_per_year))},
        },
        "variants": rows,
        "limits": [
            "ARCHIVE_COMPLETENESS_UNVERIFIED", "UNVERIFIED_SIDECAR_ORIGIN",
            "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED", "DECLARED_SYMBOL_RULES_NOT_HISTORICAL",
            "DELISTING_EXIT_PENALTY_ASSUMED", "SEGMENTS_RESET_CASH_NOT_COMPOUNDED",
            "IDEALIZED_NEXT_OPEN_FILLS", "NOT_A_PROFITABILITY_CLAIM",
            "NO_TRADING_AUTHORIZATION",
        ],
    }
    return report, audits
