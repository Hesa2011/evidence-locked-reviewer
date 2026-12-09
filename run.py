"""Usage: python run.py <collection_dir | paper_folder> [--out runs/<name>] [--only <folder>]"""
import argparse, json, os, sys, time
from pathlib import Path
from dotenv import load_dotenv

from elr import collection, dossier, llm
from elr.pipeline import review_paper


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("collection")
    ap.add_argument("--out", default=f"runs/{time.strftime('%Y%m%d-%H%M')}")
    ap.add_argument("--only")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    b = llm.get_backend()
    root = Path(a.collection)
    if (root / "paper.pdf").exists() or any(root.glob("*.pdf")):   # a single paper folder
        folders = [root]
    else:
        folders = [p for p in sorted(root.iterdir()) if p.is_dir() and any(p.glob("*.pdf"))]
    if a.only:
        folders = [p for p in folders if a.only in p.name]
    reviews = []
    for f in folders:
        print(f"→ {f.name}", file=sys.stderr)
        r = review_paper(b, f)
        if not r["claims"]:
            print(f"  ! degraded review: {r['summary']}", file=sys.stderr)
        reviews.append(r)
        (out / f"{r['paper_id']}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        (out / f"{r['paper_id']}.md").write_text(dossier.render(r), encoding="utf-8")
    g = collection.build_graph(reviews)
    (out / "claim_graph.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "resumen_coleccion.md").write_text("# Resumen de la colección\n\n" + collection.summarize(b, g), encoding="utf-8")
    u = llm.USAGE
    wall = round(time.time() - t0, 1)
    # Price per 1M tokens (USD). Defaults = list prices at time of writing; override via env.
    price = {"cheap": (float(os.getenv("ELR_PRICE_CHEAP_IN", 0.25)), float(os.getenv("ELR_PRICE_CHEAP_OUT", 2.0))),
             "strong": (float(os.getenv("ELR_PRICE_STRONG_IN", 1.25)), float(os.getenv("ELR_PRICE_STRONG_OUT", 10.0)))}
    cost = 0.0
    for m, v in u.by_model.items():
        pin, pout = price["cheap"] if m.split("+")[0] == llm.CHEAP else price["strong"]
        cost += v["in"] / 1e6 * pin + v["out"] / 1e6 * pout
        if m.endswith("+code"):
            cost += v["calls"] * float(os.getenv("ELR_PRICE_CODE_SESSION", 0.03))
    rep = {"backend": b.name, "models": {"cheap": llm.CHEAP, "strong": llm.STRONG, "code": llm.CODE, "reasoning_effort": llm.EFFORT},
           "papers": len(reviews), "wall_seconds": wall, "wall_seconds_per_paper": round(wall / max(1, len(reviews)), 1),
           "est_cost_usd": round(cost, 3), "est_cost_usd_per_paper": round(cost / max(1, len(reviews)), 3),
           "calls": u.calls, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
           "api_seconds_sum": round(u.seconds, 1), "by_model": u.by_model,
           "per_paper_seconds": {r["paper_id"]: r["seconds"] for r in reviews}}
    (out / "usage.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("papers", "wall_seconds", "est_cost_usd", "calls")}), file=sys.stderr)


if __name__ == "__main__":
    main()
