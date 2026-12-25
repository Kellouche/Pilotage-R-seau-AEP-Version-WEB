"""
Package hydropilot : Application Factory Flask pour le produit SaaS HydroPilot.
"""

import logging
import os
from pathlib import Path
from typing import Optional, Union, Dict, Any, Type

import matplotlib
matplotlib.use('Agg')

from flask import Flask
from flask_login import LoginManager

from core.adresse_site import signaler_reglages_absents
from core.app_config import get_config, BaseConfig
from core.database import init_db
from core.journalisation import configurer, installer
from web_core import ALL_BLUEPRINTS

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Veuillez vous connecter pour accéder à cette page."
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id: str):
    from core.database import get_session_factory
    from core.auth import session_valable
    from core.models import User
    try:
        identifiant, _, empreinte = str(user_id).partition("|")
        session = get_session_factory()()
        user = session.get(User, identifiant)
        # Compte désactivé, ou mot de passe changé depuis l'ouverture de cette session : elle est fermée.
        if user and not (user.is_active and session_valable(empreinte, user.password_hash)):
            user = None
        if user:
            _ = (user.id, user.email, user.full_name, user.is_active, user.is_superadmin, user.locale)
            session.expunge(user)
        session.close()
        return user
    except Exception as e:
        logging.getLogger(__name__).warning("Erreur chargement utilisateur %s : %s", user_id, e)
        return None


def create_app(config: Optional[Union[str, Type[BaseConfig], Dict[str, Any]]] = None) -> Flask:
    """
    Application Factory pour HydroPilot.

    Args:
        config: Nom d'environnement ('development', 'testing', 'production'),
                classe de configuration (ex: TestConfig), dictionnaire, ou None (auto).

    Returns:
        Instance Flask configurée avec tous ses blueprints enregistrés.
    """
    # Déterminer la racine du dépôt pour templates et assets
    repo_root = Path(__file__).resolve().parent.parent

    app = Flask(
        "hydropilot",
        root_path=str(repo_root),
        template_folder=str(repo_root / "templates"),
        static_folder=str(repo_root / "static"),
    )

    # Résolution de la configuration 12-factor
    if config is None:
        cfg = get_config()
        app.config.from_object(cfg)
    elif isinstance(config, str):
        cfg = get_config(config)
        app.config.from_object(cfg)
    elif isinstance(config, type) and issubclass(config, BaseConfig):
        app.config.from_object(config)
    elif isinstance(config, dict):
        app.config.from_mapping(config)
    else:
        app.config.from_object(config)

    configurer(production=app.config.get("ENVIRONMENT") == "production")
    installer(app)
    if app.config.get("ENVIRONMENT") == "production":
        signaler_reglages_absents()

    # Répertoires nécessaires
    upload_folder = app.config.get("UPLOAD_FOLDER", "uploads")
    os.makedirs(upload_folder, exist_ok=True)
    os.makedirs("projects", exist_ok=True)
    os.makedirs("static/css", exist_ok=True)
    os.makedirs("static/js", exist_ok=True)
    os.makedirs("templates", exist_ok=True)

    # En-têtes HTTP (UTF-8 automatique pour JSON et texte)
    @app.after_request
    def force_utf8_charset(response):
        content_type = str(response.headers.get("Content-Type", ""))
        if not content_type:
            return response
        lowered = content_type.lower()
        text_like = (
            lowered.startswith("text/")
            or lowered.startswith("application/json")
            or lowered.startswith("application/javascript")
        )
        if text_like and "charset=" not in lowered:
            response.headers["Content-Type"] = f"{content_type}; charset=utf-8"
        # Une page gardée par le navigateur ressortirait au retour en arrière dans son ancienne version
        # (et après une déconnexion) : elle est toujours redemandée au serveur.
        if lowered.startswith("text/html") and "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        return response

    from hydropilot.compression import compresser_json
    app.after_request(compresser_json)

    # Initialisation de la base de données et de l'authentification Flask-Login
    try:
        init_db(production=app.config.get("ENVIRONMENT") == "production")
    except Exception as e:
        app.logger.warning("Erreur non bloquante lors de init_db: %s", e)
    # Un calcul coupé par l'arrêt précédent du serveur est clos « interrompu » dès le redémarrage.
    try:
        from core.avis_fin import avertir_interrompus
        from core.jobs import clore_travaux_interrompus
        clore_travaux_interrompus()
        avertir_interrompus()
    except Exception as e:
        app.logger.warning("Clôture des calculs interrompus impossible : %s", e)
    # Injection du contexte multi-tenant (organisation active, rôle, fonctionnalités autorisées et statut démo)
    from core.acces_projet import lecture_seule
    app.jinja_env.globals['lecture_seule'] = lecture_seule

    @app.context_processor
    def inject_tenant_context():
        from core.auth_decorators import resolve_actor
        from core.quotas import get_organization_features, can_access_collaborators, get_trial_status
        try:
            actor, org, role = resolve_actor()
            is_super = getattr(actor, "is_superadmin", False)
            plan_name = getattr(org, "billing_plan", "trial")
            t_status = get_trial_status(org) if not is_super else {"is_trial": False, "days_remaining": 0, "is_expired": False, "total_days": 0}
            return {
                "current_org": org if not is_super else None,
                "current_role": role if not is_super else "superadmin",
                "current_features": get_organization_features(org) if not is_super else {},
                "can_manage_collaborators": can_access_collaborators(role, plan_name) if not is_super else False,
                "trial_status": t_status,
                "app_env": app.config.get("ENVIRONMENT", "development"),
            }
        except Exception:
            return {
                "current_org": None,
                "current_role": "viewer",
                "current_features": get_organization_features(None),
                "can_manage_collaborators": False,
                "trial_status": {"is_trial": False, "days_remaining": 0, "is_expired": False, "total_days": 14},
                "app_env": app.config.get("ENVIRONMENT", "development"),
            }

    login_manager.init_app(app)
    from core.protections_http import installer_protections
    installer_protections(app)
    from core.garde_acces import installer_garde
    installer_garde(app)
    from core.limite_actions import installer_limite_actions
    installer_limite_actions(app)
    from hydropilot.pages_erreur import installer_pages_erreur
    installer_pages_erreur(app)

    # Enregistrement des Blueprints modulaires
    for bp in ALL_BLUEPRINTS:
        if bp.name not in app.blueprints:
            app.register_blueprint(bp)

    # Alias d'endpoints pour rétro-compatibilité des templates/redirections existants
    legacy_aliases = {
        "dashboard": "report.dashboard",
        "report": "report.report",
        "view_text_report": "report.view_text_report",
        "index": "misc.index",
        "list_projects": "projects.list_projects",
        "projects_list": "projects.projects_list",
    }
    for alias, target in legacy_aliases.items():
        if target in app.view_functions and alias not in app.view_functions:
            app.view_functions[alias] = app.view_functions[target]

    def _legacy_url_build_error_handler(error, endpoint, values):
        if endpoint in legacy_aliases:
            from flask import url_for
            target = legacy_aliases[endpoint]
            return url_for(target, **values)
        raise error

    app.url_build_error_handlers.append(_legacy_url_build_error_handler)

    return app


__all__ = ["create_app"]
