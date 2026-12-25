#!/usr/bin/env python3
"""
Module core.quotas : Gestion et contrôle des quotas et des fonctionnalités par profil métier pour HydroPilot SaaS.
Conforme à la Fiche Produit (docs/14_FICHE_PRODUIT_CADRAGE.md) et aux Plans Métier (docs/15_PLANS_TARIFAIRES.md).

Profils métier :
1. Académique & Recherche (education / academique / decouverte) : Gratuit, lois physiques, export séries brutes, filigrane.
2. Bureau d'Études (bet / pro) : 35 000 DZD/mois, dimensionnement, chemins critiques, rapports d'ingénierie certifiés.
3. Régies et exploitants (exploitation / entreprise) : Sur consultation, optimisation énergétique Sonelgaz, variantes d'aménagement, intelligence multi-agents.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, Tuple
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from core.etat_calcul import DELAI_INACTIVITE_S
from core.models import Organization, Project, Job


PLAN_PROFILES: Dict[str, Dict[str, Any]] = {
    "trial": {
        "code": "trial",
        "name": "Version Démo (14 jours)",
        "max_nodes": 1500,
        "trial_days": 14,
        "max_concurrent_simulations": 1,
        "max_projects": 3,
        "max_simulations_per_month": 50,
        "max_members": 1,  # Compte individuel d'évaluation
        # Feature Gating métier
        "can_use_critical_paths": True,    # Moteur de calcul complet et convaincant
        "can_use_energy_sonelgaz": False,  # Réservé aux exploitants
        "can_use_whatsapp_alerts": False,  # Réservé aux exploitants
        "official_reports": False,
    },
    "education": {
        "code": "education",
        "name": "Académique & Recherche",
        "max_nodes": 150,
        "max_concurrent_simulations": 1,
        "max_projects": 3,
        "max_simulations_per_month": 50,
        "max_members": 1,  # Compte individuel strict
        # Feature Gating métier
        "can_use_critical_paths": False,
        "can_use_energy_sonelgaz": False,
        "can_use_whatsapp_alerts": False,
        "official_reports": False,  # Imposition du filigrane pédagogique
    },
    "bet": {
        "code": "bet",
        "name": "Bureau d'Études (BET)",
        "max_nodes": 1500,
        "max_concurrent_simulations": 3,
        "max_projects": 25,
        "max_simulations_per_month": 300,
        "max_members": 5,  # Jusqu'à 5 collaborateurs ingénieurs/viewers
        # Feature Gating métier
        "can_use_critical_paths": True,
        "can_use_energy_sonelgaz": False,  # Exclusif exploitation/régies
        "can_use_whatsapp_alerts": False,  # Exclusif exploitation/régies
        "official_reports": True,          # Rapports officiels sans filigrane avec logo BET
    },
    "exploitation": {
        "code": "exploitation",
        "name": "Régies & Exploitants AEP",
        "max_nodes": None,  # Illimité
        "max_concurrent_simulations": 10,
        "max_projects": None,  # Illimité
        "max_simulations_per_month": None,  # Illimité
        "max_members": None,  # Illimité
        # Feature Gating métier
        "can_use_critical_paths": True,
        "can_use_energy_sonelgaz": True,   # Exclusif exploitation
        "can_use_whatsapp_alerts": True,   # Exclusif astreinte terrain
        "official_reports": True,
    },
}

# Table de correspondance des alias historiques et commerciaux
PLAN_ALIASES: Dict[str, str] = {
    "trial": "trial",
    "demo": "trial",
    "essai": "trial",
    "decouverte": "education",
    "academique": "education",
    "education": "education",
    "recherche": "education",
    "pro": "bet",
    "bet": "bet",
    "ingenierie": "bet",
    "entreprise": "exploitation",
    "exploitation": "exploitation",
    "regie": "exploitation",
}

FEATURE_LABELS: Dict[str, str] = {
    "can_use_critical_paths": "l'analyse avancée des chemins critiques et conduites limitantes",
    "can_use_energy_sonelgaz": "le module d'optimisation énergétique du pompage (Pointe/Pleine/Creuse)",
    "can_use_whatsapp_alerts": "les alertes opérationnelles d'astreinte WhatsApp",
    "official_reports": "l'export de rapports officiels certifiés sans filigrane",
}


def normalize_plan_name(raw_name: Optional[str]) -> str:
    """Normalise un nom ou alias de plan vers l'un des profils canoniques (défaut : trial)."""
    if not raw_name:
        return "trial"
    norm = raw_name.strip().lower()
    return PLAN_ALIASES.get(norm, "trial")


def get_plan_limits(plan_name: Optional[str]) -> Dict[str, Any]:
    """Retourne la configuration complète pour un plan donné (défaut: education)."""
    canonical = normalize_plan_name(plan_name)
    return PLAN_PROFILES[canonical]


