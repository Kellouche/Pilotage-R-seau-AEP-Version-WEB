"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Droits des personnes sur leurs données (phase 7). Export : ce que la plateforme conserve sur un
        utilisateur (profil, organisations et rôles, projets qu'il a créés, son journal d'audit, bons de
        commande où il figure comme contact), sans aucun secret (empreinte du mot de passe, clés d'API).
        Effacement : les fichiers d'un projet ou d'une organisation (stockage des artefacts et dossier local
        projects/<projet>) ; les démonstrations ne sont jamais effacées. Aucun calcul hydraulique ici.
"""

import logging
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import select

from core.acces_projet import PROJETS_DEMONSTRATION
from core.models import AuditLog, Membership, Organization, Project, PurchaseOrder, User

logger = logging.getLogger("hydropilot.donnees_personnelles")


def _date(valeur):
    return valeur.isoformat() if isinstance(valeur, datetime) else valeur


def exporter_donnees(session, user_id: str) -> dict[str, Any]:
    """Données personnelles d'un utilisateur, lisibles et réutilisables (droit à la portabilité)."""
    user = session.get(User, user_id)
    if user is None:
        raise LookupError(user_id)
    adhesions = session.execute(
        select(Membership, Organization).join(Organization, Organization.id == Membership.org_id)
        .where(Membership.user_id == user.id)
    ).all()
    projets = session.execute(select(Project).where(Project.created_by_id == user.id)).scalars().all()
    journal = session.execute(
        select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.created_at)
    ).scalars().all()
    commandes = session.execute(
        select(PurchaseOrder).where(PurchaseOrder.contact_email == user.email)
    ).scalars().all()
    return {
        "export": {"date": datetime.now(timezone.utc).isoformat(), "format": "HydroPilot, données personnelles, version 1"},
        "profil": {
            "courriel": user.email, "nom": user.full_name, "langue": user.locale,
            "courriel_verifie": user.email_verified, "compte_actif": user.is_active,
            "cree_le": _date(user.created_at), "modifie_le": _date(user.updated_at),
        },
        "organisations": [
            {"nom": org.name, "identifiant": org.slug, "role": m.role, "membre_depuis": _date(m.created_at)}
            for m, org in adhesions
        ],
        "projets_crees": [
            {"identifiant": p.slug, "nom": p.name, "cree_le": _date(p.created_at)} for p in projets
        ],
        "journal_d_audit": [
            {"date": _date(a.created_at), "action": a.action, "cible": a.target_type,
             "identifiant_cible": a.target_id, "adresse_ip": a.ip_address}
            for a in journal
        ],
        "bons_de_commande_comme_contact": [
            {"reference": c.order_ref, "entite": c.entity_name, "contact": c.contact_name,
             "telephone": c.contact_phone, "formule": c.target_plan, "statut": c.status,
             "cree_le": _date(getattr(c, "created_at", None))}
            for c in commandes
        ],
    }


def supprimer_dossier_local(chemin) -> None:
    """Efface un dossier, y compris des fichiers en lecture seule ou encore tenus un instant (Windows)."""
    def _forcer(fonction, cible, _info):
        time.sleep(0.05)
        try:
            os.chmod(cible, 0o777)
            fonction(cible)
        except Exception:
            pass
    try:
        shutil.rmtree(chemin, onexc=_forcer)
    except TypeError:   # Python < 3.12
        shutil.rmtree(chemin, onerror=_forcer)
    except Exception:
        shutil.rmtree(chemin, ignore_errors=True)


def effacer_dossier_projet(slug: str, racine: str = "projects") -> bool:
    """Dossier local d'un projet ; jamais une démonstration ni un nom qui sortirait du dossier des projets."""
    if not slug or slug in PROJETS_DEMONSTRATION or any(c in slug for c in ("/", "\\")) or ".." in slug:
        return False
    dossier = Path(racine) / slug
    if not dossier.is_dir():
        return False
    supprimer_dossier_local(dossier)
    return True


def effacer_fichiers_organisation(stockage, org_id: str, slugs: Iterable[str], racine: str = "projects") -> int:
    """Tous les artefacts stockés de l'organisation et les dossiers locaux de ses projets."""
    nombre = 0
    try:
        nombre = stockage.delete_prefix(f"{str(org_id).strip('/')}/")
    except Exception as exc:
        logger.error("Effacement du stockage de l'organisation %s incomplet : %s", org_id, exc)
    for slug in slugs:
        effacer_dossier_projet(slug, racine)
    logger.info("Fichiers de l'organisation %s effacés (%d artefacts)", org_id, nombre)
    return nombre
