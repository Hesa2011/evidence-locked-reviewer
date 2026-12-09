"""Cheap lexical retrieval of evidence units for a claim (BM25-lite, no embeddings => $0)."""
import math, re
from collections import Counter

TOK = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")


def _toks(s): return TOK.findall(s.lower())


def top_units(index, query: str, k: int = 8, max_chars: int = 2500):
    docs = [(u, Counter(_toks(u.text))) for u in index.units if u.text.strip()]
    N = len(docs) or 1
    df = Counter(t for _, c in docs for t in c)
    q = set(_toks(query))
    scored = []
    for u, c in docs:
        L = sum(c.values()) or 1
        s = sum(c[t] * math.log(1 + N / (1 + df[t])) / (c[t] + 1.2 * (0.25 + 0.75 * L / 400)) for t in q if t in c)
        scored.append((s, u))
    scored.sort(key=lambda x: -x[0])
    return [u for s, u in scored[:k] if s > 0]


def render(units, max_chars: int = 2500) -> str:
    return "\n\n".join(f"### [{u.id}] ({u.locator})\n{u.text[:max_chars]}" for u in units)
