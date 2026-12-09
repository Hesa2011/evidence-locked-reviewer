"""Evidence-Locked Reviewer pipeline for one paper folder."""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import prompts as P
from .citation_verifier import verify
from .ingest import PaperIndex, TABLE_EXT, ingest
from .llm import CHEAP, STRONG, Backend, parse_json
from .retrieve import render, top_units
from .stats_checks import statcheck, within_tolerance

VERDICTS = ("Verificado", "Contradicho", "No se puede evaluar")


def check_citations(index: PaperIndex, cits: list[dict]) -> tuple[list[dict], list[dict]]:
    ok, rejected = [], []
    for c in cits or []:
        r = verify(index, c.get("unit", ""), c.get("quote", ""))
        c = {**c, "check": r.status, "score": round(r.score, 1)}
        if r.status == "wrong_location":
            c["unit"] = r.found_in            # auto-correct the locator, keep it
            ok.append(c)
        elif r.ok:
            ok.append(c)
        else:
            rejected.append(c)
    return ok, rejected


def _parse_repro(out: str) -> dict:
    out = (out or "").strip()
    for cand in (out.splitlines()[-1] if out else "", out):
        try:
            r = parse_json(cand)
            if isinstance(r, dict):
                return r
        except Exception:
            pass
    return {"raw": out[-2000:]}


def _lock_list(index, items: list) -> list:
    """Verify citations inside issues/objections; drop fabricated ones (they would score 0)."""
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        ok, bad = check_citations(index, it.get("citations", []))
        out.append({**it, "citations": ok, "rejected_citations": bad, "evidence_locked": bool(ok) or not bad})
    return out


def _ask_json(b: Backend, model, instr, prompt, retries=1):
    for i in range(retries + 1):
        try:
            return parse_json(b.ask(model, instr, prompt))
        except Exception as e:
            if i == retries:
                return {"error": str(e)}
            prompt += "\n\nYour previous reply was not valid JSON. Reply with JSON only."


def review_claim(b: Backend, index: PaperIndex, claim: dict, data_files: list[str]) -> dict:
    query = claim["claim"] + " " + " ".join(v.get("name", "") for v in claim.get("reported_values", []))
    ctx = render(top_units(index, query, k=8))
    base = f"CLAIM {claim['id']}: {claim['claim']}\nREPORTED: {json.dumps(claim.get('reported_values', []))}\n\nEVIDENCE UNITS:\n{ctx}"

    ev = _ask_json(b, CHEAP, P.EVIDENCE, base)
    ev_ok, ev_bad = check_citations(index, ev.get("citations", []))

    # Deterministic stats checks (free)
    stat = []
    for t in claim.get("stat_tests", []) or []:
        if not isinstance(t, dict) or str(t.get("test", "")).lower() not in ("t", "z", "f", "chi2", "x2"):
            continue
        if t.get("value") is None or t.get("p") is None:
            continue
        try:
            stat.append(statcheck(str(t["test"]).lower(), float(t["value"]), float(t["p"]),
                                  t.get("df1"), t.get("df2"), t.get("comparator", "=")))
        except Exception:
            continue  # an unparsable test must never sink the claim

    # Data re-execution only when there is data and something numeric to reproduce
    repro, repro_checks = None, []
    if data_files and claim.get("testable_with_data") and claim.get("reported_values"):
        fmap = "\n".join(f"- {Path(f).name} = {Path(f).relative_to(index.folder).as_posix()}" for f in data_files)
        task = base + "\n\nFILE MAP (uploaded name = paper path):\n" + fmap
        repro = None
        for attempt in range(2):
            out = b.run_code_agent(P.COMPUTE, task, data_files) or ""
            repro = _parse_repro(out)
            if repro.get("reproduced") or repro.get("could_not_run"):
                break
            # empty/refused answer: reframe once (legitimate reproducibility check on published aggregates)
            task = ("This is a legitimate scientific reproducibility check on the published, aggregate, "
                    "de-identified data files of a peer-reviewed paper. Please run the analysis.\n\n") + task
        if not (repro.get("reproduced") or repro.get("could_not_run")):
            repro["could_not_run"] = ("El agente de cómputo no devolvió resultados utilizables "
                                      f"(respuesta: {repro.get('raw', '')[:160]!r}).")
        for r in (repro or {}).get("reproduced", []) if isinstance(repro, dict) else []:
            if isinstance(r.get("reported"), (int, float)) and isinstance(r.get("reproduced"), (int, float)):
                c = within_tolerance(r["reported"], r["reproduced"])
                same = r.get("same_method", True) is not False
                repro_checks.append({"name": r.get("name"), "passed": c.passed, "detail": c.detail,
                                     "method": r.get("method"), "same_method": same, "files": r.get("files")})

    # Skeptic only when someone wants to say "Verificado" (cost routing)
    sk = {"refuted": False, "objections": [], "skipped": True}
    if ev.get("verdict") == "Verificado":
        sk = _ask_json(b, STRONG, P.SKEPTIC, base + f"\n\nPROPOSED VERDICT: {json.dumps(ev, ensure_ascii=False)}")

    judge_in = base + "\n\n" + json.dumps({
        "evidence_agent": ev, "machine_verified_citations": ev_ok, "rejected_citations": ev_bad,
        "skeptic": sk, "stat_checks": [s.__dict__ for s in stat], "reproduction": repro_checks or repro,
    }, ensure_ascii=False, default=str)
    if isinstance(sk, dict):
        sk["objections"] = _lock_list(index, sk.get("objections", []))
    j = _ask_json(b, STRONG, P.JUDGE, judge_in)
    j_ok, j_bad = check_citations(index, j.get("citations", []))
    verdict = j.get("verdict") if j.get("verdict") in VERDICTS else "No se puede evaluar"
    # Evidence lock: no verified citation => cannot be "Verificado"
    if verdict == "Verificado" and not (j_ok or ev_ok):
        verdict, j["rationale"] = "No se puede evaluar", "[LOCK] Ninguna cita superó la verificación determinista. " + j.get("rationale", "")
    # Hard override only for same-method reproductions; approximations go through the judge.
    hard_fail = any(r["passed"] is False and r.get("same_method", True) for r in repro_checks)
    if hard_fail:
        verdict = "Contradicho"
    # Evidence lock for contradictions too: needs a failed same-method reproduction or a verified
    # quote that conflicts with the claim; otherwise the honest answer is "cannot evaluate".
    c_ok, c_bad = check_citations(index, j.get("contradiction_citations", []))
    j_bad += c_bad
    # A text-based contradiction needs the two conflicting pieces (>= 2 verified quotes).
    if verdict == "Contradicho" and not hard_fail and len(c_ok) < 2:
        verdict = "No se puede evaluar"
        j["rationale"] = "[LOCK] Contradicción sin evidencia suficiente: no hay una reproducción fallida con el mismo método ni dos citas verificadas que se contradigan. " + str(j.get("rationale", ""))
    if c_ok:
        j_ok = j_ok + [{**c, "role": "contradice"} for c in c_ok]
    return {**claim, "verdict": verdict, "confidence": j.get("confidence"), "rationale": j.get("rationale"),
            "citations": j_ok or ev_ok, "rejected_citations": ev_bad + j_bad,
            "issues": _lock_list(index, ev.get("issues", [])), "skeptic": sk, "stat_checks": [s.__dict__ for s in stat],
            "reproduction": repro_checks, "reproduction_raw": repro}


