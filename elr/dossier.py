"""Render a review dossier (markdown) with the sections the challenge requires."""
import re

ICON = {"Verificado": "✅", "Contradicho": "❌", "No se puede evaluar": "❔"}


_RAWCIT = re.compile(r"\{\s*['\"]unit['\"]\s*:\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]quote['\"]\s*:\s*['\"](.*?)['\"]\s*\}", re.S)


def _one(s) -> str:
    s = _RAWCIT.sub(lambda m: f"`{m.group(1)}` «{m.group(2)[:160]}»", str(s or ""))
    return re.sub(r"\s+", " ", s).replace("|", "\\|").strip()


def _cit(c: dict) -> str:
    tag = "" if c.get("check") in (None, "exact") else f" _({c.get('check')} {c.get('score')})_"
    return f"`{c.get('unit', '?')}` «{_one(c.get('quote', ''))[:160]}»{tag}"


def _cits(cits):
    return "; ".join(_cit(c) for c in cits or []) or "_sin cita verificable_"


def _text(x) -> str:
    """Render free text that a model may have returned as str, dict or list."""
    if isinstance(x, dict):
        if "quote" in x:
            return _cit(x)
        return _one(x.get("text") or x.get("question") or " ".join(_text(v) for v in x.values()))
    if isinstance(x, list):
        return " ".join(_text(v) for v in x)
    return _one(x)


def _stat(s):
    d = re.sub(r"\((None,?\s*)+None\)|,None\)", ")", s["detail"]).replace("()", "")
    return d


def render(rev: dict) -> str:
    pid = rev["paper_id"]
    L = [f"# Dossier de revisión: {pid}", "", "## 1. Resumen", _one(rev.get("summary", "")), "",
         "## 2. Afirmaciones principales"]
    for c in rev["claims"]:
        L.append(f"{c['id']}. {_one(c['claim'])}  \n   Fuente: {_cits(c.get('claim_citations', []))}")
    L += ["", "## 3. Verificación de pruebas", "| Afirmación | Veredicto | Confianza | Citas verificadas |", "|---|---|---|---|"]
    for c in rev["claims"]:
        conf = c.get("confidence")
        L.append(f"| {c['id']} | {ICON.get(c['verdict'], '')} {c['verdict']} | {conf if conf is not None else '-'} | {_cits(c['citations'])} |")
    for c in rev["claims"]:
        L += ["", f"**{c['id']}**: {_text(c.get('rationale'))}"]
        obj = (c.get("skeptic") or {}).get("objections") or []
        if obj:
            L.append("Objeciones del escéptico:")
            L += [f"- {_text(o.get('text') if isinstance(o, dict) else o)}" + (f" {_cits(o.get('citations'))}" if isinstance(o, dict) and o.get("citations") else " _(sin cita verificada)_") for o in obj]
        if c.get("rejected_citations"):
            L.append(f"🔒 Citas descartadas por el verificador determinista: {len(c['rejected_citations'])}")
    L += ["", "## 4. Verificación de datos y código", f"Archivos disponibles: {', '.join(rev['data_files']) or 'ninguno'}"]
    any_ = False
    for c in rev["claims"]:
        for s in c.get("stat_checks", []):
            any_ = True
            st = "OK" if s["passed"] else ("FALLA" if s["passed"] is False else "n/a")
            L.append(f"- {c['id']} · {s['name']}: {st}: {_stat(s)}")
        for r in c.get("reproduction", []):
            any_ = True
            files = ", ".join(r.get("files") or []) if isinstance(r.get("files"), list) else (r.get("files") or "")
            L.append(f"- {c['id']} · reproducción `{_one(r['name'])}`: {'OK' if r['passed'] else ('FALLA' if r.get('same_method', True) else 'DIFIERE (método aproximado)')}: {r['detail']} ({_one(r.get('method'))}; {files})")
        raw = c.get("reproduction_raw")
        if isinstance(raw, dict) and raw.get("could_not_run"):
            any_ = True
            L.append(f"- {c['id']} · no se pudo ejecutar: {_text(raw['could_not_run'])}")
    if not any_:
        L.append("- No se ejecutó ninguna verificación numérica (sin datos o sin valores reproducibles).")
    if rev.get("scanned_pages"):
        L.append(f"- Páginas escaneadas sin texto (requieren OCR): {rev['scanned_pages']}")
    probs = [(c["id"], i) for c in rev["claims"] for i in c.get("issues", []) if isinstance(i, dict) and i.get("type") == "problema"]
    miss = [(c["id"], i) for c in rev["claims"] for i in c.get("issues", []) if isinstance(i, dict) and i.get("type") != "problema"]
    L += ["", "## 5. Informe de deficiencias", "### Problemas documentados"]
    L += [f"- [{cid}] {_text(i.get('text'))}" + (f" {_cits(i['citations'])}" if i.get("citations") else "") for cid, i in probs] or ["- Ninguno."]
    L += ["### Información faltante"] + ([f"- [{cid}] {_text(i.get('text'))}" for cid, i in miss] or ["- Ninguna."])
    f = rev.get("final", {}) or {}
    L += ["", "## 6. Preguntas para los autores"] + [f"{n}. {_text(q)}" for n, q in enumerate(f.get("questions", []), 1)]
    L += ["", "## 7. Recomendación", f"**{_text(f.get('recommendation')) or 'n/a'}** (confianza {f.get('confidence', '-')}). {_text(f.get('justification'))}",
          "", f"_Tiempo de reloj: {rev.get('seconds')} s._"]
    return "\n".join(L)
