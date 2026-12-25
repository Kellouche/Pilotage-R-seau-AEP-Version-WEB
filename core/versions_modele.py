"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Remplacement du modèle d'un projet après une correction confirmée, et retour au fichier d'origine.
        L'original est d'abord mis de côté dans projects/<id>/originaux/ (et dans le stockage de
        l'organisation), puis le modèle est remplacé et l'opération consignée dans le journal d'audit. Ce
        journal est la seule source de l'historique. Aucun calcul hydraulique ici.
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from core.correction_unites import empreinte
from core.database import get_db_session
from core.models import AuditLog
from core.project_manager import ensure_units_reference
from core.project_manager_saas import get_project_manager_saas

DOSSIER_ORIGINAUX = 'originaux'   # hors de data/ : le premier .inp de data/ est pris comme modèle du projet
ACTION_CORRECTION = 'project.model.units_corrected'
ACTION_RETOUR = 'project.model.original_restored'


class ModeleChange(RuntimeError):
    """Le modèle n'est plus celui dont l'effet a été montré."""


def derniere_operation(org_id: str, project_id: str) -> Optional[dict[str, Any]]:
    """Dernière correction ou dernier retour à l'original ; None si le modèle n'a jamais été remplacé."""
    with get_db_session() as session:
        trace = session.execute(
            select(AuditLog).where(
                AuditLog.org_id == str(org_id), AuditLog.target_type == 'Project', AuditLog.target_id == project_id,
                AuditLog.action.in_((ACTION_CORRECTION, ACTION_RETOUR)),
            ).order_by(AuditLog.created_at.desc()).limit(1)
        ).scalar_one_or_none()
        if trace is None:
            return None
        date = trace.created_at if trace.created_at.tzinfo else trace.created_at.replace(tzinfo=timezone.utc)
        return {'corrige': trace.action == ACTION_CORRECTION, 'date': date, 'details': dict(trace.details or {})}


def _ecrire(chemin: Path, contenu: bytes) -> None:
    provisoire = chemin.with_name(chemin.name + '.tmp')
    provisoire.write_bytes(contenu)
    os.replace(provisoire, chemin)


def remplacer(project_id: str, org_id: str, user_id: Optional[str], modele: Path, sur_disque: bool, attendue: str,
              contenu: bytes, details: dict[str, Any], retour: bool = False, adresse_ip: Optional[str] = None) -> dict[str, Any]:
    """Met l'actuel de côté, le remplace par ``contenu`` et consigne l'opération.

    ``modele`` : fichier du projet, ou copie de celui du stockage (``sur_disque`` faux).
    ``attendue`` : empreinte du fichier dont l'effet a été montré ; ModeleChange s'il a changé depuis.
    Un retour à l'original ne met rien de côté : le fichier corrigé se refait à l'identique.
    """
    modele = Path(modele)
    actuel = modele.read_bytes()
    if empreinte(actuel) != attendue:
        raise ModeleChange(project_id)
    stockage = get_project_manager_saas()
    dans_stockage = [c for c in stockage.list_project_artifacts(org_id=org_id, project_id=project_id, prefix='data/')
                     if Path(c).name == modele.name or not sur_disque and c.endswith('.inp')][:1]
    nom_modele = Path(dans_stockage[0]).name if dans_stockage and not sur_disque else modele.name
    dossier = modele.parent.parent
    details = {**details, 'fichier': nom_modele, 'empreinte_avant': attendue, 'empreinte_apres': empreinte(contenu)}
    if not retour:
        original = f'{Path(nom_modele).stem}_{datetime.now():%Y%m%d-%H%M%S}.inp'
        details['original'] = original
        if sur_disque:
            (dossier / DOSSIER_ORIGINAUX).mkdir(exist_ok=True)
            _ecrire(dossier / DOSSIER_ORIGINAUX / original, actuel)
        if dans_stockage:
            stockage.put_project_artifact(org_id, project_id, f'{DOSSIER_ORIGINAUX}/{original}', actuel, 'text/plain')
    # La trace et le remplacement vont ensemble : si l'écriture échoue, rien n'est consigné.
    with get_db_session() as session:
        session.add(AuditLog(org_id=org_id, user_id=user_id, action=ACTION_RETOUR if retour else ACTION_CORRECTION,
                             target_type='Project', target_id=project_id, ip_address=adresse_ip, details=details))
        session.flush()
        if sur_disque:
            _ecrire(modele, contenu)
        if dans_stockage:
            stockage.put_project_artifact(org_id, project_id, dans_stockage[0], contenu, 'text/plain')
    if sur_disque:
        # Unités de travail du projet : déduites de nouveau du fichier.
        (dossier / 'config' / 'units_reference.json').unlink(missing_ok=True)
        ensure_units_reference(dossier, modele)
    return details


def lire_original(project_id: str, org_id: str, nom: str, dossier: Optional[Path]) -> Optional[bytes]:
    """Contenu d'un original mis de côté : disque, sinon stockage de l'organisation."""
    nom = Path(nom).name
    if dossier and (Path(dossier) / DOSSIER_ORIGINAUX / nom).is_file():
        return (Path(dossier) / DOSSIER_ORIGINAUX / nom).read_bytes()
    return get_project_manager_saas().get_project_artifact(
        org_id=org_id, project_id=project_id, artifact_path=f'{DOSSIER_ORIGINAUX}/{nom}')
