"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-23
Objet : Décision d'accès à un projet, partagée par la garde d'accès et l'atelier.
        Rend 'proprietaire', 'demonstration' ou None (refus) pour (project_id, org).
        Aucun passe-droit pour les super-administrateurs. Fournit aussi la résolution
        d'identifiant à l'import, sans révéler qu'un nom est déjà pris ailleurs.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from sqlalchemy import func, or_, select

from core.database import get_db_session
from core.models import Project

PROJETS_DEMONSTRATION = ('SC2026-Base', 'demo-model')


class IdentifiantDejaUtilise(ValueError):
    """Le nom demandé appartient déjà à un projet de la même organisation."""


def _nom_valide(project_id) -> bool:
    """Identifiant simple : chaîne non vide, sans séparateur ni remontée de dossier."""
    if not isinstance(project_id, str):
        return False
    return bool(project_id) and '/' not in project_id and '\\' not in project_id and '..' not in project_id


def _lignes_en_base(session, project_id: str):
    return session.execute(
        select(Project).where(or_(Project.id == project_id, Project.slug == project_id))
    ).scalars().all()


def _org_locale_autorisee() -> str:
    """Slug d'organisation autorisé pour les projets seulement présents sur disque."""
    try:
        from flask import current_app
        if current_app:
            return str(current_app.config.get('ORG_PROJETS_LOCAUX', '') or '').strip()
    except Exception:
        pass
    return os.environ.get('ORG_PROJETS_LOCAUX', '').strip()


def decision_acces_projet(project_id, org, racine_projets: str = 'projects'):
    """'proprietaire', 'demonstration' ou None (refus).

    ORDRE : validation du nom, démonstration, base de données, projet local sur disque.
    Sans organisation, seules les démonstrations sont accessibles.
    """
    if not _nom_valide(project_id):
        return None

    dossier = Path(racine_projets) / project_id

    # b. Démonstration : nom exact et dossier présent, pour toute organisation.
    if project_id in PROJETS_DEMONSTRATION and dossier.is_dir():
        return 'demonstration'

    # c. Projet en base : toutes les lignes doivent appartenir à l'organisation.
    with get_db_session() as session:
        lignes = _lignes_en_base(session, project_id)
    if lignes:
        if org is not None and all(str(p.org_id) == str(org.id) for p in lignes):
            return 'proprietaire'
        return None

    # d. Projet seulement sur disque : organisation locale autorisée, nom exact.
    if org is None:
        return None
    slug_autorise = _org_locale_autorisee()
    if not slug_autorise or str(getattr(org, 'slug', '') or '') != slug_autorise:
        return None
    try:
        noms = os.listdir(racine_projets)
    except OSError:
        return None
    if project_id not in noms:
        return None
    with get_db_session() as session:
        proche = session.execute(
            select(Project).where(or_(
                func.lower(Project.id) == project_id.lower(),
                func.lower(Project.slug) == project_id.lower(),
            ))
        ).scalars().first()
    if proche is not None:
        return None
    return 'proprietaire'


def _etat_identifiant(project_id: str, org, racine_projets: str):
    """'meme_org', 'ailleurs' ou None (libre). Un nom pris ailleurs ne doit pas être révélé."""
    with get_db_session() as session:
        lignes = session.execute(
            select(Project).where(or_(
                func.lower(Project.id) == project_id.lower(),
                func.lower(Project.slug) == project_id.lower(),
            ))
        ).scalars().all()
    if lignes:
        if org is not None and all(str(p.org_id) == str(org.id) for p in lignes):
            return 'meme_org'
        return 'ailleurs'
    if project_id in PROJETS_DEMONSTRATION:
        return 'ailleurs'
    try:
        noms = os.listdir(racine_projets)
    except OSError:
        noms = []
    normalise = project_id.lower().rstrip('.')
    if any(str(n).lower().rstrip('.') == normalise for n in noms):
        return 'ailleurs'
    return None


def resoudre_identifiant_import(project_id: str, org, racine_projets: str = 'projects') -> str:
    """Identifiant final d'un import : le nom demandé s'il est libre, sinon un suffixe aléatoire.

    Lève IdentifiantDejaUtilise si le nom appartient déjà à la même organisation (réponse 409
    inchangée). Un conflit avec une autre organisation, un dossier disque ou une démonstration
    donne un nom suffixé, sans révéler le conflit.
    """
    etat = _etat_identifiant(project_id, org, racine_projets)
    if etat == 'meme_org':
        raise IdentifiantDejaUtilise(project_id)
    if etat is None:
        return project_id
    base = project_id[:40]
    for _ in range(20):
        candidat = f"{base}-{secrets.token_hex(3)}"
        if _etat_identifiant(candidat, org, racine_projets) is None:
            return candidat
    raise IdentifiantDejaUtilise(project_id)


def lecture_seule(project_id) -> dict | None:
    """{'motif', 'peut_copier'} si l'utilisateur courant ne peut que lire ce projet, sinon None.

    Sert à l'affichage ; les écritures sont refusées par core.garde_acces, avec les mêmes règles.
    """
    from flask import current_app, g

    memoire = g.setdefault('_lecture_seule', {})
    if project_id not in memoire:
        memoire[project_id] = _motif_lecture(project_id, current_app.config.get('AUTH_REQUIRED', True))
    return memoire[project_id]


def _motif_lecture(project_id, connexion_exigee) -> dict | None:
    from core.auth_decorators import has_sufficient_role, resolve_actor
    if not connexion_exigee:
        return None
    _acteur, org, role = resolve_actor()
    peut_ecrire = has_sufficient_role(role or '', 'engineer')
    if decision_acces_projet(project_id, org) == 'demonstration':
        return {'motif': 'demonstration', 'peut_copier': bool(org and peut_ecrire)}
    return None if peut_ecrire else {'motif': 'lecteur', 'peut_copier': False}
