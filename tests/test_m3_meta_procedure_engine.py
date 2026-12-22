"""Tests pour primitives/orchestrator/m3_meta_procedure_engine.py."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.orchestrator.m3_meta_procedure_engine import m3_meta_procedure_engine


def test_engine_executes_all_procedures():
    """L'engine exécute toutes les 8 procédures dans l'ordre optimal."""
    result = m3_meta_procedure_engine(
        procedure_ids=["IM-1", "IM-2", "IM-3", "IM-4", "IM-5", "IM-6", "IM-7", "IM-8"],
    )

    assert result.overall_ok is True
    assert len(result.executed_procedures) == 8
    assert result.order_optimal[0] == "IM-1"  # racine
    assert result.hash_sha256 != ""
    assert result.timestamp_utc != ""

    # Vérifier que IM-5 vient après IM-1 et IM-4
    im1_idx = result.order_optimal.index("IM-1")
    im4_idx = result.order_optimal.index("IM-4")
    im5_idx = result.order_optimal.index("IM-5")
    assert im1_idx < im5_idx
    assert im4_idx < im5_idx


def test_engine_unknown_procedure():
    """Procédure inconnue : échec."""
    result = m3_meta_procedure_engine(procedure_ids=["IM-99"])
    assert result.overall_ok is False
    assert result.hash_sha256 != ""


def test_engine_empty_list():
    """Liste vide : succès (aucune procédure à exécuter)."""
    result = m3_meta_procedure_engine(procedure_ids=[])
    assert result.overall_ok is True
    assert result.executed_procedures == []
    assert result.order_optimal == []


def test_engine_with_dax_and_mnemo():
    """Engine avec DAX et Mnemo : preuve enregistrée et lien Mnemo créé."""
    with tempfile.TemporaryDirectory() as tmp:
        dax_db = Path(tmp) / "skills_database.db"
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE proofs (
                action TEXT, entity_name TEXT, hash_sha256 TEXT,
                timestamp_utc TEXT, exit_code INTEGER, files_modified TEXT,
                details TEXT, targetId TEXT, skill TEXT, citizen TEXT, url_fragment TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE wal_entries (
                entry_id TEXT, provider TEXT, hash TEXT, text TEXT,
                is_complete INTEGER, message_count INTEGER,
                timestamp_utc TEXT, url TEXT, created_utc TEXT
            )
        """)
        conn.commit()
        conn.close()

        mnemo_path = Path(tmp) / "mnemo_persistence.json"
        hermes_path = Path(tmp) / "MEMORY.md"
        hermes_file = Path(tmp) / "MEMORY.md"
        hermes_file.write_text("# HERMES Memory\nConstitution des procédures", encoding="utf-8")
        mimir_path = Path(tmp) / "MEMORY_STATE.md"
        mimir_file = Path(tmp) / "MEMORY_STATE.md"
        mimir_file.write_text("# MIMIR Memory State\nÉtat des procédures", encoding="utf-8")

        result = m3_meta_procedure_engine(
            procedure_ids=["IM-1", "IM-2"],
            mnemo_path=str(mnemo_path),
            hermes_path=str(hermes_file),
            mimir_path=str(mimir_file),
            dax_db_path=str(dax_db),
        )

        assert result.overall_ok is True
        assert result.executed_procedures[0]["dax_inserted"] is True

        # Vérifier DAX
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM proofs")
        assert cur.fetchone()[0] >= 2
        cur.execute("SELECT COUNT(*) FROM wal_entries")
        assert cur.fetchone()[0] >= 2
        conn.close()

        # Vérifier Mnemo
        mnemo_data = json.loads(mnemo_path.read_text(encoding="utf-8"))
        assert "procedures" in mnemo_data
        assert "IM-1" in mnemo_data["procedures"]
        assert "IM-2" in mnemo_data["procedures"]
        assert mnemo_data["procedures"]["IM-1"]["proc_name"] == "M3 Procedure Compiler"


def test_engine_missing_hermes():
    """HERMES manquant : échec."""
    result = m3_meta_procedure_engine(
        procedure_ids=["IM-1"],
        hermes_path="/chemin/inexistant/MEMORY.md",
    )
    assert result.overall_ok is False


def test_engine_missing_mimir():
    """MIMIR manquant : échec."""
    result = m3_meta_procedure_engine(
        procedure_ids=["IM-1"],
        mimir_path="/chemin/inexistant/MEMORY_STATE.md",
    )
    assert result.overall_ok is False


def test_engine_hash_deterministic():
    """Même input produit le même hash."""
    r1 = m3_meta_procedure_engine(procedure_ids=["IM-1", "IM-2"])
    r2 = m3_meta_procedure_engine(procedure_ids=["IM-1", "IM-2"])
    assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    input_json = json.dumps({
        "procedure_ids": ["IM-1", "IM-2"],
    })

    proc = subprocess.run(
        [sys.executable, "primitives/orchestrator/m3_meta_procedure_engine.py"],
        input=input_json,
        capture_output=True,
        text=True,
        cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
        timeout=10,
    )

    assert proc.returncode == 0
    output = json.loads(proc.stdout)
    assert output["overall_ok"] is True
    assert len(output["executed_procedures"]) == 2
    assert output["hash_sha256"] != ""
    assert output["timestamp_utc"] != ""
