"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-22
Date de modification : 2026-12-25
Objet : Création commune d'un projet à partir d'un fichier EPANET (.inp) :
        contrôle des quotas (taille du réseau, nombre de projets), réservation
        atomique de l'identifiant par mkdir(exist_ok=False) sous projects/,
        préparation isolée EPANET / matplotlib via core.processus_epanet
        (un seul sous-processus, le plan initial étant dessiné ensuite), écriture dans l'ArtifactStore et
        enregistrement en base. Nettoyage strict du seul dossier réservé par
        la requête en cas d'échec, sans fuite de détail SQL ni technique.
"""

from __future__ import annotations

import logging
import secrets
import shutil
import threading
from pathlib import Path
from typing import Any

from flask import current_app, has_app_context
from sqlalchemy import select

from core.acces_projet import IdentifiantDejaUtilise, resoudre_identifiant_import
from core.database import get_db_session
from core.models import Organization, Project
from core.processus_epanet import (
    ErreurTache,
    ProcessusInterrompu,
    ServeurOccupe,
    executer,
)
from core.project_manager import _safe_project_name
from core.project_manager_saas import get_project_manager_saas
from core.quotas import check_network_size_quota, check_projects_count_quota

logger = logging.getLogger(__name__)

MSG_SERVEUR_OCCUPE = "Le serveur traite déjà plusieurs réseaux. Réessayez dans une minute."
MSG_EPANET_INTERROMPU = "EPANET n'a pas pu lire ce réseau : import annulé."
MSG_ERREUR_CREATION = "Erreur lors de la création du projet."
MAX_ESSAIS_RESERVATION = 20


class ErreurCreationProjet(Exception):
    """Erreur contrôlée lors de la création d'un projet (code HTTP et champs JSON)."""

    def __init__(self, message: str, code_http: int = 500, extra: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        self.code_http = code_http
        self.extra = dict(extra or {})


def _reserver_identifiant(nom_base: str, org: Any, racine: Path = Path('projects')) -> tuple[str, Path]:
    """Réserve atomiquement projects/<id> par mkdir(exist_ok=False).

    Retourne (project_id, dossier_reserve). Seule la requête ayant réussi le mkdir
    possède ce dossier et peut le supprimer en cas d'échec.
    """
    racine.mkdir(parents=True, exist_ok=True)
    base_courte = nom_base[:40]
    for essai in range(MAX_ESSAIS_RESERVATION):
        nom_demande = nom_base if essai == 0 else f"{base_courte}-{secrets.token_hex(3)}"
        candidat = resoudre_identifiant_import(nom_demande, org, racine_projets=str(racine))
        dossier = racine / candidat
        try:
            dossier.mkdir(exist_ok=False)
            return candidat, dossier
        except FileExistsError:
            continue
    logger.warning("Impossible de réserver un identifiant libre après %s essais pour %s", MAX_ESSAIS_RESERVATION, nom_base)
    raise ErreurCreationProjet(MSG_SERVEUR_OCCUPE, 503)


def _dessiner_carte_initiale(dossier: Path) -> None:
    try:
        executer('carte_initiale', {'dossier': str(dossier)}, attente_max_s=300.0)
    except Exception as exc:  # image de confort : son échec ne remet pas l'import en cause
        logger.warning("Plan initial non dessiné pour %s : %s", dossier.name, exc)


def _lancer_carte_initiale(dossier: Path) -> None:
    """Dessine le plan initial en arrière-plan, une fois le projet créé (sauf en test automatisé)."""
    if has_app_context() and current_app.config.get('TESTING'):
        return
    threading.Thread(target=_dessiner_carte_initiale, args=(dossier.resolve(),), daemon=True).start()


def creer_projet_depuis_inp(
    *,
    nom_projet: str,
    chemin_inp: str | Path,
    nom_fichier: str,
    actor: Any,
    org: Any,
    nodes_count: int,
    pipes_count: int,
    auth_required: bool = True,
) -> tuple[str, str]:
    """Valide les quotas, réserve atomiquement projects/<id> et crée le projet."""
    allowed_nodes, err_nodes = check_network_size_quota(org, nodes_count)
    if not allowed_nodes:
        raise ErreurCreationProjet(err_nodes, 403, {'quota_exceeded': 'network_size'})

    with get_db_session() as quota_session:
        allowed_proj, err_proj = check_projects_count_quota(quota_session, org)
        if not allowed_proj:
            raise ErreurCreationProjet(err_proj, 403, {'quota_exceeded': 'max_projects'})

    project_manager = get_project_manager_saas()
    nom_base = _safe_project_name(nom_projet)

    target_org_id = org.id if org else None
    if not target_org_id and not actor and not auth_required:
        with get_db_session() as session:
            default_org = session.execute(select(Organization).limit(1)).scalar_one_or_none()
            if default_org:
                target_org_id = default_org.id

    try:
        project_id, dossier_projet = _reserver_identifiant(nom_base, org)
    except IdentifiantDejaUtilise as exc:
        raise ErreurCreationProjet('Un projet avec cet identifiant existe déjà', 409) from exc

    reussi = False
    artefacts_ecrits = False
    try:
        try:
            prep = executer(
                'preparer_projet',
                {
                    'inp_source': str(Path(chemin_inp).resolve()),
                    'project_id': project_id,
                    'creer_disque': True,
                    'generer_profils': bool(target_org_id),
                },
                delai_s=90.0,
            )
        except ServeurOccupe as exc:
            raise ErreurCreationProjet(MSG_SERVEUR_OCCUPE, 503) from exc
        except ProcessusInterrompu as exc:
            raise ErreurCreationProjet(MSG_EPANET_INTERROMPU, 422) from exc
        except ErreurTache as exc:
            if exc.type_erreur != 'ModeleRefuse':
                raise
            raise ErreurCreationProjet(exc.message_erreur, 422) from exc

        if prep.get('avertissement_profils'):
            logger.warning("Erreur lors de la génération des profils réseau: %s", prep['avertissement_profils'])
        if prep.get('avertissement_disque'):
            logger.error("Échec de la préparation disque pour %s : %s", project_id, prep['avertissement_disque'])
            raise ErreurCreationProjet(MSG_ERREUR_CREATION, 500)

        if target_org_id:
            profils = None
            if prep.get('network_profile') is not None and prep.get('mapping') is not None:
                profils = (prep['network_profile'], prep['mapping'])
            artefacts_ecrits = True
            project_manager.create_project(
                org_id=str(target_org_id),
                project_id=project_id,
                project_name=nom_projet,
                inp_source_path=Path(chemin_inp),
                nodes_count=nodes_count,
                pipes_count=pipes_count,
                profils=profils,
                calculer_profils=False,
            )
            with get_db_session() as session:
                db_proj = Project(
                    id=project_id,
                    name=nom_projet,
                    slug=project_id,
                    org_id=target_org_id,
                    created_by_id=getattr(actor, 'id', None) if actor else None,
                    source_inp_key=f"{target_org_id}/{project_id}/data/{nom_fichier}",
                    nodes_count=nodes_count,
                    pipes_count=pipes_count,
                )
                session.add(db_proj)
                session.commit()
        else:
            project_id = str(prep.get('project_id') or project_id)

        reussi = True
        _lancer_carte_initiale(dossier_projet)
        return project_id, nom_projet
    except ErreurCreationProjet:
        raise
    except Exception as exc:
        logger.exception("Erreur lors de la création du projet %s : %s", project_id, exc)
        raise ErreurCreationProjet(MSG_ERREUR_CREATION, 500) from exc
    finally:
        if not reussi:
            if artefacts_ecrits and target_org_id:
                try:
                    project_manager.delete_project(org_id=str(target_org_id), project_id=project_id)
                except Exception:
                    pass
            shutil.rmtree(dossier_projet, ignore_errors=True)
