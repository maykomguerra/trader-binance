"""TB-006-A: registry of strategy families available to offline research.

Only IMPLEMENTED plugins are listed. Status ARCHIVED keeps a family runnable
for reproduction of past evidence, never as a new candidate: re-testing it
needs a new documented hypothesis (TB-REUSE-001, PR 15 decision 2026-12-05).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from .strategy_plugin import StrategySpec, check_spec
from .strategy_research import AlignmentResearchPolicy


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
