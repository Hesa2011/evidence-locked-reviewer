"""End-to-end plumbing test with a scripted fake backend (no API calls)."""
import json
import pymupdf
import pandas as pd

from elr import dossier, collection
from elr.llm import Backend
from elr.pipeline import review_paper

PAGE1 = "Results\nThe mean glucose was 5.50 mmol/L in the 120 participants of the cohort.\nTreatment reduced risk (t(48)=2.20, P=0.03)."


class Fake(Backend):
    name = "fake"
    def ask(self, model, instructions, prompt):
        if "MAIN claims" in instructions:
            return json.dumps({"summary": "Glucose study.", "claims": [
                {"id": "C1", "claim": "mean glucose was 5.50 mmol/L", "reported_values": [{"name": "mean glucose", "value": 5.5, "unit": "mmol/L"}],
                 "stat_tests": [{"test": "t", "value": 2.2, "df1": 48, "df2": None, "p": 0.03, "comparator": "="}],
                 "citations": [{"unit": "paper.pdf#P1", "quote": "The mean glucose was 5.50 mmol/L"}], "testable_with_data": True},
                {"id": "C2", "claim": "invented claim", "reported_values": [], "stat_tests": [],
                 "citations": [{"unit": "paper.pdf#P1", "quote": "AUC reached 0.99 in validation"}], "testable_with_data": False}]})
        if "REFUTE" in instructions:
            return '{"refuted": false, "objections": []}'
        if "final verdict" in instructions:
            if "C2" in prompt.split("\n")[0]:
                return '{"verdict": "Verificado", "confidence": 0.9, "rationale": "hallucinated", "citations": [{"unit": "paper.pdf#P1", "quote": "AUC reached 0.99 in validation"}]}'
            return '{"verdict": "Verificado", "confidence": 0.8, "rationale": "ok", "citations": [{"unit": "paper.pdf#P1", "quote": "mean glucose was 5.50 mmol/L in the 120 participants"}]}'
        if "support the claim" in instructions:
            return '{"verdict": "Verificado", "reasoning": "x", "citations": [], "issues": [{"type": "falta_info", "text": "No raw code."}]}'
        if "questions" in instructions:
            return '{"questions": ["Q1?"], "recommendation": "Revisión menor", "confidence": 0.6, "justification": "x"}'
        return "Resumen."
    def run_code_agent(self, instructions, prompt, files):
        m = pd.read_csv(files[0])["glucose"].mean()
        return json.dumps({"reproduced": [{"name": "mean glucose", "reported": 5.5, "reproduced": round(m, 2), "method": "mean", "files": ["glucose.csv"]}], "could_not_run": None})


def _paper(tmp, glucose):
    d = tmp / "01_Test"; (d / "datos").mkdir(parents=True)
    doc = pymupdf.open(); p = doc.new_page(); p.insert_text((50, 72), PAGE1, fontsize=10); doc.save(d / "paper.pdf")
    (d / "README.md").write_text("Test paper")
    pd.DataFrame({"glucose": glucose}).to_csv(d / "datos" / "glucose.csv", index=False)
    return d


def test_end_to_end(tmp_path):
    r = review_paper(Fake(), _paper(tmp_path, [5.4, 5.6, 5.5]))
    c1, c2 = r["claims"]
    assert c1["verdict"] == "Verificado" and c1["reproduction"][0]["passed"]
    assert c2["verdict"] == "No se puede evaluar"           # evidence lock caught hallucination
    assert c2["claim_rejected"] and c2["rejected_citations"]
    md = dossier.render(r)
    for h in ["## 1. Resumen", "## 3. Verificación", "## 5. Informe", "## 7. Recomendación"]:
        assert h in md
    g = collection.build_graph([r]); assert g["nodes"]


def test_injected_error_is_contradicted(tmp_path):
    r = review_paper(Fake(), _paper(tmp_path, [8.1, 8.4, 8.25]))  # data no longer matches 5.50
    assert r["claims"][0]["verdict"] == "Contradicho"


class Broken(Fake):
    def ask(self, *a, **k):
        raise RuntimeError("API down")


def test_always_emits_review(tmp_path):
    r = review_paper(Broken(), _paper(tmp_path, [5.5]))
    md = dossier.render(r)
    assert "Revisión degradada" in md and "## 7. Recomendación" in md


def test_fabricated_objection_citation_dropped(tmp_path):
    class F(Fake):
        def ask(self, model, instructions, prompt):
            if "REFUTE" in instructions:
                return '{"refuted": true, "objections": [{"text": "x", "citations": [{"unit": "paper.pdf#P1", "quote": "sample size was only twelve patients overall"}]}]}'
            return super().ask(model, instructions, prompt)
    r = review_paper(F(), _paper(tmp_path, [5.4, 5.6, 5.5]))
    o = r["claims"][0]["skeptic"]["objections"][0]
    assert o["citations"] == [] and o["rejected_citations"]


def test_contradiction_needs_evidence(tmp_path):
    class F(Fake):
        def ask(self, model, instructions, prompt):
            if "final verdict" in instructions and "C1" in prompt.split("\n")[0]:
                return '{"verdict": "Contradicho", "confidence": 0.8, "rationale": "r", "citations": [], "contradiction_citations": []}'
            return super().ask(model, instructions, prompt)
    r = review_paper(F(), _paper(tmp_path, [5.4, 5.6, 5.5]))
    assert r["claims"][0]["verdict"] == "No se puede evaluar"


def test_spanish_folder_names_and_minimal_folder(tmp_path):
    from elr.ingest import ingest
    d = tmp_path / "P1"; (d / "datos").mkdir(parents=True); (d / "Suplementos").mkdir()
    doc = pymupdf.open(); doc.new_page().insert_text((50, 72), PAGE1, fontsize=10); doc.save(d / "paper.pdf")
    s = pymupdf.open(); s.new_page().insert_text((50, 72), "Supplementary Table S1 lists all 120 participants.", fontsize=10); s.save(d / "Suplementos" / "S1.pdf")
    (d / "README.md").write_text("Carpeta de prueba", encoding="utf-8")
    pd.DataFrame({"glucose": [5.5]}).to_csv(d / "datos" / "g.csv", index=False)
    ids = {u.id for u in ingest(d).units}
    assert "Suplementos/S1.pdf#P1" in ids and "datos/g.csv#main" in ids and "README.md#L1-1" in ids
    # minimal folder: only paper.pdf
    m = tmp_path / "P2"; m.mkdir()
    doc.save(m / "paper.pdf")
    r = review_paper(Fake(), m)
    assert r["claims"] and r["data_files"] == []
