#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_efficiency_loop
Catégorie : detectors
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Mesure le temps d'exécution de chaque geste procédural, détecte quand une
  procédure devient obsolète ou inefficace, déclenche une régénération via le
  M3 Procedure Compiler, et enregistre les métriques d'efficacité dans DAX.

Contrat :
  - Input  : procedure_name, execution_time_ms, threshold_ms, execution_count,
             dax_db_path
  - Output : EfficiencyResult {is_inefficient, efficiency_score,
                          should_regenerate, metrics_recorded, errors}
  - Side effects: écrit dans DAX si dax_db_path fourni
  - Dépendances: stdlib only (sqlite3, datetime, json)
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class EfficiencyResult:
    is_inefficient: bool = False
    efficiency_score: float = 1.0
    should_regenerate: bool = False
    metrics_recorded: bool = False
    errors: list[str] = field(default_factory=list)


def _compute_efficiency_score(execution_time_ms: float, threshold_ms: float) -> float:
    """Calcule un score d'efficacité entre 0 et 1 (1 = très efficace)."""
    if threshold_ms <= 0:
        return 1.0
    ratio = execution_time_ms / threshold_ms
    return max(0.0, min(1.0, 1.0 - ratio))


def _insert_efficiency_metric(
    db_path: str, procedure_name: str, execution_time_ms: float,
    efficiency_score: float, is_inefficient: bool,
) -> None:
    """Insère une métrique d'efficacité dans DAX."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # Table d'efficacité (créée si nécessaire)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS efficiency_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            procedure_name TEXT,
            execution_time_ms REAL,
            efficiency_score REAL,
            is_inefficient INTEGER,
            timestamp_utc TEXT
        )
        """
    )

    cur.execute(
        """
        INSERT INTO efficiency_metrics (procedure_name, execution_time_ms, efficiency_score, is_inefficient, timestamp_utc)
        VALUES (?, ?, ?, ?, ?)
        """,
        (procedure_name, execution_time_ms, efficiency_score, 1 if is_inefficient else 0, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
    )

    conn.commit()
    conn.close()


def m3_efficiency_loop(
    procedure_name: str,
    execution_time_ms: float,
    threshold_ms: float = 1000.0,
    execution_count: int = 1,
    dax_db_path: str | None = None,
) -> EfficiencyResult:
    """Évalue l'efficacité d'une procédure et décide de la régénération."""
    result = EfficiencyResult()

    # --- Calcul du score d'efficacité ---
    result.efficiency_score = _compute_efficiency_score(execution_time_ms, threshold_ms)

    # --- Déterminer si la procédure est inefficace ---
    result.is_inefficient = execution_time_ms > threshold_ms

    # --- Décider de la régénération ---
    # Régénérer si inefficace ET exécuté assez souvent pour justifier l'investissement
    result.should_regenerate = result.is_inefficient and execution_count >= 3

    # --- Enregistrer dans DAX ---
    if dax_db_path:
        try:
            _insert_efficiency_metric(
                db_path=dax_db_path,
                procedure_name=procedure_name,
                execution_time_ms=execution_time_ms,
                efficiency_score=result.efficiency_score,
                is_inefficient=result.is_inefficient,
            )
            result.metrics_recorded = True
        except Exception as exc:
            result.errors.append(f"Échec DAX: {exc}")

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

    res = m3_efficiency_loop(
        procedure_name=params.get("procedure_name", ""),
        execution_time_ms=params.get("execution_time_ms", 0),
        threshold_ms=params.get("threshold_ms", 1000.0),
        execution_count=params.get("execution_count", 1),
        dax_db_path=params.get("dax_db_path"),
    )

    print(json.dumps({
        "is_inefficient": res.is_inefficient,
        "efficiency_score": res.efficiency_score,
        "should_regenerate": res.should_regenerate,
        "metrics_recorded": res.metrics_recorded,
        "errors": res.errors,
    }, indent=2, ensure_ascii=False))
    sys.exit(0)
