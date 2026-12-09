"""Ingest a paper folder into an index of addressable *evidence units*.

Every unit has a stable ID so any finding can point to it:
  P<page>        text of one PDF page            e.g. "paper.pdf#P4"
  T<page>.<n>    table detected on a page        e.g. "paper.pdf#T4.1"
  <file>#L<a>-<b> line range of a code/text file
  <file>#<sheet>!R<r>  row of a data table
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, asdict, field
from pathlib import Path

import pymupdf

TEXT_EXT = {".py", ".r", ".R", ".rd", ".m", ".ipynb", ".md", ".txt", ".sh", ".sql", ""}
TABLE_EXT = {".csv", ".tsv", ".xlsx", ".xls"}


@dataclass
class Unit:
    id: str
    source: str          # file name relative to the paper folder
    kind: str            # page | table | code | data
    locator: str         # human-readable location (page 4, lines 10-40 ...)
    text: str
    meta: dict = field(default_factory=dict)


@dataclass
class PaperIndex:
    paper_id: str
    folder: str
    units: list[Unit]
    scanned_pages: list[int]

    def page_text(self, page: int) -> str:
        for u in self.units:
            if u.kind == "page" and u.meta.get("page") == page:
                return u.text
        return ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=1)


def _pdf_units(pdf: Path, rel: str) -> tuple[list[Unit], list[int]]:
    units, scanned = [], []
    doc = pymupdf.open(pdf)
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        if len(text.strip()) < 50:          # likely image-only page -> needs OCR
            scanned.append(i)
        units.append(Unit(f"{rel}#P{i}", rel, "page", f"page {i}", text, {"page": i}))
        try:
            tabs = page.find_tables()
            for n, t in enumerate(tabs.tables, start=1):
                rows = t.extract()
                txt = "\n".join(" | ".join(c or "" for c in r) for r in rows)
                units.append(Unit(f"{rel}#T{i}.{n}", rel, "table",
                                  f"page {i}, detected table {n}", txt, {"page": i}))
        except Exception:
            pass
    return units, scanned


def _text_units(path: Path, rel: str, chunk: int = 60) -> list[Unit]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out = []
    for a in range(0, len(lines), chunk):
        b = min(a + chunk, len(lines))
        body = "\n".join(f"{k+1}: {lines[k]}" for k in range(a, b))
        out.append(Unit(f"{rel}#L{a+1}-{b}", rel, "code", f"lines {a+1}-{b}", body))
    return out


def _table_units(path: Path, rel: str) -> list[Unit]:
    import pandas as pd
    out = []
    try:
        if path.suffix.lower() in {".xlsx", ".xls"}:
            sheets = pd.read_excel(path, sheet_name=None)
        else:
            sep = "\t" if path.suffix.lower() == ".tsv" else None
            sheets = {"main": pd.read_csv(path, sep=sep, engine="python")}
    except Exception as e:  # unreadable data is itself a finding
        return [Unit(f"{rel}#ERR", rel, "data", "unreadable", f"ERROR: {e}")]
    for name, df in sheets.items():
        preview = df.head(15).to_string(max_cols=20)
        out.append(Unit(f"{rel}#{name}", rel, "data", f"sheet {name}",
                        f"shape={df.shape}\ncolumns={list(df.columns)[:50]}\n{preview}",
                        {"sheet": name, "rows": int(df.shape[0]), "cols": int(df.shape[1])}))
    return out


def ingest(folder: str | Path) -> PaperIndex:
    folder = Path(folder)
    units: list[Unit] = []
    scanned: list[int] = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = path.relative_to(folder).as_posix()   # "/" on every OS (stable citation ids)
        ext = path.suffix
        if ext.lower() == ".pdf":
            u, s = _pdf_units(path, rel)
            units += u
            if rel.lower().endswith("paper.pdf"):
                scanned = s
        elif ext.lower() in TABLE_EXT:
            units += _table_units(path, rel)
        elif ext in TEXT_EXT or ext.lower() in TEXT_EXT:
            units += _text_units(path, rel)
    paper_id = re.sub(r"\W+", "_", folder.name).strip("_")
    return PaperIndex(paper_id, str(folder), units, scanned)


if __name__ == "__main__":
    idx = ingest(sys.argv[1])
    kinds = {}
    for u in idx.units:
        kinds[u.kind] = kinds.get(u.kind, 0) + 1
    print(idx.paper_id, kinds, "scanned pages:", idx.scanned_pages)
