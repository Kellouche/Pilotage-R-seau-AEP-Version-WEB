"""
Module core.auth_decorators : Décorateurs de contrôle d'accès multi-tenant et RBAC pour HydroPilot SaaS.
Conforme à ADR-0001 (Authentification & Isolation Multi-Tenant) et Règle d'or de cloisonnement (Section 3).
"""

from functools import wraps
import logging
from typing import Optional, Tuple, Any, Callable
from flask import request, jsonify, redirect, url_for, g, abort, render_template
from flask_login import current_user
from sqlalchemy import select

from core.database import get_db_session
from core.models import User, Organization, Membership, Project, ApiKey
from core.auth import authenticate_api_key

logger = logging.getLogger(__name__)

# Hiérarchie des rôles RBAC HydroPilot
ROLE_HIERARCHY = {
    "viewer": 10,
    "engineer": 20,
    "admin": 30,
    "owner": 40,
    "super_admin": 40,
}


def has_sufficient_role(current_role: str, required_role: str) -> bool:
    """Vérifie si current_role dispose d'au moins les privilèges de required_role."""
    curr = ROLE_HIERARCHY.get((current_role or "").lower(), 0)
    req = ROLE_HIERARCHY.get((required_role or "viewer").lower(), 10)
    return curr >= req


def resolve_actor() -> Tuple[Optional[Any], Optional[Organization], Optional[str]]:
    """
    Résout l'acteur de la requête courante.
    Priorité :
    1. Clé d'API Bearer via Authorization: Bearer hp_live_...
    2. Session Flask-Login courante (current_user)

    Returns:
        Tuple (actor, active_organization, role) ou (None, None, None)
    """
    # 1. Vérification d'une clé API Bearer
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if token.startswith("hp_live_"):
            with get_db_session() as session:
                res = authenticate_api_key(session, token)
                if res:
                    api_key, org = res
                    # Une clé d'API valide dispose d'un rôle équivalent selon son scope
                    role = "admin" if "admin" in api_key.scopes else "engineer" if "write" in api_key.scopes else "viewer"
                    return api_key, org, role

    # 2. Vérification session Flask-Login
    if current_user and current_user.is_authenticated:
        # Cas exclusif : l'Opérateur Plateforme / SuperAdmin n'est rattaché à aucun locataire client
        if getattr(current_user, "is_superadmin", False):
            return current_user, None, "superadmin"

        # L'utilisateur connecté possède une ou plusieurs organisations
        with get_db_session() as session:
            user = session.get(User, current_user.get_id())
            if user and user.memberships:
                req_org_id = request.headers.get("X-Organization-Id") or request.args.get("org_id")
                target_membership = None
                if req_org_id:
                    target_membership = next((m for m in user.memberships if m.org_id == req_org_id), None)
                if not target_membership:
                    target_membership = user.memberships[0]

                org = session.get(Organization, target_membership.org_id)
                role = target_membership.role
                if org:
                    _ = (org.id, org.name, org.slug, org.billing_plan)
                    session.expunge(org)
                if user:
                    _ = (user.id, user.email, user.full_name)
                    session.expunge(user)
                return user, org, role

        return current_user, None, "viewer"

    return None, None, None


def _wants_json() -> bool:
    """Détermine si le client attend une réponse JSON (API, fetch, ou client machine)."""
    return (
        request.is_json
        or request.path.startswith("/api/")
        or "application/json" in request.headers.get("Accept", "")
        or bool(request.headers.get("Authorization"))
    )


def require_auth(view_func: Callable) -> Callable:
    """
    Décorateur garantissant qu'un utilisateur connecté ou une clé API valide est présent.
    """
    @wraps(view_func)
    def decorated_view(*args: Any, **kwargs: Any):
        actor, org, role = resolve_actor()
        if not actor:
            if _wants_json():
                return jsonify({"error": "Non authentifié. Clé API ou session requise."}), 401
            return redirect(url_for("auth.login", next=request.full_path))

        g.actor = actor
        g.current_org = org
        g.current_role = role
        return view_func(*args, **kwargs)

    return decorated_view


def require_org_member(min_role: str = "viewer") -> Callable:
    """
    Décorateur vérifiant que l'acteur appartient à l'organisation demandée avec au moins min_role.
    """
    def decorator(view_func: Callable) -> Callable:
        @wraps(view_func)
        def decorated_view(*args: Any, **kwargs: Any):
            actor, org, role = resolve_actor()
            if not actor:
                if _wants_json():
                    return jsonify({"error": "Non authentifié."}), 401
                return redirect(url_for("auth.login", next=request.full_path))

            if not org or not has_sufficient_role(role, min_role):
                if _wants_json():
                    return jsonify({"error": "Privilèges insuffisants pour cette organisation."}), 403
                abort(403)

            g.actor = actor
            g.current_org = org
            g.current_role = role
            return view_func(*args, **kwargs)

        return decorated_view

    return decorator