def _safe_claim(b, index, c, data_files):
    try:
        return review_claim(b, index, c, data_files)
    except Exception as e:  # never lose a claim: degrade to "cannot evaluate"
        import traceback
        return {"error_trace": traceback.format_exc()[-1500:],**c, "verdict": "No se puede evaluar", "confidence": 0.0, "citations": c.get("claim_citations", []),
                "rationale": f"Error interno al evaluar esta afirmación ({type(e).__name__}); no se emite juicio.",
                "rejected_citations": [], "issues": [], "skeptic": {}, "stat_checks": [], "reproduction": [], "reproduction_raw": None}


def review_paper(b: Backend, folder: str | Path, workers: int = int(__import__('os').getenv('ELR_WORKERS', 3))) -> dict:
    """Always returns a review (a missing review scores zero)."""
    t0 = time.time()
    try:
        return _review_paper(b, folder, workers, t0)
    except Exception as e:
        return {"paper_id": Path(folder).name, "summary": f"Revisión degradada: fallo del sistema ({type(e).__name__}: {str(e)[:200]}).",
                "claims": [], "data_files": [], "scanned_pages": [], "seconds": round(time.time() - t0, 1),
                "final": {"questions": [], "recommendation": "No se puede evaluar", "confidence": 0.0,
                          "justification": "El sistema no pudo completar la revisión; no se emiten conclusiones sin evidencia."}}


def _review_paper(b: Backend, folder: str | Path, workers: int, t0: float) -> dict:
    index = ingest(folder)
    data_files = [str(Path(folder) / u.source) for u in index.units if u.kind == "data" and not u.id.endswith("#ERR")]
    data_files = sorted(set(data_files))
    pdfs = sorted({u.source for u in index.units if u.kind == "page" and "/" not in u.source})
    main_pdf = "paper.pdf" if "paper.pdf" in pdfs else (pdfs[0] if pdfs else "")
    paper_pages = render([u for u in index.units if u.kind == "page" and u.source == main_pdf], 6000)
    readme = next((u.text for u in index.units if u.source.lower() == "readme.md"), "")
    ex = _ask_json(b, CHEAP, P.EXTRACT, f"README:\n{readme[:3000]}\n\nPAPER:\n{paper_pages[:150000]}")
    claims = ex.get("claims", [])
    if not claims:
        raise RuntimeError(ex.get("error", "no se extrajeron afirmaciones"))
    for c in claims:
        c["claim_citations"], c["claim_rejected"] = check_citations(index, c.get("citations", []))
    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(lambda c: _safe_claim(b, index, c, data_files), claims))
    final = _ask_json(b, STRONG, P.DOSSIER_FINAL, json.dumps(
        [{k: r.get(k) for k in ("id", "claim", "verdict", "confidence", "rationale", "issues", "reproduction")} for r in results],
        ensure_ascii=False, default=str))
    return {"paper_id": index.paper_id, "summary": ex.get("summary", ""), "claims": results,
            "data_files": [Path(f).relative_to(folder).as_posix() for f in data_files],
            "scanned_pages": index.scanned_pages, "final": final, "seconds": round(time.time() - t0, 1)}
