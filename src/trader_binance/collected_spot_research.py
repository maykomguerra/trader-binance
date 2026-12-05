"""TB-005-L: repeat the TB-005-K study on a LONG collected Spot history.

Same candidates, virtual cash, quantity, baseline and stress costs as the
TB-005-K FIXED_PLAN (declared before this data was collected); only the
number of rolling folds grows with the admitted history. Reuses TB-005-F
admission and TB-005-E walk-forward; no new backtester or exchange access.
Retrospective/exploratory: many folds reduce noise but are NOT a
profitability claim, a prospective preregistration or trading authority.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

from .external_spot_research import FIXED_PLAN, _metric, _policy
from .holdout_research import HoldoutPlan
from .local_spot_csv import (
    ASSUMPTION, _decode, _json_unique_pairs, _read_bounded,
    _reject_json_constant, load_local_spot_csv,
)
from .walk_forward import RollingWalkForwardPlan, evaluate_rolling_walk_forward

STUDY_SCHEMA = "TB-SPOT-RETROSPECTIVE-COLLECTED/v1"
_HEX = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
_TIME = "%Y-%m-%dT%H:%M:%SZ"
_CUSTODY_LIMIT = 1_000_000


def _utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime(_TIME)


def _parse(value: object, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"custody {label} must be a UTC string")
    try:
        return datetime.strptime(value, _TIME).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError(f"custody {label} malformed") from exc


def _check_custody(
    path: Path, *, csv_sha: str, manifest_sha: str,
    start: datetime, end: datetime, rows: int, symbol: str, seconds: int,
) -> tuple[str, ...]:
    """Bind a TB-SPOT-ARCHIVE-BUNDLE/v1 to the exact admitted bytes and grid."""
    try:
        data = json.loads(
            _decode(_read_bounded(path, limit=_CUSTODY_LIMIT)),
            object_pairs_hook=_json_unique_pairs,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("invalid custody JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("custody JSON must be an object")
    expected = {
        "bundle_version": "TB-SPOT-ARCHIVE-BUNDLE/v1",
        "symbol": symbol,
        "timeframe_seconds": seconds,
        "start_utc": _utc(start),
        "end_utc": _utc(end),
        "row_count": rows,
        "normalized_csv_sha256": csv_sha,
        "normalized_manifest_sha256": manifest_sha,
        "availability_model": ASSUMPTION,
        "source_authenticity": "UNVERIFIED_LOCAL_SIDECARS",
    }
    for field, required in expected.items():
        if type(data.get(field)) is not type(required) or data[field] != required:
            raise ValueError(f"custody mismatch: {field}")
    archives = data.get("archives")
    if not isinstance(archives, list) or len(archives) < 2:
        raise ValueError("custody must list at least two archives")
    cursor_index, cursor_time = 0, start
    digests: list[str] = []
    for i, item in enumerate(archives):
        if not isinstance(item, dict):
            raise ValueError("custody archive must be an object")
        a_start = _parse(item.get("start_utc"), "start_utc")
        a_end = _parse(item.get("end_utc"), "end_utc")
        first, nxt, candles = (
            item.get("first_bar_index"), item.get("next_bar_index"), item.get("candles"),
        )
        if (item.get("ordinal") != i + 1 or a_start != cursor_time
            or type(first) is not int or type(nxt) is not int or type(candles) is not int
            or first != cursor_index or nxt - first != candles or candles < 1
            or (a_end - a_start) != timedelta(seconds=seconds * candles)):
            raise ValueError(f"custody archive {i + 1} not contiguous with the series")
        name = item.get("zip_filename")
        if (not isinstance(name, str) or not name.startswith(symbol + "-")
            or item.get("checksum_filename") != f"{name}.CHECKSUM"
            or item.get("checksum_status") != "MATCHED_SUPPLIED_LOCAL_SIDECAR"
            or item.get("origin_authenticity") != "UNVERIFIED_SIDECAR_ORIGIN"):
            raise ValueError(f"custody archive {i + 1} names/statuses invalid")
        for field in ("zip_sha256", "checksum_file_sha256", "normalized_part_sha256"):
            if not isinstance(item.get(field), str) or not _HEX.fullmatch(item[field]):
                raise ValueError(f"custody archive {i + 1} invalid: {field}")
        if _parse(item.get("declared_obtained_at_utc"), "obtained time") < a_end:
            raise ValueError("custody obtaining time predates source end")
        digests.append(item["zip_sha256"])
        cursor_index, cursor_time = nxt, a_end
    if cursor_index != rows or cursor_time != end:
        raise ValueError("custody archives do not cover the whole series")
    return tuple(digests)


def research_collected_spot_history(
    csv_path: Path,
    manifest_path: Path,
    custody_path: Path,
    *,
    expected_csv_sha256: str,
    train_slots: int = 24,
    oos_slots: int = 24,
) -> dict[str, object]:
    """Roll the TB-005-K plan over the whole admitted history (≥ 2 folds)."""
    if not isinstance(expected_csv_sha256, str) or not _HEX.fullmatch(expected_csv_sha256):
        raise ValueError("expected CSV SHA-256 must be 64 lowercase hex characters")
    paths = (csv_path, manifest_path, custody_path)
    if not all(isinstance(p, Path) for p in paths):
        raise ValueError("CSV, manifest and custody must be explicit local Paths")
    if len({p.resolve() for p in paths}) != 3:
        raise ValueError("CSV, manifest and custody paths must be different")
    csv_sha = hashlib.sha256(_read_bounded(csv_path, limit=2_000_000)).hexdigest()
    if csv_sha != expected_csv_sha256:
        raise ValueError("CSV SHA-256 differs from the predeclared expected value")
    manifest_sha = hashlib.sha256(_read_bounded(manifest_path, limit=8192)).hexdigest()
    admitted = load_local_spot_csv(csv_path, manifest_path)
    window = admitted.historical_window
    seconds = int(window.timeframe.total_seconds())
    if window.pair.symbol != "BTCUSDT" or window.pair.quote_asset != "USDT":
        # The fixed 0.001 BTC quantity and 200 USDT cash were sized for BTCUSDT.
        raise ValueError("TB-005-K fixed plan applies only to BTCUSDT")
    archive_hashes = _check_custody(
        custody_path, csv_sha=csv_sha, manifest_sha=manifest_sha,
        start=window.start, end=window.end, rows=admitted.candles_count,
        symbol=window.pair.symbol, seconds=seconds,
    )
    slots = window.expected_slots
    if (type(train_slots) is not int or type(oos_slots) is not int
        or train_slots < 1 or oos_slots < 1):
        raise ValueError("train/oos slots must be positive integers")
    if (slots - train_slots) <= 0 or (slots - train_slots) % oos_slots:
        raise ValueError(
            f"{slots} candles cannot be split into {train_slots} train + k*{oos_slots} OOS "
            "exactly (no tail truncation)"
        )
    fold_count = (slots - train_slots) // oos_slots
    base = FIXED_PLAN.holdout
    plan = RollingWalkForwardPlan(
        HoldoutPlan(
            train_slots, oos_slots, base.candidates, base.initial_quote_cash,
            base.baseline_costs, base.stress_cases,
        ),
        fold_count,
    )
    result = evaluate_rolling_walk_forward(admitted.evidence, window, plan)
    if not result.completed or result.aggregate is None:
        raise ValueError(
            f"historical research BLOCKED: fold={result.failed_fold_ordinal} "
            f"reason={result.reason}"
        )
    folds: list[dict[str, object]] = []
    for fold in result.folds:
        selected = fold.report.selected_policy
        if selected is None:
            raise AssertionError("completed fold must select a policy")
        folds.append({
            "ordinal": fold.ordinal,
            "oos_start_utc": _utc(fold.report.holdout_window.start),
            "oos_end_utc_exclusive": _utc(fold.report.holdout_window.end),
            "selected_policy": _policy(selected),
            "selected_policy_oos": _metric(fold.selected_metrics),
            "buy_and_hold_same_fixed_quantity_oos": _metric(fold.buy_and_hold_metrics),
            "cost_stress_oos": {
                case.label: str(case.strategy.net_change_vs_initial_quote)
                for case in fold.report.selected_policy_cost_stress
            },
        })
    agg = result.aggregate
    return {
        "schema": STUDY_SCHEMA,
        "status": "COMPLETE_RETROSPECTIVE_EXPLORATORY_ONLY",
        "sample_origin": "COLLECTED_BINANCE_PUBLIC_SPOT_ARCHIVES_SIDECAR_UNSIGNED",
        "input_csv_sha256": csv_sha,
        "manifest_sha256": manifest_sha,
        "archives": len(archive_hashes),
        "zip_sha256_by_archive": list(archive_hashes),
        "historical_availability_model": ASSUMPTION,
        "pair": window.pair.symbol,
        "timeframe_seconds": seconds,
        "start_utc": _utc(window.start),
        "end_utc_exclusive": _utc(window.end),
        "candles": slots,
        "train_slots": train_slots,
        "oos_slots": oos_slots,
        "fold_count": fold_count,
        "plan_reused_from": "TB-005-K FIXED_PLAN (candidates, 200 USDT virtual, 0.001 BTC, costs)",
        "initial_virtual_quote_usdt_per_fold": str(base.initial_quote_cash),
        "baseline_taker_fee_bps": str(base.baseline_costs.taker_fee_bps),
        "baseline_slippage_bps": str(base.baseline_costs.slippage_bps),
        "policy_candidates": [_policy(p) for p in base.candidates],
        "folds": folds,
        "descriptive_aggregate_not_compounded": {
            "positive_folds": agg.positive,
            "negative_folds": agg.negative,
            "flat_folds": agg.flat,
            "selected_policy_changes": agg.selected_policy_changes,
            "sum_independent_strategy_change_quote": str(agg.sum_independent_net_change_quote),
            "mean_independent_strategy_change_quote": str(agg.mean_independent_net_change_quote),
            "worst_independent_strategy_change_quote": str(agg.worst_independent_net_change_quote),
            "sum_independent_buy_and_hold_change_quote": str(
                agg.sum_independent_buy_hold_net_change_quote
            ),
            "strategy_beats_buy_and_hold_folds": agg.selected_beats_buy_hold_folds,
            "cost_stress": [
                {
                    "label": c.label,
                    "sum_independent_change_quote": str(c.sum_independent_net_change_quote),
                    "negative_folds": c.negative_folds,
                    "worst_independent_change_quote": str(c.worst_independent_net_change_quote),
                }
                for c in result.cost_stress
            ],
        },
        "research_limitations": [
            "RETROSPECTIVE_EXPLORATORY_NOT_EXTERNALLY_PREREGISTERED",
            "INDEPENDENT_FOLD_CASH_AND_INDICATOR_WARMUP_RESETS",
            "SUM_OF_FOLDS_NOT_COMPOUNDED_ACCOUNT_EQUITY",
            "OPEN_POSITIONS_MARKED_GROSS_NO_FINAL_LIQUIDATION_FEES",
            "BUY_HOLD_SAME_0_001_BTC_NOT_FULLY_INVESTED_BENCHMARK",
            "REAL_FEES_SPREAD_LATENCY_LIQUIDITY_AND_PARTIAL_FILLS_NOT_VERIFIED",
            "SIDECAR_FROM_SAME_HOST_NOT_INDEPENDENT_SIGNATURE",
            "RECEIPTS_ASSUMED_AT_CLOSE_NOT_OBSERVED",
            "NOT_A_PROFITABILITY_CLAIM_OR_TRADING_AUTHORIZATION",
        ],
    }
