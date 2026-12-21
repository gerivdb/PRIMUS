#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_proof_recorder
Catégorie : validation
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Enregistre automatiquement une preuve matérielle (hash SHA-256 + timestamp
  UTC) dans DAX proofs/wal_entries et distille dans le vault RAGX. Échoue
  (fail hard) si l'enregistrement DAX échoue.

Contrat :
  - Input  : file_path, action, entity_name, details, skill, citizen,
             dax_db_path, ragx_vault_path
  - Output : ProofRecordResult {proof_recorded, hash_sha256, timestamp_utc,
                          dax_inserted, ragx_ingested, proof_id, errors}
  - Side effects: écrit dans DAX SQLite et RAGX vault
  - Dépendances: stdlib only (sqlite3, hashlib, datetime, json, pathlib)
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class ProofRecordResult:
    proof_recorded: bool = False
    hash_sha256: str = ""
    timestamp_utc: str = ""
    dax_inserted: bool = False
    ragx_ingested: bool = False
    proof_id: str = ""
    errors: list[str] = field(default_factory=list)


def _compute_file_hash(file_path: str) -> str:
    """Calcule le hash SHA-256 d'un fichier."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _insert_dax_proof(
    db_path: str, action: str, entity_name: str, hash_sha256: str,
    timestamp_utc: str, files_modified: str, details: str, skill: str, citizen: str,
) -> str:
    """Insère une preuve dans DAX (tables proofs + wal_entries). Retourne proof_id."""
    proof_id = f"proof_{hash_sha256[:16]}"

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute(
        """
        INSERT INTO proofs (action, entity_name, hash_sha256, timestamp_utc, exit_code, files_modified, details, targetId, skill, citizen, url_fragment)
        VALUES (?, ?, ?, ?, 0, ?, ?, NULL, ?, ?, NULL)
        """,
        (action, entity_name, hash_sha256, timestamp_utc, files_modified, details, skill, citizen),
    )

    cur.execute(
        """
        INSERT INTO wal_entries (entry_id, provider, hash, text, is_complete, message_count, timestamp_utc, url, created_utc)
        VALUES (?, ?, ?, ?, 1, 1, ?, NULL, ?)
        """,
        (proof_id, skill, hash_sha256, details, timestamp_utc, timestamp_utc),
    )

    conn.commit()
    conn.close()
    return proof_id


def _ingest_ragx(ragx_path: str, manifest_name: str, content: str) -> bool:
    """Distille une preuve dans le vault RAGX (écrit un fichier manifest JSON)."""
    vault = Path(ragx_path) / "sources"
    vault.mkdir(parents=True, exist_ok=True)
    manifest_path = vault / f"{manifest_name}.json"
    manifest = {
        "manifest_name": manifest_name,
        "content": content,
        "ingested_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return True


def m3_proof_recorder(
    file_path: str,
    action: str,
    entity_name: str,
    details: str,
    skill: str,
    citizen: str,
    dax_db_path: str | None = None,
    ragx_vault_path: str | None = None,
) -> ProofRecordResult:
    """Enregistre une preuve matérielle dans DAX et RAGX."""
    result = ProofRecordResult()
    result.timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # --- Vérifier que le fichier existe ---
    fp = Path(file_path)
    if not fp.exists():
        result.errors.append(f"Fichier introuvable: {file_path}")
        return result

    # --- Calculer le hash SHA-256 ---
    result.hash_sha256 = _compute_file_hash(str(fp))
    result.proof_id = f"proof_{result.hash_sha256[:16]}"

    # --- Insérer dans DAX ---
    if dax_db_path:
        try:
            _insert_dax_proof(
                dax_db_path, action, entity_name, result.hash_sha256,
                result.timestamp_utc, str(fp), details, skill, citizen,
            )
            result.dax_inserted = True
        except Exception as exc:
            result.errors.append(f"Échec DAX: {exc}")
            # Fail hard sur DAX
            result.proof_recorded = False
            return result
    else:
        result.errors.append("dax_db_path requis pour l'enregistrement DAX")
        result.proof_recorded = False
        return result

    # --- Ingestion RAGX ---
    if ragx_vault_path:
        try:
            manifest_name = f"proof_{result.proof_id}"
            content = json.dumps({
                "action": action,
                "entity_name": entity_name,
                "hash_sha256": result.hash_sha256,
                "timestamp_utc": result.timestamp_utc,
                "details": details,
                "skill": skill,
                "citizen": citizen,
            }, indent=2, ensure_ascii=False)
            _ingest_ragx(ragx_vault_path, manifest_name, content)
            result.ragx_ingested = True
        except Exception as exc:
            result.errors.append(f"Échec RAGX (non bloquant): {exc}")

    result.proof_recorded = True
    return result


if __name__ == "__main__":
    import sys

    raw = sys.stdin.read() if not sys.stdin.isatty() else "{}"
    try:
        params = json.loads(raw)
    except json.JSONDecodeError:
        print(json.dumps({"error": "input must be JSON"}), file=sys.stderr)
        sys.exit(1)

    res = m3_proof_recorder(
        file_path=params.get("file_path", ""),
        action=params.get("action", ""),
        entity_name=params.get("entity_name", ""),
        details=params.get("details", ""),
        skill=params.get("skill", ""),
        citizen=params.get("citizen", ""),
        dax_db_path=params.get("dax_db_path"),
        ragx_vault_path=params.get("ragx_vault_path"),
    )

    print(json.dumps({
        "proof_recorded": res.proof_recorded,
        "hash_sha256": res.hash_sha256,
        "timestamp_utc": res.timestamp_utc,
        "dax_inserted": res.dax_inserted,
        "ragx_ingested": res.ragx_ingested,
        "proof_id": res.proof_id,
        "errors": res.errors,
    }, indent=2, ensure_ascii=False))
    sys.exit(0 if res.proof_recorded else 1)
