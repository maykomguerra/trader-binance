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
    BollingerReversion, CarterBb20Slope, CarterBb50Rsi3, DidiRatioRotation,
    DonchianBreakout, ElderRay, ElderTripleScreenDaily, LongTrendFilter,
    RsiReversion, SinghTrendBouncer, TimeSeriesMomentum, VolatilityTarget,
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
    # Quote assets of the pairs this family is registered for (TB-006-E):
    # USDT pairs for single-asset rules, BTC for the ETHBTC rotation.
    quote_assets: tuple[str, ...] = ("USDT",)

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
    # TB-006-B P1 families (D-014), ARCHIVED by D-015 after TB-006-C (BTC and
    # ETH 1d 2018-2024: 18/18 rejected). Variants were fixed BEFORE any real-data
    # run; parameters are in DAILY bars. base_quantity only matters for
    # fixed-unit sizing; studies use EquityFractionSizing.
    FamilyEntry(
        "tsmom", FamilyStatus.ARCHIVED,
        ("Moskowitz, Ooi & Pedersen (2012)", "Liu & Tsyvinski (2021)"),
        tuple(TimeSeriesMomentum(n, _UNIT) for n in (30, 90, 180)),
        "Long if trailing N-day return > 0, else cash.",
    ),
    FamilyEntry(
        "donchian", FamilyStatus.ARCHIVED,
        ("Faith, Way of the Turtle (2007)", "Covel, Trend Following"),
        (DonchianBreakout(20, 10, _UNIT), DonchianBreakout(55, 20, _UNIT)),
        "Turtle System 1 (20/10) and System 2 (55/20) channels; no ATR stop.",
    ),
    FamilyEntry(
        "trend_filter", FamilyStatus.ARCHIVED,
        ("Brock, Lakonishok & LeBaron (1992)", "Faber (2007)", "Corbet et al. (2019)"),
        (LongTrendFilter(100, _UNIT), LongTrendFilter(200, _UNIT)),
        "New hypothesis vs archived crossover: one long SMA on daily bars.",
    ),
    FamilyEntry(
        "vol_target", FamilyStatus.ARCHIVED,
        ("Moreira & Muir (2017)", "Harvey et al. (2018)"),
        (
            VolatilityTarget(TimeSeriesMomentum(90, _UNIT), Decimal("0.4"), 30),
            VolatilityTarget(LongTrendFilter(200, _UNIT), Decimal("0.4"), 30),
        ),
        "Overlay: exposure x min(1, 40% / realized 30-day vol, annualized).",
    ),
    # TB-006-D P2a mean reversion (D-016), fixed before any real-data run.
    # P2a, P2b and P3 ARCHIVED by D-018 after the 2018-2024 daily study
    # (all rejected; docs/validation/TB-006-E-P2-P3-DAILY-2018-2024-RESULT.md).
    FamilyEntry(
        "rsi_reversion", FamilyStatus.ARCHIVED,
        ("Connors & Alvarez, Short Term Trading Strategies That Work (2009)",),
        (RsiReversion(10, 70, 2, 200, _UNIT), RsiReversion(5, 70, 2, 200, _UNIT)),
        "Buy RSI(2) < 10 or < 5 above SMA200; exit RSI(2) > 70.",
    ),
    FamilyEntry(
        "bollinger_reversion", FamilyStatus.ARCHIVED,
        ("Bollinger, Bollinger on Bollinger Bands (2001)", "Chan, Algorithmic Trading (2013)"),
        (BollingerReversion(20, Decimal("2"), 200, _UNIT),
         BollingerReversion(20, Decimal("2"), None, _UNIT)),
        "Buy close < SMA20 - 2 sd (with and without SMA200 filter); exit at SMA20.",
    ),
    # TB-006-E book strategies, pre-registered (commit a50ce5b) before any
    # real-data run: docs/research/TB-006-E-BOOK-STRATEGIES-PREREGISTRATION.md
    FamilyEntry(
        "book_reversion", FamilyStatus.ARCHIVED,
        ("Carter, 20 Forex Trading Strategies (#4, #8)",
         "Singh, 17 Proven Currency Trading Strategies (Strategy 8)",
         "Elder, The New Trading for a Living (ch. 39)",
         "Elder, Come Into My Trading Room (Elder-ray)"),
        (CarterBb50Rsi3(_UNIT), SinghTrendBouncer(_UNIT), CarterBb20Slope(_UNIT),
         ElderRay(_UNIT), ElderTripleScreenDaily(_UNIT)),
        "P2b: pullback-in-trend rules from the Owner's books, daily bars.",
    ),
    FamilyEntry(
        "ratio_rotation", FamilyStatus.ARCHIVED,
        ("Didi Aguiar, Indexacao (long-only one-leg rotation)",),
        (DidiRatioRotation(Decimal("0.01")),),
        "P3: hold ETH vs BTC on ETHBTC while SMA3 > SMA8 > SMA20.",
        ("BTC",),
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
