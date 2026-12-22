"""Demand draws for R2: volume, side-to-side O-D shares and class mix (all ASSUMED)."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from statistics import NormalDist
from typing import Any, Mapping, Sequence

import numpy as np

from traffic_twin.experiments.demand import OdPattern, generate_demand, od_weights, read_routes, write_routes


def latin_hypercube(seed: int, dimensions: int, blocks: int = 2, size: int = 16) -> np.ndarray:
    """Stacked Latin hypercubes, so that every block is one on its own."""
    rng = np.random.default_rng(seed)
    return np.vstack([
        np.column_stack([(rng.permutation(size) + rng.random(size)) / size for _ in range(dimensions)])
        for _ in range(blocks)])


def _log_gamma_cdf(shape: float, logx: float) -> float:
    """Regularized lower incomplete gamma P(shape, exp(logx)), by series or fraction."""
    x = math.exp(logx)
    lead = shape * logx - x - math.lgamma(shape)
    if x < shape + 1:
        term = total = 1 / shape
        n = shape
        while abs(term) > 1e-16 * abs(total):
            n += 1
            term *= x / n
            total += term
        return math.exp(lead) * total
    b = x + 1 - shape
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 10000):
        a = -i * (i - shape)
        b += 2
        d = 1 / (a * d + b)
        c = b + a / c
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return 1 - math.exp(lead) * h


def gamma_quantile(probability: float, shape: float) -> float:
    """Inverse gamma CDF with unit scale. Values below 1e-300 return zero."""
    if not 0 < probability < 1 or shape <= 0:
        raise ValueError("need 0 < probability < 1 and shape > 0")
    low, high = math.log(1e-300), math.log(shape + 50 * math.sqrt(shape) + 800)
    if _log_gamma_cdf(shape, low) >= probability:
        return 0.0
    for _ in range(200):
        middle = (low + high) / 2
        if _log_gamma_cdf(shape, middle) < probability:
            low = middle
        else:
            high = middle
    return math.exp((low + high) / 2)


def dirichlet(uniforms: Sequence[float], mean: Sequence[float], concentration: float) -> list[float]:
    values = [gamma_quantile(float(u), concentration * m) for u, m in zip(uniforms, mean, strict=True)]
    total = sum(values)
    return [v / total for v in values]


def lognormal(uniform: float, cv: float) -> float:
    """Mean one with the given coefficient of variation."""
    sigma2 = math.log(1 + cv * cv)
    return math.exp(NormalDist(-sigma2 / 2, math.sqrt(sigma2)).inv_cdf(uniform))


def side_shares(net: Any, gateways: Sequence[Any], pattern: OdPattern,
                class_weight: Mapping[str, float]) -> dict[str, float]:
    """Nominal share of every side pair. It is the same for all classes on this network."""
    side = {g.edge: g.side for g in gateways}
    counts: Counter[str] = Counter()
    for (a, b), w in od_weights(net, gateways, pattern, class_weight, "passenger").items():
        counts[f"{side[a]}-{side[b]}"] += w
    total = sum(counts.values())
    return {k: counts[k] / total for k in sorted(counts)}


def make_draw(uniforms: Sequence[float], nominal: Mapping[str, float], mix: Mapping[str, float],
              tier: Mapping[str, float]) -> dict[str, Any]:
    if len(uniforms) != 1 + len(nominal) + len(mix):
        raise ValueError("one coordinate per volume, side pair and class is needed")
    cut = 1 + len(nominal)
    return {
        "volume": lognormal(float(uniforms[0]), tier["volume_cv"]),
        "od": dict(zip(nominal, dirichlet(uniforms[1:cut], list(nominal.values()), tier["od"]))),
        "mix": dict(zip(mix, dirichlet(uniforms[cut:], list(mix.values()), tier["mix"]))),
    }


def drawn_pattern(name: str, pattern: OdPattern, nominal: Mapping[str, float],
                  od: Mapping[str, float]) -> OdPattern:
    return OdPattern(name, {k: pattern.multipliers.get(k, 1.0) * od[k] / nominal[k] for k in nominal})


def design_flows(net_path: str | Path, net: Any, gateways: Sequence[Any], pattern: OdPattern,
                 class_weight: Mapping[str, float], signals: Sequence[str], output: str | Path,
                 mix: Mapping[str, float]) -> dict[str, dict[tuple[str, str], float]]:
    """``expected_movement_flow`` for a given class mix, with the same design sample rule."""
    trips = generate_demand(net, gateways, OdPattern(f"design|{pattern.name}", pattern.multipliers),
                            class_weight, vehicles_per_hour=2000.0, duration_s=36000.0, seed=0, mix=mix)
    write_routes(net_path, trips, output)
    counts: dict[str, dict[tuple[str, str], float]] = {s: {} for s in signals}
    for _, _, edges in read_routes(output):
        for a, b in zip(edges, edges[1:]):
            node = net.edges[a].to_node
            if node in counts:
                counts[node][a, b] = counts[node].get((a, b), 0.0) + 1.0
    return {s: {m: n / len(trips) for m, n in c.items()} for s, c in counts.items()}


def jensen_shannon(p: Sequence[float], q: Sequence[float]) -> float:
    """Divergence in bits, between 0 and 1."""
    total = 0.0
    for a, b in zip(p, q, strict=True):
        m = (a + b) / 2
        total += sum(v / 2 * math.log2(v / m) for v in (a, b) if v > 0)
    return max(0.0, total)
