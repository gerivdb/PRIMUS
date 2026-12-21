"""Tests pour primitives/deduction/m3_to_primus_compiler.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.deduction.m3_to_primus_compiler import m3_to_primus_compiler


SAMPLE_ATOM = """---
type: ATOM
name: m3-test-atom-6
version: "1.0.0"
status: active
intent_hash: 0xTEST_ATOM_6_20261221
shard_id: "G"
turn_counter: "1"
timestamp: "2026-12-21T22:00:00Z"
wal_reference: "0x243"
stratum: "L4-TOOLS"
domain: "engineering-class"
---

# Atome M3 de test pour IM-6

## Definition

Atome M3 pour tester le compilateur M3 vers PRIMUS.
"""


def test_compiler_generates_primitive():
    """Génère une primitive, un schéma et un test à partir d'un atome."""
    with tempfile.TemporaryDirectory() as tmp:
        atoms_dir = Path(tmp) / "atoms"
        atoms_dir.mkdir()
        (atoms_dir / "test-atom.md").write_text(SAMPLE_ATOM, encoding="utf-8")
        output_dir = Path(tmp) / "output"

        result = m3_to_primus_compiler(str(atoms_dir), str(output_dir))

        assert len(result.generated_primitives) == 1
        assert "m3-test-atom-6" in result.generated_primitives
        assert len(result.schemas_created) == 1
        assert len(result.tests_created) == 1
        assert len(result.errors) == 0

        # Vérifier que les fichiers ont été écrits
        assert (output_dir / "m3_test_atom_6.py").exists()
        assert (output_dir / "m3_test_atom_6.schema.json").exists()
        assert (output_dir / "test_m3_test_atom_6.py").exists()


def test_compiler_no_output_dir():
    """Sans output_dir, génère en mémoire seulement."""
    with tempfile.TemporaryDirectory() as tmp:
        atoms_dir = Path(tmp) / "atoms"
        atoms_dir.mkdir()
        (atoms_dir / "test-atom.md").write_text(SAMPLE_ATOM, encoding="utf-8")

        result = m3_to_primus_compiler(str(atoms_dir))

        assert len(result.generated_primitives) == 1
        assert result.hash_sha256 != ""
        assert result.timestamp_utc != ""


def test_compiler_empty_dir():
    """Répertoire vide : aucun primitive générée."""
    with tempfile.TemporaryDirectory() as tmp:
        result = m3_to_primus_compiler(str(tmp))

        assert result.generated_primitives == []
        assert result.errors == []


def test_compiler_nonexistent_dir():
    """Répertoire inexistant : erreur."""
    result = m3_to_primus_compiler("/chemin/inexistant")
    assert len(result.errors) > 0
    assert len(result.generated_primitives) == 0


def test_hash_deterministic():
    """Même input produit le même hash."""
    with tempfile.TemporaryDirectory() as tmp:
        atoms_dir = Path(tmp) / "atoms"
        atoms_dir.mkdir()
        (atoms_dir / "test-atom.md").write_text(SAMPLE_ATOM, encoding="utf-8")

        r1 = m3_to_primus_compiler(str(atoms_dir))
        r2 = m3_to_primus_compiler(str(atoms_dir))

        assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        atoms_dir = Path(tmp) / "atoms"
        atoms_dir.mkdir()
        (atoms_dir / "test-atom.md").write_text(SAMPLE_ATOM, encoding="utf-8")

        input_json = json.dumps({"atoms_dir": str(atoms_dir)})

        proc = subprocess.run(
            [sys.executable, "primitives/deduction/m3_to_primus_compiler.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert len(output["generated_primitives"]) == 1
        assert output["hash_sha256"] != ""
