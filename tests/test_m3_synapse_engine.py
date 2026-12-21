"""Tests pour primitives/deduction/m3_synapse_engine.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.deduction.m3_synapse_engine import m3_synapse_engine


def make_synapse(syn_id: str, proof_file: Path | None = None, deps: list[str] | None = None) -> dict:
    """Crée une synapse de test."""
    s = {"id": syn_id}
    if proof_file is not None:
        s["proof_ref"] = str(proof_file)
    if deps is not None:
        s["depends_on"] = deps
    return s


def test_engine_linear_graph():
    """Graphe linéaire sans cycle : toutes les synapses exécutées."""
    with tempfile.TemporaryDirectory() as tmp:
        proof = Path(tmp) / "proof.json"
        proof.write_text('{"ok": true}', encoding="utf-8")

        synapses = [
            make_synapse("s1", proof),
            make_synapse("s2", proof, ["s1"]),
            make_synapse("s3", proof, ["s2"]),
        ]
        gate_result = {"gate_passed": True}

        result = m3_synapse_engine(synapses=synapses, gate_result=gate_result)

        assert result.overall_ok is True
        assert result.executed == ["s1", "s2", "s3"]
        assert result.cycles_detected == []
        assert len(result.wal_traces) == 3
        assert all(t["status"] == "EXECUTED" for t in result.wal_traces)
        assert result.hash_sha256 != ""


def test_engine_cycle_detected():
    """Cycle détecté : pas d'exécution, overall_ok=False."""
    synapses = [
        make_synapse("s1", None, ["s2"]),
        make_synapse("s2", None, ["s1"]),
    ]
    gate_result = {"gate_passed": True}

    result = m3_synapse_engine(synapses=synapses, gate_result=gate_result)

    assert result.overall_ok is False
    assert len(result.cycles_detected) > 0
    assert result.executed == []


def test_engine_gate_rejected():
    """Gate rejeté : pas d'exécution, overall_ok=False."""
    synapses = [make_synapse("s1")]
    gate_result = {"gate_passed": False}

    result = m3_synapse_engine(synapses=synapses, gate_result=gate_result)

    assert result.overall_ok is False
    assert result.executed == []


def test_engine_missing_proof():
    """Synapse sans proof_ref : non exécutée, overall_ok=False."""
    with tempfile.TemporaryDirectory() as tmp:
        proof = Path(tmp) / "proof.json"
        proof.write_text('{"ok": true}', encoding="utf-8")

        synapses = [
            make_synapse("s1", proof),
            make_synapse("s2"),  # pas de proof_ref
        ]
        gate_result = {"gate_passed": True}

        result = m3_synapse_engine(synapses=synapses, gate_result=gate_result)

        assert result.overall_ok is False
        assert "s1" in result.executed
        assert "s2" not in result.executed


def test_engine_empty():
    """Graphe vide : overall_ok=True."""
    result = m3_synapse_engine(synapses=[], gate_result={"gate_passed": True})

    assert result.overall_ok is True
    assert result.executed == []


def test_hash_deterministic():
    """Même input produit le même hash."""
    synapses = [make_synapse("s1")]
    gate_result = {"gate_passed": True}

    r1 = m3_synapse_engine(synapses=synapses, gate_result=gate_result)
    r2 = m3_synapse_engine(synapses=synapses, gate_result=gate_result)

    assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        proof = Path(tmp) / "proof.json"
        proof.write_text('{"ok": true}', encoding="utf-8")

        input_json = json.dumps({
            "synapses": [{"id": "s1", "proof_ref": str(proof)}],
            "gate_result": {"gate_passed": True},
        })

        proc = subprocess.run(
            [sys.executable, "primitives/deduction/m3_synapse_engine.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["overall_ok"] is True
        assert output["executed"] == ["s1"]
        assert output["hash_sha256"] != ""
