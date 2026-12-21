"""Judge-vs-rater agreement (D9b), pure functions: Cohen's kappa and Spearman rank correlation."""
from __future__ import annotations

import math
from typing import Sequence


def cohens_kappa(a: Sequence, b: Sequence) -> dict:
    """Cohen's kappa for two raters over the same items (any hashable labels). kappa is None when chance
    agreement is 1 (both raters used a single identical label) - undefined, reported as such, never as 1."""
    if len(a) != len(b):
        raise ValueError("rating lists differ in length")
    n = len(a)
    if n == 0:
        return {"n": 0, "kappa": None, "observed": None, "expected": None}
    labels = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((sum(x == lab for x in a) / n) * (sum(y == lab for y in b) / n) for lab in labels)
    kappa = None if math.isclose(pe, 1.0) else (po - pe) / (1 - pe)
    return {"n": n, "kappa": None if kappa is None else round(kappa, 4), "observed": round(po, 4), "expected": round(pe, 4)}


def _ranks(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(a: Sequence[float], b: Sequence[float]) -> dict:
    """Spearman rho = Pearson correlation of average ranks (ties handled). rho is None when either side is constant."""
    if len(a) != len(b):
        raise ValueError("rating lists differ in length")
    n = len(a)
    if n < 2:
        return {"n": n, "rho": None}
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
    if va == 0 or vb == 0:
        return {"n": n, "rho": None}
    return {"n": n, "rho": round(cov / math.sqrt(va * vb), 4)}


def present_flag(verdict: str) -> bool:
    """Fact level: `present` vs not present (missing_or_wrong and contradicted both count as not present)."""
    return verdict == "present"


def faithfulness_pass(score: int) -> bool:
    return score >= 4
