"""Tests pour primitives/detectors/m3_efficiency_loop.py."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.detectors.m3_efficiency_loop import m3_efficiency_loop


def test_efficient_procedure():
    """Procédure rapide : score élevé, pas de régénération."""
    result = m3_efficiency_loop(
        procedure_name="proc_fast",
        execution_time_ms=50.0,
        threshold_ms=1000.0,
        execution_count=1,
    )

    assert result.is_inefficient is False
    assert result.efficiency_score > 0.9
    assert result.should_regenerate is False


def test_inefficient_procedure():
    """Procédure lente : score bas, inefficace."""
    result = m3_efficiency_loop(
        procedure_name="proc_slow",
        execution_time_ms=5000.0,
        threshold_ms=1000.0,
        execution_count=1,
    )

    assert result.is_inefficient is True
    assert result.efficiency_score < 0.5
    assert result.should_regenerate is False  # count < 3


def test_should_regenerate():
    """Procédure inefficace exécutée 3+ fois : régénération déclenchée."""
    result = m3_efficiency_loop(
        procedure_name="proc_slow_repeated",
        execution_time_ms=5000.0,
        threshold_ms=1000.0,
        execution_count=5,
    )

    assert result.is_inefficient is True
    assert result.should_regenerate is True


def test_boundary_threshold():
    """Au seuil exactement : pas inefficace."""
    result = m3_efficiency_loop(
        procedure_name="proc_boundary",
        execution_time_ms=1000.0,
        threshold_ms=1000.0,
        execution_count=1,
    )

    assert result.is_inefficient is False  # > pas >=


def test_efficiency_score_zero():
    """Temps très élevé : score proche de 0."""
    result = m3_efficiency_loop(
        procedure_name="proc_very_slow",
        execution_time_ms=100000.0,
        threshold_ms=1000.0,
        execution_count=1,
    )

    assert result.efficiency_score == 0.0


def test_metrics_recorded_in_dax():
    """Métriques enregistrées dans DAX."""
    with tempfile.TemporaryDirectory() as tmp:
        dax_db = Path(tmp) / "skills_database.db"
        conn = sqlite3.connect(str(dax_db))
        conn.commit()
        conn.close()

        result = m3_efficiency_loop(
            procedure_name="proc_dax_test",
            execution_time_ms=2000.0,
            threshold_ms=1000.0,
            execution_count=1,
            dax_db_path=str(dax_db),
        )

        assert result.metrics_recorded is True

        # Vérifier dans la base
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM efficiency_metrics WHERE procedure_name='proc_dax_test'")
        assert cur.fetchone()[0] == 1
        conn.close()


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    input_json = json.dumps({
        "procedure_name": "cli_proc",
        "execution_time_ms": 1500.0,
        "threshold_ms": 1000.0,
        "execution_count": 4,
    })

    proc = subprocess.run(
        [sys.executable, "primitives/detectors/m3_efficiency_loop.py"],
        input=input_json,
        capture_output=True,
        text=True,
        cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
        timeout=10,
    )

    assert proc.returncode == 0
    output = json.loads(proc.stdout)
    assert output["is_inefficient"] is True
    assert output["should_regenerate"] is True
    assert 0.0 <= output["efficiency_score"] <= 1.0
