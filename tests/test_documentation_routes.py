"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : docs/09 liste toutes les routes du serveur, et aucune qui n'existe plus.
"""

import re
from pathlib import Path

from app import app

DOC = Path(__file__).resolve().parents[1] / "docs" / "09_ENDPOINTS_DOCUMENTATION.md"


def _forme(adresse: str) -> str:
    return re.sub(r"<[^>]+>", "<>", adresse).rstrip("/") or "/"


def test_routes_et_documentation_identiques():
    lignes = [ligne for ligne in DOC.read_text(encoding="utf-8").splitlines() if ligne.startswith("|")]
    # Les adresses sont dans les deux premières colonnes ; la description peut en citer d'autres.
    ecrites = {_forme(a) for ligne in lignes for a in re.findall(r"`(/[^`\s?]*)`", "|".join(ligne.split("|")[:3]))}
    reelles = {_forme(r.rule) for r in app.url_map.iter_rules() if r.endpoint != "static"}
    assert sorted(reelles - ecrites) == [], "routes à consigner dans docs/09"
    assert sorted(ecrites - reelles) == [], "routes disparues, à retirer de docs/09"
