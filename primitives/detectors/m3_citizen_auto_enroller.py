#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_citizen_auto_enroller
Catégorie : detectors
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Scanne un répertoire de skills M3 pour générer automatiquement des
  déclarations de citoyens VEX (vex.yaml) avec auto_start, restart_policy,
  max_restarts, health_check, lock_file, log_file.

Contrat :
  - Input  : skills_dir (str), vex_path (str|None)
  - Output : CitizenEnrollerResult {citizens, vex_entries, created_count, errors}
  - Side effects: none (écrit sur disque si output_path fourni)
  - Dépendances: stdlib only (pathlib, hashlib, datetime, json, re)
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class CitizenEnrollerResult:
    citizens: list[dict] = field(default_factory=list)
    vex_entries: list[dict] = field(default_factory=list)
    created_count: int = 0
    errors: list[str] = field(default_factory=list)


def _extract_frontmatter(content: str) -> dict[str, str]:
    """Extrait le frontmatter YAML d'un fichier SKILL.md."""
    result: dict[str, str] = {}
    if not content.startswith("---\n"):
        return result
    end = content.find("\n---\n", 4)
    if end == -1:
        return result
    block = content[4:end]
    for line in block.splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            result[key.strip()] = val.strip().strip('"').strip("'")
    return result


def _generate_vex_entry(skill_name: str, frontmatter: dict[str, str]) -> dict:
    """Génère une entrée vex.yaml pour un skill M3."""
    return {
        "name": skill_name,
        "type": "citizen",
        "command": f"python {skill_name}.py",
        "working_dir": str(Path(".").resolve()),
        "auto_start": False,
        "restart_policy": "on-failure",
        "max_restarts": 3,
        "health_check": f"{skill_name}_health_check",
        "lock_file": f".kilo/locks/{skill_name}.lock",
        "log_file": f".kilo/logs/{skill_name}.log",
        "intent_hash": frontmatter.get("intent_hash", ""),
        "stratum": frontmatter.get("stratum", "L4-TOOLS"),
    }


def m3_citizen_auto_enroller(
    skills_dir: str, vex_path: str | None = None
) -> CitizenEnrollerResult:
    """Scanne un répertoire de skills et génère des entrées VEX citizen."""
    result = CitizenEnrollerResult()

    skills_path = Path(skills_dir)
    if not skills_path.exists():
        result.errors.append(f"Répertoire des skills introuvable: {skills_dir}")
        return result

    # --- Scanner les SKILL.md ---
    skill_files = list(skills_path.rglob("SKILL.md"))

    for skill_file in skill_files:
        try:
            content = skill_file.read_text(encoding="utf-8")
            frontmatter = _extract_frontmatter(content)
            skill_name = frontmatter.get("name", skill_file.parent.name)

            citizen = {
                "name": skill_name,
                "type": "citizen",
                "skill_file": str(skill_file),
                "stratum": frontmatter.get("stratum", "L4-TOOLS"),
                "intent_hash": frontmatter.get("intent_hash", ""),
                "version": frontmatter.get("version", "1.0.0"),
            }
            result.citizens.append(citizen)

            vex_entry = _generate_vex_entry(skill_name, frontmatter)
            result.vex_entries.append(vex_entry)
            result.created_count += 1

        except Exception as exc:
            result.errors.append(f"Erreur sur {skill_file}: {exc}")

    # --- Écriture optionnelle dans vex.yaml ---
    if vex_path:
        vex = Path(vex_path)
        vex.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = []
        lines.append("# VEX - Citizens déclarés automatiquement par m3_citizen_auto_enroller")
        lines.append(f"# Généré le: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
        lines.append("")
        for entry in result.vex_entries:
            lines.append(f"- name: {entry['name']}")
            lines.append(f"  type: {entry['type']}")
            lines.append(f"  command: {entry['command']}")
            lines.append(f"  working_dir: {entry['working_dir']}")
            lines.append(f"  auto_start: {entry['auto_start']}")
            lines.append(f"  restart_policy: {entry['restart_policy']}")
            lines.append(f"  max_restarts: {entry['max_restarts']}")
            lines.append(f"  health_check: {entry['health_check']}")
            lines.append(f"  lock_file: {entry['lock_file']}")
            lines.append(f"  log_file: {entry['log_file']}")
            lines.append(f"  intent_hash: {entry['intent_hash']}")
            lines.append(f"  stratum: {entry['stratum']}")
            lines.append("")
        vex.write_text("\n".join(lines), encoding="utf-8")
        result.errors.append(f"vex.yaml écrit: {vex_path}")

    # --- Preuve materielle ---
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = f"{skills_dir}:{result.created_count}:{ts}"
    result.hash_sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    result.timestamp_utc = ts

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

    res = m3_citizen_auto_enroller(
        skills_dir=params.get("skills_dir", ""),
        vex_path=params.get("vex_path"),
    )

    print(json.dumps({
        "citizens": res.citizens,
        "vex_entries": res.vex_entries,
        "created_count": res.created_count,
        "errors": res.errors,
        "hash_sha256": res.hash_sha256,
        "timestamp_utc": res.timestamp_utc,
    }, indent=2, ensure_ascii=False))
    sys.exit(0 if len(res.errors) == 0 else 1)
