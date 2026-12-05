"""TB-005-K: retrospective local Spot research, without a new backtester.

The 72-hour 1h BTCUSDT input MUST be admitted by TB-005-F and bound to a
TB-005-I custody JSON. Selection/replay/Spot fills use existing TB-005-E.
This is retrospective and NOT tamperproof prospective preregistration.
No Binance client, network I/O, account, paper/live orders or capital.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

from .holdout_research import DeclaredStress, HoldoutPlan
from .local_spot_csv import (
    ASSUMPTION, _decode, _json_unique_pairs, _read_bounded,
    _reject_json_constant, load_local_spot_csv,
)
from .offline_backtest import CostAssumptions
from .strategy_research import AlignmentResearchPolicy, OfflineMetrics
from .walk_forward import RollingWalkForwardPlan, evaluate_rolling_walk_forward

STUDY_SCHEMA = "TB-SPOT-RETROSPECTIVE-72H/v1"
EXPECTED_SLOTS = 72
EXPECTED_INTERVAL = timedelta(hours=1)
_EXPECTED_CSV_SHA = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
_DIGITS = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)

# Declared in source, independently of the supplied historical data.
# 0.001 BTC, not 1 BTC: a hypothetical entry at ~95,000 USDT/BTC costs
# ~95 USDT, feasible against 200 USDT virtual cash plus modeled costs.
FIXED_PLAN = RollingWalkForwardPlan(
    HoldoutPlan(
        24, 24,
        (
            AlignmentResearchPolicy(3, 4, Decimal("0.001")),
            AlignmentResearchPolicy(2, 5, Decimal("0.001")),
            AlignmentResearchPolicy(3, 6, Decimal("0.001")),
        ),
        Decimal("200"),
        CostAssumptions(Decimal("10"), Decimal("5")),
        (
            DeclaredStress("adverse", CostAssumptions(Decimal("20"), Decimal("15"))),
            DeclaredStress("severe", CostAssumptions(Decimal("40"), Decimal("35"))),
        ),
    ),
    2,
)


def _utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _metric(value: OfflineMetrics) -> dict[str, str | int]:
    return {
        "net_change_quote": str(value.net_change_vs_initial_quote),
        "final_marked_equity_quote": str(value.gross_final_equity_quote),
        "simple_return_pct": str(value.simple_return_pct),
        "max_drawdown_pct": str(value.max_drawdown_pct),
        "total_hypothetical_fees_quote": str(value.total_hypothetical_fees_quote),
        "hypothetical_fills": value.hypothetical_fills,
        "rejected_intents": value.rejected_intents,
        "open_base_position_at_end": str(value.end_base_quantity),
    }


def _policy(value: AlignmentResearchPolicy) -> dict[str, str | int]:
    if not isinstance(value, AlignmentResearchPolicy):
        # TB-006-A generic plugin: family, variant and declared params only.
        return {
            "family": value.family,
            "variant_id": value.variant_id,
            **{f"param_{k}": v for k, v in value.params},
            "base_quantity": str(value.base_quantity),
        }
    return {
        "ema_period": value.ema_period,
        "sma_period": value.sma_period,
        "base_quantity_btc": str(value.base_quantity),
    }


def _check_custody(
    custody_path: Path, *,
    csv_sha: str,
    manifest_sha: str,
    start: datetime,
    timeframe: timedelta,
) -> tuple[str, ...]:
    """Bind custody claims to the exact CSV bytes, manifest, and 72-slot grid.

    This checks only internal consistency of untrusted local text. The
    original ZIPs/sidecars are NOT re-opened by this research command.
    """
    try:
        data = json.loads(
            _decode(_read_bounded(custody_path, limit=32768)),
            object_pairs_hook=_json_unique_pairs,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("invalid custody JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("custody JSON must be an object")
    end = start + EXPECTED_SLOTS * timeframe
    expected = {
        "bundle_version": "TB-SPOT-ARCHIVE-BUNDLE/v1",
        "symbol": "BTCUSDT",
        "timeframe_seconds": 3600,
        "start_utc": _utc(start),
        "end_utc": _utc(end),
        "row_count": EXPECTED_SLOTS,
        "normalized_csv_sha256": csv_sha,
        "normalized_manifest_sha256": manifest_sha,
        "availability_model": ASSUMPTION,
        "source_authenticity": "UNVERIFIED_LOCAL_SIDECARS",
    }
    for field, required in expected.items():
        if type(data.get(field)) is not type(required) or data[field] != required:
            raise ValueError(f"custody mismatch: {field}")
    sources = data.get("archives")
    if not isinstance(sources, list) or len(sources) != 3:
        raise ValueError("72h study requires exactly three custody archives")
    digests: list[str] = []
    for i, item in enumerate(sources):
        if not isinstance(item, dict):
            raise ValueError("custody archive must be an object")
        start_i = start + timedelta(days=i)
        expected_filename = f"BTCUSDT-1h-{start_i.date().isoformat()}.zip"
        expected_fields = {
            "ordinal": i + 1,
            "zip_filename": expected_filename,
            "checksum_filename": expected_filename + ".CHECKSUM",
            "first_bar_index": i * 24,
            "next_bar_index": (i + 1) * 24,
            "candles": 24,
            "start_utc": _utc(start_i),
            "end_utc": _utc(start_i + timedelta(days=1)),
            "checksum_status": "MATCHED_SUPPLIED_LOCAL_SIDECAR",
            "origin_authenticity": "UNVERIFIED_SIDECAR_ORIGIN",
        }
        for field, required in expected_fields.items():
            if type(item.get(field)) is not type(required) or item[field] != required:
                raise ValueError(f"custody archive {i + 1} mismatch: {field}")
        for field in ("zip_sha256", "checksum_file_sha256", "normalized_part_sha256"):
            digest = item.get(field)
            if not isinstance(digest, str) or not _DIGITS.fullmatch(digest):
                raise ValueError(f"custody archive {i + 1} invalid: {field}")
        if not isinstance(item.get("declared_obtained_at_utc"), str):
            raise ValueError("custody source must declare obtaining time")
        try:
            obtained = datetime.strptime(
                item["declared_obtained_at_utc"], "%Y-%m-%dT%H:%M:%SZ"
            ).replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise ValueError("custody source has malformed obtaining time") from exc
        if obtained < start_i + timedelta(days=1):
            raise ValueError("custody obtaining time predates source end")
        digests.append(item["zip_sha256"])
    return tuple(digests)


def research_local_spot_72h(
    csv_path: Path,
    manifest_path: Path,
    custody_path: Path,
    *,
    expected_csv_sha256: str,
) -> dict[str, object]:
    """Return fully serializable, reproducible Decimal-preserving JSON data.

    Do NOT treat this retrospective scan as a sealed external preregistration.
    The code and parameter choices are only versioned from this research step.
    """
    if (not isinstance(expected_csv_sha256, str)
        or not _EXPECTED_CSV_SHA.fullmatch(expected_csv_sha256)):
        raise ValueError("expected CSV SHA-256 must be 64 lowercase hex characters")
    if not all(isinstance(path, Path) for path in (csv_path, manifest_path, custody_path)):
        raise ValueError("CSV, manifest and custody must be explicit local Paths")
    if len({csv_path.resolve(), manifest_path.resolve(), custody_path.resolve()}) != 3:
        raise ValueError("CSV, manifest and custody paths must be different")
    # Verify each byte before relying on any assertions in the custody file.
    csv_sha = _sha(_read_bounded(csv_path, limit=2_000_000))
    if csv_sha != expected_csv_sha256:
        raise ValueError("CSV SHA-256 differs from the predeclared expected value")
    manifest_sha = _sha(_read_bounded(manifest_path, limit=8192))
    admitted = load_local_spot_csv(csv_path, manifest_path)
    window = admitted.historical_window
    if (window.pair.venue != "BINANCE" or window.pair.symbol != "BTCUSDT"
        or window.timeframe != EXPECTED_INTERVAL
        or window.expected_slots != EXPECTED_SLOTS
        or admitted.candles_count != EXPECTED_SLOTS):
        raise ValueError("research requires exact BTCUSDT Spot 1h / 72 bars")
    if admitted.provenance.availability_assumption != ASSUMPTION:
        raise ValueError("availability hypothesis mismatch")
    archive_hashes = _check_custody(
        custody_path, csv_sha=csv_sha, manifest_sha=manifest_sha,
        start=window.start, timeframe=window.timeframe,
    )
    result = evaluate_rolling_walk_forward(
        admitted.evidence, window, FIXED_PLAN,
    )
    if not result.completed or result.aggregate is None:
        raise ValueError(
            f"historical research BLOCKED: fold={result.failed_fold_ordinal} "
            f"reason={result.reason}"
        )

    folds: list[dict[str, object]] = []
    for fold in result.folds:
        training = fold.report.train_window
        holdout = fold.report.holdout_window
        selected = fold.report.selected_policy
        if selected is None:
            raise AssertionError("completed study must select a policy")
        folds.append({
            "ordinal": fold.ordinal,
            "train_start_utc": _utc(training.start),
            "train_end_utc_exclusive": _utc(training.end),
            "oos_start_utc": _utc(holdout.start),
            "oos_end_utc_exclusive": _utc(holdout.end),
            "selected_policy": _policy(selected),
            "training_selection_scores": [
                {"policy": _policy(x.policy), "net_change_quote": str(
                    x.metrics.net_change_vs_initial_quote
                )}
                for x in fold.report.training_scores
            ],
            "selected_policy_oos": _metric(fold.selected_metrics),
            "buy_and_hold_same_fixed_quantity_oos": _metric(fold.buy_and_hold_metrics),
            "stay_in_cash_oos": _metric(fold.stay_in_cash_metrics),
            "cost_stress_oos": [
                {
                    "label": case.label,
                    "taker_fee_bps": str(case.costs.taker_fee_bps),
                    "slippage_bps": str(case.costs.slippage_bps),
                    "selected_policy": _metric(case.strategy),
                    "buy_and_hold": _metric(case.buy_and_hold),
                    "stay_in_cash": _metric(case.stay_in_cash),
                }
                for case in fold.report.selected_policy_cost_stress
            ],
        })
    aggregate = result.aggregate
    return {
        "schema": STUDY_SCHEMA,
        "status": "COMPLETE_RETROSPECTIVE_EXPLORATORY_ONLY",
        "sample_origin": "LOCAL_FILES_CLAIMED_BINANCE_PUBLIC_SPOT_UNVERIFIED",
        "input_csv_sha256": csv_sha,
        "manifest_sha256": manifest_sha,
        "zip_sha256_by_day": list(archive_hashes),
        "source_authenticity": admitted.provenance.origin_authenticity,
        "historical_availability_model": ASSUMPTION,
        "pair": window.pair.symbol,
        "timeframe_seconds": 3600,
        "start_utc": _utc(window.start),
        "end_utc_exclusive": _utc(window.end),
        "candles": EXPECTED_SLOTS,
        "initial_virtual_quote_usdt_per_fold": "200",
        "fixed_base_quantity_btc": "0.001",
        "baseline_taker_fee_bps": "10",
        "baseline_slippage_bps": "5",
        "policy_candidates": [_policy(p) for p in FIXED_PLAN.holdout.candidates],
        "folds": folds,
        "descriptive_aggregate_not_compounded": {
            "positive_folds": aggregate.positive,
            "negative_folds": aggregate.negative,
            "flat_folds": aggregate.flat,
            "selected_policy_changes": aggregate.selected_policy_changes,
            "sum_independent_strategy_change_quote": str(
                aggregate.sum_independent_net_change_quote
            ),
            "mean_independent_strategy_change_quote": str(
                aggregate.mean_independent_net_change_quote
            ),
            "worst_independent_strategy_change_quote": str(
                aggregate.worst_independent_net_change_quote
            ),
            "sum_independent_buy_and_hold_change_quote": str(
                aggregate.sum_independent_buy_hold_net_change_quote
            ),
            "strategy_beats_buy_and_hold_folds": aggregate.selected_beats_buy_hold_folds,
            "strategy_beats_cash_folds": aggregate.selected_beats_cash_folds,
            "cost_stress": [
                {
                    "label": case.label,
                    "sum_independent_change_quote": str(
                        case.sum_independent_net_change_quote
                    ),
                    "negative_folds": case.negative_folds,
                    "worst_independent_change_quote": str(
                        case.worst_independent_net_change_quote
                    ),
                }
                for case in result.cost_stress
            ],
        },
        "research_limitations": [
            "RETROSPECTIVE_EXPLORATORY_NOT_EXTERNALLY_PREREGISTERED",
            "ONLY_TWO_24H_OOS_FOLDS_SMALL_SAMPLE",
            "INDEPENDENT_FOLD_CASH_AND_INDICATOR_WARMUP_RESETS",
            "SUM_OF_FOLDS_NOT_COMPOUNDED_ACCOUNT_EQUITY",
            "OPEN_POSITIONS_MARKED_GROSS_NO_FINAL_LIQUIDATION_FEES",
            "BUY_HOLD_SAME_0_001_BTC_NOT_FULLY_INVESTED_BENCHMARK",
            "REAL_FEES_SPREAD_LATENCY_LIQUIDITY_AND_PARTIAL_FILLS_NOT_VERIFIED",
            "CUSTODY_LOCAL_NOT_SIGNED_OR_REAUTHENTICATED_FROM_ZIPS",
            "RECEIPTS_ASSUMED_AT_CLOSE_NOT_OBSERVED",
            "NOT_A_PROFITABILITY_CLAIM_OR_TRADING_AUTHORIZATION",
        ],
    }
