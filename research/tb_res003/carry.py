"""TB-RES-003 (D-039): funding carry, long Spot + short USD-M perpetual (offline).

Rules are fixed in docs/research/TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md;
this module only implements them. Historical public files only; the
perpetual is DATA, nothing is traded (D-001 unchanged). Data from 2025-01-01
on is refused (judge 2025-2026 sealed, D-036).

Time model (UTC hour grid, ``grid_ms[h]`` = open time of hour h):

- decision at 00:00 of day d (hour index h) uses only data available before
  h: closes of hours < h, funding with ``calc_time < h``;
- every trade of that decision executes at the OPEN of hour h (spot and
  perpetual at the same instant);
- a funding record at time tau (hour he = floor(tau)) is paid to a position
  only if it was opened in an hour before he and is still open after the
  open of he (conservative: the funding of the entry hour and of the exit
  hour is never received nor paid);
- liquidation is checked every hour from the entry hour on with the hour's
  mark price HIGH; the spot leg is then sold at the next available open.

Implementation choices that the pre-registration leaves open (declared, not
tuned): an entry gets ``min(equity / K, cash)`` where K is the number of
slices of the universe (1, 2 or 10) and the equity is the one measured at
the decision; a held slice is not resized except by the margin rebalance;
after a margin rebalance the "initial collateral" reference becomes the new
collateral; when an open price is missing an exit is retried at the next
decision and an entry or rebalance is skipped; minimum order sizes are
checked only on ENTRIES (exits and rebalances only reduce positions).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import hashlib
import math
from pathlib import Path

import numpy as np

from trader_binance.tb010_public_data import PublicFile, parse_um_hourly

from research.tb010.panel import HOUR_MS, load_panel

DAY_MS = 86_400_000
DAY_H = 24
SEALED_MS = 1_735_689_600_000          # 2025-01-01T00:00Z
WARMUP_MS = 1_567_296_000_000          # 2019-09-01T00:00Z
START_MS = 1_577_836_800_000           # 2020-01-01T00:00Z
END_MS = SEALED_MS                     # measurement ends 2024-12-31 24:00
JUDGE_START_MS = SEALED_MS             # judge (D-046): 2025-01-01 ..
JUDGE_END_MS = 1_793_491_200_000       # .. 2026-10-31 24:00 (Owner card 2026-12-07)
LOOKBACK_30D_H = 30 * DAY_H
GAP_LIMIT_H = 6
MONDAY_OFFSET_MS = 4 * DAY_MS          # 1970-01-01 was a Thursday


@dataclass(frozen=True)
class Market:
    symbols: tuple[str, ...]
    grid_ms: np.ndarray                 # int64 (T,)
    spot_open: np.ndarray               # float (T, S), NaN = missing
    spot_close: np.ndarray
    spot_qvol: np.ndarray
    perp_open: np.ndarray
    perp_close: np.ndarray
    mark_open: np.ndarray
    mark_high: np.ndarray
    mark_close: np.ndarray
    covered: np.ndarray                 # bool (T, S): month has all four datasets
    funding_ms: tuple[np.ndarray, ...]  # per symbol, calc_time (available) ms
    funding_rate: tuple[np.ndarray, ...]
    dataset_sha256: str
    coverage: dict = field(default_factory=dict)

    def col(self, symbol: str) -> int:
        return self.symbols.index(symbol)


@dataclass(frozen=True)
class CarryConfig:
    universe: tuple[str, ...] | None    # fixed symbols; None = TOP-N ranking
    top_n: int = 10
    entry: str = "ALWAYS"               # ALWAYS | GATED
    leverage: float = 1.0
    spot_fee: float = 10e-4
    spot_slip: float = 5e-4
    perp_fee: float = 5e-4
    perp_slip: float = 5e-4
    capital: float = 10_000.0
    gate_enter: float = 0.10            # annualized, last 7 days of funding
    gate_exit: float = 0.0
    margin_floor: float = 0.5
    maintenance: float = 0.01
    liquidation_fee: float = 0.01
    min_spot: float = 0.0               # 0 = minimums off (10,000 USDT runs)
    min_perp: tuple[tuple[str, float], ...] = ()
    min_perp_default: float = 0.0
    exclude: tuple[str, ...] = ()       # gate 6: slices removed

    @property
    def slices(self) -> int:
        return len(self.universe) if self.universe is not None else self.top_n


COSTS = {  # (spot fee, spot slip, perp fee, perp slip) in bps, section 5
    "base": (10, 5, 5, 5),
    "adverse": (20, 15, 10, 15),
    "severe": (40, 35, 20, 35),
}


def with_costs(cfg: CarryConfig, scenario: str) -> CarryConfig:
    sf, ss, pf, ps = (x / 10_000 for x in COSTS[scenario])
    return replace(cfg, spot_fee=sf, spot_slip=ss, perp_fee=pf, perp_slip=ps)


# ------------------------------------------------------------------ loading


def _digest(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.name.encode())
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def _months_in(folder: Path, pattern: str, cut: int) -> set[str]:
    if not folder.is_dir():
        return set()
    return {z.stem[cut:cut + 7] for z in folder.glob(pattern)}


def _load_perp(data_dir: Path, kind: str, symbol: str, judge: bool = False
               ) -> tuple[np.ndarray, np.ndarray, str, dict[str, int]]:
    """(open_ms, values[o,h,l,c]) of a um_1h / um_mark_1h folder, cached."""
    folder = data_dir / kind / symbol
    zips = sorted(folder.glob(f"{symbol}-1h-*.zip")) if folder.is_dir() else []
    if not zips:
        return np.zeros(0, np.int64), np.zeros((0, 4)), "", {}
    digest = _digest(zips)
    cache = folder / f".tbres003-{digest[:16]}.npz"
    if cache.is_file():
        st = np.load(cache)
        return st["open_ms"], st["values"], digest, {}
    ms: list[int] = []
    rows: list[tuple[float, float, float, float]] = []
    dropped: dict[str, int] = {}
    for z in zips:
        period = z.stem[len(symbol) + 4:]
        item = PublicFile(kind, symbol, period)
        bars, d = parse_um_hourly(item, z, z.with_name(z.name + ".CHECKSUM"), judge=judge)
        for k, v in d.items():
            dropped[k] = dropped.get(k, 0) + v
        for b in bars:
            ms.append(b.open_ms)
            rows.append((float(b.open), float(b.high), float(b.low), float(b.close)))
    arr = np.asarray(ms, dtype=np.int64)
    vals = np.asarray(rows, dtype=np.float64).reshape(-1, 4)
    if arr.size and np.any(np.diff(arr) <= 0):
        raise ValueError(f"{kind} {symbol}: hours overlap across files")
    np.savez(cache, open_ms=arr, values=vals)
    return arr, vals, digest, dropped


def load_market(data_dir: Path, symbols: list[str] | None = None,
                start_ms: int = WARMUP_MS, *, judge: bool = False) -> Market:
    """Spot 1h + funding (TB-010 panel) and perpetual/mark 1h on one grid.

    ``judge=True`` reads 2025-01..2026-10 for the single Owner-approved judge
    run (D-046); without it 2025+ is refused as before."""
    if symbols is None:
        fund = {p.name for p in (data_dir / "um_funding").iterdir() if p.is_dir()}
        spot = {p.name for p in (data_dir / "spot_1h").iterdir() if p.is_dir()}
        perp = {p.name for p in (data_dir / "um_1h").iterdir() if p.is_dir()}
        symbols = sorted(fund & spot & perp)
    panel = load_panel(data_dir, symbols=symbols, start_ms=start_ms, judge=judge)
    grid = panel.grid_ms
    if grid[-1] >= (JUDGE_END_MS if judge else SEALED_MS):
        raise ValueError("BLOCKED: data after the allowed period reached the market grid")
    T, S = grid.size, len(panel.symbols)
    arrays = {k: np.full((T, S), np.nan) for k in
              ("perp_open", "perp_close", "mark_open", "mark_high", "mark_close")}
    covered = np.zeros((T, S), dtype=bool)
    month_of = np.array([np.datetime64(int(x), "ms").astype("datetime64[M]").astype(str)
                         for x in grid[::DAY_H]])
    month_hour = np.repeat(month_of, DAY_H)[:T]
    digests = [f"panel {panel.dataset_sha256}"]
    coverage: dict[str, dict] = {}
    dropped_all: dict[str, int] = {}
    for j, s in enumerate(panel.symbols):
        for kind, (fo, fc, fh) in (("um_1h", ("perp_open", "perp_close", None)),
                                   ("um_mark_1h", ("mark_open", "mark_close", "mark_high"))):
            ms, vals, dg, dropped = _load_perp(data_dir, kind, s, judge)
            for k, v in dropped.items():
                dropped_all[f"{kind}:{k}"] = dropped_all.get(f"{kind}:{k}", 0) + v
            if not ms.size:
                continue
            digests.append(f"{kind} {s} {dg}")
            keep = (ms >= grid[0]) & (ms <= grid[-1])
            idx = (ms[keep] - grid[0]) // HOUR_MS
            arrays[fo][idx, j] = vals[keep, 0]
            arrays[fc][idx, j] = vals[keep, 3]
            if fh:
                arrays[fh][idx, j] = vals[keep, 1]
        months = (_months_in(data_dir / "spot_1h" / s, f"{s}-1h-*.zip", len(s) + 4)
                  & _months_in(data_dir / "um_1h" / s, f"{s}-1h-*.zip", len(s) + 4)
                  & _months_in(data_dir / "um_mark_1h" / s, f"{s}-1h-*.zip", len(s) + 4)
                  & _months_in(data_dir / "um_funding" / s, f"{s}-fundingRate-*.zip",
                               len(s) + 13))
        covered[:, j] = np.isin(month_hour, sorted(months))
        coverage[s] = {"covered_months": len(months)}
    dataset = hashlib.sha256("\n".join(sorted(digests)).encode()).hexdigest()
    return Market(panel.symbols, grid, panel.data["open"], panel.data["close"],
                  panel.data["quote_volume"], arrays["perp_open"], arrays["perp_close"],
                  arrays["mark_open"], arrays["mark_high"], arrays["mark_close"], covered,
                  panel.funding_ms, panel.funding_rate, dataset,
                  {"per_symbol": coverage, "dropped": dropped_all})


# ------------------------------------------------------------ point-in-time


def day_hours(market: Market) -> np.ndarray:
    """Hour indices of every 00:00 UTC with at least one hour before it."""
    h = np.flatnonzero(market.grid_ms % DAY_MS == 0)
    return h[h >= 1]


def _missing_runs(has: np.ndarray) -> np.ndarray:
    """Length of the run of missing hours ending at each hour (0 if present)."""
    run = np.zeros(has.shape, dtype=np.int32)
    cur = np.zeros(has.shape[1], dtype=np.int32)
    for t in range(has.shape[0]):
        cur = np.where(has[t], 0, cur + 1)
        run[t] = cur
    return run


def eligibility(market: Market, hours: np.ndarray) -> np.ndarray:
    """(D, S) bool, section 2, from data strictly before each decision hour."""
    T, S = market.spot_close.shape
    spot_has = ~np.isnan(market.spot_close)
    perp_has = ~np.isnan(market.perp_close)
    run = np.maximum(_missing_runs(spot_has), _missing_runs(perp_has))

    def first(has: np.ndarray) -> np.ndarray:
        any_ = has.any(axis=0)
        return np.where(any_, has.argmax(axis=0), T + 1)

    first_spot, first_perp = first(spot_has), first(perp_has)
    first_fund = np.array([f[0] if f.size else np.iinfo(np.int64).max
                           for f in market.funding_ms], dtype=np.int64)
    out = np.zeros((hours.size, S), dtype=bool)
    for d, h in enumerate(hours):
        if h < DAY_H:
            continue
        t_ms = market.grid_ms[h]
        ok = (first_spot <= h - LOOKBACK_30D_H) & (first_perp <= h - LOOKBACK_30D_H)
        ok &= first_fund <= t_ms - 30 * DAY_MS
        ok &= run[h - DAY_H:h].max(axis=0) <= GAP_LIMIT_H
        ok &= market.covered[h]
        out[d] = ok
    return out


def funding_signal(market: Market, hours: np.ndarray, days: int = 7) -> np.ndarray:
    """(D, S) sum of funding rates with calc_time in [t - days, t), x 365/days."""
    t = market.grid_ms[hours]
    out = np.full((hours.size, len(market.symbols)), np.nan)
    for j, (fm, fr) in enumerate(zip(market.funding_ms, market.funding_rate)):
        if not fm.size:
            continue
        csum = np.concatenate([[0.0], np.cumsum(fr)])
        hi = np.searchsorted(fm, t, side="left")
        lo = np.searchsorted(fm, t - days * DAY_MS, side="left")
        val = (csum[hi] - csum[lo]) * 365.0 / days
        out[:, j] = np.where(hi > lo, val, np.nan)
    return out


def gate_states(signal: np.ndarray, enter: float, exit_: float) -> np.ndarray:
    """Hysteresis: on when signal >= enter, off when < exit, else previous."""
    state = np.zeros(signal.shape, dtype=bool)
    cur = np.zeros(signal.shape[1], dtype=bool)
    for d in range(signal.shape[0]):
        s = signal[d]
        cur = np.where(np.isnan(s), False, np.where(s >= enter, True,
                                                    np.where(s < exit_, False, cur)))
        state[d] = cur
    return state


def top_members(market: Market, hours: np.ndarray, eligible: np.ndarray, n: int
                ) -> np.ndarray:
    """(D, S) weekly TOP-n by Spot quote volume of the previous 30 days, among
    the symbols eligible at the Monday 00:00 ranking."""
    qv = np.nan_to_num(market.spot_qvol)
    csum = np.vstack([np.zeros((1, qv.shape[1])), np.cumsum(qv, axis=0)])
    out = np.zeros(eligible.shape, dtype=bool)
    current = np.zeros(eligible.shape[1], dtype=bool)
    for d, h in enumerate(hours):
        if (market.grid_ms[h] - MONDAY_OFFSET_MS) % (7 * DAY_MS) == 0:
            vol = csum[h] - csum[max(0, h - LOOKBACK_30D_H)]
            cand = np.flatnonzero(eligible[d] & (vol > 0))
            order = sorted(cand.tolist(), key=lambda j: (-vol[j], market.symbols[j]))
            current = np.zeros(eligible.shape[1], dtype=bool)
            current[order[:n]] = True
        out[d] = current
    return out


def daily_funding(market: Market, hours: np.ndarray) -> np.ndarray:
    """(D, S) sum of funding rates with calc_time in [t, t + 1 day) (ceiling only)."""
    t = market.grid_ms[hours]
    out = np.zeros((hours.size, len(market.symbols)))
    for j, (fm, fr) in enumerate(zip(market.funding_ms, market.funding_rate)):
        if fm.size:
            csum = np.concatenate([[0.0], np.cumsum(fr)])
            out[:, j] = (csum[np.searchsorted(fm, t + DAY_MS)] - csum[np.searchsorted(fm, t)])
    return out


@dataclass(frozen=True)
class Signals:
    hours: np.ndarray          # decision hours of the measurement period (D,)
    eligible: np.ndarray       # (D, S)
    gated: np.ndarray          # (D, S) GATED state
    signal: np.ndarray         # (D, S) annualized 7-day funding
    top: np.ndarray            # (D, S) weekly TOP-n membership
    funding_day: np.ndarray    # (D, S)


def _assert_sealed(market: Market, limit_ms: int = SEALED_MS) -> None:
    if limit_ms not in (SEALED_MS, JUDGE_END_MS):
        raise ValueError("limit must be the sealed boundary or the judge end")
    if market.grid_ms.size and int(market.grid_ms[-1]) >= limit_ms:
        raise ValueError("BLOCKED: 2025+ data reached the study (judge 2025-2026 is sealed)")
    for fm in market.funding_ms:
        if fm.size and int(fm[-1]) >= limit_ms:
            raise ValueError("BLOCKED: 2025+ funding reached the study (judge is sealed)")


def build_signals(market: Market, cfg: CarryConfig, start_ms: int = START_MS,
                  end_ms: int = END_MS, limit_ms: int = SEALED_MS) -> Signals:
    _assert_sealed(market, limit_ms)
    every = day_hours(market)
    elig = eligibility(market, every)
    sig = funding_signal(market, every)
    gate = gate_states(sig, cfg.gate_enter, cfg.gate_exit)
    top = top_members(market, every, elig, cfg.top_n)
    live = (market.grid_ms[every] >= start_ms) & (market.grid_ms[every] < end_ms)
    hours = every[live]
    return Signals(hours, elig[live], gate[live], sig[live], top[live],
                   daily_funding(market, hours))


def hold_mask(market: Market, sig: Signals, cfg: CarryConfig,
              gate: np.ndarray | None = None) -> np.ndarray:
    S = len(market.symbols)
    if cfg.universe is None:
        member = sig.top.copy()
    else:
        member = np.zeros((sig.hours.size, S), dtype=bool)
        for s in cfg.universe:
            if s in market.symbols:
                member[:, market.col(s)] = True
    for s in cfg.exclude:
        if s in market.symbols:
            member[:, market.col(s)] = False
    hold = member & sig.eligible
    if cfg.entry == "GATED":
        hold &= sig.gated if gate is None else gate
    elif cfg.entry != "ALWAYS":
        raise ValueError("entry must be ALWAYS or GATED")
    return hold


# --------------------------------------------------------------- simulation


@dataclass
class _Pos:
    q: float
    pe: float          # average entry price of the short perpetual
    m: float           # collateral (USDT) in the futures wallet
    m_ref: float       # "initial collateral" for the 50% margin rule
    entry_hour: int
    value_in: float


@dataclass
class SimResult:
    times_ms: np.ndarray       # decision times (D,)
    equity: np.ndarray         # (D + 1,) at each decision before trades + final
    returns: np.ndarray        # (D,)
    decomposition: dict
    counts: dict
    contribution: dict         # symbol -> P&L in USDT


def _ffill(a: np.ndarray) -> np.ndarray:
    out = a.copy()
    idx = np.where(np.isnan(out), 0, np.arange(out.shape[0])[:, None])
    np.maximum.accumulate(idx, axis=0, out=idx)
    return np.take_along_axis(out, idx, axis=0)


def simulate(market: Market, cfg: CarryConfig, hours: np.ndarray, hold: np.ndarray,
             end_ms: int = END_MS, limit_ms: int = SEALED_MS) -> SimResult:
    """Hour-accurate carry book over the decision hours (see module doc)."""
    _assert_sealed(market, limit_ms)
    T, S = market.spot_close.shape
    L = float(cfg.leverage)
    K = cfg.slices
    ss, sf, ps, pf = cfg.spot_slip, cfg.spot_fee, cfg.perp_slip, cfg.perp_fee
    mm = cfg.maintenance
    min_perp = dict(cfg.min_perp)
    so, po = market.spot_open, market.perp_open
    sc_ff, pc_ff = _ffill(market.spot_close), _ffill(market.perp_close)
    mark_close_ff = _ffill(market.mark_close)
    mh = market.mark_high
    end_h = int(min(T, (end_ms - market.grid_ms[0]) // HOUR_MS))
    ev_h = [((fm - market.grid_ms[0]) // HOUR_MS).astype(np.int64) for fm in market.funding_ms]
    ev_r = market.funding_rate

    cash = cfg.capital
    pos: dict[int, _Pos] = {}
    dec = {k: 0.0 for k in ("funding_received", "funding_paid", "spot_fees", "perp_fees",
                            "slippage", "liquidation_loss")}
    cnt = {k: 0 for k in ("entries", "entry_attempts", "refused_min_order", "refused_symbol_days", "exits",
                          "deferred_exits", "rebalances", "liquidations",
                          "funding_events", "funding_price_fallback", "no_open_price",
                          "mark_missing_hours")}
    contrib = {s: 0.0 for s in market.symbols}
    D = hours.size
    equity = np.zeros(D + 1)
    reopened: set[int] = set()     # liquidated since the last decision

    def value(j: int, p: _Pos, h: int) -> float:
        return p.q * sc_ff[h, j] + p.m + p.q * (p.pe - pc_ff[h, j])

    def close(j: int, p: _Pos, h: int) -> float:
        S_, F_ = so[h, j], po[h, j]
        sx, fx = S_ * (1 - ss), F_ * (1 + ps)
        proceeds = p.q * sx * (1 - sf)
        fee_p = p.q * fx * pf
        dec["spot_fees"] += p.q * sx * sf
        dec["perp_fees"] += fee_p
        dec["slippage"] += p.q * S_ * ss + p.q * F_ * ps
        out = proceeds + p.m + p.q * (p.pe - fx) - fee_p
        contrib[market.symbols[j]] += out - p.value_in
        return out

    for d, h in enumerate(hours):
        h = int(h)
        equity[d] = cash + sum(value(j, p, h - 1) for j, p in pos.items())
        eq = equity[d]
        # 1. exits
        for j in sorted(pos):
            if hold[d, j]:
                continue
            if np.isnan(so[h, j]) or np.isnan(po[h, j]):
                cnt["deferred_exits"] += 1
                continue
            cash += close(j, pos.pop(j), h)
            cnt["exits"] += 1
        # 2. margin rebalance (data before h; trade at the open of h)
        for j in sorted(pos):
            p = pos[j]
            mark = mark_close_ff[h - 1, j]
            mark = pc_ff[h - 1, j] if np.isnan(mark) else mark
            if np.isnan(mark) or p.m + p.q * (p.pe - mark) >= cfg.margin_floor * p.m_ref:
                continue
            S_, F_ = so[h, j], po[h, j]
            if np.isnan(S_) or np.isnan(F_):
                cnt["no_open_price"] += 1
                continue
            e = p.q * S_ + p.m + p.q * (p.pe - F_)
            q_new = e * L / (L + 1) / S_
            delta = p.q - q_new
            if delta <= 0:
                continue
            sx, fx = S_ * (1 - ss), F_ * (1 + ps)
            dec["spot_fees"] += delta * sx * sf
            dec["perp_fees"] += delta * fx * pf
            dec["slippage"] += delta * S_ * ss + delta * F_ * ps
            p.m += delta * sx * (1 - sf) + delta * (p.pe - fx) - delta * fx * pf
            p.q = q_new
            p.m_ref = p.m + p.q * (p.pe - F_)
            cnt["rebalances"] += 1
        # 3. entries
        for j in np.flatnonzero(hold[d]):
            j = int(j)
            if j in pos:
                continue
            S_, F_ = so[h, j], po[h, j]
            if np.isnan(S_) or np.isnan(F_):
                cnt["no_open_price"] += 1
                continue
            c = min(eq / K, cash)
            if c <= 0:
                continue
            a, m0 = c * L / (L + 1), c / (L + 1)
            sx, fx = S_ * (1 + ss), F_ * (1 - ps)
            q = a / (sx * (1 + sf))
            # attempts and refusals are counted once per holding episode (a
            # refused slice is retried every day without being counted again)
            first_day = d == 0 or not hold[d - 1, j] or j in reopened
            if first_day:
                cnt["entry_attempts"] += 1
            if cfg.min_spot or min_perp or cfg.min_perp_default:
                need = min_perp.get(market.symbols[j], cfg.min_perp_default)
                if a < cfg.min_spot or q * F_ < need:
                    if first_day:
                        cnt["refused_min_order"] += 1
                        cnt["refused_symbol_days"] += 1
                    else:
                        cnt["refused_symbol_days"] += 1
                    continue
            fee_p = q * fx * pf
            dec["spot_fees"] += q * sx * sf
            dec["perp_fees"] += fee_p
            dec["slippage"] += q * S_ * ss + q * F_ * ps
            pos[j] = _Pos(q, fx, m0 - fee_p, m0, h, c)
            cash -= c
            cnt["entries"] += 1
        reopened = set()
        # 4. funding and liquidation, hour by hour segments until next decision
        h_next = int(hours[d + 1]) if d + 1 < D else end_h
        for j in sorted(pos):
            p = pos[j]
            eh, er = ev_h[j], ev_r[j]
            lo, hi = np.searchsorted(eh, h), np.searchsorted(eh, h_next)
            events = [(int(eh[k]), float(er[k])) for k in range(lo, hi) if eh[k] > p.entry_hour]
            seg_start = h
            liquidated = False
            for he, rate in events + [(h_next, None)]:
                # hours [seg_start, he) with the current collateral
                if he > seg_start:
                    window = mh[seg_start:he, j]
                    cnt["mark_missing_hours"] += int(np.isnan(window).sum())
                    p_liq = (p.m + p.q * p.pe) / (p.q * (1 + mm))
                    hit = np.flatnonzero(window >= p_liq)
                    if hit.size:
                        hl = seg_start + int(hit[0])
                        lost = p.m + p.q * (p.pe - p_liq) + cfg.liquidation_fee * p.q * p_liq
                        dec["liquidation_loss"] += lost
                        k = hl + 1
                        while k < T and np.isnan(so[k, j]):
                            k += 1
                        S_ = so[k, j] if k < T else sc_ff[T - 1, j]
                        sx = S_ * (1 - ss)
                        dec["spot_fees"] += p.q * sx * sf
                        dec["slippage"] += p.q * S_ * ss
                        out = p.q * sx * (1 - sf) - cfg.liquidation_fee * p.q * p_liq
                        contrib[market.symbols[j]] += out - p.value_in
                        cash += out
                        cnt["liquidations"] += 1
                        liquidated = True
                        break
                if rate is None:
                    break
                price = market.mark_open[he, j]
                if np.isnan(price):
                    price = po[he, j]
                    if np.isnan(price):
                        price = pc_ff[he - 1, j]
                    cnt["funding_price_fallback"] += 1
                amount = p.q * price * rate
                p.m += amount
                dec["funding_received" if amount >= 0 else "funding_paid"] += abs(amount)
                cnt["funding_events"] += 1
                seg_start = he
            if liquidated:
                del pos[j]
                reopened.add(j)
    last = end_h - 1
    equity[D] = cash + sum(value(j, p, last) for j, p in pos.items())
    for j, p in pos.items():
        contrib[market.symbols[j]] += value(j, p, last) - p.value_in
    total = equity[D] - cfg.capital
    dec["funding_net"] = dec["funding_received"] - dec["funding_paid"]
    dec["basis_and_price_residual"] = (total - dec["funding_net"] + dec["spot_fees"]
                                       + dec["perp_fees"] + dec["slippage"]
                                       + dec["liquidation_loss"])
    dec["total_pnl"] = total
    rets = equity[1:] / equity[:-1] - 1
    return SimResult(market.grid_ms[hours], equity, rets, dec, cnt,
                     {k: v for k, v in contrib.items() if v})


# ------------------------------------------------------------------ metrics


def metrics(res: SimResult) -> dict:
    eq, r = res.equity, res.returns
    D = r.size
    peak = np.maximum.accumulate(eq)
    dd = float((1 - eq / peak).max())
    worst30 = float(np.min(eq[30:] / eq[:-30] - 1)) if eq.size > 30 else float("nan")
    years = np.array([int(str(np.datetime64(int(t), "ms").astype("datetime64[Y]")))
                      for t in res.times_ms])
    by_year = {int(y): float(np.prod(1 + r[years == y]) - 1) for y in np.unique(years)}
    first = years <= 2022
    sd = r.std(ddof=1) if D > 2 else 0.0
    return {
        "days": int(D),
        "total_return": float(eq[-1] / eq[0] - 1),
        "annualized_return": float((eq[-1] / eq[0]) ** (365.0 / D) - 1) if eq[-1] > 0 else -1.0,
        "sharpe": float(r.mean() / sd * math.sqrt(365.0)) if sd > 0 else 0.0,
        "max_drawdown": dd,
        "worst_30d": worst30,
        "by_year": by_year,
        "half_2020_2022": float(np.prod(1 + r[first]) - 1),
        "half_2023_2024": float(np.prod(1 + r[~first]) - 1),
    }


def shifted_gate(gated: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Random-time null: the GATED path circularly shifted over the days."""
    D = gated.shape[0]
    return np.roll(gated, int(rng.integers(30, D - 30)), axis=0)
