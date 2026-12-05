"""TB-006-A: registry of strategy families available to offline research.

Only IMPLEMENTED plugins are listed. Status ARCHIVED keeps a family runnable
for reproduction of past evidence, never as a new candidate: re-testing it
needs a new documented hypothesis (TB-REUSE-001, PR 15 decision 2026-12-05).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from .strategy_families import (
    DonchianBreakout, LongTrendFilter, TimeSeriesMomentum, VolatilityTarget,
)
from .strategy_plugin import StrategySpec, check_spec
from .strategy_research import AlignmentResearchPolicy


_UNIT = Decimal("0.001")


class FamilyStatus(str, Enum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


@dataclass(frozen=True, slots=True)
class FamilyEntry:
    family: str
    status: FamilyStatus
    sources: tuple[str, ...]
    registered_variants: tuple[StrategySpec, ...]
    note: str

    def __post_init__(self) -> None:
        if not self.registered_variants:
            raise ValueError("a registered family needs at least one variant")
        for spec in self.registered_variants:
            check_spec(spec)
            if spec.family != self.family:
                raise ValueError("variant family mismatch")
        if len({s.variant_id for s in self.registered_variants}) != len(self.registered_variants):
            raise ValueError("duplicate variant_id in family")


REGISTRY: tuple[FamilyEntry, ...] = (
    FamilyEntry(
        "ema_sma_crossover",
        FamilyStatus.ARCHIVED,
        ("CODEX Trader EMA/SMA alignment concept (TB-005-C)",),
        (
            AlignmentResearchPolicy(3, 4, Decimal("0.001")),
            AlignmentResearchPolicy(2, 5, Decimal("0.001")),
            AlignmentResearchPolicy(3, 6, Decimal("0.001")),
        ),
        "Archived 2026-12-05 after 365 OOS folds of BTCUSDT 1h 2024 lost before costs.",
    ),
    # TB-006-B P1 families (D-014). Variants are fixed BEFORE any real-data
    # run; parameters are in DAILY bars. base_quantity only matters for
    # fixed-unit sizing; studies use EquityFractionSizing.
    FamilyEntry(
        "tsmom", FamilyStatus.ACTIVE,
        ("Moskowitz, Ooi & Pedersen (2012)", "Liu & Tsyvinski (2021)"),
        tuple(TimeSeriesMomentum(n, _UNIT) for n in (30, 90, 180)),
        "Long if trailing N-day return > 0, else cash.",
    ),
    FamilyEntry(
        "donchian", FamilyStatus.ACTIVE,
        ("Faith, Way of the Turtle (2007)", "Covel, Trend Following"),
        (DonchianBreakout(20, 10, _UNIT), DonchianBreakout(55, 20, _UNIT)),
        "Turtle System 1 (20/10) and System 2 (55/20) channels; no ATR stop.",
    ),
    FamilyEntry(
        "trend_filter", FamilyStatus.ACTIVE,
        ("Brock, Lakonishok & LeBaron (1992)", "Faber (2007)", "Corbet et al. (2019)"),
        (LongTrendFilter(100, _UNIT), LongTrendFilter(200, _UNIT)),
        "New hypothesis vs archived crossover: one long SMA on daily bars.",
    ),
    FamilyEntry(
        "vol_target", FamilyStatus.ACTIVE,
        ("Moreira & Muir (2017)", "Harvey et al. (2018)"),
        (
            VolatilityTarget(TimeSeriesMomentum(90, _UNIT), Decimal("0.4"), 30),
            VolatilityTarget(LongTrendFilter(200, _UNIT), Decimal("0.4"), 30),
        ),
        "Overlay: exposure x min(1, 40% / realized 30-day vol, annualized).",
    ),
)


def family(name: str) -> FamilyEntry:
    for entry in REGISTRY:
        if entry.family == name:
            return entry
    raise KeyError(name)


def candidate_variants(name: str) -> tuple[StrategySpec, ...]:
    """Variants allowed as NEW research candidates; archived families refuse."""
    entry = family(name)
    if entry.status is FamilyStatus.ARCHIVED:
        raise ValueError(f"family {name} is ARCHIVED; reproduction only")
    return entry.registered_variants