def require_feature(feature_name: str) -> Callable:
    """
    Décorateur vérifiant que le plan d'abonnement de l'organisation active autorise la fonctionnalité métier demandée.
    (ex: 'can_use_energy_sonelgaz', 'can_use_critical_paths', 'can_use_whatsapp_alerts').
    """
    def decorator(view_func: Callable) -> Callable:
        @wraps(view_func)
        def decorated_view(*args: Any, **kwargs: Any):
            from flask import current_app
            actor, org, role = resolve_actor()
            if not actor:
                if current_app.config.get("AUTH_REQUIRED", False):
                    if _wants_json():
                        return jsonify({"error": "Non authentifié."}), 401
                    return redirect(url_for("auth.login", next=request.full_path))
                return view_func(*args, **kwargs)

            from core.quotas import check_feature_access
            allowed, _ = check_feature_access(org, feature_name)
            if not allowed:
                logger.info(
                    "Accès masqué à une ressource non souscrite (404) : org=%s plan=%s feature=%s",
                    getattr(org, "id", "none"),
                    getattr(org, "billing_plan", "none"),
                    feature_name,
                )
                if _wants_json():
                    return jsonify({"error": "Ressource introuvable."}), 404
                abort(404)

            g.actor = actor
            g.current_org = org
            g.current_role = role
            return view_func(*args, **kwargs)

        return decorated_view

    return decorator


def require_superadmin(view_func: Callable) -> Callable:
    """
    Décorateur réservant l'accès aux super-administrateurs de la plateforme HydroPilot SaaS.
    Règle d'invisibilité : retourne un code HTTP 404 strict si l'utilisateur n'est pas superadmin.
    """
    @wraps(view_func)
    def decorated_view(*args: Any, **kwargs: Any):
        actor, org, role = resolve_actor()
        if not actor:
            if _wants_json():
                return jsonify({"error": "Non authentifié."}), 401
            return redirect(url_for("auth.login", next=request.full_path))

        is_super = getattr(actor, "is_superadmin", False)
        if not is_super:
            logger.info("Tentative d'accès non autorisé à l'administration par user=%s (404)", getattr(actor, "id", "none"))
            if _wants_json():
                return jsonify({"error": "Ressource introuvable."}), 404
            abort(404)

        g.actor = actor
        g.current_org = org
        g.current_role = role
        return view_func(*args, **kwargs)

    return decorated_view


def require_collaborators_access(view_func: Callable) -> Callable:
    """
    Décorateur d'accès à l'espace de gestion des collaborateurs.
    Règle d'invisibilité : si l'acteur n'a pas le droit d'administrer (ex. rôle simple ingénieur/viewer,
    ou formule Académique), renvoie un code HTTP 404 strict pour masquer l'existence de la ressource.
    """
    @wraps(view_func)
    def decorated_view(*args: Any, **kwargs: Any):
        actor, org, role = resolve_actor()
        if not actor:
            if _wants_json():
                return jsonify({"error": "Non authentifié."}), 401
            return redirect(url_for("auth.login", next=request.full_path))

        from core.quotas import can_access_collaborators
        plan_name = getattr(org, "billing_plan", "education")
        if not can_access_collaborators(role, plan_name):
            logger.info(
                "Accès masqué à l'espace collaborateurs (404) : user=%s role=%s plan=%s",
                getattr(actor, "id", "none"),
                role,
                plan_name,
            )
            if _wants_json():
                return jsonify({"error": "Ressource introuvable."}), 404
            abort(404)

        g.actor = actor
        g.current_org = org
        g.current_role = role
        return view_func(*args, **kwargs)

    return decorated_view


def require_project_access(min_role: str = "viewer") -> Callable:
    """
    Décorateur de cloisonnement multi-tenant pour toutes les routes manipulant un projet.
    Vérifie :
    1. Authentification valide (session ou clé API)
    2. Existence du projet
    3. Appartenance du projet à l'organisation de l'utilisateur avec privilèges >= min_role.
    Règle d'or de sécurité : Si le projet appartient à une autre organisation, retourne 404 (non 403)
    pour prévenir l'énumération inter-tenant des ressources.
    """
    def decorator(view_func: Callable) -> Callable:
        @wraps(view_func)
        def decorated_view(*args: Any, **kwargs: Any):
            from flask import current_app
            actor, org, role = resolve_actor()
            if not actor:
                if current_app.config.get("AUTH_REQUIRED", False):
                    if _wants_json():
                        return jsonify({"error": "Non authentifié."}), 401
                    return redirect(url_for("auth.login", next=request.full_path))
                # En mode dev / test non restreint, continuer si anonyme
                return view_func(*args, **kwargs)

            # Extraction du project_id depuis kwargs ou arguments de route
            project_id = kwargs.get("project_id") or request.view_args.get("project_id") if request.view_args else None
            if not project_id:
                project_id = request.args.get("project_id") or request.form.get("project_id")

            if not project_id:
                if _wants_json():
                    return jsonify({"error": "Paramètre project_id manquant."}), 400
                abort(400)

            with get_db_session() as session:
                project = session.execute(
                    select(Project).where(
                        (Project.id == project_id) | (Project.slug == project_id)
                    )
                ).scalar_one_or_none()

                if project:
                    # Vérifier l'appartenance à la même organisation
                    if not org or project.org_id != org.id:
                        # Règle d'or : renvoyer 404 pour ne pas divulguer l'existence d'un projet tiers
                        logger.warning(
                            "Tentative d'accès inter-tenant bloquée : actor=%s org=%s projet_id=%s projet_org=%s",
                            getattr(actor, "id", "unknown"),
                            getattr(org, "id", "none"),
                            project_id,
                            project.org_id,
                        )
                        if _wants_json():
                            return jsonify({"error": f"Projet « {project_id} » introuvable."}), 404
                        abort(404)

                    if not has_sufficient_role(role, min_role):
                        logger.warning("Rôle insuffisant pour modifier le projet : role=%s required=%s", role, min_role)
                        if _wants_json():
                            return jsonify({"error": "Droits insuffisants sur ce projet."}), 403
                        abort(403)

                    g.project = project

            g.actor = actor
            g.current_org = org
            g.current_role = role
            return view_func(*args, **kwargs)

        return decorated_view

    return decorator
