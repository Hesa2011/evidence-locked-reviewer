"""Minimal local sandbox for the non-Azure fallback: temp dir, copied files,
timeout, isolated interpreter. Not a security boundary; run judges' code in a container."""
import shutil, subprocess, sys, tempfile
from pathlib import Path


def run_python(code: str, files: list[str], timeout: int = 180) -> str:
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            shutil.copy(f, Path(d) / Path(f).name)
        (Path(d) / "_elr_run.py").write_text(code, encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, "-X", "utf8", "-I", "_elr_run.py"], cwd=d, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=timeout)
            return (p.stdout[-6000:] + ("\nSTDERR:\n" + p.stderr[-3000:] if p.returncode else ""))
        except subprocess.TimeoutExpired:
            return "TIMEOUT"
