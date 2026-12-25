"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Bornes de débit d'entrée admises pour un projet, lues et enregistrées dans inputs/config/business_bounds.json.
"""

from __future__ import annotations

import json
from pathlib import Path


def chemin_bornes(project_path: Path) -> Path:
    return project_path / "inputs" / "config" / "business_bounds.json"


def lire_bornes(project_path: Path) -> dict:
    default_payload = {
        "inlet_flow_bounds": {
            "global": {"min_m3_h": 0.0, "max_m3_h": 1e6},
            "by_point_id": {},
        }
    }
    try:
        p = chemin_bornes(project_path)
        if not p.exists():
            return default_payload
        payload = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return default_payload
        out = dict(default_payload)
        out.update(payload)
        return out
    except Exception:
        return default_payload


def enregistrer_bornes(project_path: Path, payload: dict):
    p = chemin_bornes(project_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
