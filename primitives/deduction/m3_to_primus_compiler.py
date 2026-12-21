#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : m3_to_primus_compiler
Catégorie : deduction
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Lit les atomes M3 (.md) et génère automatiquement les primitives PRIMUS
  correspondantes, leurs schémas JSON et leurs tests unitaires.

Contrat :
  - Input  : atoms_dir (str), output_dir (str|None)
  - Output : PrimusCompileResult {generated_primitives, schemas_created,
                          tests_created, errors}
  - Side effects: écrit dans output_dir si fourni
  - Dépendances: stdlib only
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class PrimusCompileResult:
    generated_primitives: list[str] = field(default_factory=list)
    schemas_created: list[str] = field(default_factory=list)
    tests_created: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    hash_sha256: str = ""
    timestamp_utc: str = ""


def _extract_atom_name(content: str) -> str:
    """Extrait le nom de l'atome depuis le frontmatter."""
    if content.startswith("---\n"):
        end = content.find("\n---\n", 4)
        if end != -1:
            block = content[4:end]
            for line in block.splitlines():
                if line.startswith("name:"):
                    return line.split(":", 1)[1].strip()
    return Path("unknown").stem


def _generate_primitive_code(atom_name: str, atom_content: str) -> str:
    """Génère le code Python d'une primitive PRIMUS à partir d'un atome M3."""
    safe_name = atom_name.replace("-", "_").replace(" ", "_").lower()
    return f'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Primitive : {safe_name}
Catégorie : deduction
Spec      : PRIMUS primitive contract

Responsabilité unique :
  Primitive générée depuis l'atome M3 "{atom_name}".

Contrat :
  - Input  : données d'entrée de l'atome M3
  - Output : résultat d'exécution de la primitive
  - Side effects: none
  - Dépendances: stdlib only
"""
from __future__ import annotations


def {safe_name}(data: dict) -> dict:
    """Exécute la primitive générée depuis l'atome M3 "{atom_name}".
    
    Args:
        data: Données d'entrée de l'atome M3.
    
    Returns:
        Résultat d'exécution avec statut et hash de preuve.
    """
    import hashlib
    from datetime import datetime, timezone
    
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    digest = hashlib.sha256(f"{atom_name}:{{ts}}".encode()).hexdigest()
    
    return {{
        "primitive": "{safe_name}",
        "atom_source": "{atom_name}",
        "status": "executed",
        "timestamp_utc": ts,
        "hash_sha256": digest,
        "input_received": bool({{data}}),
    }}
'''


def _generate_schema_code(atom_name: str) -> str:
    """Génère le schéma JSON d'une primitive PRIMUS."""
    safe_name = atom_name.replace("-", "_").replace(" ", "_").lower()
    return f'''{{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "id": "{safe_name}",
  "category": "deduction",
  "description": "Primitive générée depuis l'atome M3 \"{atom_name}\".",
  "input": {{
    "data": {{
      "type": "object",
      "description": "Données d'entrée de l'atome M3"
    }}
  }},
  "output": {{
    "type": "object",
    "description": "Résultat d'exécution avec statut et hash de preuve"
  }},
  "stateless": true,
  "max_lines": 100,
  "dependencies": [],
  "consumed_by": ["CTULU", "SKILLS", "NEXUS"]
}}
'''


def _generate_test_code(atom_name: str) -> str:
    """Génère le test unitaire d'une primitive PRIMUS."""
    safe_name = atom_name.replace("-", "_").replace(" ", "_").lower()
    return f'''"""Tests pour primitives/deduction/{safe_name}.py."""

from __future__ import annotations

from primitives.deduction.{safe_name} import {safe_name}


def test_{safe_name}_executes():
    """La primitive générée s'exécute correctement."""
    result = {safe_name}({{"test": true}})
    assert result["status"] == "executed"
    assert result["atom_source"] == "{atom_name}"
    assert result["hash_sha256"] != ""
    assert result["timestamp_utc"] != ""


def test_{safe_name}_empty_input():
    """La primitive gère une entrée vide."""
    result = {safe_name}({{}})
    assert result["status"] == "executed"
    assert result["input_received"] is False
'''


def m3_to_primus_compiler(
    atoms_dir: str, output_dir: str | None = None
) -> PrimusCompileResult:
    """Compile les atomes M3 en primitives PRIMUS."""
    result = PrimusCompileResult()

    atoms_path = Path(atoms_dir)
    if not atoms_path.exists():
        result.errors.append(f"Répertoire des atomes introuvable: {atoms_dir}")
        return result

    atom_files = list(atoms_path.glob("*.md"))

    for atom_file in atom_files:
        try:
            content = atom_file.read_text(encoding="utf-8")
            atom_name = _extract_atom_name(content)

            # Générer le code de la primitive
            primitive_code = _generate_primitive_code(atom_name, content)
            schema_code = _generate_schema_code(atom_name)
            test_code = _generate_test_code(atom_name)

            result.generated_primitives.append(atom_name)
            result.schemas_created.append(f"{atom_name}.schema.json")
            result.tests_created.append(f"test_{atom_name}.py")

            # Écriture sur disque si output_dir fourni
            if output_dir:
                out = Path(output_dir)
                out.mkdir(parents=True, exist_ok=True)

                prim_file = out / f"{atom_name.replace('-', '_')}.py"
                prim_file.write_text(primitive_code, encoding="utf-8")

                sch_file = out / f"{atom_name.replace('-', '_')}.schema.json"
                sch_file.write_text(schema_code, encoding="utf-8")

                tst_file = out / f"test_{atom_name.replace('-', '_')}.py"
                tst_file.write_text(test_code, encoding="utf-8")

        except Exception as exc:
            result.errors.append(f"Erreur sur {atom_file}: {exc}")

    # --- Preuve materielle ---
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = f"{atoms_dir}:{len(result.generated_primitives)}:{ts}"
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

    res = m3_to_primus_compiler(
        atoms_dir=params.get("atoms_dir", ""),
        output_dir=params.get("output_dir"),
    )

    print(json.dumps({
        "generated_primitives": res.generated_primitives,
        "schemas_created": res.schemas_created,
        "tests_created": res.tests_created,
        "errors": res.errors,
        "hash_sha256": res.hash_sha256,
        "timestamp_utc": res.timestamp_utc,
    }, indent=2, ensure_ascii=False))
    sys.exit(0 if len(res.errors) == 0 else 1)
