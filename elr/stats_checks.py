"""Deterministic statistical consistency checks (no LLM).

- GRIM: is a reported mean of integer data possible given n?
- p-value recomputation from t / F / chi2 / z statistics (statcheck-style).
- Tolerance comparison of a reproduced number vs the reported one.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from scipy import stats


@dataclass
class Check:
    name: str
    passed: bool | None   # None = cannot evaluate
    detail: str


def grim(mean: float, n: int, decimals: int = 2, items: int = 1) -> Check:
    if n <= 0 or n * items > 10 ** decimals * 10:
        return Check("GRIM", None, "n too large for GRIM to be informative")
    total = mean * n * items
    candidates = (math.floor(total), math.ceil(total))
    ok = any(round(c / (n * items), decimals) == round(mean, decimals) for c in candidates)
    return Check("GRIM", ok, f"mean={mean} n={n}: {'possible' if ok else 'IMPOSSIBLE for integer data'}")


def recompute_p(test: str, value: float, df1: float | None = None, df2: float | None = None,
                two_sided: bool = True) -> float:
    test = test.lower()
    if test == "t":
        p = stats.t.sf(abs(value), df1)
        return 2 * p if two_sided else p
    if test == "z":
        p = stats.norm.sf(abs(value))
        return 2 * p if two_sided else p
    if test == "f":
        return stats.f.sf(value, df1, df2)
    if test in ("chi2", "x2"):
        return stats.chi2.sf(value, df1)
    raise ValueError(f"unsupported test {test}")


def _decimals(x: float) -> int:
    txt = repr(float(x))
    return len(txt.split(".")[1].rstrip("0")) if "." in txt else 0


def statcheck(test: str, value: float, reported_p: float, df1=None, df2=None,
              comparator: str = "=") -> Check:
    """statcheck-style: allow for rounding of BOTH the statistic and the reported p."""
    half = 0.5 * 10 ** -max(_decimals(value), 2)
    lo, hi = sorted(recompute_p(test, abs(value) + d, df1, df2) for d in (half, -half))
    p = recompute_p(test, value, df1, df2)
    p_half = 0.5 * 10 ** -max(_decimals(reported_p), 2)
    if comparator == "<":
        ok = lo < reported_p
    elif comparator == ">":
        ok = hi > reported_p
    else:
        ok = lo - p_half <= reported_p <= hi + p_half
    decision_flip = comparator == "=" and (p < 0.05) != (reported_p < 0.05)
    return Check("statcheck", bool(ok),
                 f"{test}{'(' + ', '.join(str(d) for d in (df1, df2) if d is not None) + ')' if (df1 is not None or df2 is not None) else ''}={value}: recomputed p={p:.4g} [{lo:.4g}-{hi:.4g}] vs reported {comparator}{reported_p}"
                 + (" [DECISION ERROR at 0.05]" if decision_flip else ""))


def within_tolerance(reported: float, reproduced: float, rel: float = 0.02, abs_tol: float = 0.005) -> Check:
    diff = abs(reported - reproduced)
    ok = diff <= max(abs_tol, rel * abs(reported))
    return Check("reproduction", ok, f"reported={reported} reproduced={reproduced} diff={diff:.4g}")
