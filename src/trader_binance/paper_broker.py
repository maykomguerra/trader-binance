"""TB-011-C: simulated Spot broker (paper broker), offline only.

`ExecutionPort` is the execution contract the rest of the platform talks to.
`SimulatedSpotBroker` implements it over the TB-011-B `FinancialLedger`; a
future Testnet/Demo adapter (TB-008, needs an Owner mandate) would implement
the same port with a virtual balance, so nothing upstream changes.

Rules of this broker:

- No order without a risk decision. `submit` takes the `RiskDecision` of the
  TB-007-A engine: a BUY needs an APPROVED/REDUCED ENTRY and may not exceed the
  approved quantity; a SELL needs an approved exit. A decision serves one
  order only. Missing or mismatched decisions are REJECTED and recorded.
- Filters are DECLARED values loaded from a versioned file
  (`config/binance_spot_filters_declared.json`), never fetched from an API:
  symbol status (only TRADING accepts new orders; CANCEL_ONLY and the others
  only allow cancels), PRICE_FILTER, LOT_SIZE, MARKET_LOT_SIZE, NOTIONAL. The
  broker validates; it never rounds or resizes a quantity, up or down.
- Idempotency: `client_order_id` is deterministic (SHA-256 of run, symbol,
  side, source event and decision time; Binance format `[A-Za-z0-9-_]{1,36}`).
  Submitting the same order again returns the existing record and never
  executes twice; the same id with different content raises
  `ClientOrderIdConflict` and records nothing.
- States: NEW -> FILLED | REJECTED | EXPIRED | CANCELED (Binance names).
  MARKET fills fully at the NEXT bar open with adverse slippage and a taker
  fee in the quote asset. LIMIT is IOC only (no resting book): it fills at the
  same price if marketable, otherwise EXPIRED. If the next bar is missing or
  late the order EXPIRES: a choice without an execution price stays in cash.
- Every fill is one `FILL` event in the ledger (its reason carries the
  `client_order_id`), and every order transition is one line of an
  append-only order log chained by SHA-256 (fsync when a path is given).
  Reopening rebuilds the orders from the log and reconciles orders the ledger
  shows as filled, so a crash between the two writes cannot cause a re-fill.
- Fault injection for tests: missing bar, unknown submit response (the order
  was accepted but the ack was lost), forced exchange rejection.

Limits: no partial fills, order book, spread or market impact; slippage is a
fixed declared number of bps; fees only in the quote asset (no BNB); filter
values are declared and may differ from the exchange. No network,
credentials, SDK or real orders.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Mapping, Protocol, runtime_checkable

from .ledger import FinancialLedger, Side
from .market import Candle, _decimal, _utc
from .offline_backtest import CostAssumptions
from .risk_engine import RiskAction, RiskDecision, RiskVerdict, SymbolRules

FILTERS_SCHEMA = "TB-DECLARED-SPOT-FILTERS/v1"
ORDER_LOG_SCHEMA = "TB-PAPER-ORDER-LOG/v1"
GENESIS = "0" * 64
PRECISION = 34
_ZERO = Decimal(0)
_BPS = Decimal("10000")
_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
_CLIENT_ID = re.compile(r"[A-Za-z0-9_-]{1,36}")
_LEDGER_TAG = re.compile(r"^order:([A-Za-z0-9_-]{1,36})(?::|$)")


# --- declared filters ---------------------------------------------------------

class SymbolStatus(str, Enum):
    """Binance Spot symbol status. Only TRADING accepts new orders here."""

    TRADING = "TRADING"
    END_OF_DAY = "END_OF_DAY"
    HALT = "HALT"
    BREAK = "BREAK"
    CANCEL_ONLY = "CANCEL_ONLY"


def _nonneg(value: object, name: str) -> Decimal:
    if isinstance(value, str):
        value = Decimal(value)
    return _decimal(value, name, positive=False)


def _multiple(value: Decimal, step: Decimal) -> bool:
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return (value % step) == 0


@dataclass(frozen=True, slots=True)
class PriceFilter:
    """price >= minPrice, price <= maxPrice, price % tickSize == 0; 0 disables."""

    min_price: Decimal
    max_price: Decimal
    tick_size: Decimal

    def __post_init__(self) -> None:
        for name in ("min_price", "max_price", "tick_size"):
            _nonneg(getattr(self, name), name)
        if self.max_price and self.min_price > self.max_price:
            raise ValueError("minPrice above maxPrice")


@dataclass(frozen=True, slots=True)
class LotFilter:
    """LOT_SIZE (all fields required, step > 0) or MARKET_LOT_SIZE (0 disables)."""

    min_qty: Decimal
    max_qty: Decimal
    step_size: Decimal

    def __post_init__(self) -> None:
        for name in ("min_qty", "max_qty", "step_size"):
            _nonneg(getattr(self, name), name)
        if self.max_qty and self.min_qty > self.max_qty:
            raise ValueError("minQty above maxQty")


@dataclass(frozen=True, slots=True)
class NotionalFilter:
    """price x quantity within [minNotional, maxNotional]; for MARKET orders
    each bound applies only if its applyToMarket flag is set."""

    min_notional: Decimal
    apply_min_to_market: bool
    max_notional: Decimal
    apply_max_to_market: bool

    def __post_init__(self) -> None:
        _nonneg(self.min_notional, "min_notional")
        _nonneg(self.max_notional, "max_notional")
        if not isinstance(self.apply_min_to_market, bool) or not isinstance(
                self.apply_max_to_market, bool):
            raise ValueError("applyMinToMarket/applyMaxToMarket must be bool")


@dataclass(frozen=True, slots=True)
class SymbolFilters:
    symbol: str
    base_asset: str
    quote_asset: str
    status: SymbolStatus
    price: PriceFilter
    lot: LotFilter
    market_lot: LotFilter | None
    notional: NotionalFilter

    def __post_init__(self) -> None:
        if not self.symbol or self.symbol != self.base_asset + self.quote_asset:
            raise ValueError(f"{self.symbol}: symbol must be base_asset + quote_asset")
        if not isinstance(self.status, SymbolStatus):
            raise ValueError("status must be SymbolStatus")
        if self.lot.step_size <= 0:
            raise ValueError(f"{self.symbol}: LOT_SIZE stepSize must be > 0")

    def to_risk_rules(self) -> SymbolRules:
        """The same declared minimums for the risk engine (MARKET entries), so
        risk sizing and broker validation never disagree."""
        step = self.lot.step_size
        min_qty = self.lot.min_qty
        if self.market_lot is not None:
            if self.market_lot.step_size > step:
                step = self.market_lot.step_size
            min_qty = max(min_qty, self.market_lot.min_qty)
        min_notional = self.notional.min_notional if self.notional.apply_min_to_market \
            else _ZERO
        return SymbolRules(self.symbol, step, min_qty, min_notional)


@dataclass(frozen=True, slots=True)
class DeclaredFilters:
    """The versioned file, with its SHA-256 so every run states what it used."""

    symbols: Mapping[str, SymbolFilters]
    verified_against_exchange: bool
    source: str
    file_sha256: str
    costs: CostAssumptions

    def get(self, symbol: str) -> SymbolFilters | None:
        return self.symbols.get(symbol)


def _lot(raw: Mapping[str, str]) -> LotFilter:
    return LotFilter(_nonneg(raw["minQty"], "minQty"), _nonneg(raw["maxQty"], "maxQty"),
                     _nonneg(raw["stepSize"], "stepSize"))


def load_declared_filters(path: Path) -> DeclaredFilters:
    """Read the declared filter file (local file only; nothing is fetched)."""
    raw_bytes = Path(path).read_bytes()
    data = json.loads(raw_bytes.decode("utf-8"))
    if data.get("schema") != FILTERS_SCHEMA:
        raise ValueError("unexpected declared filters schema")
    if data.get("verified_against_exchange") is not False:
        # This slice only knows hand-declared values; a verified file needs TB-008.
        raise ValueError("declared filters must say verified_against_exchange: false")
    return filters_from_document(data, raw_bytes, verified=False)


def symbol_filters_from_item(item: Mapping[str, object]) -> SymbolFilters:
    """One symbol entry of a filter file (declared or verified) -> SymbolFilters."""
    pf, nf = item["PRICE_FILTER"], item["NOTIONAL"]
    market = item.get("MARKET_LOT_SIZE")
    return SymbolFilters(
        item["symbol"], item["base_asset"], item["quote_asset"],
        SymbolStatus(item["status"]),
        PriceFilter(_nonneg(pf["minPrice"], "minPrice"), _nonneg(pf["maxPrice"], "maxPrice"),
                    _nonneg(pf["tickSize"], "tickSize")),
        _lot(item["LOT_SIZE"]), None if market is None else _lot(market),
        NotionalFilter(_nonneg(nf["minNotional"], "minNotional"), nf["applyMinToMarket"],
                       _nonneg(nf["maxNotional"], "maxNotional"), nf["applyMaxToMarket"]),
    )


def filters_from_document(data: Mapping[str, object], raw_bytes: bytes, *,
                          verified: bool) -> DeclaredFilters:
    """Shared body of the declared (TB-011-C) and verified (TB-008-A) loaders."""
    symbols: dict[str, SymbolFilters] = {}
    for item in data["symbols"]:
        filters = symbol_filters_from_item(item)
        if filters.symbol in symbols:
            raise ValueError(f"duplicate symbol {filters.symbol}")
        symbols[filters.symbol] = filters
    costs = CostAssumptions(Decimal(data["quote_asset_fee_bps"]), Decimal(data["slippage_bps"]))
    return DeclaredFilters(MappingProxyType(symbols), verified, data["source"],
                           hashlib.sha256(raw_bytes).hexdigest(), costs)


# --- orders -------------------------------------------------------------------

class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"  # IOC only in this slice


class OrderStatus(str, Enum):
    NEW = "NEW"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELED = "CANCELED"


FINAL_STATUSES = frozenset({OrderStatus.FILLED, OrderStatus.REJECTED, OrderStatus.EXPIRED,
                            OrderStatus.CANCELED})


class BrokerReason(str, Enum):
    ACCEPTED = "ACCEPTED"
    FILLED_AT_NEXT_OPEN = "FILLED_AT_NEXT_OPEN"
    # risk linkage
    RISK_DECISION_REQUIRED = "RISK_DECISION_REQUIRED"
    RISK_DECISION_MISMATCH = "RISK_DECISION_MISMATCH"
    RISK_NOT_APPROVED = "RISK_NOT_APPROVED"
    ABOVE_RISK_APPROVED_QUANTITY = "ABOVE_RISK_APPROVED_QUANTITY"
    RISK_DECISION_ALREADY_USED = "RISK_DECISION_ALREADY_USED"
    # declared exchange rules
    UNKNOWN_SYMBOL = "UNKNOWN_SYMBOL"
    SYMBOL_NOT_TRADING = "SYMBOL_NOT_TRADING"
    LIMIT_PRICE_REQUIRED = "LIMIT_PRICE_REQUIRED"
    PRICE_NOT_ALLOWED_FOR_MARKET = "PRICE_NOT_ALLOWED_FOR_MARKET"
    PRICE_FILTER_MIN = "PRICE_FILTER_MIN"
    PRICE_FILTER_MAX = "PRICE_FILTER_MAX"
    PRICE_FILTER_TICK = "PRICE_FILTER_TICK"
    LOT_SIZE_MIN = "LOT_SIZE_MIN"
    LOT_SIZE_MAX = "LOT_SIZE_MAX"
    LOT_SIZE_STEP = "LOT_SIZE_STEP"
    MARKET_LOT_SIZE_MIN = "MARKET_LOT_SIZE_MIN"
    MARKET_LOT_SIZE_MAX = "MARKET_LOT_SIZE_MAX"
    MARKET_LOT_SIZE_STEP = "MARKET_LOT_SIZE_STEP"
    NOTIONAL_MIN = "NOTIONAL_MIN"
    NOTIONAL_MAX = "NOTIONAL_MAX"
    # execution
    INSUFFICIENT_QUOTE = "INSUFFICIENT_QUOTE"
    INSUFFICIENT_BASE = "INSUFFICIENT_BASE"
    LIMIT_NOT_MARKETABLE = "LIMIT_NOT_MARKETABLE"
    NO_EXECUTABLE_BAR = "NO_EXECUTABLE_BAR"
    CANCELED_BY_CLIENT = "CANCELED_BY_CLIENT"
    SIMULATED_EXCHANGE_REJECTION = "SIMULATED_EXCHANGE_REJECTION"
    RECONCILED_FROM_LEDGER = "RECONCILED_FROM_LEDGER"


def make_client_order_id(run_id: str, symbol: str, side: Side | str, source_event_id: str,
                         decided_at: datetime) -> str:
    """Deterministic id: the same decision always maps to the same order."""
    payload = json.dumps([run_id, symbol, Side(side).value, source_event_id,
                          _utc(decided_at, "decided_at").strftime(_FORMAT)],
                         separators=(",", ":"), ensure_ascii=False)
    return "tb-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True, slots=True)
class OrderIntent:
    """What the caller asks the port to do. `reference_price` is the last known
    close at the decision (used for MARKET NOTIONAL, as Binance uses its
    reference/average price); it is not the fill price."""

    client_order_id: str
    symbol: str
    side: Side
    order_type: OrderType
    quantity: Decimal
    decided_at: datetime
    source_event_id: str
    reference_price: Decimal
    limit_price: Decimal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.client_order_id, str) or not _CLIENT_ID.fullmatch(
                self.client_order_id):
            raise ValueError("client_order_id must match [A-Za-z0-9_-]{1,36}")
        if not isinstance(self.symbol, str) or not self.symbol:
            raise ValueError("symbol required")
        object.__setattr__(self, "side", Side(self.side))
        object.__setattr__(self, "order_type", OrderType(self.order_type))
        _decimal(self.quantity, "quantity", positive=True)
        object.__setattr__(self, "decided_at", _utc(self.decided_at, "decided_at"))
        if not isinstance(self.source_event_id, str) or not self.source_event_id:
            raise ValueError("source_event_id required")
        _decimal(self.reference_price, "reference_price", positive=True)
        if self.limit_price is not None:
            _decimal(self.limit_price, "limit_price", positive=True)
        if not isinstance(self.reason, str):
            raise ValueError("reason must be a string")

    @classmethod
    def create(cls, *, run_id: str, symbol: str, side: Side | str, quantity: Decimal,
               decided_at: datetime, source_event_id: str, reference_price: Decimal,
               order_type: OrderType | str = OrderType.MARKET,
               limit_price: Decimal | None = None, reason: str = "") -> "OrderIntent":
        cid = make_client_order_id(run_id, symbol, side, source_event_id, decided_at)
        return cls(cid, symbol, Side(side), OrderType(order_type), quantity, decided_at,
                   source_event_id, reference_price, limit_price, reason)

    def payload(self) -> dict[str, object]:
        return {
            "client_order_id": self.client_order_id, "symbol": self.symbol,
            "side": self.side.value, "type": self.order_type.value,
            "quantity": str(self.quantity), "decided_at_utc": self.decided_at.strftime(_FORMAT),
            "source_event_id": self.source_event_id,
            "reference_price": str(self.reference_price),
            "limit_price": None if self.limit_price is None else str(self.limit_price),
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class OrderRecord:
    """Current state of one order. Fill fields are set only when FILLED."""

    intent: OrderIntent
    status: OrderStatus
    reason: BrokerReason
    updated_at: datetime
    risk_key: str | None = None
    stop_price: Decimal | None = None
    fill_price: Decimal | None = None
    fee_quote: Decimal | None = None
    fill_bar_event_id: str | None = None
    ledger_sequence: int | None = None

    @property
    def client_order_id(self) -> str:
        return self.intent.client_order_id

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES

    def payload(self) -> dict[str, object]:
        def s(v: Decimal | None) -> str | None:
            return None if v is None else str(v)
        return {
            "order": self.intent.payload(), "status": self.status.value,
            "broker_reason": self.reason.value,
            "updated_at_utc": self.updated_at.strftime(_FORMAT), "risk_key": self.risk_key,
            "stop_price": s(self.stop_price), "fill_price": s(self.fill_price),
            "fee_quote": s(self.fee_quote), "fill_bar_event_id": self.fill_bar_event_id,
            "ledger_sequence": self.ledger_sequence,
        }


def _record_from_payload(data: Mapping[str, object]) -> OrderRecord:
    o = data["order"]

    def d(v: object) -> Decimal | None:
        return None if v is None else Decimal(str(v))

    def t(v: str) -> datetime:
        return datetime.strptime(v, _FORMAT).replace(tzinfo=timezone.utc)

    intent = OrderIntent(o["client_order_id"], o["symbol"], Side(o["side"]),
                         OrderType(o["type"]), Decimal(o["quantity"]), t(o["decided_at_utc"]),
                         o["source_event_id"], Decimal(o["reference_price"]),
                         d(o["limit_price"]), o["reason"])
    return OrderRecord(intent, OrderStatus(data["status"]), BrokerReason(data["broker_reason"]),
                       t(data["updated_at_utc"]), data["risk_key"], d(data["stop_price"]),
                       d(data["fill_price"]), d(data["fee_quote"]), data["fill_bar_event_id"],
                       data["ledger_sequence"])


@dataclass(frozen=True, slots=True)
class ExecutionBar:
    """The only market data the broker needs: the open of a bar."""

    symbol: str
    open_time: datetime
    open_price: Decimal
    source_event_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "open_time", _utc(self.open_time, "open_time"))
        _decimal(self.open_price, "open_price", positive=True)

    @classmethod
    def from_candle(cls, candle: Candle) -> "ExecutionBar":
        return cls(candle.pair.symbol, candle.open_time, candle.open, candle.source_event_id)


class ClientOrderIdConflict(ValueError):
    """Same client_order_id with different content: nothing is recorded."""


class UnknownOrderResponse(RuntimeError):
    """The submit outcome is unknown to the caller (lost acknowledgement).
    Recover with `get_order` or by submitting the same intent again."""

    def __init__(self, client_order_id: str) -> None:
        super().__init__(f"unknown response for {client_order_id}")
        self.client_order_id = client_order_id


@runtime_checkable
class ExecutionPort(Protocol):
    """Execution contract. The simulated broker implements it now; a future
    Testnet/Demo adapter would implement it with a virtual balance."""

    def submit(self, intent: OrderIntent, risk: RiskDecision | None) -> OrderRecord: ...

    def cancel(self, client_order_id: str, at: datetime) -> OrderRecord: ...

    def get_order(self, client_order_id: str) -> OrderRecord | None: ...

    def open_orders(self, symbol: str | None = None) -> tuple[OrderRecord, ...]: ...


@dataclass(frozen=True, slots=True)
class FaultInjection:
    """Test-only faults. `missing_bars`: (symbol, open_time) treated as absent;
    `unknown_response_ids`: the first submit of these ids is accepted but
    raises `UnknownOrderResponse`; `forced_rejections`: ids rejected by the
    simulated exchange."""

    missing_bars: frozenset[tuple[str, datetime]] = frozenset()
    unknown_response_ids: frozenset[str] = frozenset()
    forced_rejections: frozenset[str] = frozenset()


NO_FAULTS = FaultInjection()


def _risk_key(risk: RiskDecision) -> str:
    raw = json.dumps([risk.action.value, risk.symbol, risk.source_event_id,
                      risk.decided_at.strftime(_FORMAT), risk.policy_sha256],
                     separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class SimulatedSpotBroker:
    """Offline `ExecutionPort` over a `FinancialLedger` (see module docstring)."""

    def __init__(self, ledger: FinancialLedger, filters: DeclaredFilters, *,
                 costs: CostAssumptions | None = None, path: Path | None = None,
                 faults: FaultInjection = NO_FAULTS,
                 max_open_delay: timedelta = timedelta(minutes=1)) -> None:
        if not isinstance(ledger, FinancialLedger):
            raise ValueError("ledger must be FinancialLedger")
        if not isinstance(filters, DeclaredFilters):
            raise ValueError("filters must be DeclaredFilters")
        costs = filters.costs if costs is None else costs
        if costs.min_notional_quote != 0:
            raise ValueError("minimums come from the declared NOTIONAL filter, not costs")
        for f in filters.symbols.values():
            if f.quote_asset != ledger.quote_asset:
                raise ValueError(f"{f.symbol}: quote asset differs from the ledger")
        self.ledger = ledger
        self.filters = filters
        self.costs = costs
        self.faults = faults
        self.max_open_delay = max_open_delay
        self._path = path
        self._orders: dict[str, OrderRecord] = {}
        self._order_seq: list[str] = []  # submission order
        self._used_risk: dict[str, str] = {}
        self._unknown_fired: set[str] = set()
        self._head = GENESIS
        self._lines = 0

    # --- persistence --------------------------------------------------------

    @classmethod
    def open(cls, path: Path, ledger: FinancialLedger, filters: DeclaredFilters,
             **kwargs) -> "SimulatedSpotBroker":
        """Rebuild orders from the log (verifying the chain), then reconcile
        NEW orders that the ledger already shows as filled."""
        broker = cls(ledger, filters, path=None, **kwargs)
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if text and not text.endswith("\n"):
                raise ValueError("order log must end with a newline (truncated write?)")
            for number, line in enumerate(text.splitlines(), start=1):
                data = json.loads(line)
                if _canonical(data) != line:
                    raise ValueError(f"order log line {number} is not canonical")
                if data.get("schema") != ORDER_LOG_SCHEMA or data.get("sequence") != number:
                    raise ValueError(f"order log schema/sequence invalid at line {number}")
                if data.get("prev_sha256") != broker._head:
                    raise ValueError(f"order log hash chain broken at line {number}")
                body = {k: v for k, v in data.items()
                        if k not in ("schema", "sequence", "prev_sha256")}
                broker._apply(_record_from_payload(body))
                broker._head = hashlib.sha256(line.encode("utf-8")).hexdigest()
                broker._lines = number
        broker._path = path
        broker._reconcile_with_ledger()
        return broker

    def _reconcile_with_ledger(self) -> None:
        for event in self.ledger.events:
            data = json.loads(event.line)
            if data.get("kind") != "FILL":
                continue
            match = _LEDGER_TAG.match(data.get("reason", ""))
            if match is None:
                continue
            record = self._orders.get(match.group(1))
            if record is None:
                raise ValueError(f"ledger fill for unknown order {match.group(1)}")
            if record.status is OrderStatus.FILLED:
                continue
            if record.status is not OrderStatus.NEW:
                raise ValueError(f"ledger fill for {record.client_order_id} in {record.status}")
            self._store(replace(record, status=OrderStatus.FILLED,
                                reason=BrokerReason.RECONCILED_FROM_LEDGER,
                                updated_at=event.at, fill_price=Decimal(data["price"]),
                                fee_quote=Decimal(data["fee"]),
                                ledger_sequence=event.sequence))

    def _apply(self, record: OrderRecord) -> None:
        cid = record.client_order_id
        if cid not in self._orders:
            self._order_seq.append(cid)
        self._orders[cid] = record
        if record.risk_key is not None and record.status is not OrderStatus.REJECTED:
            self._used_risk[record.risk_key] = cid

    def _store(self, record: OrderRecord) -> OrderRecord:
        payload = {"schema": ORDER_LOG_SCHEMA, "sequence": self._lines + 1,
                   "prev_sha256": self._head, **record.payload()}
        line = _canonical(payload)
        if self._path is not None:
            with self._path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        self._head = hashlib.sha256(line.encode("utf-8")).hexdigest()
        self._lines += 1
        self._apply(record)
        return record

    @property
    def head_sha256(self) -> str:
        return self._head

    # --- ExecutionPort ------------------------------------------------------

    def get_order(self, client_order_id: str) -> OrderRecord | None:
        return self._orders.get(client_order_id)

    def open_orders(self, symbol: str | None = None) -> tuple[OrderRecord, ...]:
        return tuple(r for cid in self._order_seq
                     if (r := self._orders[cid]).status is OrderStatus.NEW
                     and (symbol is None or r.intent.symbol == symbol))

    def orders(self) -> tuple[OrderRecord, ...]:
        return tuple(self._orders[cid] for cid in self._order_seq)

    def submit(self, intent: OrderIntent, risk: RiskDecision | None) -> OrderRecord:
        if not isinstance(intent, OrderIntent):
            raise ValueError("intent must be OrderIntent")
        existing = self._orders.get(intent.client_order_id)
        if existing is not None:
            if existing.intent != intent:
                raise ClientOrderIdConflict(
                    f"{intent.client_order_id} already used with different content")
            return existing  # idempotent: never executes twice
        key = _risk_key(risk) if isinstance(risk, RiskDecision) else None
        reason = self._check_risk(intent, risk, key) or self._check_filters(intent)
        if reason is None and intent.client_order_id in self.faults.forced_rejections:
            reason = BrokerReason.SIMULATED_EXCHANGE_REJECTION
        if reason is not None:
            return self._store(OrderRecord(intent, OrderStatus.REJECTED, reason,
                                           intent.decided_at, key))
        stop = risk.stop_price if intent.side is Side.BUY else None
        record = self._store(OrderRecord(intent, OrderStatus.NEW, BrokerReason.ACCEPTED,
                                         intent.decided_at, key, stop))
        cid = intent.client_order_id
        if cid in self.faults.unknown_response_ids and cid not in self._unknown_fired:
            self._unknown_fired.add(cid)
            raise UnknownOrderResponse(cid)
        return record

    def cancel(self, client_order_id: str, at: datetime) -> OrderRecord:
        """Cancel a NEW order (allowed in any symbol status, CANCEL_ONLY too).
        A final order is returned unchanged."""
        record = self._orders.get(client_order_id)
        if record is None:
            raise KeyError(client_order_id)
        if record.is_final:
            return record
        at = _utc(at, "at")
        return self._store(replace(record, status=OrderStatus.CANCELED,
                                   reason=BrokerReason.CANCELED_BY_CLIENT, updated_at=at))

    # --- validation ---------------------------------------------------------

    def _check_risk(self, intent: OrderIntent, risk: RiskDecision | None,
                    key: str | None) -> BrokerReason | None:
        if not isinstance(risk, RiskDecision) or key is None:
            return BrokerReason.RISK_DECISION_REQUIRED
        if (risk.symbol != intent.symbol or risk.source_event_id != intent.source_event_id
                or risk.decided_at != intent.decided_at):
            return BrokerReason.RISK_DECISION_MISMATCH
        if intent.side is Side.BUY:
            if risk.action is not RiskAction.ENTRY:
                return BrokerReason.RISK_DECISION_MISMATCH
            if risk.verdict not in (RiskVerdict.APPROVED, RiskVerdict.REDUCED):
                return BrokerReason.RISK_NOT_APPROVED
        else:
            if risk.action not in (RiskAction.STRATEGY_EXIT, RiskAction.STOP_EXIT):
                return BrokerReason.RISK_DECISION_MISMATCH
            if risk.verdict is not RiskVerdict.APPROVED:
                return BrokerReason.RISK_NOT_APPROVED
        if intent.quantity > risk.approved_quantity:
            return BrokerReason.ABOVE_RISK_APPROVED_QUANTITY
        if key in self._used_risk:
            return BrokerReason.RISK_DECISION_ALREADY_USED
        return None

    def _check_filters(self, intent: OrderIntent) -> BrokerReason | None:
        f = self.filters.get(intent.symbol)
        if f is None:
            return BrokerReason.UNKNOWN_SYMBOL
        if f.status is not SymbolStatus.TRADING:
            return BrokerReason.SYMBOL_NOT_TRADING
        market = intent.order_type is OrderType.MARKET
        if market and intent.limit_price is not None:
            return BrokerReason.PRICE_NOT_ALLOWED_FOR_MARKET
        if not market:
            price = intent.limit_price
            if price is None:
                return BrokerReason.LIMIT_PRICE_REQUIRED
            pf = f.price
            if pf.min_price and price < pf.min_price:
                return BrokerReason.PRICE_FILTER_MIN
            if pf.max_price and price > pf.max_price:
                return BrokerReason.PRICE_FILTER_MAX
            if pf.tick_size and not _multiple(price, pf.tick_size):
                return BrokerReason.PRICE_FILTER_TICK
        qty = intent.quantity
        if qty < f.lot.min_qty:
            return BrokerReason.LOT_SIZE_MIN
        if f.lot.max_qty and qty > f.lot.max_qty:
            return BrokerReason.LOT_SIZE_MAX
        if not _multiple(qty, f.lot.step_size):
            return BrokerReason.LOT_SIZE_STEP
        if market and f.market_lot is not None:
            ml = f.market_lot
            if ml.min_qty and qty < ml.min_qty:
                return BrokerReason.MARKET_LOT_SIZE_MIN
            if ml.max_qty and qty > ml.max_qty:
                return BrokerReason.MARKET_LOT_SIZE_MAX
            if ml.step_size and not _multiple(qty, ml.step_size):
                return BrokerReason.MARKET_LOT_SIZE_STEP
        nf = f.notional
        with localcontext() as ctx:
            ctx.prec = PRECISION
            notional = qty * (intent.reference_price if market else intent.limit_price)
        if (not market or nf.apply_min_to_market) and notional < nf.min_notional:
            return BrokerReason.NOTIONAL_MIN
        if (nf.max_notional and (not market or nf.apply_max_to_market)
                and notional > nf.max_notional):
            return BrokerReason.NOTIONAL_MAX
        return None

    # --- simulated execution ------------------------------------------------

    def on_bar(self, bar: ExecutionBar) -> tuple[OrderRecord, ...]:
        """Execute or expire the NEW orders of `bar.symbol` decided at or before
        its open. Returns the records that changed, in submission order."""
        if not isinstance(bar, ExecutionBar):
            raise ValueError("bar must be ExecutionBar")
        changed: list[OrderRecord] = []
        missing = (bar.symbol, bar.open_time) in self.faults.missing_bars
        for record in self.open_orders(bar.symbol):
            intent = record.intent
            if bar.open_time < intent.decided_at:
                continue  # a bar from before the decision can never fill it
            if missing or bar.open_time - intent.decided_at > self.max_open_delay:
                changed.append(self._finish(record, OrderStatus.EXPIRED,
                                            BrokerReason.NO_EXECUTABLE_BAR, bar.open_time))
                continue
            changed.append(self._execute(record, bar))
        return tuple(changed)

    def expire_pending(self, at: datetime, symbol: str | None = None) -> tuple[OrderRecord, ...]:
        """Expire NEW orders that will never see a next bar (end of data)."""
        at = _utc(at, "at")
        return tuple(self._finish(r, OrderStatus.EXPIRED, BrokerReason.NO_EXECUTABLE_BAR, at)
                     for r in self.open_orders(symbol))

    def _finish(self, record: OrderRecord, status: OrderStatus, reason: BrokerReason,
                at: datetime) -> OrderRecord:
        return self._store(replace(record, status=status, reason=reason, updated_at=at))

    def _execute(self, record: OrderRecord, bar: ExecutionBar) -> OrderRecord:
        intent = record.intent
        with localcontext() as ctx:
            ctx.prec = PRECISION
            slip = self.costs.slippage_bps / _BPS
            fee_rate = self.costs.taker_fee_bps / _BPS
            buy = intent.side is Side.BUY
            price = +(bar.open_price * (1 + slip if buy else 1 - slip))
            if intent.order_type is OrderType.LIMIT and (
                    price > intent.limit_price if buy else price < intent.limit_price):
                return self._finish(record, OrderStatus.EXPIRED,
                                    BrokerReason.LIMIT_NOT_MARKETABLE, bar.open_time)
            fee = +(intent.quantity * price * fee_rate)
            if buy and intent.quantity * price + fee > self.ledger.cash:
                return self._finish(record, OrderStatus.REJECTED,
                                    BrokerReason.INSUFFICIENT_QUOTE, bar.open_time)
            held = self.ledger.positions.get(intent.symbol)
            if not buy and (held is None or intent.quantity > held.quantity):
                return self._finish(record, OrderStatus.REJECTED,
                                    BrokerReason.INSUFFICIENT_BASE, bar.open_time)
        tag = f"order:{intent.client_order_id}"
        event = self.ledger.fill(bar.open_time, intent.symbol, intent.side, intent.quantity,
                                 price, fee, reason=f"{tag}:{intent.reason}" if intent.reason
                                 else tag, stop_price=record.stop_price if buy else None)
        return self._store(replace(record, status=OrderStatus.FILLED,
                                   reason=BrokerReason.FILLED_AT_NEXT_OPEN,
                                   updated_at=bar.open_time, fill_price=price, fee_quote=fee,
                                   fill_bar_event_id=bar.source_event_id,
                                   ledger_sequence=event.sequence))


def verify_order_log(path: Path) -> str:
    """Verify sequence, canonical form and hash chain; return the head hash."""
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        raise ValueError("order log must end with a newline (truncated write?)")
    prev = GENESIS
    for number, line in enumerate(text.splitlines(), start=1):
        data = json.loads(line)
        if data.get("schema") != ORDER_LOG_SCHEMA or data.get("sequence") != number:
            raise ValueError(f"order log schema/sequence invalid at line {number}")
        if data.get("prev_sha256") != prev or _canonical(data) != line:
            raise ValueError(f"order log line {number} broken")
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return prev
