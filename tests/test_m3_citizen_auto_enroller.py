"""Tests pour primitives/detectors/m3_citizen_auto_enroller.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from primitives.detectors.m3_citizen_auto_enroller import m3_citizen_auto_enroller


SAMPLE_SKILL = """---
name: test-skill-alpha
version: "1.0.0"
intent_hash: "0xTEST_SKILL_ALPHA_20261221"
strate: "L4-TOOLS"
shard_id: "G"
---

# Test Skill Alpha

Skill de test pour l'auto-enrôlement VEX.
"""


def test_enroller_scans_skills():
    """Détecte les SKILL.md et génère des entrées VEX."""
    with tempfile.TemporaryDirectory() as tmp:
        skills_dir = Path(tmp) / "skills"
        skill_dir = skills_dir / "test-skill-alpha"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(SAMPLE_SKILL, encoding="utf-8")

        result = m3_citizen_auto_enroller(str(skills_dir))

        assert result.created_count == 1
        assert len(result.citizens) == 1
        assert result.citizens[0]["name"] == "test-skill-alpha"
        assert result.citizens[0]["intent_hash"] == "0xTEST_SKILL_ALPHA_20261221"
        assert len(result.vex_entries) == 1
        assert result.vex_entries[0]["name"] == "test-skill-alpha"
        assert result.vex_entries[0]["auto_start"] is False
        assert result.vex_entries[0]["restart_policy"] == "on-failure"
        assert result.errors == []


def test_enroller_empty_dir():
    """Répertoire sans skills : created_count=0."""
    with tempfile.TemporaryDirectory() as tmp:
        result = m3_citizen_auto_enroller(str(tmp))

        assert result.created_count == 0
        assert result.citizens == []
        assert result.vex_entries == []


def test_enroller_nonexistent_dir():
    """Répertoire inexistant : erreur."""
    result = m3_citizen_auto_enroller("/chemin/inexistant")
    assert result.created_count == 0
    assert len(result.errors) > 0


def test_enroller_writes_vex():
    """Écrit le fichier vex.yaml quand output_path est fourni."""
    with tempfile.TemporaryDirectory() as tmp:
        skills_dir = Path(tmp) / "skills"
        skill_dir = skills_dir / "test-skill"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(SAMPLE_SKILL, encoding="utf-8")
        vex_path = Path(tmp) / "vex.yaml"

        result = m3_citizen_auto_enroller(str(skills_dir), str(vex_path))

        assert vex_path.exists()
        content = vex_path.read_text(encoding="utf-8")
        assert "test-skill" in content
        assert "0xTEST_SKILL_ALPHA_20261221" in content
        assert "on-failure" in content


def test_hash_deterministic():
    """Même input produit le même hash."""
    with tempfile.TemporaryDirectory() as tmp:
        skills_dir = Path(tmp) / "skills"
        skill_dir = skills_dir / "test-skill"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(SAMPLE_SKILL, encoding="utf-8")

        r1 = m3_citizen_auto_enroller(str(skills_dir))
        r2 = m3_citizen_auto_enroller(str(skills_dir))

        assert r1.hash_sha256 == r2.hash_sha256


def test_cli_interface():
    """Interface CLI fonctionne via subprocess."""
    with tempfile.TemporaryDirectory() as tmp:
        skills_dir = Path(tmp) / "skills"
        skill_dir = skills_dir / "test-skill"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(SAMPLE_SKILL, encoding="utf-8")

        input_json = json.dumps({"skills_dir": str(skills_dir)})

        proc = subprocess.run(
            [sys.executable, "primitives/detectors/m3_citizen_auto_enroller.py"],
            input=input_json,
            capture_output=True,
            text=True,
            cwd="D:\\DO\\WEB\\TOOLS\\L4-TOOLS\\PRIMUS",
            timeout=10,
        )

        assert proc.returncode == 0
        output = json.loads(proc.stdout)
        assert output["created_count"] == 1
        assert output["hash_sha256"] != ""
        assert output["timestamp_utc"] != ""
