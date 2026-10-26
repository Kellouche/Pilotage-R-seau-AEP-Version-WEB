#!/usr/bin/env python3
"""
Module core.quotas : Gestion et contrôle des quotas et des fonctionnalités par profil métier pour HydroPilot SaaS.
Conforme à la Fiche Produit (docs/14_FICHE_PRODUIT_CADRAGE.md) et aux Plans Métier (docs/15_PLANS_TARIFAIRES.md).

Profils métier :
1. Académique & Recherche (education / academique / decouverte) : Gratuit, lois physiques, export séries brutes, filigrane.
2. Bureau d'Études (bet / pro) : 35 000 DZD/mois, dimensionnement, chemins critiques, rapports d'ingénierie certifiés.
3. Régies & Exploitants (exploitation / entreprise) : Sur consultation, optimisation Sonelgaz, sectorisation, alertes astreinte WhatsApp.
"""

from typing import Dict, Any, Optional, Tuple
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from core.models import Organization, Project, Job


PLAN_PROFILES: Dict[str, Dict[str, Any]] = {
    "education": {
        "code": "education",
        "name": "Académique & Recherche",
        "max_nodes": 150,
        "max_concurrent_simulations": 1,
        "max_projects": 3,
        "max_simulations_per_month": 50,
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
        # Feature Gating métier
        "can_use_critical_paths": True,
        "can_use_energy_sonelgaz": True,   # Exclusif Sonelgaz
        "can_use_whatsapp_alerts": True,   # Exclusif astreinte terrain
        "official_reports": True,
    },
}

# Table de correspondance des alias historiques et commerciaux
PLAN_ALIASES: Dict[str, str] = {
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
    "can_use_energy_sonelgaz": "le module d'optimisation énergétique Sonelgaz (Pointe/Pleine/Creuse)",
    "can_use_whatsapp_alerts": "les alertes opérationnelles d'astreinte WhatsApp",
    "official_reports": "l'export de rapports officiels certifiés sans filigrane",
}


def normalize_plan_name(raw_name: Optional[str]) -> str:
    """Normalise un nom ou alias de plan vers l'un des 3 profils canoniques : education, bet, exploitation."""
    if not raw_name:
        return "education"
    norm = raw_name.strip().lower()
    return PLAN_ALIASES.get(norm, "education")


def get_plan_limits(plan_name: Optional[str]) -> Dict[str, Any]:
    """Retourne la configuration complète pour un plan donné (défaut: education)."""
    canonical = normalize_plan_name(plan_name)
    return PLAN_PROFILES[canonical]


def check_feature_access(org: Optional[Organization], feature_name: str) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si le plan de l'organisation a le droit d'utiliser une fonctionnalité métier spécifique.

    Args:
        org: Organisation active
        feature_name: Identifiant de fonctionnalité (ex: 'can_use_energy_sonelgaz')

    Returns:
        Tuple (is_allowed, error_message)
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    allowed = bool(plan.get(feature_name, False))

    if not allowed:
        label = FEATURE_LABELS.get(feature_name, f"la fonctionnalité « {feature_name} »")
        if feature_name == "can_use_energy_sonelgaz":
            msg = (
                f"Accès restreint : {label} est strictement réservé aux régies et entreprises d'exploitation (ADE, SEAAL, SEOR). "
                f"Votre formule actuelle « {plan['name']} » ne comprend pas ce module industriel."
            )
        elif feature_name == "can_use_whatsapp_alerts":
            msg = (
                f"Accès restreint : {label} est réservé aux services d'astreinte des exploitants de réseau. "
                f"Veuillez passer à la formule « Régies & Exploitants AEP » pour activer ce canal."
            )
        elif feature_name == "can_use_critical_paths":
            msg = (
                f"Accès restreint : {label} nécessite une formule Bureau d'Études (BET) ou Régies & Exploitants. "
                f"La formule « {plan['name']} » est réservée à la simulation physique de base."
            )
        else:
            msg = f"Votre formule « {plan['name']} » n'inclut pas {label}."

        return False, msg

    return True, None


def check_network_size_quota(org: Optional[Organization], node_count: int) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si la taille du réseau (nombre de nœuds) respecte le quota du plan de l'organisation.
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    max_nodes = plan.get("max_nodes")

    if max_nodes is not None and node_count > max_nodes:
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
            msg = (
                f"Nombre maximum de projets atteint pour la formule « {plan['name']} » ({current_count}/{max_projects}). "
                f"Veuillez archiver un projet existant ou souscrire à une formule supérieure (BET ou Régies)."
            )
            return False, msg

    return True, None


def check_concurrent_simulations_quota(session: Session, org: Optional[Organization]) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si l'organisation n'a pas dépassé son quota de calculs simultanés en cours.
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    max_concurrent = plan.get("max_concurrent_simulations", 1)

    active_jobs = session.execute(
        select(func.count(Job.id)).where(
            Job.org_id == org.id,
            Job.status.in_(["queued", "running"]),
        )
    ).scalar() or 0

    if active_jobs >= max_concurrent:
        msg = (
            f"Limite de calculs simultanés atteinte pour la formule « {plan['name']} » ({active_jobs}/{max_concurrent}). "
            f"Veuillez patienter pendant la finalisation des simulations en cours ou passer à la formule supérieure."
        )
        return False, msg

    return True, None
