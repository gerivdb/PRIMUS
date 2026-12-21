"""Tests pour primitives/detectors/m3_entropy_guard.py."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.detectors.m3_entropy_guard import m3_entropy_guard


SAMPLE_SPEC = """---
type: ATOM
name: m3-test-proc
version: "2.0.0"
status: active
intent_hash: 0xENTROPY_TEST_20261221
shard_id: "G"
turn_counter: "1"
timestamp: "2026-12-21T22:00:00Z"
wal_reference: "0x243"
stratum: "L4-TOOLS"
domain: "engineering-class"
---

# Spec M3 pour test d'entropie
"""

SAMPLE_PROC_MATCHING = """#!/usr/bin/env python3
# intent_hash: 0xENTROPY_TEST_20261221
# version: 2.0.0
# stratum: L4-TOOLS
import sys

def main():
    print("procédure conforme")
    sys.exit(0)

if __name__ == "__main__":
    main()
"""

SAMPLE_PROC_DRIFTED = """#!/usr/bin/env python3
# version: 1.0.0
import sys

def main():
    print("procédure dérivee")
    sys.exit(0)

if __name__ == "__main__":
    main()
"""


def test_no_drift():
    """Procédure conforme : pas de dérive, score bas."""
    with tempfile.TemporaryDirectory() as tmp:
        spec_file = Path(tmp) / "spec.md"
        spec_file.write_text(SAMPLE_SPEC, encoding="utf-8")
        proc_file = Path(tmp) / "proc.py"
        proc_file.write_text(SAMPLE_PROC_MATCHING, encoding="utf-8")

        result = m3_entropy_guard(str(proc_file), str(spec_file))

        assert result.drift_detected is False
        assert result.entropy_score < 0.5
        assert result.should_regenerate is False
        assert len(result.errors) == 0


def test_drift_detected():
    """Procédure divergente : dérive détectée."""
    with tempfile.TemporaryDirectory() as tmp:
        spec_file = Path(tmp) / "spec.md"
        spec_file.write_text(SAMPLE_SPEC, encoding="utf-8")
        proc_file = Path(tmp) / "proc.py"
        proc_file.write_text(SAMPLE_PROC_DRIFTED, encoding="utf-8")

        result = m3_entropy_guard(str(proc_file), str(spec_file))

        assert result.drift_detected is True
        assert result.entropy_score > 0
        assert len(result.differences) > 0


def test_missing_files():
    """Fichiers manquants : erreur."""
    result = m3_entropy_guard("/inexistant.py", "/inexistant.md")
    assert len(result.errors) > 0
    assert result.drift_detected is False


def test_entropy_score_range():
    """Score d'entropie entre 0 et 1."""
    with tempfile.TemporaryDirectory() as tmp:
        spec_file = Path(tmp) / "spec.md"
        spec_file.write_text(SAMPLE_SPEC, encoding="utf-8")
        proc_file = Path(tmp) / "proc.py"
        proc_file.write_text(SAMPLE_PROC_DRIFTED, encoding="utf-8")

        result = m3_entropy_guard(str(proc_file), str(spec_file))

        assert 0.0 <= result.entropy_score <= 1.0


def test_dax_recording():
    """Enregistrement dans DAX."""
    with tempfile.TemporaryDirectory() as tmp:
        spec_file = Path(tmp) / "spec.md"
        spec_file.write_text(SAMPLE_SPEC, encoding="utf-8")
        proc_file = Path(tmp) / "proc.py"
        proc_file.write_text(SAMPLE_PROC_DRIFTED, encoding="utf-8")
        dax_db = Path(tmp) / "skills_database.db"
        conn = sqlite3.connect(str(dax_db))
        conn.commit()
        conn.close()

        result = m3_entropy_guard(
            str(proc_file), str(spec_file), dax_db_path=str(dax_db),
        )

        assert result.drift_detected is True

        # Vérifier dans la base
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM entropy_metrics")
        assert cur.fetchone()[0] == 1
        conn.close()


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        spec_file = Path(tmp) / "spec.md"
        spec_file.write_text(SAMPLE_SPEC, encoding="utf-8")
        proc_file = Path(tmp) / "proc.py"
        proc_file.write_text(SAMPLE_PROC_DRIFTED, encoding="utf-8")

        input_json = json.dumps({
            "procedure_path": str(proc_file),
            "m3_spec_path": str(spec_file),
        })

        proc = subprocess.run(
            [sys.executable, "primitives/detectors/m3_entropy_guard.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["drift_detected"] is True
        assert 0.0 <= output["entropy_score"] <= 1.0
        assert len(output["differences"]) > 0
