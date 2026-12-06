import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_best_schedule_passes_official_esa_evaluator(tmp_path):
    output = tmp_path / "esa_submission.json"

    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "src/export_submission.py",
            "runs/improve/best_8.792028.json",
            "--output",
            str(output),
            "--check",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    assert result.returncode == 0, result.stdout + result.stderr

    vector = json.loads(output.read_text(encoding="utf-8"))
    saved_vector = json.loads(
        (ROOT / "results" / "esa_submission.json").read_text(encoding="utf-8")
    )

    assert len(vector) == 1044
    assert vector == saved_vector
