"""Error injection: copy a paper folder and corrupt one number in a data table,
so we can measure whether the reviewer flags it (error recall)."""
import random, shutil
from pathlib import Path
import pandas as pd


def inject(folder: str, out: str, seed: int = 0) -> dict:
    rng = random.Random(seed)
    shutil.copytree(folder, out, dirs_exist_ok=True)
    tables = [p for p in Path(out).rglob("*") if p.suffix.lower() in {".csv", ".xlsx"}]
    if not tables:
        return {"injected": False, "reason": "no data tables"}
    p = rng.choice(tables)
    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p)
    else:
        df = pd.read_excel(p)
    num = df.select_dtypes("number").columns
    if not len(num):
        return {"injected": False, "reason": f"no numeric columns in {p.name}"}
    col = rng.choice(list(num))
    before = df[col].mean()
    df[col] = df[col] * 1.5            # shifts every derived statistic
    (df.to_csv(p, index=False) if p.suffix.lower() == ".csv" else df.to_excel(p, index=False))
    return {"injected": True, "file": str(p.relative_to(out)), "column": col, "mean_before": before, "factor": 1.5}
