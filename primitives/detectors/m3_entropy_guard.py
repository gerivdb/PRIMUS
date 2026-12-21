#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_entropy_guard
Catégorie : detectors
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Compare l'implémentation actuelle d'une procédure avec sa spécification M3,
  détecte les écarts (dérive d'entropie procédurale), déclenche une alerte ou
  une régénération automatique, et enregistre l'entropie procédurale dans DAX.

Contrat :
  - Input  : procedure_path, m3_spec_path, dax_db_path
  - Output : EntropyResult {drift_detected, entropy_score, differences,
                          should_regenerate, errors}
  - Side effects: écrit dans DAX si dax_db_path fourni
  - Dépendances: stdlib only
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class EntropyResult:
    drift_detected: bool = False
    entropy_score: float = 0.0
    differences: list[str] = field(default_factory=list)
    should_regenerate: bool = False
    errors: list[str] = field(default_factory=list)


def _extract_spec_props(content: str) -> dict[str, str]:
    """Extrait les propriétés clés depuis le frontmatter d'un spec M3."""
    props: dict[str, str] = {}
    if not content.startswith("---\n"):
        return props
    end = content.find("\n---\n", 4)
    if end == -1:
        return props
    block = content[4:end]
    for line in block.splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            props[key.strip()] = val.strip().strip('"').strip("'")
    return props


def _check_procedure_content(proc_content: str, spec_props: dict[str, str]) -> list[str]:
    """Vérifie que les propriétés du spec sont présentes dans la procédure."""
    differences: list[str] = []

    intent_hash = spec_props.get("intent_hash", "")
    if intent_hash and intent_hash not in proc_content:
        differences.append(f"intent_hash manquant dans la procédure: {intent_hash}")

    version = spec_props.get("version", "")
    if version and version not in proc_content:
        differences.append(f"version non cohérente dans la procédure: {version}")

    stratum = spec_props.get("stratum", "")
    if stratum and stratum not in proc_content:
        differences.append(f"stratum non cohérent dans la procédure: {stratum}")

    # Vérifier les règles KiloCode clés
    if "CREATE_NO_WINDOW" not in proc_content and "win32" in proc_content.lower():
        differences.append("CREATE_NO_WINDOW manquant (win32-hidden-window-enforcement)")

    if "sys.exit" not in proc_content and "import sys" in proc_content:
        differences.append("Absence de gestion de code de sortie (no-silent-import-masking)")

    return differences


def _insert_entropy_metric(
    db_path: str, procedure_name: str, entropy_score: float,
    drift_detected: bool, differences: list[str],
) -> None:
    """Insère une métrique d'entropie dans DAX."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS entropy_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            procedure_name TEXT,
            entropy_score REAL,
            drift_detected INTEGER,
            differences TEXT,
            timestamp_utc TEXT
        )
        """
    )

    cur.execute(
        """
        INSERT INTO entropy_metrics (procedure_name, entropy_score, drift_detected, differences, timestamp_utc)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            procedure_name,
            entropy_score,
            1 if drift_detected else 0,
            ";".join(differences),
            datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        ),
    )

    conn.commit()
    conn.close()


def m3_entropy_guard(
    procedure_path: str,
    m3_spec_path: str,
    dax_db_path: str | None = None,
) -> EntropyResult:
    """Compare une procédure avec sa spec M3 et détecte la dérive d'entropie."""
    result = EntropyResult()

    proc_path = Path(procedure_path)
    spec_path = Path(m3_spec_path)

    if not proc_path.exists():
        result.errors.append(f"Procédure introuvable: {procedure_path}")
        return result
    if not spec_path.exists():
        result.errors.append(f"Spec M3 introuvable: {m3_spec_path}")
        return result

    proc_content = proc_path.read_text(encoding="utf-8")
    spec_content = spec_path.read_text(encoding="utf-8")

    spec_props = _extract_spec_props(spec_content)
    result.differences = _check_procedure_content(proc_content, spec_props)

    # Calcul du score d'entropie (0 = pas de dérive, 1 = dérive maximale)
    num_checks = max(len(spec_props) + 2, 1)  # +2 pour les règles KiloCode
    result.entropy_score = len(result.differences) / num_checks
    result.entropy_score = min(result.entropy_score, 1.0)

    result.drift_detected = len(result.differences) > 0
    result.should_regenerate = result.drift_detected and result.entropy_score > 0.3

    # Enregistrement dans DAX
    if dax_db_path:
        try:
            _insert_entropy_metric(
                db_path=dax_db_path,
                procedure_name=proc_path.name,
                entropy_score=result.entropy_score,
                drift_detected=result.drift_detected,
                differences=result.differences,
            )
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

    res = m3_entropy_guard(
        procedure_path=params.get("procedure_path", ""),
        m3_spec_path=params.get("m3_spec_path", ""),
        dax_db_path=params.get("dax_db_path"),
    )

    print(json.dumps({
        "drift_detected": res.drift_detected,
        "entropy_score": res.entropy_score,
        "differences": res.differences,
        "should_regenerate": res.should_regenerate,
        "errors": res.errors,
    }, indent=2, ensure_ascii=False))
    sys.exit(0)
