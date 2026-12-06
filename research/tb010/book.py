"""TB-010-F (correção): carteira com caixa explícito e motor de risco independente.

Architecture only: no strategy is wired here (Owner, 2026-12-06). It answers
three separate questions in this order, each owned by a different layer:

1. WHETHER and HOW MUCH to be in the market: the caller passes target
   weights per decision, ``targets[d, s] >= 0`` with ``sum(targets[d]) <= 1``.
   What is not allocated is CASH, explicitly (``1 - sum``), and a row of zeros
   means "do not operate". A signal never sees the risk engine.
2. WHAT the risk engine admits: every entry goes through
   ``trader_binance.risk_engine.RiskEngine`` (TB-007-A, unchanged): 2% risk
   per trade from a k x ATR stop, monthly 6% lock, drawdown de-risking,
   BTC+ETH group cap, lot step floored and minimum notional refused. The
   engine can only reduce or refuse. Stops are checked on each hourly close
   and exited at the next hourly open. Every decision is audit-chained.
3. WHAT is executable: fills only at the next hourly OPEN that exists, with
   fee + slippage per side; a missing price means not filled (cash stays).

Simplifications declared (not hidden): no pyramiding and no partial resize
of a held position (a target change only matters at 0 or from 0); ATR is the
simple mean true range of the last ``policy.atr_period`` bars of
``atr_bar_hours`` hours ending at the decision (not Wilder); symbol rules are
DECLARED values, not read from exchangeInfo. No network, keys or orders.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_FLOOR, Decimal

import numpy as np

from trader_binance.risk_engine import (
    AccountSnapshot, EntryRequest, OpenPosition, RiskDecision, RiskEngine, RiskPolicy,
    RiskVerdict, SymbolRules, audit_lines, stop_hit,
)

from .panel import HOUR_MS, Panel

_ZERO = Decimal(0)


@dataclass(frozen=True)
class BookConfig:
    capital: Decimal = Decimal("10000")
    fee_bps: Decimal = Decimal("10")
    slippage_bps: Decimal = Decimal("5")
    policy: RiskPolicy = field(default_factory=RiskPolicy)
    # Declared, NOT fetched: must be checked against exchangeInfo before any
    # connected use (Binance LOT_SIZE / NOTIONAL differ per symbol).
    quantity_step: Decimal = Decimal("0.00001")
    min_quantity: Decimal = _ZERO
    min_notional: Decimal = Decimal("5")
    atr_bar_hours: int = 24

    def rules(self, symbol: str) -> SymbolRules:
        return SymbolRules(symbol, self.quantity_step, self.min_quantity, self.min_notional)


@dataclass
class Position:
    quantity: Decimal
    entry_price: Decimal
    stop_price: Decimal


@dataclass
class BookResult:
    times: np.ndarray            # decision hour indexes
    equity: np.ndarray           # marked equity at each decision close, before trading
    cash_fraction: np.ndarray    # cash / equity after the decision's fills
    exposure: np.ndarray         # 1 - cash_fraction
    period_return: np.ndarray    # equity[d+1] / equity[d] - 1 (last = NaN)
    decisions: tuple[RiskDecision, ...]
    audit: tuple[str, ...]
    unfilled: int = 0            # approved entries without a next open (stayed cash)

    def verdict_counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for x in self.decisions:
            key = f"{x.action.value}:{x.verdict.value}:{'+'.join(r.value for r in x.reasons)}"
            out[key] = out.get(key, 0) + 1
        return dict(sorted(out.items()))


def validate_targets(targets: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    t = np.asarray(targets, dtype=float)
    if t.shape != shape:
        raise ValueError(f"targets must have shape {shape}")
    if not np.isfinite(t).all() or (t < 0).any():
        raise ValueError("targets must be finite and >= 0 (Spot long-only, no leverage)")
    if (t.sum(axis=1) > 1 + 1e-9).any():
        raise ValueError("targets may not exceed 100% of equity; the rest is cash")
    return t


def _dec(x: float) -> Decimal:
    return Decimal(repr(float(x)))


def _utc(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def mean_true_range(panel: Panel, t: int, col: int, bars: int, bar_hours: int) -> Decimal | None:
    """Simple mean true range of the last ``bars`` bars of ``bar_hours`` hours
    ending at hour t (inclusive), from hourly rows <= t only. None if any
    hour of the window is missing."""
    lo = t + 1 - (bars + 1) * bar_hours
    if lo < 0:
        return None
    h = panel.data["high"][lo:t + 1, col].reshape(bars + 1, bar_hours)
    low = panel.data["low"][lo:t + 1, col].reshape(bars + 1, bar_hours)
    c = panel.data["close"][lo:t + 1, col].reshape(bars + 1, bar_hours)
    if np.isnan(h).any() or np.isnan(low).any() or np.isnan(c).any():
        return None
    bh, bl, bc = h.max(axis=1), low.min(axis=1), c[:, -1]
    tr = np.maximum(bh[1:] - bl[1:], np.maximum(abs(bh[1:] - bc[:-1]), abs(bl[1:] - bc[:-1])))
    return _dec(float(tr.mean()))


def simulate_book(panel: Panel, times: np.ndarray, targets: np.ndarray,
                  cfg: BookConfig = BookConfig()) -> BookResult:
    """Event loop over decision hours ``times`` (sorted, < T-1)."""
    times = np.asarray(times, dtype=np.int64)
    if times.size == 0 or np.any(np.diff(times) <= 0) or times[-1] >= panel.grid_ms.size - 1:
        raise ValueError("times must be increasing hour indexes with a next hour")
    S = len(panel.symbols)
    tgt = validate_targets(targets, (times.size, S))
    o, c = panel.data["open"], panel.data["close"]
    side = (cfg.fee_bps + cfg.slippage_bps) / Decimal(10_000)
    engines = {j: RiskEngine(cfg.policy, cfg.rules(panel.symbols[j])) for j in range(S)}
    cash = cfg.capital
    book: dict[int, Position] = {}
    last_close: dict[int, Decimal] = {}
    decisions: list[RiskDecision] = []
    peak = cfg.capital
    month_start, month_key = cfg.capital, None
    eq_out, cash_out = np.zeros(times.size), np.zeros(times.size)
    unfilled = 0
    pending_stop: set[int] = set()
    prev_t = int(times[0])

    def mark(j: int) -> Decimal:
        return last_close.get(j, book[j].entry_price)

    def equity() -> Decimal:
        return cash + sum((p.quantity * mark(j) for j, p in book.items()), _ZERO)

    def sell(j: int, hour: int, stop: bool) -> bool:
        nonlocal cash
        px = o[hour, j]
        if np.isnan(px):
            return False
        p = book.pop(j)
        fill = _dec(px)
        cash += p.quantity * fill * (1 - side)
        decisions.append(engines[j].record_exit(
            symbol=panel.symbols[j], source_event_id=f"h{hour}", decided_at=_utc(int(panel.grid_ms[hour])),
            reference_price=fill, quantity=p.quantity, stop_hit=stop, stop_price=p.stop_price,
            equity_quote=max(equity(), _ZERO)))
        return True

    for d, t in enumerate(times.tolist()):
        # Hours since the previous decision: stop exits at the next open, then
        # stop checks on each closed hour (the decision hour included).
        for hour in range(prev_t + 1 if d else t, t + 1):
            for j in sorted(pending_stop):
                if j in book and sell(j, hour, True):
                    pending_stop.discard(j)
            for j in list(book):
                if not np.isnan(c[hour, j]):
                    last_close[j] = _dec(c[hour, j])
                    if j not in pending_stop and stop_hit(last_close[j], book[j].stop_price):
                        pending_stop.add(j)
        prev_t = t
        when = _utc(int(panel.grid_ms[t]) + HOUR_MS)
        eq = equity()
        key = (when.year, when.month)
        if key != month_key:
            month_key, month_start = key, max(eq, Decimal("0.01"))
        peak = max(peak, eq)
        eq_out[d] = float(eq)
        # Exits first (strategy target 0, or pending stop), at the next open.
        for j in list(book):
            if tgt[d, j] == 0 or j in pending_stop:
                if sell(j, t + 1, j in pending_stop):
                    pending_stop.discard(j)
        # Entries through the risk engine, best target first.
        for j in np.argsort(-tgt[d], kind="stable").tolist():
            if tgt[d, j] <= 0 or j in book or np.isnan(c[t, j]):
                continue
            ref = _dec(c[t, j])
            eq_now = equity()
            peak = max(peak, eq_now)
            acct = AccountSnapshot(
                max(eq_now, _ZERO), peak, month_start,
                tuple(OpenPosition(panel.symbols[k], p.quantity, p.entry_price, mark(k), p.stop_price)
                      for k, p in book.items()))
            budget = min(_dec(tgt[d, j]) * eq_now, cash / (1 + side))
            if budget <= 0:
                continue
            decision = engines[j].evaluate_entry(EntryRequest(
                panel.symbols[j], f"d{d}", when, ref,
                mean_true_range(panel, t, j, cfg.policy.atr_period, cfg.atr_bar_hours),
                budget / ref, acct))
            decisions.append(decision)
            if decision.verdict is RiskVerdict.REJECTED:
                continue
            px = o[t + 1, j]
            if np.isnan(px):
                unfilled += 1
                continue
            fill = _dec(px)
            qty = decision.approved_quantity
            cost = qty * fill * (1 + side)
            if cost > cash:  # the open gapped above the reference: shrink, floor to the step
                qty = (cash / (fill * (1 + side)) / cfg.quantity_step).to_integral_value(
                    rounding=ROUND_FLOOR) * cfg.quantity_step
                if qty <= 0 or qty * fill < cfg.min_notional:
                    unfilled += 1
                    continue
                cost = qty * fill * (1 + side)
            cash -= cost
            book[j] = Position(qty, fill, decision.stop_price)
            last_close[j] = ref
        eq_after = equity()
        cash_out[d] = float(cash / eq_after) if eq_after > 0 else 1.0
    ret = np.full(times.size, np.nan)
    ret[:-1] = eq_out[1:] / eq_out[:-1] - 1
    decided = tuple(decisions)
    return BookResult(times, eq_out, cash_out, 1 - cash_out, ret, decided, audit_lines(decided),
                      unfilled)
