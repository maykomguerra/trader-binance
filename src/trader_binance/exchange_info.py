"""TB-008-A: public Binance Spot `exchangeInfo` -> verified filters, offline only.

This module never touches the network. It receives the raw bytes of a public
`GET /api/v3/exchangeInfo` response (fetched elsewhere by the opt-in CLI
`examples/fetch_binance_exchange_info.py`, D-044) and:

- validates the response shape and extracts, per requested symbol, the filters
  the simulated broker models (status, PRICE_FILTER, LOT_SIZE,
  MARKET_LOT_SIZE, NOTIONAL; legacy MIN_NOTIONAL is mapped to NOTIONAL);
- compares them with the hand-declared file of TB-011-C, field by field:
  EQUAL, DECLARED_STRICTER (every order the declared file accepts, the exchange
  would also accept on that field), DECLARED_LOOSER (the declared file could
  accept an order the exchange would reject) or MISSING;
- builds a verified filter document (`TB-VERIFIED-SPOT-FILTERS/v1`) with
  provenance (URL, serverTime, received time, SHA-256 of the raw response),
  loadable by `load_verified_filters` for the simulated broker.

Unknown statuses fail closed. Filters the broker does not model are listed,
never silently dropped. Verified filters do not authorize any order.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Mapping, Sequence

from .paper_broker import (
    DeclaredFilters, SymbolStatus, filters_from_document, symbol_filters_from_item,
)

VERIFIED_SCHEMA = "TB-VERIFIED-SPOT-FILTERS/v1"
DIFF_SCHEMA = "TB-EXCHANGE-INFO-DIFF/v1"
PUBLIC_HOST = "data-api.binance.vision"
MODELED_FILTERS = ("PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "NOTIONAL", "MIN_NOTIONAL")

EQUAL = "EQUAL"
DECLARED_STRICTER = "DECLARED_STRICTER"
DECLARED_LOOSER = "DECLARED_LOOSER"
MISSING = "MISSING"

_FIELDS = {  # filter -> ((field, kind), ...); kind decides the comparison rule
    "PRICE_FILTER": (("minPrice", "min"), ("maxPrice", "max"), ("tickSize", "step")),
    "LOT_SIZE": (("minQty", "min"), ("maxQty", "max"), ("stepSize", "step")),
    "MARKET_LOT_SIZE": (("minQty", "min"), ("maxQty", "max"), ("stepSize", "step")),
    "NOTIONAL": (("minNotional", "min"), ("applyMinToMarket", "flag"),
                 ("maxNotional", "max"), ("applyMaxToMarket", "flag")),
}


def _dec(value: object, where: str) -> Decimal:
    if not isinstance(value, str):
        raise ValueError(f"{where}: expected a decimal string")
    try:
        out = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{where}: not a decimal") from exc
    if not out.is_finite() or out < 0:
        raise ValueError(f"{where}: must be a finite non-negative decimal")
    return out


def _norm(value: Decimal) -> str:
    """Canonical text: 0.01000000 -> 0.01, 9000.00000000 -> 9000."""
    return format(value.normalize(), "f")


@dataclass(frozen=True, slots=True)
class ExchangeSymbol:
    """Exchange values for one symbol, as canonical decimal strings / bools."""

    symbol: str
    base_asset: str
    quote_asset: str
    status: str
    filters: Mapping[str, Mapping[str, object]]
    unmodeled_filters: tuple[str, ...]

    def as_item(self) -> dict[str, object]:
        item: dict[str, object] = {"symbol": self.symbol, "base_asset": self.base_asset,
                                   "quote_asset": self.quote_asset, "status": self.status}
        for name in ("PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "NOTIONAL"):
            if name in self.filters:
                item[name] = dict(self.filters[name])
        return item


@dataclass(frozen=True, slots=True)
class ExchangeInfoSnapshot:
    server_time_ms: int
    raw_sha256: str
    symbols: Mapping[str, ExchangeSymbol]
    missing_symbols: tuple[str, ...]


def _filter_values(name: str, raw: Mapping[str, object], where: str) -> dict[str, object]:
    out: dict[str, object] = {}
    for field, kind in _FIELDS[name]:
        value = raw.get(field)
        if kind == "flag":
            if not isinstance(value, bool):
                raise ValueError(f"{where}.{field}: expected bool")
            out[field] = value
        else:
            out[field] = _norm(_dec(value, f"{where}.{field}"))
    return out


def _symbol(raw: Mapping[str, object]) -> ExchangeSymbol:
    symbol = raw.get("symbol")
    if not isinstance(symbol, str) or not symbol:
        raise ValueError("exchangeInfo symbol without name")
    status = raw.get("status")
    if status not in {s.value for s in SymbolStatus}:
        raise ValueError(f"{symbol}: unknown status {status!r} (fail closed)")
    base, quote = raw.get("baseAsset"), raw.get("quoteAsset")
    if not isinstance(base, str) or not isinstance(quote, str) or base + quote != symbol:
        raise ValueError(f"{symbol}: baseAsset + quoteAsset must equal symbol")
    filters: dict[str, dict[str, object]] = {}
    unmodeled: list[str] = []
    raw_filters = raw.get("filters")
    if not isinstance(raw_filters, list):
        raise ValueError(f"{symbol}: filters must be a list")
    for entry in raw_filters:
        kind = entry.get("filterType") if isinstance(entry, dict) else None
        if not isinstance(kind, str):
            raise ValueError(f"{symbol}: filter without filterType")
        if kind in filters:
            raise ValueError(f"{symbol}: duplicate filter {kind}")
        if kind == "MIN_NOTIONAL":  # legacy: min only, one flag for market orders
            legacy = {"minNotional": entry.get("minNotional"),
                      "applyMinToMarket": entry.get("applyToMarket"),
                      "maxNotional": "0", "applyMaxToMarket": False}
            filters["MIN_NOTIONAL"] = _filter_values("NOTIONAL", legacy, f"{symbol}.MIN_NOTIONAL")
        elif kind in _FIELDS:
            filters[kind] = _filter_values(kind, entry, f"{symbol}.{kind}")
        else:
            unmodeled.append(kind)
    if "NOTIONAL" not in filters and "MIN_NOTIONAL" in filters:
        filters["NOTIONAL"] = filters["MIN_NOTIONAL"]
    filters.pop("MIN_NOTIONAL", None)
    for required in ("PRICE_FILTER", "LOT_SIZE", "NOTIONAL"):
        if required not in filters:
            raise ValueError(f"{symbol}: exchangeInfo without {required}")
    return ExchangeSymbol(symbol, base, quote, status, filters, tuple(sorted(unmodeled)))


def parse_exchange_info(raw: bytes, symbols: Sequence[str]) -> ExchangeInfoSnapshot:
    """Parse a raw public exchangeInfo response for the requested symbols."""
    if not symbols:
        raise ValueError("at least one symbol is required")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("exchangeInfo is not UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("exchangeInfo must be a JSON object")
    server_time = data.get("serverTime")
    if not isinstance(server_time, int) or isinstance(server_time, bool) or server_time <= 0:
        raise ValueError("exchangeInfo without a valid serverTime")
    raw_symbols = data.get("symbols")
    if not isinstance(raw_symbols, list):
        raise ValueError("exchangeInfo without a symbols list")
    wanted = set(symbols)
    found: dict[str, ExchangeSymbol] = {}
    for entry in raw_symbols:
        if isinstance(entry, dict) and entry.get("symbol") in wanted:
            parsed = _symbol(entry)
            if parsed.symbol in found:
                raise ValueError(f"duplicate symbol {parsed.symbol} in exchangeInfo")
            found[parsed.symbol] = parsed
    missing = tuple(s for s in symbols if s not in found)
    return ExchangeInfoSnapshot(server_time, hashlib.sha256(raw).hexdigest(), found, missing)


# --- comparison -----------------------------------------------------------------

def _compare(kind: str, declared: object, exchange: object) -> str:
    if declared == exchange:
        return EQUAL
    if kind == "flag":  # applyToMarket: True on the declared side is the stricter one
        return DECLARED_STRICTER if declared is True else DECLARED_LOOSER
    d, e = Decimal(str(declared)), Decimal(str(exchange))
    if d == e:
        return EQUAL
    if kind == "min":
        return DECLARED_STRICTER if d > e else DECLARED_LOOSER
    if kind == "max":  # 0 disables the bound (no maximum)
        if e == 0:
            return DECLARED_STRICTER
        if d == 0:
            return DECLARED_LOOSER
        return DECLARED_STRICTER if d < e else DECLARED_LOOSER
    # step: 0 disables; a declared step that is a multiple of the exchange step
    # only accepts values the exchange accepts too.
    if e == 0:
        return DECLARED_STRICTER
    if d == 0:
        return DECLARED_LOOSER
    return DECLARED_STRICTER if (d % e) == 0 else DECLARED_LOOSER


def _declared_item(declared: DeclaredFilters, symbol: str) -> dict[str, object] | None:
    f = declared.get(symbol)
    if f is None:
        return None
    item: dict[str, object] = {
        "status": f.status.value,
        "PRICE_FILTER": {"minPrice": f.price.min_price, "maxPrice": f.price.max_price,
                         "tickSize": f.price.tick_size},
        "LOT_SIZE": {"minQty": f.lot.min_qty, "maxQty": f.lot.max_qty,
                     "stepSize": f.lot.step_size},
        "NOTIONAL": {"minNotional": f.notional.min_notional,
                     "applyMinToMarket": f.notional.apply_min_to_market,
                     "maxNotional": f.notional.max_notional,
                     "applyMaxToMarket": f.notional.apply_max_to_market},
    }
    if f.market_lot is not None:
        item["MARKET_LOT_SIZE"] = {"minQty": f.market_lot.min_qty,
                                   "maxQty": f.market_lot.max_qty,
                                   "stepSize": f.market_lot.step_size}
    return item


def _text(value: object) -> object:
    return _norm(value) if isinstance(value, Decimal) else value


def compare_with_declared(declared: DeclaredFilters,
                          snapshot: ExchangeInfoSnapshot) -> dict[str, object]:
    """Field-by-field report declared x exchange. `ok` is False on any LOOSER/MISSING."""
    rows: list[dict[str, object]] = []
    unmodeled: dict[str, list[str]] = {}

    def add(symbol: str, field: str, d: object, e: object, verdict: str) -> None:
        rows.append({"symbol": symbol, "field": field, "declared": _text(d),
                     "exchange": e, "verdict": verdict})

    for symbol in sorted(set(declared.symbols) | set(snapshot.symbols)
                         | set(snapshot.missing_symbols)):
        d_item = _declared_item(declared, symbol)
        e_sym = snapshot.symbols.get(symbol)
        if d_item is None or e_sym is None:
            add(symbol, "symbol", "present" if d_item else None,
                "present" if e_sym else None, MISSING)
            continue
        unmodeled[symbol] = list(e_sym.unmodeled_filters)
        status = EQUAL if d_item["status"] == e_sym.status else (
            DECLARED_LOOSER if d_item["status"] == SymbolStatus.TRADING.value
            else DECLARED_STRICTER)
        add(symbol, "status", d_item["status"], e_sym.status, status)
        for name, fields in _FIELDS.items():
            d_f, e_f = d_item.get(name), e_sym.filters.get(name)
            if d_f is None and e_f is None:
                continue
            if d_f is None or e_f is None:
                verdict = DECLARED_STRICTER if e_f is None else DECLARED_LOOSER
                add(symbol, name, "present" if d_f else None, "present" if e_f else None,
                    verdict)
                continue
            for field, kind in fields:
                dv = d_f[field]
                add(symbol, f"{name}.{field}", dv, e_f[field],
                    _compare(kind, _text(dv), e_f[field]))
    bad = [r for r in rows if r["verdict"] in (DECLARED_LOOSER, MISSING)]
    return {
        "schema": DIFF_SCHEMA,
        "server_time_ms": snapshot.server_time_ms,
        "exchange_info_sha256": snapshot.raw_sha256,
        "declared_filters_sha256": declared.file_sha256,
        "ok": not bad,
        "counts": {v: sum(1 for r in rows if r["verdict"] == v)
                   for v in (EQUAL, DECLARED_STRICTER, DECLARED_LOOSER, MISSING)},
        "rows": rows,
        "unmodeled_filters": unmodeled,
        "notice": "Read-only comparison. Verified filters do not authorize any order.",
    }


# --- verified document -------------------------------------------------------------

def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def build_verified_document(snapshot: ExchangeInfoSnapshot, declared: DeclaredFilters, *,
                            source_url: str, received_at: datetime) -> dict[str, object]:
    """Verified filter file for the simulated broker. Costs (fee, slippage) are not in
    exchangeInfo and are copied from the declared file, stated as such."""
    if snapshot.missing_symbols:
        raise ValueError(f"symbols missing in exchangeInfo: {list(snapshot.missing_symbols)}")
    if received_at.tzinfo is None:
        raise ValueError("received_at must be timezone-aware")
    costs = declared.costs
    return {
        "schema": VERIFIED_SCHEMA,
        "verified_against_exchange": True,
        "source": f"Public Binance Spot exchangeInfo ({source_url}); read-only, no credentials.",
        "source_url": source_url,
        "server_time_ms": snapshot.server_time_ms,
        "server_time_utc": _iso(snapshot.server_time_ms),
        "received_at_utc": received_at.astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ"),
        "exchange_info_sha256": snapshot.raw_sha256,
        "costs_source": f"declared file {declared.file_sha256} (not in exchangeInfo)",
        "quote_asset_fee_bps": _norm(Decimal(costs.taker_fee_bps)),
        "slippage_bps": _norm(Decimal(costs.slippage_bps)),
        "symbols": [snapshot.symbols[s].as_item() for s in sorted(snapshot.symbols)],
        "unmodeled_filters": {s: list(snapshot.symbols[s].unmodeled_filters)
                              for s in sorted(snapshot.symbols)},
    }


def load_verified_filters(path: Path) -> DeclaredFilters:
    """Read a verified filter file (local file only; nothing is fetched)."""
    raw_bytes = Path(path).read_bytes()
    data = json.loads(raw_bytes.decode("utf-8"))
    if data.get("schema") != VERIFIED_SCHEMA:
        raise ValueError("unexpected verified filters schema")
    if data.get("verified_against_exchange") is not True:
        raise ValueError("verified filters must say verified_against_exchange: true")
    for key in ("source_url", "server_time_ms", "exchange_info_sha256"):
        if key not in data:
            raise ValueError(f"verified filters without {key}")
    for item in data["symbols"]:
        symbol_filters_from_item(item)  # fail early with the symbol name
    return filters_from_document(data, raw_bytes, verified=True)