def get_organization_features(org: Optional[Organization]) -> Dict[str, Any]:
    """Retourne l'ensemble des indicateurs de fonctionnalités activées pour l'organisation."""
    plan_name = getattr(org, "billing_plan", None) if org else "education"
    plan = get_plan_limits(plan_name)
    return {
        "can_use_critical_paths": bool(plan.get("can_use_critical_paths", False)),
        "can_use_energy_sonelgaz": bool(plan.get("can_use_energy_sonelgaz", False)),
        "can_use_whatsapp_alerts": bool(plan.get("can_use_whatsapp_alerts", False)),
        "official_reports": bool(plan.get("official_reports", False)),
        "plan_code": plan.get("code", "education"),
        "plan_name": plan.get("name", "Académique & Recherche"),
    }


def check_feature_access(org: Optional[Organization], feature_name: str) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si le plan de l'organisation a le droit d'utiliser une fonctionnalité métier spécifique.
    Principe d'invisibilité : si non autorisé, renvoie simplement 'Ressource introuvable.' sans divulgation.

    Args:
        org: Organisation active
        feature_name: Identifiant de fonctionnalité (ex: 'can_use_energy_sonelgaz')

    Returns:
        Tuple (is_allowed, error_message)
    """
    if not org:
        return True, None

    features = get_organization_features(org)
    allowed = bool(features.get(feature_name, False))

    if not allowed:
        return False, "Ressource introuvable."

    return True, None


def get_trial_status(org: Optional[Organization]) -> Dict[str, Any]:
    """
    Retourne le statut de la période d'essai ou de la licence active pour une organisation :
    is_trial, days_remaining, is_expired, total_days.
    """
    if not org:
        return {"is_trial": False, "days_remaining": 0, "is_expired": False, "total_days": 14}

    now = datetime.now(timezone.utc)
    billing_status = getattr(org, "billing_status", None)
    valid_until = getattr(org, "license_valid_until", None)

    # Si l'organisation dispose d'une licence B2B/B2G active validée par bon de commande
    if billing_status == "active" and valid_until:
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        is_expired = now > valid_until
        delta = valid_until - now
        return {
            "is_trial": False,
            "days_remaining": max(0, delta.days),
            "is_expired": is_expired,
            "total_days": 365,
        }

    # Cas d'une formule Académique / Éducation permanente
    if getattr(org, "billing_plan", "") in ("education", "academique", "decouverte") and billing_status == "active":
        return {"is_trial": False, "days_remaining": 9999, "is_expired": False, "total_days": 9999}

    # Cas de la période d'essai (Version Démo 14 jours ou prolongation admin)
    if getattr(org, "billing_plan", "") in ("trial", "demo", "essai") or billing_status == "trial":
        if valid_until:
            if valid_until.tzinfo is None:
                valid_until = valid_until.replace(tzinfo=timezone.utc)
            delta = valid_until - now
            remaining = max(0, delta.days)
            return {
                "is_trial": True,
                "days_remaining": remaining,
                "is_expired": now > valid_until,
                "total_days": 14,
            }
        created_at = getattr(org, "created_at", None)
        if not created_at:
            return {"is_trial": True, "days_remaining": 14, "is_expired": False, "total_days": 14}

        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        elapsed = (now - created_at).days
        remaining = max(0, 14 - elapsed)
        return {
            "is_trial": True,
            "days_remaining": remaining,
            "is_expired": remaining <= 0,
            "total_days": 14,
        }

    return {"is_trial": False, "days_remaining": 0, "is_expired": False, "total_days": 14}


def check_network_size_quota(org: Optional[Organization], node_count: int) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si la taille du réseau (nombre de nœuds) respecte le quota du plan de l'organisation.
    Prend en compte l'expiration de la Version Démo (14 jours).
    """
    if not org:
        return True, None

    # 1. Vérification d'expiration de la version démo
    trial_status = get_trial_status(org)
    if trial_status["is_expired"]:
        return False, "Votre période d'essai de 14 jours est terminée. Veuillez choisir une formule définitive (Bureau d'Études, Régies ou Académique) pour continuer à importer des réseaux."

    plan = get_plan_limits(org.billing_plan)
    max_nodes = plan.get("max_nodes")

    if max_nodes is not None and node_count > max_nodes:
        if trial_status["is_trial"]:
            msg = (
                f"Quota dépassé : la Version Démo est limitée aux réseaux de {max_nodes} nœuds maximum (votre fichier comporte {node_count} nœuds). "
                f"Pour modéliser des réseaux d'agglomération de grande échelle, veuillez choisir une formule définitive (Régies sans limite)."
            )
        else:
            msg = (
                f"Quota dépassé pour la formule « {plan['name']} » : ce réseau comporte {node_count} nœuds, "
                f"alors que votre plan est limité à {max_nodes} nœuds maximum. "
                f"Veuillez passer à la formule Bureau d'Études (BET) ou Régies pour analyser ce réseau."
            )
        return False, msg

    return True, None


