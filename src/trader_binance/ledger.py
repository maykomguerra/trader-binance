"""TB-011-B: single financial ledger of the simulated account (offline only).

One source of truth for cash, positions and results, in `Decimal`. Every
change is an append-only event chained by SHA-256, and the state is rebuilt
only by replaying those events:

- `VIRTUAL_DEPOSIT`: the virtual starting capital. Only as the first event;
  there is no withdrawal or later deposit event (D-037: simulation only).
- `FILL`: an executed BUY or SELL at a price, with its fee in the quote asset.
  The fee is part of the same event, so cash changes in one step.
- `FEE`: a quote-asset charge that is not part of a fill.
- `MARK`: closing prices for every held position. It sets marked equity, the
  peak, and the equity at the start of the UTC day and month.

Conventions:

- A MARK at instant `t` closes the period that ends at `t` (a daily candle
  that opened on day D is marked at D+1 00:00 UTC). The equity at the start of
  a day or month is the last marked equity at or before its first instant.
  A FILL or FEE at `t` belongs to the day that contains `t`.
- Marked equity changes only on MARK. Fills between two marks change cash and
  positions, not the marked equity the risk engine sees.
- The ledger never rounds quantities and never clamps: an event that would
  make cash or a position negative is refused and the state is unchanged.
- Arithmetic runs in a local Decimal context of 34 digits.

The ledger does not decide anything: strategies, the risk engine and the
(simulated) broker decide; the ledger records and reports. `to_account_snapshot`
gives the risk engine the marked state at a decision.

Local file I/O only; no network, credentials or orders.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Iterable, Mapping

from .risk_engine import AccountSnapshot, OpenPosition

GENESIS = "0" * 64
SCHEMA = "TB-FINANCIAL-LEDGER/v1"
PRECISION = 34
_ZERO = Decimal(0)
_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


class EventKind(str, Enum):
    VIRTUAL_DEPOSIT = "VIRTUAL_DEPOSIT"
    FILL = "FILL"
    FEE = "FEE"
    MARK = "MARK"


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass(frozen=True, slots=True)
class LedgerPosition:
    """Open long position. `average_price` excludes fees; `stop_price` is the
    protective stop attached by the entry fill (None if none)."""

    quantity: Decimal
    average_price: Decimal
    stop_price: Decimal | None


@dataclass(frozen=True, slots=True)
class LedgerEvent:
    sequence: int
    kind: EventKind
    at: datetime
    line: str
    sha256: str


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("event time must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _dec(value: object, name: str, *, positive: bool) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be {'> 0' if positive else '>= 0'}")
    return value


def _ceil_day(t: datetime) -> datetime:
    floor = t.replace(hour=0, minute=0, second=0, microsecond=0)
    return floor if floor == t else floor + timedelta(days=1)


def _ceil_month(t: datetime) -> datetime:
    floor = t.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if floor == t:
        return floor
    return floor + timedelta(days=calendar.monthrange(t.year, t.month)[1])


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class FinancialLedger:
    """Append-only financial state of one simulated account."""

    def __init__(self, *, quote_asset: str = "USDT", path: Path | None = None) -> None:
        # Use `create` or `open`; the bare constructor holds no deposit yet.
        if not quote_asset or not quote_asset.isalnum():
            raise ValueError("quote_asset must be a non-empty alphanumeric code")
        self.quote_asset = quote_asset
        self._path = path
        self._events: list[LedgerEvent] = []
        self._head = GENESIS
        self._last_at: datetime | None = None
        self._deposit = _ZERO
        self._cash = _ZERO
        self._positions: dict[str, LedgerPosition] = {}
        self._marks: dict[str, Decimal] = {}
        self._equity = _ZERO
        self._peak = _ZERO
        self._month_start = _ZERO
        self._day_start = _ZERO
        self._next_month = None  # first instant of the next month
        self._next_day = None
        self._realized = _ZERO  # (sell price - average price) x quantity
        self._fees = _ZERO
        self._day_realized = _ZERO
        self._day_entries = 0
        self._marked = False

    # --- construction -----------------------------------------------------

    @classmethod
    def create(cls, deposit: Decimal, at: datetime, *, quote_asset: str = "USDT",
               path: Path | None = None) -> "FinancialLedger":
        """New ledger with its single virtual deposit. With `path`, the file
        must not exist yet; every event is then written with fsync."""
        if path is not None and path.exists():
            raise ValueError(f"ledger file already exists: {path}")
        ledger = cls(quote_asset=quote_asset, path=path)
        ledger._append(EventKind.VIRTUAL_DEPOSIT, _utc(at),
                       {"asset": quote_asset, "amount": str(_dec(deposit, "deposit",
                                                                   positive=True))})
        return ledger

    @classmethod
    def open(cls, path: Path) -> "FinancialLedger":
        """Rebuild the state only by replaying the file; any break raises."""
        text = path.read_text(encoding="utf-8")
        if not text:
            raise ValueError("empty ledger file")
        if not text.endswith("\n"):
            raise ValueError("ledger must end with a newline (truncated write?)")
        lines = text.splitlines()
        first = json.loads(lines[0])
        ledger = cls(quote_asset=first.get("asset", "USDT"), path=None)
        for number, line in enumerate(lines, start=1):
            ledger._replay(line, number)
        ledger._path = path
        return ledger

    def _replay(self, line: str, number: int) -> None:
        data = json.loads(line)
        if _canonical(data) != line:
            raise ValueError(f"ledger line {number} is not canonical")
        if data.get("schema") != SCHEMA or data.get("sequence") != number:
            raise ValueError(f"ledger schema/sequence invalid at line {number}")
        if data.get("prev_sha256") != self._head:
            raise ValueError(f"ledger hash chain broken at line {number}")
        kind = EventKind(data["kind"])
        at = datetime.strptime(data["at_utc"], _FORMAT).replace(tzinfo=timezone.utc)
        body = {k: v for k, v in data.items()
                if k not in ("schema", "sequence", "prev_sha256", "kind", "at_utc",
                             "cash_after", "equity_after")}
        if kind is EventKind.VIRTUAL_DEPOSIT:
            if body.get("asset") != self.quote_asset:
                raise ValueError(f"deposit asset mismatch at line {number}")
            self._append(kind, at, body)
        elif kind is EventKind.FILL:
            stop = body.get("stop_price")
            self.fill(at, body["symbol"], Side(body["side"]), Decimal(body["quantity"]),
                      Decimal(body["price"]), Decimal(body["fee"]), reason=body["reason"],
                      stop_price=None if stop is None else Decimal(stop))
        elif kind is EventKind.FEE:
            self.fee(at, Decimal(body["amount"]), reason=body["reason"])
        else:
            self.mark(at, {s: Decimal(p) for s, p in body["prices"]})
        if self._events[-1].line != line:
            raise ValueError(f"ledger line {number} does not match its replay")

    # --- events -----------------------------------------------------------

    def _check_time(self, at: datetime) -> datetime:
        at = _utc(at)
        if not self._events:
            raise ValueError("the first event must be the virtual deposit")
        if at < self._last_at:
            raise ValueError("events must be in non-decreasing time order")
        return at

    def _roll(self, at: datetime, *, closing: bool) -> None:
        """Start a new UTC day/month when `at` is past its boundary. A MARK
        exactly on a boundary still closes the previous period."""
        def past(boundary: datetime) -> bool:
            return at > boundary if closing else at >= boundary

        if past(self._next_month):
            self._month_start = self._equity
            self._next_month = _ceil_month(at) if closing else _ceil_month(
                at + timedelta(microseconds=1))
        if past(self._next_day):
            self._day_start = self._equity
            self._day_realized = _ZERO
            self._day_entries = 0
            self._next_day = _ceil_day(at) if closing else _ceil_day(
                at + timedelta(microseconds=1))

    def _append(self, kind: EventKind, at: datetime, body: dict) -> LedgerEvent:
        if kind is EventKind.VIRTUAL_DEPOSIT:
            if self._events:
                raise ValueError("a virtual deposit is only allowed as the first event")
            amount = Decimal(body["amount"])
            self._deposit = self._cash = self._equity = amount
            self._peak = self._month_start = self._day_start = amount
            self._next_month = _ceil_month(at)
            self._next_day = _ceil_day(at)
        payload = {"schema": SCHEMA, "sequence": len(self._events) + 1,
                   "prev_sha256": self._head, "kind": kind.value,
                   "at_utc": at.strftime(_FORMAT), "cash_after": str(self._cash),
                   "equity_after": str(self._equity), **body}
        line = _canonical(payload)
        sha = hashlib.sha256(line.encode("utf-8")).hexdigest()
        if self._path is not None:
            with self._path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        event = LedgerEvent(payload["sequence"], kind, at, line, sha)
        self._events.append(event)
        self._head = sha
        self._last_at = at
        return event

    def fill(self, at: datetime, symbol: str, side: Side | str, quantity: Decimal,
             price: Decimal, fee: Decimal, *, reason: str = "",
             stop_price: Decimal | None = None) -> LedgerEvent:
        """Record an executed fill. BUY: cash -= qty x price + fee. SELL:
        cash += qty x price - fee. Refused if cash or the position would go
        negative. `stop_price` is kept with a NEW position (a top-up keeps the
        existing stop)."""
        at = self._check_time(at)
        side = Side(side)
        if not symbol or not isinstance(symbol, str):
            raise ValueError("symbol must be a non-empty string")
        if not isinstance(reason, str):
            raise ValueError("reason must be a string")
        _dec(quantity, "quantity", positive=True)
        _dec(price, "price", positive=True)
        _dec(fee, "fee", positive=False)
        if stop_price is not None:
            _dec(stop_price, "stop_price", positive=False)
        with localcontext() as ctx:
            ctx.prec = PRECISION
            gross = quantity * price
            pos = self._positions.get(symbol)
            if side is Side.SELL:
                if pos is None or quantity > pos.quantity:
                    raise ValueError(f"cannot sell more {symbol} than held")
                cash = self._cash + (gross - fee)
                if cash < 0:
                    raise ValueError("fee larger than the sale would leave negative cash")
                self._roll(at, closing=False)
                pnl = (price - pos.average_price) * quantity
                self._cash = cash
                self._realized += pnl
                self._day_realized += pnl - fee
                del self._positions[symbol]
                if quantity < pos.quantity:
                    self._positions[symbol] = LedgerPosition(
                        pos.quantity - quantity, pos.average_price, pos.stop_price)
                else:
                    self._marks.pop(symbol, None)
            else:
                cash = self._cash - (gross + fee)
                if cash < 0:
                    raise ValueError("insufficient virtual cash for the buy")
                self._roll(at, closing=False)
                self._cash = cash
                self._day_realized -= fee
                if pos is None:
                    self._positions[symbol] = LedgerPosition(quantity, price, stop_price)
                    self._day_entries += 1
                else:
                    total = pos.quantity + quantity
                    average = (pos.quantity * pos.average_price + gross) / total
                    self._positions[symbol] = LedgerPosition(total, average, pos.stop_price)
            self._fees += fee
        body = {"symbol": symbol, "side": side.value, "quantity": str(quantity),
                "price": str(price), "fee": str(fee), "fee_asset": self.quote_asset,
                "reason": reason,
                "stop_price": None if stop_price is None else str(stop_price)}
        return self._append(EventKind.FILL, at, body)

    def fee(self, at: datetime, amount: Decimal, *, reason: str) -> LedgerEvent:
        """A quote-asset charge outside a fill."""
        at = self._check_time(at)
        _dec(amount, "amount", positive=True)
        if not reason or not isinstance(reason, str):
            raise ValueError("a fee needs a reason")
        with localcontext() as ctx:
            ctx.prec = PRECISION
            cash = self._cash - amount
            if cash < 0:
                raise ValueError("insufficient virtual cash for the fee")
            self._roll(at, closing=False)
            self._cash = cash
            self._fees += amount
            self._day_realized -= amount
        return self._append(EventKind.FEE, at, {"amount": str(amount), "reason": reason})

    def mark(self, at: datetime, prices: Mapping[str, Decimal]) -> LedgerEvent:
        """Mark every held position at its closing price; sets marked equity,
        peak, and day/month start equity (see module conventions)."""
        at = self._check_time(at)
        if set(prices) != set(self._positions):
            raise ValueError("a mark needs a price for every held position, and only those")
        for symbol, price in prices.items():
            _dec(price, f"mark price of {symbol}", positive=True)
        with localcontext() as ctx:
            ctx.prec = PRECISION
            self._roll(at, closing=True)
            value = self._cash + sum((p.quantity * prices[s]
                                      for s, p in self._positions.items()), _ZERO)
            self._equity = value
            self._peak = max(self._peak, value)
        self._marks = {s: prices[s] for s in self._positions}
        self._marked = True
        return self._append(EventKind.MARK, at,
                            {"prices": [[s, str(prices[s])] for s in self._positions]})

    # --- read-only state ----------------------------------------------------

    @property
    def cash(self) -> Decimal:
        return self._cash

    @property
    def positions(self) -> Mapping[str, LedgerPosition]:
        return MappingProxyType(self._positions)

    @property
    def equity(self) -> Decimal:
        """Marked equity (last MARK; the deposit before the first one)."""
        return self._equity

    @property
    def peak_equity(self) -> Decimal:
        return self._peak

    @property
    def month_start_equity(self) -> Decimal:
        return self._month_start

    @property
    def day_start_equity(self) -> Decimal:
        return self._day_start

    @property
    def deposit(self) -> Decimal:
        return self._deposit

    @property
    def realized_pnl(self) -> Decimal:
        """Sum of (sell price - average price) x quantity, before fees."""
        return self._realized

    @property
    def fees_paid(self) -> Decimal:
        return self._fees

    @property
    def unrealized_pnl(self) -> Decimal:
        """(last mark - average price) x quantity over open positions."""
        with localcontext() as ctx:
            ctx.prec = PRECISION
            return sum(((self._mark_of(s) - p.average_price) * p.quantity
                        for s, p in self._positions.items()), _ZERO)

    @property
    def head_sha256(self) -> str:
        return self._head

    @property
    def events(self) -> tuple[LedgerEvent, ...]:
        return tuple(self._events)

    def balances(self) -> dict[str, Decimal]:
        """Balance per asset: the quote asset plus one entry per held symbol
        (keyed by base asset when the symbol ends with the quote asset)."""
        out = {self.quote_asset: self._cash}
        for symbol, pos in self._positions.items():
            base = symbol[:-len(self.quote_asset)] if symbol.endswith(self.quote_asset) \
                and len(symbol) > len(self.quote_asset) else symbol
            out[base] = out.get(base, _ZERO) + pos.quantity
        return out

    def _mark_of(self, symbol: str) -> Decimal:
        price = self._marks.get(symbol)
        if price is None:
            raise ValueError(f"{symbol} was bought after the last mark; mark it first")
        return price

    def check_invariants(self, tolerance: Decimal = Decimal("1e-18")) -> None:
        """No negative balance, and conservation at the last marks:
        cash + positions at mark + fees = deposit + realized + unrealized
        (within `tolerance` x deposit, for Decimal rounding)."""
        if self._cash < 0 or any(p.quantity <= 0 for p in self._positions.values()):
            raise ValueError("negative balance in the ledger")
        with localcontext() as ctx:
            ctx.prec = PRECISION
            value = sum((p.quantity * self._mark_of(s) for s, p in self._positions.items()),
                        _ZERO)
            left = self._cash + value + self._fees
            right = self._deposit + self._realized + self.unrealized_pnl
            if abs(left - right) > tolerance * self._deposit:
                raise ValueError(f"conservation broken: {left} != {right}")

    def to_account_snapshot(self, *, exclude: Iterable[str] = (),
                            extra: Iterable[OpenPosition] = (),
                            daily: bool = False) -> AccountSnapshot:
        """Marked state for the risk engine. `exclude` drops positions already
        being closed by the caller; `extra` adds entries approved but not yet
        filled. `daily` fills the TB-009-A day fields."""
        skip = set(exclude)
        held = [OpenPosition(s, p.quantity, p.average_price, self._mark_of(s),
                             p.stop_price if p.stop_price is not None else _ZERO)
                for s, p in self._positions.items() if s not in skip]
        positions = tuple(held + list(extra))
        equity = max(self._equity, _ZERO)
        if not daily:
            return AccountSnapshot(equity, self._peak, self._month_start, positions)
        return AccountSnapshot(equity, self._peak, self._month_start, positions,
                               self._day_start, self._day_realized, self._day_entries)
