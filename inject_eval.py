"""Error-injection evaluation (honest recall).

Corrupts one numeric column of a paper's data (in a temp copy), re-runs the
reviewer and counts the error as DETECTED only if:
  (a) a reproduction that used the injected file now fails, or
  (b) a claim whose evidence/reproduction touches the injected file changes to
      "Contradicho" compared with a baseline run (--baseline <paper>.json).
Changes unrelated to the injected file are reported as noise, not detections.

Usage: python inject_eval.py <paper_folder> --baseline runs/all/<paper_id>.json [--seed 0] [--out runs/inject]
"""
import argparse, json, sys, tempfile
from pathlib import Path
from dotenv import load_dotenv

from elr import dossier, llm
from elr.inject import inject
from elr.pipeline import review_paper


def _touches(claim: dict, fname: str) -> bool:
    blob = json.dumps({k: claim.get(k) for k in ("reproduction", "reproduction_raw", "citations")}, default=str)
    return fname in blob


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("paper")
    ap.add_argument("--baseline", help="JSON of a normal run of the same paper")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="runs/inject")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    base = json.loads(Path(a.baseline).read_text(encoding="utf-8")) if a.baseline else {"claims": []}
    base_v = {c["claim"][:80]: c["verdict"] for c in base.get("claims", [])}
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / Path(a.paper).name
        info = inject(a.paper, str(dst), seed=a.seed)
        print("injected:", info, file=sys.stderr)
        if not info.get("injected"):
            return
        r = review_paper(llm.get_backend(), dst)
    fname = Path(info["file"]).name
    failed = [(c["id"], x["name"]) for c in r["claims"] for x in c.get("reproduction", [])
              if x["passed"] is False and fname in json.dumps(x.get("files"), default=str)]
    new_contra = [c for c in r["claims"] if c["verdict"] == "Contradicho" and base_v.get(c["claim"][:80]) != "Contradicho"]
    related = [c["id"] for c in new_contra if _touches(c, fname)]
    noise = [c["id"] for c in new_contra if not _touches(c, fname)]
    used = [c["id"] for c in r["claims"] if _touches(c, fname)]
    res = {"injection": info, "detected": bool(failed or related), "failed_reproductions_on_injected_file": failed,
           "new_contradictions_related": related, "unrelated_changes_noise": noise,
           "claims_that_used_injected_file": used, "baseline_used": bool(a.baseline), "seconds": r["seconds"]}
    (out / f"{r['paper_id']}_seed{a.seed}.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    (out / f"{r['paper_id']}_seed{a.seed}.md").write_text(dossier.render(r), encoding="utf-8")
    print(json.dumps(res, default=str))


if __name__ == "__main__":
    main()
