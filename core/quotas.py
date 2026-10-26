#!/usr/bin/env python3
"""
Module core.quotas : Gestion et contrôle des quotas par plan d'abonnement pour HydroPilot SaaS.
Conforme à la Fiche Produit (docs/14_FICHE_PRODUIT_CADRAGE.md) et aux Plans Tarifaires (docs/15_PLANS_TARIFAIRES.md).
"""

from typing import Dict, Any, Optional, Tuple
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from core.models import Organization, Project, Job, UsageCounter


PLAN_LIMITS: Dict[str, Dict[str, Any]] = {
    "decouverte": {
        "name": "Découverte (Gratuit)",
        "max_nodes": 150,
        "max_concurrent_simulations": 1,
        "max_projects": 3,
        "max_simulations_per_month": 20,
        "allows_advanced_curves": False,
        "allows_export_word": False,
    },
    "academique": {
        "name": "Académique & Recherche",
        "max_nodes": 500,
        "max_concurrent_simulations": 1,
        "max_projects": 10,
        "max_simulations_per_month": 100,
        "allows_advanced_curves": True,
        "allows_export_word": True,
    },
    "pro": {
        "name": "Professionnel",
        "max_nodes": 1500,
        "max_concurrent_simulations": 3,
        "max_projects": 25,
        "max_simulations_per_month": 300,
        "allows_advanced_curves": True,
        "allows_export_word": True,
    },
    "entreprise": {
        "name": "Entreprise & Régies Publiques",
        "max_nodes": None,  # Illimité
        "max_concurrent_simulations": 10,
        "max_projects": None,  # Illimité
        "max_simulations_per_month": None,  # Illimité
        "allows_advanced_curves": True,
        "allows_export_word": True,
    },
}


def get_plan_limits(plan_name: Optional[str]) -> Dict[str, Any]:
    """Retourne les limites configurées pour un plan donné (défaut: decouverte)."""
    norm = (plan_name or "decouverte").strip().lower()
    return PLAN_LIMITS.get(norm, PLAN_LIMITS["decouverte"])


def check_network_size_quota(org: Optional[Organization], node_count: int) -> Tuple[bool, Optional[str]]:
    """
    Vérifie si la taille du réseau (nombre de nœuds) respecte le quota du plan de l'organisation.

    Returns:
        Tuple (is_allowed, error_message)
    """
    if not org:
        return True, None

    plan = get_plan_limits(org.billing_plan)
    max_nodes = plan.get("max_nodes")

    if max_nodes is not None and node_count > max_nodes:
        msg = (
            f"Quota dépassé pour la formule « {plan['name']} » : ce réseau comporte {node_count} nœuds, "
            f"alors que votre plan est limité à {max_nodes} nœuds maximum. "
            f"Veuillez passer à la formule Professionnel ou Entreprise pour analyser ce réseau."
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
                f"Veuillez archiver ou supprimer un projet existant, ou souscrire à une formule supérieure."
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