def check_projects_count_quota(session: Session, org: Optional[Organization]) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si l'organisation n'a pas atteint le nombre maximum de projets autorisés par son plan.
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    max_projects = plan.get("max_projects")

    if max_projects is not None:
        current_count = session.execute(
            select(func.count(Project.id)).where(Project.org_id == org.id)
        ).scalar() or 0

        if current_count >= max_projects:
            if plan.get("code") == "education":
                msg = (
                    f"Nombre maximum de projets atteint pour l'offre « Académique & Recherche » ({current_count}/{max_projects}). "
                    f"Veuillez supprimer un projet d'études existant pour en libérer l'emplacement, ou souscrire à l'offre Bureau d'Études (BET)."
                )
            else:
                msg = (
                    f"Nombre maximum de projets atteint pour la formule « {plan['name']} » ({current_count}/{max_projects}). "
                    f"Veuillez archiver un projet existant ou souscrire à une formule supérieure (BET ou Régies)."
                )
            return False, msg

    return True, None


def _en_attente() -> tuple[str, ...]:
    """États « pas encore commencé » qui occupent une place : « pending » seulement si un worker traite ces travaux."""
    from core.app_config import get_config
    return ("queued", "pending") if get_config().CALCULS_PAR_WORKER else ("queued",)


def check_concurrent_simulations_quota(session: Session, org: Optional[Organization]) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si l'organisation n'a pas dépassé son quota de calculs simultanés en cours.
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    max_concurrent = plan.get("max_concurrent_simulations", 1)

    limite = datetime.now(timezone.utc) - timedelta(seconds=DELAI_INACTIVITE_S)
    active_jobs = session.execute(
        select(func.count(Job.id)).where(
            Job.org_id == org.id,
            # Un calcul coupé par un arrêt du serveur reste « running » : sans signe de vie, il ne compte plus.
            or_(Job.status.in_(_en_attente()), and_(Job.status == "running", Job.updated_at >= limite)),
        )
    ).scalar() or 0

    if active_jobs >= max_concurrent:
        msg = (
            f"Limite de calculs simultanés atteinte pour la formule « {plan['name']} » ({active_jobs}/{max_concurrent}). "
            f"Veuillez patienter pendant la finalisation des simulations en cours ou passer à la formule supérieure."
        )
        return False, msg

    return True, None


def check_members_count_quota(session: Session, org: Optional[Organization]) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si l'organisation n'a pas atteint le nombre maximum de collaborateurs autorisés.
    (1 pour Académique, 5 pour Bureau d'Études, illimité pour Régies).
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    max_members = plan.get("max_members")

    if max_members is not None:
        from core.models import Membership
        current_count = session.execute(
            select(func.count(Membership.id)).where(Membership.org_id == org.id)
        ).scalar() or 0

        if current_count >= max_members:
            msg = (
                f"Nombre maximum de collaborateurs atteint pour la formule « {plan['name']} » ({current_count}/{max_members}). "
                f"Veuillez passer à la formule supérieure pour autoriser des collaborateurs supplémentaires."
            )
            return False, msg

    return True, None


def can_access_collaborators(role: str, plan_name: str) -> bool:
    """
    Règle d'invisibilité stricte pour l'espace Collaborateurs :
    - Formule Académique : Jamais (404)
    - Utilisateurs simples (engineer, viewer) : Jamais (404)
    - Administrateur délégué (admin) : Uniquement si formule Régies & Exploitation
    - Super Administrateur (super_admin / owner) : Bureau d'Études et Régies
    """
    canonical_plan = normalize_plan_name(plan_name)
    if canonical_plan == "education":
        return False

    norm_role = (role or "").strip().lower()
    if norm_role in ("super_admin", "owner"):
        return True
    if norm_role == "admin" and canonical_plan == "exploitation":
        return True
    return False


def get_assignable_roles(actor_role: str, plan_name: str) -> list:
    """
    Retourne la liste des rôles affichables dans le sélecteur d'attribution :
    - En Régie/Exploitation, SEUL le Super Admin peut créer/nommer un Administrateur délégué.
    - En Bureau d'Études, seul le Super Admin est là, et il ne peut nommer QUE Ingénieur ou Observateur.
    - Un Admin délégué (en Régie) ne peut nommer QUE Ingénieur ou Observateur.
    """
    canonical_plan = normalize_plan_name(plan_name)
    norm_role = (actor_role or "").strip().lower()

    if canonical_plan == "exploitation" and norm_role in ("super_admin", "owner"):
        return [
            ("engineer", "Ingénieur Hydraulique"),
            ("viewer", "Observateur / Décideur"),
            ("admin", "Administrateur Délégué"),
        ]

    if (canonical_plan == "bet" and norm_role in ("super_admin", "owner")) or (canonical_plan == "exploitation" and norm_role == "admin"):
        return [
            ("engineer", "Ingénieur Hydraulique"),
            ("viewer", "Observateur / Décideur"),
        ]

    return []

