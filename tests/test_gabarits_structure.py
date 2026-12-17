"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-17
Date de modification : 2026-12-17
Objet : Garde-fous de la structure des gabarits (phase 1 de la refonte UI) : chaque page étend
        un gabarit de templates/layouts, aucune ressource n'est chargée depuis un CDN et aucune
        barre de navigation n'est dupliquée dans les pages.
"""

import re
from pathlib import Path

import pytest

RACINE_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"

# Gabarits orphelins (rendus par aucune route) : suppression différée à la demande du propriétaire.
ORPHELINS_DIFFERES = {"index.html", "config_prototype.html", "epanet_report_modal.html"}

# Documents HTML complets autorisés : la racine commune et le référentiel de développement /design.
DOCUMENTS_AUTORISES = {"layouts/_racine.html", "design/styleguide.html"}

MOTIF_CDN = re.compile(r"cdn\.jsdelivr|cdnjs\.|unpkg\.com|fonts\.googleapis|fonts\.gstatic", re.I)
MOTIF_NAVBAR = re.compile(r'class="[^"]*\bnavbar\b')


def _gabarits():
    for chemin in sorted(RACINE_TEMPLATES.rglob("*.html")):
        relatif = chemin.relative_to(RACINE_TEMPLATES).as_posix()
        if relatif not in ORPHELINS_DIFFERES:
            yield relatif, chemin.read_text(encoding="utf-8")


GABARITS = list(_gabarits())


def test_inventaire_non_vide():
    assert len(GABARITS) > 20


@pytest.mark.parametrize("relatif,contenu", GABARITS, ids=[g[0] for g in GABARITS])
def test_aucun_document_autonome_hors_gabarits(relatif, contenu):
    if relatif in DOCUMENTS_AUTORISES:
        return
    assert "<!doctype" not in contenu.lower(), (
        f"{relatif} est un document autonome : il doit étendre un gabarit de templates/layouts"
    )


@pytest.mark.parametrize("relatif,contenu", GABARITS, ids=[g[0] for g in GABARITS])
def test_aucune_ressource_cdn(relatif, contenu):
    trouve = MOTIF_CDN.search(contenu)
    assert trouve is None, f"{relatif} charge une ressource externe ({trouve.group(0)}) : utiliser static/vendor"


@pytest.mark.parametrize("relatif,contenu", GABARITS, ids=[g[0] for g in GABARITS])
def test_barre_de_navigation_unique(relatif, contenu):
    if relatif == "layouts/public.html":
        return
    assert MOTIF_NAVBAR.search(contenu) is None, (
        f"{relatif} définit sa propre barre de navigation : elle appartient aux gabarits"
    )
