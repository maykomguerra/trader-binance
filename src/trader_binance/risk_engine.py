"""TB-007-A: independent offline risk engine (Spot long-only, research only).

The engine decides HOW MUCH (if anything) a strategy's wish to enter may
become, and WHEN an open position must be closed by its stop. Strategies never
receive a reference to it: they only return a target exposure; the evaluator
asks this module, and the module can only REDUCE or REFUSE, never enlarge.

Rules (book concepts; parameters are declared, not discovered by optimisation):

- Risk per trade (Elder "2% rule"): the loss from entry to the initial stop
  may not exceed `risk_per_trade_fraction` of marked equity.
- Stop distance by volatility (Turtle "N"): stop = close - k x ATR(Wilder).
  Position = risk budget / (k x ATR), so volatile markets get smaller sizes.
- Monthly lock (Elder "6% rule"): month-to-date loss of MARKED equity (so
  open profit given back also counts) plus the entry-to-stop risk of
  existing positions plus the new trade's risk may not exceed
  `monthly_loss_limit_fraction` of equity at the start of the UTC month.
  Once reached, entries are blocked until the next month. Exits never are.
- Drawdown de-risking (Turtle / Faith): every full `drawdown_step_fraction`
  below peak equity cuts the size by `drawdown_size_cut_fraction`
  (default: -20% per -10%). At 100% cut, entries stop.
- Correlated exposure (BTC+ETH): the combined marked value of a declared group
  may not exceed a fraction of equity.
- Exchange minimums: quantity is FLOORED to the declared lot step. If the
  result is below the declared minimum quantity or notional, the entry is
  REFUSED. Never rounded up (rounding up would raise the risk above budget).
- No pyramiding in this slice: a second entry while a position is open is
  refused.
- Daily limits (TB-009-A, optional, Owner inputs): the daily stop works like
  the monthly lock on the UTC day (marked day loss + open risk + new risk);
  the daily target only PAUSES new entries once the day's REALIZED profit
  reaches it (it never enlarges, never forces a trade); an optional cap on
  entries per day. Exits are never blocked.

Every decision becomes an append-only, SHA-256 chained audit record.

Limits: the stop is a fixed protective stop (no trailing; profit exits are the
strategy's job). It is checked on bar CLOSE and exited at the NEXT open, so a gap
can lose more than the budget. Symbol rules are DECLARED values; they are not
fetched from any exchange. No network, credentials or orders.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal, localcontext
from enum import Enum
from pathlib import Path

from .market import _decimal, _utc

_PRECISION = 34
_ZERO = Decimal(0)
_ONE = Decimal(1)
GENESIS = "0" * 64
_SCHEMA = "TB-RISK-AUDIT/v1"


def _fraction(value: Decimal, name: str, *, allow_zero: bool = False) -> Decimal:
    _decimal(value, name, positive=not allow_zero)
    if value > _ONE:
        raise ValueError(f"{name} must be <= 1")
    return value


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


@dataclass(frozen=True, slots=True)
class SymbolRules:
    """Declared lot step and minimums, mirroring Binance LOT_SIZE/NOTIONAL fields.

    These are DECLARED inputs, not values read from exchangeInfo. They must be
    checked against the official exchange before any connected use.
    """

    symbol: str
    quantity_step: Decimal
    min_quantity: Decimal
    min_notional_quote: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol required")
        _decimal(self.quantity_step, "quantity_step", positive=True)
        _decimal(self.min_quantity, "min_quantity", positive=False)
        _decimal(self.min_notional_quote, "min_notional_quote", positive=False)


@dataclass(frozen=True, slots=True)
class CorrelationGroup:
    name: str
    symbols: frozenset[str]
    max_exposure_fraction: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("group name required")
        if not isinstance(self.symbols, frozenset) or len(self.symbols) < 2:
            raise ValueError("group needs a frozenset of at least two symbols")
        _fraction(self.max_exposure_fraction, "max_exposure_fraction")


# D-018: 2% per trade (Owner, 2026-12-05); 6% monthly (Elder default, Owner may
# change); BTC+ETH group at 50% of equity is a PROPOSED default, pending Owner.
DEFAULT_GROUPS = (
    CorrelationGroup("BTC_ETH", frozenset({"BTCUSDT", "ETHUSDT"}), Decimal("0.50")),
)


@dataclass(frozen=True, slots=True)
class DailyLimits:
    """Owner's daily inputs (TB-ARCH-002 section 7). `None` disables a limit.

    `loss_limit_fraction` (stop do dia, y%): blocks NEW entries once the marked
    loss since the start of the UTC day plus open risk reaches it.
    `target_pause_fraction` (meta do dia, x%): once REALIZED profit of the day
    reaches it, new entries pause until the next day. It is a ceiling, never
    an objective: nothing in the engine trades more to reach it.
    `max_entries`: maximum approved entries per UTC day.
    """

    loss_limit_fraction: Decimal | None = None
    target_pause_fraction: Decimal | None = None
    max_entries: int | None = None

    def __post_init__(self) -> None:
        if self.loss_limit_fraction is not None:
            _fraction(self.loss_limit_fraction, "loss_limit_fraction")
        if self.target_pause_fraction is not None:
            _fraction(self.target_pause_fraction, "target_pause_fraction")
        if self.max_entries is not None and (
                isinstance(self.max_entries, bool) or not isinstance(self.max_entries, int)
                or not 1 <= self.max_entries <= 1000):
            raise ValueError("max_entries must be integer in [1, 1000] or None")

    def payload(self) -> dict[str, object]:
        return {
            "loss_limit_fraction": _opt(self.loss_limit_fraction),
            "target_pause_fraction": _opt(self.target_pause_fraction),
            "max_entries": self.max_entries,
        }


@dataclass(frozen=True, slots=True)
class RiskPolicy:
    """Immutable risk parameters. Strategies cannot see or change them."""

    risk_per_trade_fraction: Decimal = Decimal("0.02")
    monthly_loss_limit_fraction: Decimal = Decimal("0.06")
    atr_period: int = 20
    stop_atr_multiple: Decimal = Decimal("2")
    drawdown_step_fraction: Decimal = Decimal("0.10")
    drawdown_size_cut_fraction: Decimal = Decimal("0.20")
    max_position_fraction: Decimal = Decimal("1")
    groups: tuple[CorrelationGroup, ...] = DEFAULT_GROUPS
    daily: DailyLimits | None = None

    def __post_init__(self) -> None:
        _fraction(self.risk_per_trade_fraction, "risk_per_trade_fraction")
        _fraction(self.monthly_loss_limit_fraction, "monthly_loss_limit_fraction")
        if self.risk_per_trade_fraction > self.monthly_loss_limit_fraction:
            raise ValueError("risk per trade cannot exceed the monthly limit")
        if (isinstance(self.atr_period, bool) or not isinstance(self.atr_period, int)
                or not 1 <= self.atr_period <= 500):
            raise ValueError("atr_period must be integer in [1, 500]")
        _decimal(self.stop_atr_multiple, "stop_atr_multiple", positive=True)
        _fraction(self.drawdown_step_fraction, "drawdown_step_fraction")
        _fraction(self.drawdown_size_cut_fraction, "drawdown_size_cut_fraction",
                  allow_zero=True)
        _fraction(self.max_position_fraction, "max_position_fraction")
        if not isinstance(self.groups, tuple) or not all(
                isinstance(g, CorrelationGroup) for g in self.groups):
            raise ValueError("groups must be a tuple of CorrelationGroup")
        if self.daily is not None:
            if not isinstance(self.daily, DailyLimits):
                raise ValueError("daily must be DailyLimits or None")
            loss = self.daily.loss_limit_fraction
            # Incoherent hierarchy is refused, never silently adjusted.
            if loss is not None and loss < self.risk_per_trade_fraction:
                raise ValueError("daily loss limit cannot be below the risk per trade")
            if loss is not None and loss > self.monthly_loss_limit_fraction:
                raise ValueError("daily loss limit cannot exceed the monthly limit")

    @property
    def policy_sha256(self) -> str:
        """Fingerprint stored in every audit record (which rules decided)."""
        payload = {
            "risk_per_trade_fraction": str(self.risk_per_trade_fraction),
            "monthly_loss_limit_fraction": str(self.monthly_loss_limit_fraction),
            "atr_period": self.atr_period,
            "stop_atr_multiple": str(self.stop_atr_multiple),
            "drawdown_step_fraction": str(self.drawdown_step_fraction),
            "drawdown_size_cut_fraction": str(self.drawdown_size_cut_fraction),
            "max_position_fraction": str(self.max_position_fraction),
            "groups": [[g.name, sorted(g.symbols), str(g.max_exposure_fraction)]
                       for g in self.groups],
        }
        if self.daily is not None:  # absent key keeps TB-007-A hashes unchanged
            payload["daily"] = self.daily.payload()
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class OpenPosition:
    """`open_risk_quote` is entry-to-stop (Elder): open profit is not counted
    as risk, and a stop at or above entry carries zero risk."""

    symbol: str
    quantity: Decimal
    entry_price: Decimal
    mark_price: Decimal
    stop_price: Decimal

    def __post_init__(self) -> None:
        _decimal(self.quantity, "quantity", positive=True)
        _decimal(self.entry_price, "entry_price", positive=True)
        _decimal(self.mark_price, "mark_price", positive=True)
        _decimal(self.stop_price, "stop_price", positive=False)

    @property
    def open_risk_quote(self) -> Decimal:
        return max(_ZERO, (self.entry_price - self.stop_price) * self.quantity)

    @property
    def value_quote(self) -> Decimal:
        return self.mark_price * self.quantity


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    """Marked account state at the decision close (known, never future)."""

    equity_quote: Decimal
    peak_equity_quote: Decimal
    month_start_equity_quote: Decimal
    positions: tuple[OpenPosition, ...] = ()
    # TB-009-A daily state (UTC day), required only when the policy has `daily`.
    day_start_equity_quote: Decimal | None = None
    day_realized_pnl_quote: Decimal = _ZERO
    day_entries: int = 0

    def __post_init__(self) -> None:
        _decimal(self.equity_quote, "equity_quote", positive=False)
        _decimal(self.peak_equity_quote, "peak_equity_quote", positive=True)
        _decimal(self.month_start_equity_quote, "month_start_equity_quote", positive=True)
        if self.equity_quote > self.peak_equity_quote:
            raise ValueError("peak equity cannot be below current equity")
        if not isinstance(self.positions, tuple) or not all(
                isinstance(p, OpenPosition) for p in self.positions):
            raise ValueError("positions must be a tuple of OpenPosition")
        if self.day_start_equity_quote is not None:
            _decimal(self.day_start_equity_quote, "day_start_equity_quote", positive=True)
        if (not isinstance(self.day_realized_pnl_quote, Decimal)
                or not self.day_realized_pnl_quote.is_finite()):
            raise ValueError("day_realized_pnl_quote must be a finite Decimal")
        if (isinstance(self.day_entries, bool) or not isinstance(self.day_entries, int)
                or self.day_entries < 0):
            raise ValueError("day_entries must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class EntryRequest:
    symbol: str
    source_event_id: str
    decided_at: datetime
    reference_price: Decimal
    atr: Decimal | None
    wanted_quantity: Decimal
    account: AccountSnapshot

    def __post_init__(self) -> None:
        object.__setattr__(self, "decided_at", _utc(self.decided_at, "decided_at"))
        _decimal(self.reference_price, "reference_price", positive=True)
        _decimal(self.wanted_quantity, "wanted_quantity", positive=True)
        if self.atr is not None:
            _decimal(self.atr, "atr", positive=False)
        if not isinstance(self.account, AccountSnapshot):
            raise ValueError("account must be AccountSnapshot")


class RiskAction(str, Enum):
    ENTRY = "ENTRY"
    STRATEGY_EXIT = "STRATEGY_EXIT"
    STOP_EXIT = "STOP_EXIT"


class RiskVerdict(str, Enum):
    APPROVED = "APPROVED"
    REDUCED = "REDUCED"
    REJECTED = "REJECTED"


class RiskReason(str, Enum):
    WITHIN_LIMITS = "WITHIN_LIMITS"
    RISK_PER_TRADE_CAP = "RISK_PER_TRADE_CAP"
    DRAWDOWN_SIZE_CUT = "DRAWDOWN_SIZE_CUT"
    DRAWDOWN_HALT = "DRAWDOWN_HALT"
    MONTHLY_BUDGET_CAP = "MONTHLY_BUDGET_CAP"
    MONTHLY_LIMIT_REACHED = "MONTHLY_LIMIT_REACHED"
    GROUP_EXPOSURE_CAP = "GROUP_EXPOSURE_CAP"
    GROUP_EXPOSURE_FULL = "GROUP_EXPOSURE_FULL"
    POSITION_FRACTION_CAP = "POSITION_FRACTION_CAP"
    POSITION_ALREADY_OPEN = "POSITION_ALREADY_OPEN"
    INSUFFICIENT_ATR_HISTORY = "INSUFFICIENT_ATR_HISTORY"
    NON_POSITIVE_STOP = "NON_POSITIVE_STOP"
    BELOW_EXCHANGE_MINIMUM = "BELOW_EXCHANGE_MINIMUM"
    NON_POSITIVE_EQUITY = "NON_POSITIVE_EQUITY"
    RISK_REDUCING_EXIT = "RISK_REDUCING_EXIT"
    STOP_HIT_ON_CLOSE = "STOP_HIT_ON_CLOSE"
    DAILY_STATE_MISSING = "DAILY_STATE_MISSING"
    DAILY_LOSS_LIMIT_REACHED = "DAILY_LOSS_LIMIT_REACHED"
    DAILY_BUDGET_CAP = "DAILY_BUDGET_CAP"
    DAILY_TARGET_PAUSE = "DAILY_TARGET_PAUSE"
    DAILY_ENTRY_CAP = "DAILY_ENTRY_CAP"


@dataclass(frozen=True, slots=True)
class RiskDecision:
    """One auditable decision. `risk_quote` is the initial R of an entry."""

    action: RiskAction
    verdict: RiskVerdict
    reasons: tuple[RiskReason, ...]
    symbol: str
    source_event_id: str
    decided_at: datetime
    reference_price: Decimal
    requested_quantity: Decimal
    approved_quantity: Decimal
    stop_price: Decimal | None = None
    risk_quote: Decimal = _ZERO
    size_multiplier: Decimal = _ONE
    equity_quote: Decimal = _ZERO
    policy_sha256: str = ""


@dataclass(frozen=True, slots=True)
class RiskEngine:
    """Stateless evaluator. All state comes in the request; nothing is cached."""

    policy: RiskPolicy
    rules: SymbolRules

    def __post_init__(self) -> None:
        if not isinstance(self.policy, RiskPolicy):
            raise ValueError("policy must be RiskPolicy")
        if not isinstance(self.rules, SymbolRules):
            raise ValueError("rules must be SymbolRules")

    def _reject(self, req: EntryRequest, reason: RiskReason,
                stop: Decimal | None = None, mult: Decimal = _ONE) -> RiskDecision:
        return RiskDecision(
            RiskAction.ENTRY, RiskVerdict.REJECTED, (reason,), req.symbol,
            req.source_event_id, req.decided_at, req.reference_price,
            req.wanted_quantity, _ZERO, stop, _ZERO, mult,
            req.account.equity_quote, self.policy.policy_sha256,
        )

    def evaluate_entry(self, req: EntryRequest) -> RiskDecision:
        if not isinstance(req, EntryRequest):
            raise ValueError("req must be EntryRequest")
        if req.symbol != self.rules.symbol:
            raise ValueError("request symbol does not match declared symbol rules")
        p, acct, price = self.policy, req.account, req.reference_price
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            equity = acct.equity_quote
            if equity <= 0:
                return self._reject(req, RiskReason.NON_POSITIVE_EQUITY)
            # 1. No pyramiding.
            if any(x.symbol == req.symbol for x in acct.positions):
                return self._reject(req, RiskReason.POSITION_ALREADY_OPEN)
            # 2. Monthly lock (Elder 6%): marked month loss + open risk.
            month_cap = p.monthly_loss_limit_fraction * acct.month_start_equity_quote
            month_loss = max(_ZERO, acct.month_start_equity_quote - equity)
            open_risk = sum((x.open_risk_quote for x in acct.positions), _ZERO)
            remaining = month_cap - month_loss - open_risk
            if remaining <= 0:
                return self._reject(req, RiskReason.MONTHLY_LIMIT_REACHED)
            # 2b. Daily limits (Owner inputs): pause, cap or lock new entries.
            day_remaining: Decimal | None = None
            if p.daily is not None:
                day_start = acct.day_start_equity_quote
                if day_start is None:
                    return self._reject(req, RiskReason.DAILY_STATE_MISSING)
                if (p.daily.max_entries is not None
                        and acct.day_entries >= p.daily.max_entries):
                    return self._reject(req, RiskReason.DAILY_ENTRY_CAP)
                target = p.daily.target_pause_fraction
                if target is not None and acct.day_realized_pnl_quote >= target * day_start:
                    return self._reject(req, RiskReason.DAILY_TARGET_PAUSE)
                if p.daily.loss_limit_fraction is not None:
                    day_loss = max(_ZERO, day_start - equity)
                    day_remaining = (p.daily.loss_limit_fraction * day_start
                                     - day_loss - open_risk)
                    if day_remaining <= 0:
                        return self._reject(req, RiskReason.DAILY_LOSS_LIMIT_REACHED)
            # 3. Volatility stop (Turtle N).
            if req.atr is None or req.atr <= 0:
                return self._reject(req, RiskReason.INSUFFICIENT_ATR_HISTORY)
            distance = p.stop_atr_multiple * req.atr
            stop = +(price - distance)
            if stop <= 0:
                return self._reject(req, RiskReason.NON_POSITIVE_STOP)
            # 4. Drawdown de-risking.
            drawdown = (acct.peak_equity_quote - equity) / acct.peak_equity_quote
            steps = (drawdown / p.drawdown_step_fraction).to_integral_value(ROUND_FLOOR)
            mult = max(_ZERO, _ONE - p.drawdown_size_cut_fraction * steps)
            if mult <= 0:
                return self._reject(req, RiskReason.DRAWDOWN_HALT, stop, mult)
            # 5. Risk budget = min(2% x multiplier, what is left of the month).
            budget = p.risk_per_trade_fraction * equity * mult
            binding: list[RiskReason] = []
            if mult < _ONE:
                binding.append(RiskReason.DRAWDOWN_SIZE_CUT)
            if remaining < budget:
                budget = remaining
                binding.append(RiskReason.MONTHLY_BUDGET_CAP)
            if day_remaining is not None and day_remaining < budget:
                budget = day_remaining
                binding.append(RiskReason.DAILY_BUDGET_CAP)
            caps: list[tuple[Decimal, RiskReason]] = [
                (budget / distance, RiskReason.RISK_PER_TRADE_CAP),
                (p.max_position_fraction * equity / price, RiskReason.POSITION_FRACTION_CAP),
            ]
            # 6. Correlated group exposure (BTC+ETH).
            for group in p.groups:
                if req.symbol not in group.symbols:
                    continue
                used = sum((x.value_quote for x in acct.positions
                            if x.symbol in group.symbols), _ZERO)
                room = group.max_exposure_fraction * equity - used
                if room <= 0:
                    return self._reject(req, RiskReason.GROUP_EXPOSURE_FULL, stop, mult)
                caps.append((room / price, RiskReason.GROUP_EXPOSURE_CAP))
            wanted = _floor(req.wanted_quantity, self.rules.quantity_step)
            qty = min([wanted] + [cap for cap, _ in caps])
            limiting = [r for cap, r in caps if cap == qty and qty < wanted]
            # Drawdown/month only matter if the risk budget itself was binding.
            if RiskReason.RISK_PER_TRADE_CAP not in limiting:
                binding = []
            binding.extend(limiting)
            # 7. Exchange minimums: floor, never round up.
            qty = +_floor(qty, self.rules.quantity_step)
            if (qty <= 0 or qty < self.rules.min_quantity
                    or qty * price < self.rules.min_notional_quote):
                return self._reject(req, RiskReason.BELOW_EXCHANGE_MINIMUM, stop, mult)
            verdict = RiskVerdict.APPROVED if qty == wanted else RiskVerdict.REDUCED
            if verdict is RiskVerdict.APPROVED:
                binding = [RiskReason.WITHIN_LIMITS]
            return RiskDecision(
                RiskAction.ENTRY, verdict, tuple(binding), req.symbol,
                req.source_event_id, req.decided_at, price, req.wanted_quantity,
                qty, stop, +(qty * distance), mult, equity, p.policy_sha256,
            )

    def record_exit(self, *, symbol: str, source_event_id: str, decided_at: datetime,
                    reference_price: Decimal, quantity: Decimal, stop_hit: bool,
                    stop_price: Decimal | None, equity_quote: Decimal) -> RiskDecision:
        """Exits reduce risk and are always approved; they are still audited."""
        action = RiskAction.STOP_EXIT if stop_hit else RiskAction.STRATEGY_EXIT
        reason = RiskReason.STOP_HIT_ON_CLOSE if stop_hit else RiskReason.RISK_REDUCING_EXIT
        return RiskDecision(
            action, RiskVerdict.APPROVED, (reason,), symbol, source_event_id,
            _utc(decided_at, "decided_at"), reference_price, quantity, quantity,
            stop_price, _ZERO, _ONE, equity_quote, self.policy.policy_sha256,
        )


def stop_hit(close: Decimal, stop_price: Decimal | None) -> bool:
    """Causal stop check on a CLOSED bar (exit happens at the next open)."""
    return stop_price is not None and close <= stop_price


# --- Audit trail -----------------------------------------------------------

def _opt(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _audit_line(decision: RiskDecision, sequence: int, prev: str) -> str:
    payload = {
        "schema": _SCHEMA,
        "sequence": sequence,
        "prev_sha256": prev,
        "policy_sha256": decision.policy_sha256,
        "action": decision.action.value,
        "verdict": decision.verdict.value,
        "reasons": [r.value for r in decision.reasons],
        "symbol": decision.symbol,
        "source_event_id": decision.source_event_id,
        "decided_at_utc": decision.decided_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reference_price": str(decision.reference_price),
        "requested_quantity": str(decision.requested_quantity),
        "approved_quantity": str(decision.approved_quantity),
        "stop_price": _opt(decision.stop_price),
        "risk_quote": str(decision.risk_quote),
        "size_multiplier": str(decision.size_multiplier),
        "equity_quote": str(decision.equity_quote),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def audit_lines(decisions: tuple[RiskDecision, ...]) -> tuple[str, ...]:
    """Canonical JSON Lines, each chained to the SHA-256 of the previous line."""
    lines: list[str] = []
    prev = GENESIS
    for n, decision in enumerate(decisions, start=1):
        if not isinstance(decision, RiskDecision):
            raise ValueError("decisions must be RiskDecision")
        line = _audit_line(decision, n, prev)
        lines.append(line)
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return tuple(lines)


def write_audit(path: Path, decisions: tuple[RiskDecision, ...]) -> str:
    """Write a fresh audit file; returns the SHA-256 of the last line (head)."""
    lines = audit_lines(decisions)
    path.write_text("".join(x + "\n" for x in lines), encoding="utf-8", newline="\n")
    return verify_audit(path)


def verify_audit(path: Path) -> str:
    """Verify sequence and hash chain; return the head hash. Raises on tamper."""
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        raise ValueError("audit must end with a newline (truncated write?)")
    prev = GENESIS
    for number, line in enumerate(text.splitlines(), start=1):
        data = json.loads(line)
        if data.get("schema") != _SCHEMA or data.get("sequence") != number:
            raise ValueError(f"audit schema/sequence invalid at line {number}")
        if data.get("prev_sha256") != prev:
            raise ValueError(f"audit hash chain broken at line {number}")
        if json.dumps(data, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False) != line:
            raise ValueError(f"audit line {number} is not canonical")
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return prev
