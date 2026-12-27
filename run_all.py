"""Rebuild every deliverable from the raw data, in order.

    python run_all.py

Needs the raw files in data/ (not committed). Steps: clean -> SQL answers ->
extended analysis + charts -> dashboard data -> report PDFs.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = [
    "src/clean_data.py",
    "src/run_analysis.py",
    "src/extended_analysis.py",
    "src/build_dashboard_data.py",
    "src/build_report.py",
]

for step in STEPS:
    print(f"==> {step}", flush=True)
    subprocess.run([sys.executable, str(ROOT / step)], check=True, cwd=ROOT)
print("All steps finished.")
