"""TB-006-B: run the registered P1 strategy library on a collected Spot bundle.

Pipeline (all reused): TB-005-L custody check -> TB-005-F admission ->
`variant_study.run_variant_study` with the D-014 plan (fixed variants,
365-bar read-only warmup, 90-bar OOS segments, 200 virtual USDT, equity
fraction sizing, 10+5 bps base and 20+15 / 40+35 bps stress) -> JSON report
with the D-014 gates. 2025 is SEALED: input reaching 2025-01-01 is refused.

Offline only: no downloads, API, credentials, orders or capital. A PASS on
every computable gate is still NOT a trading authorization.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
from pathlib import Path

from .collected_spot_research import _HEX, _check_custody, _utc
from .holdout_research import DeclaredStress
from .local_spot_csv import _read_bounded, load_local_spot_csv
from .offline_backtest import CostAssumptions
from .replay import HistoricalWindow
from .research_ledger import TrialOutcome, TrialRecord, append_trial, read_trials
from .strategy_library import REGISTRY, FamilyStatus
from .strategy_plugin import EquityFractionSizing, StrategySpec
from .xs_momentum import VARIANT_KEYS as XS_VARIANT_KEYS
from .variant_study import GateStatus, SegmentPlan, StudyReport, run_variant_study

STUDY_SCHEMA = "TB-006-STRATEGY-LIBRARY-STUDY/v1"
SEALED_FROM = datetime(2025, 1, 1, tzinfo=timezone.utc)
COSTS = CostAssumptions(Decimal("10"), Decimal("5"))
STRESS = (
    DeclaredStress("adverse", CostAssumptions(Decimal("20"), Decimal("15"))),
    DeclaredStress("severe", CostAssumptions(Decimal("40"), Decimal("35"))),
)
# Virtual cash per segment by quote asset (~USD 200 planned capital, D-003).
CASH_BY_QUOTE = {"USDT": Decimal("200"), "BTC": Decimal("0.003")}
# D-014 gate 7 regimes, by calendar year of the segment midpoint.
REGIMES = {"bull": (2020, 2021), "bear": (2022,), "range": (2019, 2023)}


def active_variants(quote_asset: str = "USDT") -> tuple[StrategySpec, ...]:
    return tuple(
        v for e in REGISTRY
        if e.status is FamilyStatus.ACTIVE and quote_asset in e.quote_assets
        for v in e.registered_variants
    )


def registered_variants(
    families: tuple[str, ...], quote_asset: str = "USDT",
) -> tuple[StrategySpec, ...]:
    """Reproduction of named families, ARCHIVED included (no new variants)."""
    known = {e.family for e in REGISTRY}
    unknown = [f for f in families if f not in known]
    if unknown:
        raise ValueError(f"unregistered families: {unknown}")
    return tuple(
        v for e in REGISTRY
        if e.family in families and quote_asset in e.quote_assets
        for v in e.registered_variants
    )


def _regime_gate(report_variant) -> tuple[GateStatus, dict[str, str]]:
    sums: dict[str, Decimal] = {}
    for name, years in REGIMES.items():
        values = [
            s.net_change_quote for s in report_variant.segments
            if (s.start + (s.end - s.start) / 2).year in years
        ]
        if values:
            sums[name] = sum(values, Decimal(0))
    if len(sums) < 3:
        return GateStatus.NOT_EVALUATED, {k: str(v) for k, v in sums.items()}
    positive = sum(v > 0 for v in sums.values())
    return (GateStatus.PASS if positive >= 2 else GateStatus.FAIL,
            {k: str(v) for k, v in sums.items()})


def _neighbor_gate(report: StudyReport, variant) -> GateStatus:
    """Gate 9: every registered sibling in the same family is also positive."""
    family = [v for v in report.variants if v.spec.family == variant.spec.family]
    if len(family) < 2:
        return GateStatus.NOT_EVALUATED
    return GateStatus.PASS if all(v.sum_net_change_quote > 0 for v in family) else GateStatus.FAIL


def _f(value: float) -> str:
    return f"{value:.6f}"


def research_strategy_library(
    csv_path: Path, manifest_path: Path, custody_path: Path, *,
    expected_csv_sha256: str, segment_slots: int = 90, context_slots: int = 365,
    ledger_path: Path | None = None, recorded_at: datetime | None = None,
    reproduce_families: tuple[str, ...] = (),
) -> dict[str, object]:
    if not isinstance(expected_csv_sha256, str) or not _HEX.fullmatch(expected_csv_sha256):
        raise ValueError("expected CSV SHA-256 must be 64 lowercase hex characters")
    csv_sha = hashlib.sha256(_read_bounded(csv_path, limit=2_000_000)).hexdigest()
    if csv_sha != expected_csv_sha256:
        raise ValueError("CSV SHA-256 differs from the predeclared expected value")
    manifest_sha = hashlib.sha256(_read_bounded(manifest_path, limit=8192)).hexdigest()
    admitted = load_local_spot_csv(csv_path, manifest_path)
    full = admitted.historical_window
    if full.end > SEALED_FROM:
        raise ValueError("input reaches the SEALED 2025 holdout (D-014); end it at 2024-12-31")
    _check_custody(
        custody_path, csv_sha=csv_sha, manifest_sha=manifest_sha,
        start=full.start, end=full.end, rows=admitted.candles_count,
        symbol=full.pair.symbol, seconds=int(full.timeframe.total_seconds()),
    )
    quote = full.pair.quote_asset
    if quote not in CASH_BY_QUOTE:
        raise ValueError(f"no registered virtual cash for quote asset {quote}")
    cash = CASH_BY_QUOTE[quote]
    if reproduce_families:
        variants = registered_variants(reproduce_families, quote)
        if not variants:
            raise ValueError(f"no registered variant of {list(reproduce_families)} for {quote}")
    else:
        variants = active_variants(quote)
        if not variants:
            raise ValueError(
                f"no ACTIVE family registered for {quote} pairs; "
                "use reproduce_families to re-run archived ones")
    segments = (full.expected_slots - context_slots) // segment_slots
    if segments < 2:
        raise ValueError("history too short for context + 2 segments")
    used = context_slots + segments * segment_slots
    dropped = full.expected_slots - used  # oldest bars, deterministic
    start = full.start + full.timeframe * dropped
    window = HistoricalWindow(full.pair, full.timeframe, start, full.end, full.end, used)
    evidence = tuple(x for x in admitted.evidence if x.candle.open_time >= start)
    plan = SegmentPlan(segment_slots, context_slots, segments, cash, COSTS, STRESS,
                       EquityFractionSizing())
    prior = read_trials(ledger_path) if ledger_path is not None else ()
    # N counts every variant ever tried (ledger) AND every pre-registered
    # variant in the registry, so the order of studies cannot lower N.
    prior_keys = frozenset(r.variant_key for r in prior) | frozenset(
        (v.family, v.variant_id) for e in REGISTRY for v in e.registered_variants
    ) | XS_VARIANT_KEYS  # TB-006-F P4 grid, pre-registered (D-020)
    report = run_variant_study(evidence, window, variants, plan, prior_variants=prior_keys)
    if report.status.value != "COMPLETE":
        raise ValueError(f"study BLOCKED: {report.reason}")

    rows = []
    for v in report.variants:
        regime_status, regime_sums = _regime_gate(v)
        gates = dict(v.gates)
        gates.pop("1_2_7_9_10_study_level")
        gates.update({
            "1_data_before_sealed_2025": GateStatus.PASS,
            "2_fixed_parameter_oos_segments": GateStatus.PASS,
            "7_positive_in_2_of_3_regimes": regime_status,
            "9_family_neighbors_positive": _neighbor_gate(report, v),
            "10_sealed_2025_holdout": GateStatus.NOT_EVALUATED,
            "8b_without_best_10pct_trades": GateStatus.NOT_EVALUATED,
        })
        failed = any(g is GateStatus.FAIL for g in gates.values())
        rows.append({
            "family": v.spec.family, "variant_id": v.spec.variant_id,
            "params": dict(v.spec.params),
            "sum_net_change_quote": str(v.sum_net_change_quote),
            "stress_sum_net_change_quote": {k: str(x) for k, x in v.sum_stress_net_change_quote},
            "positive_segments": v.positive_segments, "segments": len(v.segments),
            "worst_segment_drawdown_pct": str(v.worst_segment_drawdown_pct),
            "fills": v.total_fills, "fees_quote": str(v.total_fees_quote),
            "sharpe_annualized": _f(v.annualized_sharpe),
            "probabilistic_sharpe": _f(v.probabilistic_sharpe),
            "deflated_sharpe": _f(v.deflated_sharpe),
            "regime_sums_quote": regime_sums,
            "gates": {k: g.value for k, g in sorted(gates.items())},
            "verdict": "REJECTED" if failed else "PENDING_SEALED_HOLDOUT",
        })
    if ledger_path is not None:
        at = recorded_at or datetime.now(timezone.utc)
        for row in rows:
            spec = next(s for s in variants if s.variant_id == row["variant_id"])
            append_trial(ledger_path, TrialRecord(
                at, spec.family, spec.variant_id, spec.params, csv_sha,
                f"TB-006 library {full.pair.symbol} {int(full.timeframe.total_seconds())}s "
                f"{_utc(window.start)}..{_utc(window.end)}",
                TrialOutcome.REJECTED if row["verdict"] == "REJECTED" else TrialOutcome.INCONCLUSIVE,
                "D-014 gates; " + row["verdict"],
            ))
    return {
        "schema": STUDY_SCHEMA,
        "status": "COMPLETE_OFFLINE_RESEARCH_NOT_AUTHORIZATION",
        "pair": full.pair.symbol,
        "timeframe_seconds": int(full.timeframe.total_seconds()),
        "input_csv_sha256": csv_sha, "manifest_sha256": manifest_sha,
        "study_start_utc": _utc(window.start), "end_utc_exclusive": _utc(window.end),
        "dropped_oldest_bars": dropped, "context_slots": context_slots,
        "segment_slots": segment_slots, "segments": segments,
        "virtual_cash_per_segment_quote": str(cash),
        "quote_asset": quote,
        "sizing": "EQUITY_FRACTION step=0.00001 buffer=200bps band=5%",
        "costs_bps": {"fee": "10", "slippage": "5"},
        "trials_for_deflation": report.trials_for_deflation,
        "pbo": None if report.pbo is None else _f(report.pbo.pbo),
        "buy_and_hold_full": {
            "sum_net_change_quote": str(report.buy_hold_full_sum_net_change_quote),
            "sharpe_annualized": _f(report.buy_hold_full_annualized_sharpe or 0.0),
        },
        "variants": rows,
        "limits": [
            "UNVERIFIED_SIDECAR_ORIGIN", "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED",
            "SEGMENTS_RESET_CASH_NOT_COMPOUNDED", "IDEALIZED_NEXT_OPEN_FILLS",
            "NOT_A_PROFITABILITY_CLAIM", "NO_TRADING_AUTHORIZATION",
        ],
    }
