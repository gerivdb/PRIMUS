#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_synapse_engine
Catégorie : deduction
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Exécute un graphe de synapses M3 (condition d'entrée → action → preuve
  observable). Construit un DAG, détecte les cycles, vérifie la preuve
  observable de chaque synapse avant exécution, et écrit une trace WAL par
  exécution.

Contrat :
  - Input  : synapses (liste), gate_result (résultat M3 Session Gate)
  - Output : SynapseEngineResult {executed, cycles_detected, wal_traces,
                          overall_ok, timestamp_utc, hash_sha256}
  - Side effects: none (WAL traces are returned, not written to disk)
  - Dépendances: stdlib only
"""
from __future__ import annotations

import hashlib
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class SynapseEngineResult:
    executed: list[str] = field(default_factory=list)
    cycles_detected: list[list[str]] = field(default_factory=list)
    wal_traces: list[dict] = field(default_factory=list)
    overall_ok: bool = False
    timestamp_utc: str = ""
    hash_sha256: str = ""


def _topological_sort(
    nodes: list[str], edges: dict[str, list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Trie topologiquement les nœuds et détecte les cycles (algorithme de Kahn).

    Retourne (ordre_d_exécution, liste_des_cycles).
    """
    # Construire le graphe des dépendances entrantes
    in_degree: dict[str, int] = {n: 0 for n in nodes}
    adj: dict[str, list[str]] = {n: [] for n in nodes}

    for src, targets in edges.items():
        for tgt in targets:
            # src dépend de tgt => arête tgt -> src (tgt doit précéder src)
            if tgt in in_degree:
                in_degree[src] += 1
                adj[tgt].append(src)

    # File des nœuds sans dépendance entrante
    queue: deque[str] = deque([n for n in nodes if in_degree[n] == 0])
    order: list[str] = []

    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbor in adj[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    # Détecter les cycles : nœuds non visités font partie d'un cycle
    unvisited = [n for n in nodes if n not in order]
    cycles: list[list[str]] = []
    if unvisited:
        # Trouver les composantes fortement connectées simplifiées
        visited = set()
        for start in unvisited:
            if start in visited:
                continue
            cycle: list[str] = []
            current = start
            while current not in visited and current in unvisited:
                visited.add(current)
                cycle.append(current)
                # Suivre le premier voisin non visité
                next_nodes = [t for t in adj.get(current, []) if t in unvisited]
                if not next_nodes:
                    break
                current = next_nodes[0]
            if len(cycle) > 1:
                cycles.append(cycle)

    return order, cycles


def _verify_proof(synapse: dict) -> bool:
    """Vérifie qu'une synapse a une proof_ref observable sur disque."""
    proof_ref = synapse.get("proof_ref", "")
    if not proof_ref:
        return False
    from pathlib import Path
    return Path(proof_ref).exists()


def _build_wal_trace(
    synapse_id: str, status: str, timestamp_utc: str, details: str = ""
) -> dict:
    """Construit une entrée de trace WAL pour une exécution de synapse."""
    return {
        "synapse_id": synapse_id,
        "status": status,
        "timestamp_utc": timestamp_utc,
        "wal_reference": "0x243",
        "details": details,
    }


def m3_synapse_engine(
    synapses: list[dict] | None = None,
    gate_result: dict | None = None,
) -> SynapseEngineResult:
    """Exécute un graphe de synapses M3 avec détection de cycles et traces WAL."""
    result = SynapseEngineResult()
    result.timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    synapses = synapses or []
    gate_result = gate_result or {}

    # --- Vérifier le gate préalable (IM-8) ---
    if not gate_result.get("gate_passed", False):
        result.overall_ok = False
        result.hash_sha256 = hashlib.sha256(
            f"gate_rejected:{result.timestamp_utc}".encode("utf-8")
        ).hexdigest()
        return result

    # --- Construire le graphe ---
    nodes: list[str] = []
    edges: dict[str, list[str]] = {}
    syn_map: dict[str, dict] = {}

    for syn in synapses:
        syn_id = syn.get("id", "")
        if not syn_id:
            continue
        nodes.append(syn_id)
        syn_map[syn_id] = syn
        deps = syn.get("depends_on", syn.get("edges", []))
        edges[syn_id] = deps if isinstance(deps, list) else [deps] if deps else []

    # --- Tri topologique + détection de cycles ---
    order, cycles = _topological_sort(nodes, edges)
    result.cycles_detected = cycles

    if cycles:
        result.overall_ok = False
        result.hash_sha256 = hashlib.sha256(
            f"cycles_detected:{len(cycles)}:{result.timestamp_utc}".encode("utf-8")
        ).hexdigest()
        return result

    # --- Exécuter dans l'ordre topologique ---
    for syn_id in order:
        syn = syn_map[syn_id]

        # Vérifier la preuve observable avant exécution
        if not _verify_proof(syn):
            result.wal_traces.append(
                _build_wal_trace(syn_id, "PROOF_MISSING", result.timestamp_utc, "proof_ref introuvable")
            )
            result.overall_ok = False
            continue

        # Exécuter la synapse (enregistrement de l'exécution planifiée)
        result.executed.append(syn_id)
        result.wal_traces.append(
            _build_wal_trace(syn_id, "EXECUTED", result.timestamp_utc, "synapse exécutée avec succès")
        )

    result.overall_ok = len(result.executed) == len(nodes) and len(cycles) == 0

    # --- Preuve materielle ---
    payload = f"{result.overall_ok}:{len(result.executed)}:{result.timestamp_utc}"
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

    res = m3_synapse_engine(
        synapses=params.get("synapses", []),
        gate_result=params.get("gate_result", {}),
    )

    print(json.dumps({
        "executed": res.executed,
        "cycles_detected": res.cycles_detected,
        "wal_traces": res.wal_traces,
        "overall_ok": res.overall_ok,
        "timestamp_utc": res.timestamp_utc,
        "hash_sha256": res.hash_sha256,
    }, indent=2, ensure_ascii=False))
    sys.exit(0 if res.overall_ok else 1)
