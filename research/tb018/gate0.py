"""TB-018-S1 gate 0: data quality only (no BTC price or return is read).

Rules fixed in docs/research/TB-018-S1-STABLECOIN-LIQUIDITY-PREREGISTRATION.md
section 4. A failure archives the family without spending N.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from research.tb018.supply import WINDOW_END, WINDOW_START, days

MEASURE_START = date(2020, 1, 1)
COVERAGE_MIN = 0.99
AGREEMENT_MIN = 0.95
JUMP_MAX = 0.10
AGG_RATIO = 0.95
AGG_MIN = 0.99
LAG_DAYS = 2      # decision on day t uses O(t-2)
WINDOW_DAYS = 28  # S(t) = O(t-2) / O(t-30) - 1


def total_supply(series: dict[str, dict[date, float]], assets=("usdt", "usdc")
                 ) -> dict[date, float]:
    common = set.intersection(*(set(series.get(a, {})) for a in assets))
    return {d: sum(series[a][d] for a in assets) for d in common}


def signal(supply: dict[date, float], t: date) -> float | None:
    now, past = t - timedelta(days=LAG_DAYS), t - timedelta(days=LAG_DAYS + WINDOW_DAYS)
    if now not in supply or past not in supply or supply[past] <= 0:
        return None
    return supply[now] / supply[past] - 1.0


def state(value: float | None) -> int | None:
    return None if value is None else (1 if value >= 0 else 0)


@dataclass(frozen=True)
class Gate0:
    coverage: float
    agreement: float
    agreement_days: int
    jumps: list[tuple[str, float]]
    aggregation: float
    aggregation_days: int
    primary_exposed_share: float
    primary_state_changes: int

    @property
    def checks(self) -> dict[str, bool]:
        return {
            "1_coverage": self.coverage >= COVERAGE_MIN,
            "2_agreement": self.agreement >= AGREEMENT_MIN,
            "3_jumps": not self.jumps,
            "4_aggregation": self.aggregation >= AGG_MIN,
        }

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def evaluate(primary: dict[str, dict[date, float]], secondary: dict[str, dict[date, float]]
             ) -> Gate0:
    window = days(WINDOW_START, WINDOW_END)
    o1 = total_supply(primary)
    o2 = total_supply(secondary)
    coverage = sum(1 for d in window if d in o1) / len(window)

    measure = days(MEASURE_START, WINDOW_END)
    same = 0
    states = []
    for t in measure:
        s1, s2 = state(signal(o1, t)), state(signal(o2, t))
        states.append(s1)
        if s1 is not None and s1 == s2:
            same += 1
    agreement = same / len(measure)

    jumps = []
    for d in window[1:]:
        prev = d - timedelta(days=1)
        if d in o1 and prev in o1 and o1[prev] > 0:
            move = o1[d] / o1[prev] - 1.0
            if abs(move) > JUMP_MAX:
                jumps.append((d.isoformat(), move))

    usdt, eth, trx = (primary.get(a, {}) for a in ("usdt", "usdt_eth", "usdt_trx"))
    both = [d for d in window if d in usdt and d in eth and d in trx]
    ok = sum(1 for d in both if usdt[d] >= AGG_RATIO * (eth[d] + trx[d]))
    aggregation = ok / len(both) if both else 0.0

    defined = [s for s in states if s is not None]
    exposed = sum(defined) / len(defined) if defined else 0.0
    changes = sum(1 for a, b in zip(defined, defined[1:]) if a != b)
    return Gate0(coverage, agreement, len(measure), jumps, aggregation, len(both),
                 exposed, changes)
