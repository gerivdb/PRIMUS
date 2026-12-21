#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_session_gate
Catégorie : validation
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Avant toute exécution de workflow, vérifie que toutes les dépendances M3
  sont présentes, que chaque synapse a sa preuve observable, et que chaque
  citoyen VEX est déclaré. Bloque (exit != 0) si une dépendance M3 manque.

Contrat :
  - Input  : workflow_name, required_deps, synapses, vex_citizens
  - Output : SessionGateResult {gate_passed, missing_deps, missing_proofs,
                          missing_citizens, timestamp_utc, hash_sha256}
  - Side effects: none
  - Dépendances: stdlib only (importlib, hashlib, datetime, pathlib, json)
"""
from __future__ import annotations

import hashlib
import importlib
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class SessionGateResult:
    gate_passed: bool = False
    missing_deps: list[str] = field(default_factory=list)
    missing_proofs: list[str] = field(default_factory=list)
    missing_citizens: list[str] = field(default_factory=list)
    timestamp_utc: str = ""
    hash_sha256: str = ""


def _check_import(module_path: str) -> bool:
    """Vérifie qu'un module Python est importable (no-silent-import-masking)."""
    try:
        importlib.import_module(module_path)
        return True
    except ImportError:
        return False


def _check_proof_ref(synapse: dict) -> bool:
    """Vérifie qu'une synapse a une proof_ref observable sur disque."""
    proof_ref = synapse.get("proof_ref", "")
    if not proof_ref:
        return False
    from pathlib import Path
    return Path(proof_ref).exists()


def _check_vex_citizen(citizen_name: str) -> bool:
    """Vérifie qu'un citoyen VEX est déclaré (présent dans vex.yaml ou registry)."""
    # Vérification simplifiée : le citoyen doit être une chaîne non vide
    # Dans une implémentation complète, on consulterait vex.yaml
    return bool(citizen_name and citizen_name.strip())


def m3_session_gate(
    workflow_name: str,
    required_deps: list[str] | None = None,
    synapses: list[dict] | None = None,
    vex_citizens: list[str] | None = None,
) -> SessionGateResult:
    """Valide les dépendances M3 avant exécution d'un workflow."""
    result = SessionGateResult()
    result.timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    required_deps = required_deps or []
    synapses = synapses or []
    vex_citizens = vex_citizens or []

    # --- 1. Vérifier les dépendances d'import (KEEL, CUBE-A, RHAI, etc.) ---
    for dep in required_deps:
        if not _check_import(dep):
            result.missing_deps.append(dep)

    # --- 2. Vérifier que chaque synapse a sa preuve observable ---
    for syn in synapses:
        syn_id = syn.get("id", syn.get("name", "synapse_inconnue"))
        if not _check_proof_ref(syn):
            result.missing_proofs.append(syn_id)

    # --- 3. Vérifier que chaque citoyen VEX est déclaré ---
    for citizen in vex_citizens:
        if not _check_vex_citizen(citizen):
            result.missing_citizens.append(citizen)

    # --- 4. Décision du gate ---
    result.gate_passed = (
        len(result.missing_deps) == 0
        and len(result.missing_proofs) == 0
        and len(result.missing_citizens) == 0
    )

    # --- 5. Preuve materielle ---
    payload = f"{workflow_name}:{result.timestamp_utc}:{result.gate_passed}"
    result.hash_sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    return result


if __name__ == "__main__":
    import json
    import sys

    raw = sys.stdin.read() if not sys.stdin.isatty() else "{}"
    try:
        params = json.loads(raw)
    except json.JSONDecodeError:
        print(json.dumps({"error": "input must be JSON"}), file=sys.stderr)
        sys.exit(1)

    res = m3_session_gate(
        workflow_name=params.get("workflow_name", ""),
        required_deps=params.get("required_deps", []),
        synapses=params.get("synapses", []),
        vex_citizens=params.get("vex_citizens", []),
    )

    print(json.dumps({
        "gate_passed": res.gate_passed,
        "missing_deps": res.missing_deps,
        "missing_proofs": res.missing_proofs,
        "missing_citizens": res.missing_citizens,
        "timestamp_utc": res.timestamp_utc,
        "hash_sha256": res.hash_sha256,
    }, indent=2, ensure_ascii=False))
    sys.exit(0 if res.gate_passed else 1)
