"""Run the MahaDBT 2.0 reconnaissance probe and save a JSON report.

Usage: cd /app/backend && python -m scripts.run_recon
"""
import json
from pathlib import Path

from services.mahadbt_recon import run_probe

OUT = Path(__file__).resolve().parents[2] / "test-reports" / "phase0" / "mahadbt_recon_probe.json"

if __name__ == "__main__":
    report = run_probe()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
