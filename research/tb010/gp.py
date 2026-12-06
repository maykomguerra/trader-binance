"""TB-010-E: genetic programming of readable ranking rules (family D2).

A rule is a small expression tree over the dataset features (ranked symbol
features and raw market features). Its value ranks the eligible coins at
every decision time; the portfolio is built by the same construction as
D1b. The search only ever sees the periods passed in ``search_mask``.

Expressions are nested tuples: ("feat", k), ("const", c) or (op, a[, b]).
"""
from __future__ import annotations

import math

import numpy as np

from .evaluate import Config, _buffered_weights, _portfolio, _topk_weights, _vol_scale, sharpe

BINARY = ("add", "sub", "mul", "max", "min")
UNARY = ("neg",)
CONSTS = (-1.0, -0.5, 0.5, 1.0)


def size(e) -> int:
    return 1 if e[0] in ("feat", "const") else 1 + sum(size(c) for c in e[1:])


def depth(e) -> int:
    return 1 if e[0] in ("feat", "const") else 1 + max(depth(c) for c in e[1:])


def to_text(e, names) -> str:
    op = e[0]
    if op == "feat":
        return names[e[1]]
    if op == "const":
        return f"{e[1]:g}"
    if op == "neg":
        return f"-({to_text(e[1], names)})"
    a, b = to_text(e[1], names), to_text(e[2], names)
    return {"add": f"({a} + {b})", "sub": f"({a} - {b})", "mul": f"({a} * {b})",
            "max": f"max({a}, {b})", "min": f"min({a}, {b})"}[op]


def evaluate_expr(e, X: np.ndarray) -> np.ndarray:
    op = e[0]
    if op == "feat":
        return X[:, :, e[1]]
    if op == "const":
        return np.full(X.shape[:2], e[1])
    if op == "neg":
        return -evaluate_expr(e[1], X)
    a, b = evaluate_expr(e[1], X), evaluate_expr(e[2], X)
    if op == "add":
        return a + b
    if op == "sub":
        return a - b
    if op == "mul":
        return a * b
    if op == "max":
        return np.maximum(a, b)
    return np.minimum(a, b)


def random_expr(rng: np.random.Generator, n_feat: int, max_depth: int, grow: bool = True):
    if max_depth <= 1 or (grow and rng.random() < 0.3):
        if rng.random() < 0.85:
            return ("feat", int(rng.integers(n_feat)))
        return ("const", float(rng.choice(CONSTS)))
    if rng.random() < 0.15:
        return ("neg", random_expr(rng, n_feat, max_depth - 1, grow))
    op = str(rng.choice(BINARY))
    return (op, random_expr(rng, n_feat, max_depth - 1, grow),
            random_expr(rng, n_feat, max_depth - 1, grow))


def _paths(e, prefix=()):
    yield prefix
    if e[0] not in ("feat", "const"):
        for i, c in enumerate(e[1:], start=1):
            yield from _paths(c, prefix + (i,))


def _get(e, path):
    for i in path:
        e = e[i]
    return e


def _set(e, path, new):
    if not path:
        return new
    i = path[0]
    return e[:i] + (_set(e[i], path[1:], new),) + e[i + 1:]


def mutate(e, rng, n_feat, max_depth):
    paths = list(_paths(e))
    p = paths[int(rng.integers(len(paths)))]
    out = _set(e, p, random_expr(rng, n_feat, max(1, max_depth - len(p))))
    return out if depth(out) <= max_depth else e


def crossover(a, b, rng, max_depth):
    pa = list(_paths(a))
    pb = list(_paths(b))
    out = _set(a, pa[int(rng.integers(len(pa)))], _get(b, pb[int(rng.integers(len(pb)))]))
    return out if depth(out) <= max_depth else a


def net_returns(score: np.ndarray, eligible: np.ndarray, gross: np.ndarray, cfg: Config,
                ppy: float) -> np.ndarray:
    """Net per-period returns of the D1b construction for a score (D, S)."""
    inv = np.ones(score.shape[0], dtype=bool)
    if cfg.buffer:
        w = _buffered_weights(score, eligible, cfg.top_k, cfg.buffer, inv)
    else:
        w = _topk_weights(score, eligible, cfg.top_k, inv)
    if cfg.vol_target:
        w = w * _vol_scale(w, gross, cfg.vol_target, cfg.vol_lookback, ppy)[:, None]
    return _portfolio(w, gross, (cfg.fee_bps + cfg.slippage_bps) / 10_000)[0]


def ranks_coins(score: np.ndarray, eligible: np.ndarray) -> bool:
    """A rule must order the coins: a score equal for every eligible coin
    (e.g. built only from market features) would pick by list order."""
    s = np.where(eligible, score, np.nan)
    with np.errstate(all="ignore"):
        spread = np.nanmax(s, axis=1) - np.nanmin(s, axis=1)
    return bool(np.nanmean(spread > 1e-12) > 0.9)


def fitness(e, X, eligible, gross, cfg, ppy, penalty) -> float:
    with np.errstate(all="ignore"):
        score = evaluate_expr(e, X)
    if not np.isfinite(score).all() or not ranks_coins(score, eligible):
        return -math.inf
    return sharpe(net_returns(score, eligible, gross, cfg, ppy), ppy) - penalty * size(e)


def search(X, eligible, gross, search_mask, cfg: Config, ppy: float, *, population=200,
           generations=30, max_depth=4, penalty=0.02, tournament=5, seed=20261206,
           progress=None) -> list[tuple[float, tuple]]:
    """Return the final population sorted by search fitness (best first).

    Only rows where ``search_mask`` is True are ever evaluated.
    """
    rng = np.random.default_rng(seed)
    Xs, Es, Gs = X[search_mask], eligible[search_mask], gross[search_mask]
    n_feat = X.shape[2]
    pop = [random_expr(rng, n_feat, max_depth, grow=bool(i % 2)) for i in range(population)]
    cache: dict = {}

    def fit(e):
        if e not in cache:
            cache[e] = fitness(e, Xs, Es, Gs, cfg, ppy, penalty)
        return cache[e]

    for g in range(generations):
        scored = sorted(((fit(e), e) for e in pop), key=lambda x: -x[0])
        if progress:
            progress(g, scored[0][0], len(cache))
        elite = [e for _, e in scored[: max(2, population // 20)]]
        nxt = list(elite)
        while len(nxt) < population:
            def pick():
                idx = rng.integers(len(pop), size=tournament)
                return max((pop[i] for i in idx), key=fit)
            r = rng.random()
            if r < 0.6:
                child = crossover(pick(), pick(), rng, max_depth)
            elif r < 0.9:
                child = mutate(pick(), rng, n_feat, max_depth)
            else:
                child = random_expr(rng, n_feat, max_depth)
            nxt.append(child)
        pop = nxt
    for e in pop:
        fit(e)
    # Every rule evaluated in the search, best first (the shortlist needs
    # distinct rules, and the final population has converged to near-copies).
    return sorted(((f, e) for e, f in cache.items()), key=lambda x: -x[0]), len(cache)
