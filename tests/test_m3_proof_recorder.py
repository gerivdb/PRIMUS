"""Tests pour primitives/validation/m3_proof_recorder.py."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.validation.m3_proof_recorder import m3_proof_recorder


def test_proof_record_with_dax():
    """Enregistrement de preuve avec base DAX."""
    with tempfile.TemporaryDirectory() as tmp:
        # Créer un fichier à prouver
        target_file = Path(tmp) / "test_file.txt"
        target_file.write_text("contenu de test", encoding="utf-8")

        # Créer une base DAX vide avec les tables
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

        result = m3_proof_recorder(
            file_path=str(target_file),
            action="test_action",
            entity_name="test_entity",
            details="test details",
            skill="test_skill",
            citizen="test_citizen",
            dax_db_path=str(dax_db),
        )

        assert result.proof_recorded is True
        assert result.hash_sha256 != ""
        assert result.timestamp_utc != ""
        assert result.dax_inserted is True
        assert result.proof_id != ""
        assert result.errors == []

        # Vérifier que la preuve est dans la base
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM proofs WHERE hash_sha256=?", (result.hash_sha256,))
        assert cur.fetchone()[0] == 1
        cur.execute("SELECT COUNT(*) FROM wal_entries WHERE hash=?", (result.hash_sha256,))
        assert cur.fetchone()[0] == 1
        conn.close()


def test_proof_record_missing_file():
    """Fichier manquant : proof_recorded=False."""
    result = m3_proof_recorder(
        file_path="/chemin/inexistant.txt",
        action="test",
        entity_name="test",
        details="test",
        skill="test",
        citizen="test",
        dax_db_path="/tmp/nonexistent.db",
    )
    assert result.proof_recorded is False
    assert len(result.errors) > 0


def test_proof_record_no_dax_path():
    """Pas de chemin DAX : échec."""
    with tempfile.TemporaryDirectory() as tmp:
        target_file = Path(tmp) / "test.txt"
        target_file.write_text("test", encoding="utf-8")
        result = m3_proof_recorder(
            file_path=str(target_file),
            action="test",
            entity_name="test",
            details="test",
            skill="test",
            citizen="test",
        )
        assert result.proof_recorded is False


def test_proof_record_with_ragx():
    """Ingestion RAGX quand le chemin est fourni."""
    with tempfile.TemporaryDirectory() as tmp:
        target_file = Path(tmp) / "test_file.txt"
        target_file.write_text("contenu de test", encoding="utf-8")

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

        ragx_vault = Path(tmp) / "ragx_vault"

        result = m3_proof_recorder(
            file_path=str(target_file),
            action="test_action",
            entity_name="test_entity",
            details="test details",
            skill="test_skill",
            citizen="test_citizen",
            dax_db_path=str(dax_db),
            ragx_vault_path=str(ragx_vault),
        )

        assert result.proof_recorded is True
        assert result.ragx_ingested is True
        # Vérifier que le manifest a été créé
        manifests = list((ragx_vault / "sources").glob("proof_*.json"))
        assert len(manifests) >= 1


def test_hash_is_deterministic():
    """Même fichier produit le même hash."""
    with tempfile.TemporaryDirectory() as tmp:
        target_file = Path(tmp) / "test.txt"
        target_file.write_text("contenu stable", encoding="utf-8")

        dax_db = Path(tmp) / "skills_database.db"
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("CREATE TABLE proofs (action TEXT, entity_name TEXT, hash_sha256 TEXT, timestamp_utc TEXT, exit_code INTEGER, files_modified TEXT, details TEXT, targetId TEXT, skill TEXT, citizen TEXT, url_fragment TEXT)")
        cur.execute("CREATE TABLE wal_entries (entry_id TEXT, provider TEXT, hash TEXT, text TEXT, is_complete INTEGER, message_count INTEGER, timestamp_utc TEXT, url TEXT, created_utc TEXT)")
        conn.commit()
        conn.close()

        r1 = m3_proof_recorder(
            file_path=str(target_file), action="a", entity_name="e",
            details="d", skill="s", citizen="c", dax_db_path=str(dax_db),
        )
        r2 = m3_proof_recorder(
            file_path=str(target_file), action="a", entity_name="e",
            details="d", skill="s", citizen="c", dax_db_path=str(dax_db),
        )

        assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        target_file = Path(tmp) / "test_file.txt"
        target_file.write_text("test", encoding="utf-8")

        dax_db = Path(tmp) / "skills_database.db"
        conn = sqlite3.connect(str(dax_db))
        cur = conn.cursor()
        cur.execute("CREATE TABLE proofs (action TEXT, entity_name TEXT, hash_sha256 TEXT, timestamp_utc TEXT, exit_code INTEGER, files_modified TEXT, details TEXT, targetId TEXT, skill TEXT, citizen TEXT, url_fragment TEXT)")
        cur.execute("CREATE TABLE wal_entries (entry_id TEXT, provider TEXT, hash TEXT, text TEXT, is_complete INTEGER, message_count INTEGER, timestamp_utc TEXT, url TEXT, created_utc TEXT)")
        conn.commit()
        conn.close()

        input_json = json.dumps({
            "file_path": str(target_file),
            "action": "cli_test",
            "entity_name": "cli_entity",
            "details": "cli details",
            "skill": "cli_skill",
            "citizen": "cli_citizen",
            "dax_db_path": str(dax_db),
        })

        proc = subprocess.run(
            [sys.executable, "primitives/validation/m3_proof_recorder.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["proof_recorded"] is True
        assert output["dax_inserted"] is True
        assert output["hash_sha256"] != ""
