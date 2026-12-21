"""Tests pour primitives/validation/m3_session_gate.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.validation.m3_session_gate import m3_session_gate


def test_gate_all_deps_present():
    """Gate passe quand toutes les dépendances sont présentes."""
    result = m3_session_gate(
        workflow_name="test_workflow",
        required_deps=["hashlib", "json", "pathlib"],
        synapses=[{"id": "s1", "proof_ref": str(Path(__file__))}],
        vex_citizens=["citizen_a"],
    )

    assert result.gate_passed is True
    assert result.missing_deps == []
    assert result.missing_proofs == []
    assert result.missing_citizens == []
    assert result.hash_sha256 != ""
    assert result.timestamp_utc != ""


def test_gate_missing_dep():
    """Gate échoue quand une dépendance d'import manque."""
    result = m3_session_gate(
        workflow_name="test_workflow",
        required_deps=["hashlib", "nonexistent_module_xyz"],
    )

    assert result.gate_passed is False
    assert "nonexistent_module_xyz" in result.missing_deps


def test_gate_missing_proof():
    """Gate échoue quand une synapse n'a pas de proof_ref observable."""
    result = m3_session_gate(
        workflow_name="test_workflow",
        synapses=[{"id": "s1", "proof_ref": "/chemin/inexistant/proof.json"}],
    )

    assert result.gate_passed is False
    assert "s1" in result.missing_proofs


def test_gate_missing_citizen():
    """Gate échoue quand un citoyen VEX n'est pas déclaré."""
    result = m3_session_gate(
        workflow_name="test_workflow",
        vex_citizens=[""],
    )

    assert result.gate_passed is False
    assert "" in result.missing_citizens


def test_gate_empty_is_valid():
    """Gate vide (aucune dépendance) est valide."""
    result = m3_session_gate(workflow_name="empty_workflow")

    assert result.gate_passed is True
    assert result.missing_deps == []
    assert result.missing_proofs == []
    assert result.missing_citizens == []


def test_hash_is_deterministic():
    """Même input produit le même hash."""
    r1 = m3_session_gate(
        workflow_name="wf",
        required_deps=["hashlib"],
        synapses=[{"id": "s1", "proof_ref": str(Path(__file__))}],
        vex_citizens=["c1"],
    )
    r2 = m3_session_gate(
        workflow_name="wf",
        required_deps=["hashlib"],
        synapses=[{"id": "s1", "proof_ref": str(Path(__file__))}],
        vex_citizens=["c1"],
    )

    assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        proof_file = Path(tmp) / "proof.json"
        proof_file.write_text('{"ok": true}', encoding="utf-8")

        input_json = json.dumps({
            "workflow_name": "cli_test",
            "required_deps": ["hashlib", "json"],
            "synapses": [{"id": "s1", "proof_ref": str(proof_file)}],
            "vex_citizens": ["citizen_a"],
        })

        proc = subprocess.run(
            [sys.executable, "primitives/validation/m3_session_gate.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["gate_passed"] is True
        assert output["hash_sha256"] != ""
        assert output["timestamp_utc"] != ""
