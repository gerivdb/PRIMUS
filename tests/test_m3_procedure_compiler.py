"""Tests pour primitives/deduction/m3_procedure_compiler.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.deduction.m3_procedure_compiler import m3_procedure_compiler


SAMPLE_ATOM = """---
type: ATOM
name: m3-test-atom
version: "1.0.0"
status: active
intent_hash: 0xTEST_ATOM_20261221
shard_id: "G"
turn_counter: "1"
timestamp: "2026-12-21T22:00:00Z"
wal_reference: "0x243"
stratum: "L4-TOOLS"
domain: "engineering-class"
invariants:
  friction: 0.0
  entropy: 0.0
---

# Atome M3 de test

## Definition

Atome M3 minimal pour tester le compilateur de procedure.
"""


def test_compile_valid_atom():
    """Compilation d'un atome M3 valide produit une procedure valide."""
    with tempfile.TemporaryDirectory() as tmp:
        atom_path = Path(tmp) / "test_atom.md"
        atom_path.write_text(SAMPLE_ATOM, encoding="utf-8")

        result = m3_procedure_compiler(str(atom_path))

        assert result.valid is True
        assert result.hash_sha256 != ""
        assert result.timestamp_utc != ""
        assert result.procedure_code != ""
        assert result.errors == []
        assert "m3-test-atom" in result.procedure_code
        assert "0xTEST_ATOM_20261221" in result.procedure_code
        assert "CREATE_NO_WINDOW" in result.procedure_code
        assert "sha256" in result.procedure_code


def test_compile_nonexistent_atom():
    """Atome inexistant retourne valid=False avec erreur."""
    result = m3_procedure_compiler("/chemin/inexistant.md")
    assert result.valid is False
    assert len(result.errors) > 0
    assert "introuvable" in result.errors[0]


def test_compile_wrong_extension():
    """Fichier non .md retourne valid=False."""
    with tempfile.TemporaryDirectory() as tmp:
        wrong_path = Path(tmp) / "test.txt"
        wrong_path.write_text("not an atom", encoding="utf-8")
        result = m3_procedure_compiler(str(wrong_path))
        assert result.valid is False
        assert ".md" in result.errors[0]


def test_compile_writes_to_disk():
    """output_path ecrit le fichier sur disque."""
    with tempfile.TemporaryDirectory() as tmp:
        atom_path = Path(tmp) / "test_atom.md"
        atom_path.write_text(SAMPLE_ATOM, encoding="utf-8")
        output_path = Path(tmp) / "generated_procedure.py"

        result = m3_procedure_compiler(str(atom_path), str(output_path))

        assert result.valid is True
        assert output_path.exists()
        written = output_path.read_text(encoding="utf-8")
        assert written == result.procedure_code


def test_hash_is_deterministic():
    """Meme atome produit le meme hash."""
    with tempfile.TemporaryDirectory() as tmp:
        atom_path = Path(tmp) / "test_atom.md"
        atom_path.write_text(SAMPLE_ATOM, encoding="utf-8")

        r1 = m3_procedure_compiler(str(atom_path))
        r2 = m3_procedure_compiler(str(atom_path))

        assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        atom_path = Path(tmp) / "test_atom.md"
        atom_path.write_text(SAMPLE_ATOM, encoding="utf-8")
        input_json = json.dumps({"atom_path": str(atom_path)})

        proc = subprocess.run(
            [sys.executable, "primitives/deduction/m3_procedure_compiler.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["valid"] is True
        assert output["hash_sha256"] != ""
        assert output["timestamp_utc"] != ""
