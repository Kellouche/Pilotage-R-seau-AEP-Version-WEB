"""
Module de configuration 12-factor pour HydroPilot.

Fournit :
1. Les classes de configuration environnementales (DevConfig, StagingConfig, ProdConfig, TestConfig).
2. L'accès centralisé et sécurisé aux variables d'environnement.
3. La validation stricte des secrets en production (aucun secret par défaut).
4. La compatibilité descendante pour l'analyse des arguments CLI existants.
"""

import argparse
import json
import os
from datetime import timedelta
from pathlib import Path
from typing import Dict, Any, Optional

try:
    from dotenv import load_dotenv
    # Charge le fichier .env si présent à la racine du dépôt. Un processus de calcul reçoit l'environnement du
    # serveur, base de repli comprise (core/processus_epanet.py) : relire .env l'écraserait.
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if os.environ.get("HYDROPILOT_ENV_CHARGE") == "1":
        pass
    elif env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
    else:
        load_dotenv(override=True)
except ImportError:
    pass

from core.hydraulic_audit import DEFAULT_HYDRAULIC_AUDIT_PATH
from core.network_map import DEFAULT_NETWORK_MAP_FUTURE_PATH, DEFAULT_NETWORK_MAP_PATH
from core.performance_curves import DEFAULT_PRESSURE_VELOCITY_DIR
from core.reporting import (
    DEFAULT_DECISION_REPORT_PATH,
    DEFAULT_EXPLOIT_LOG_PATH,
    DEFAULT_TECH_LOG_PATH,
)
from core.simulation_profiles import available_profiles


# ---------------------------------------------------------------------------
# 12-Factor Application Configuration Classes
# ---------------------------------------------------------------------------

class BaseConfig:
    """Configuration de base commune à tous les environnements."""
    
    ENVIRONMENT = "base"
    DEBUG = False
    TESTING = False
    
    # Sécurité web & Sessions Flask
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    # Toute route non publique exige un acteur authentifié (session ou clé d'API).
    # Volontairement non réglable par variable d'environnement.
    AUTH_REQUIRED = True
    # Organisation autorisée à ouvrir les projets présents uniquement sur disque (vide = refus).
    ORG_PROJETS_LOCAUX = os.environ.get("ORG_PROJETS_LOCAUX", "")
    # Nombre maximal de processus EPANET simultanés par processus serveur (ex. 2 gunicorn = jusqu'à 4).
    EPANET_PROCESSUS_MAX = int(os.environ.get("EPANET_PROCESSUS_MAX", 2))
    # Simulations simultanées par processus serveur ; les suivantes attendent leur tour.
    SIMULATIONS_PROCESSUS_MAX = int(os.environ.get("SIMULATIONS_PROCESSUS_MAX", 1))
    # Durée maximale d'une simulation, hors attente.
    DELAI_SIMULATION_S = int(os.environ.get("DELAI_SIMULATION_S", 3600))
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))  # 16 MB max upload
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", "uploads")
    # Vrai : les simulations sont confiées au processus core.worker et survivent à un redémarrage du site.
    # Il faut alors un worker en marche qui partage la base et le dossier projects/ ; sinon elles attendent sans fin.
    CALCULS_PAR_WORKER = os.environ.get("CALCULS_PAR_WORKER", "false").strip().lower() in ("true", "1", "oui")
    # Demandes par compte et par dix minutes : lancements de calcul, puis exports et imports de fichiers.
    CALCULS_PAR_10_MIN = int(os.environ.get("CALCULS_PAR_10_MIN", 30))
    FICHIERS_PAR_10_MIN = int(os.environ.get("FICHIERS_PAR_10_MIN", 60))
    JSON_AS_ASCII = False
    # Durée du cookie « Rester connecté » (Flask-Login, 365 jours par défaut) : alignée sur le
    # libellé de la page de connexion (templates/auth/login.html).
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    # Cookies illisibles par les scripts, et jamais joints à une écriture venue d'un autre site.
    SESSION_COOKIE_HTTPONLY = REMEMBER_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = REMEMBER_COOKIE_SAMESITE = "Lax"
    # Mandataires de confiance devant le serveur : adresse du visiteur et HTTPS lus dans leurs en-têtes (0 = aucun).
    NB_PROXYS = int(os.environ.get("NB_PROXYS", 0))
    
    # Base de données PostgreSQL
    POSTGRES_USER = os.environ.get("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "mysecretpassword")
    POSTGRES_HOST = os.environ.get("POSTGRES_HOST", "localhost")
    POSTGRES_PORT = os.environ.get("POSTGRES_PORT", "5440")
    POSTGRES_DB = os.environ.get("POSTGRES_DB", "postgres")
    
    # URL SQLAlchemy (si DATABASE_URL est fournie, elle a priorité)
    DATABASE_URL = os.environ.get("DATABASE_URL")
    
    @classmethod
    def get_database_url(cls) -> str:
        if cls.DATABASE_URL:
            return cls.DATABASE_URL
        return f"postgresql://{cls.POSTGRES_USER}:{cls.POSTGRES_PASSWORD}@{cls.POSTGRES_HOST}:{cls.POSTGRES_PORT}/{cls.POSTGRES_DB}"
    
    # Stockage des artefacts (local ou S3 / MinIO)
    STORAGE_BACKEND = os.environ.get("STORAGE_BACKEND", "local")  # 'local' ou 's3'
    STORAGE_LOCAL_ROOT = os.environ.get("STORAGE_LOCAL_ROOT", "projects")
    S3_ENDPOINT_URL = os.environ.get("S3_ENDPOINT_URL", "")  # ex: http://localhost:9000 pour MinIO
    S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME", "hydropilot-artifacts")
    S3_ACCESS_KEY_ID = os.environ.get("S3_ACCESS_KEY_ID", "")
    S3_SECRET_ACCESS_KEY = os.environ.get("S3_SECRET_ACCESS_KEY", "")
    S3_REGION_NAME = os.environ.get("S3_REGION_NAME", "eu-west-3")
    
    # File de jobs asynchrones (Redis / Celery)
    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    
    # Notifications WhatsApp (Twilio)
    TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
    TWILIO_WHATSAPP_FROM = os.environ.get("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
    WHATSAPP_TARGET = os.environ.get("WHATSAPP_TARGET", "")

    @classmethod
    def validate(cls) -> None:
        """Méthode de validation des paramètres requise avant mise en service."""
        pass


class DevConfig(BaseConfig):
    """Configuration pour le développement local."""
    ENVIRONMENT = "development"
    DEBUG = True
    TESTING = False


class TestConfig(BaseConfig):
    """Configuration pour la suite de tests automatisés (isolée en mémoire vive)."""
    ENVIRONMENT = "testing"
    DEBUG = False
    TESTING = True
    # En test, on utilise un chemin d'upload isolé
    UPLOAD_FOLDER = "tests/fixtures/uploads"
    # Base de données isolée en mémoire vive (ne pollue jamais la base de travail/production)
    DATABASE_URL = "sqlite:///:memory:"

    @classmethod
    def get_database_url(cls) -> str:
        return "sqlite:///:memory:"


class StagingConfig(BaseConfig):
    """Configuration pour l'environnement d'essai / pré-production."""
    ENVIRONMENT = "staging"
    DEBUG = False
    TESTING = False


# Valeurs écrites dans le dépôt jusqu'au 25/12/2026 (docker-compose.yml) : publiques, donc refusées en production.
SECRETS_PUBLIES = ("hydropilot_prod_secret_key_change_in_real_prod_2026", "hydropilot_secret_2026", "minioadmin_secret_2026")


class ProdConfig(BaseConfig):
    """Configuration pour la production (règles de sécurité strictes)."""
    ENVIRONMENT = "production"
    DEBUG = False
    TESTING = False
    # Cookies réservés à HTTPS ; COOKIES_HTTPS=false pour un site servi en clair sur un réseau interne.
    SESSION_COOKIE_SECURE = REMEMBER_COOKIE_SECURE = os.environ.get("COOKIES_HTTPS", "true").strip().lower() not in ("false", "0", "non")

    @classmethod
    def validate(cls) -> None:
        """Échoue immédiatement au démarrage si un secret critique manque ou est par défaut."""
        errors = []
        
        # 1. Secret Key Flask
        if not cls.SECRET_KEY or cls.SECRET_KEY in ("dev-secret-key-change-in-production", "secret", "changeme"):
            errors.append("SECRET_KEY est manquante ou utilise une valeur de développement non sécurisée.")
            
        # 2. Mot de passe BDD
        if not cls.DATABASE_URL:
            if not cls.POSTGRES_PASSWORD or cls.POSTGRES_PASSWORD in ("mysecretpassword", "postgres", "password"):
                errors.append("POSTGRES_PASSWORD est manquant ou utilise le mot de passe par défaut faible.")

        # 3. Secrets publiés dans le dépôt : clé de session, base, stockage
        valeurs = {
            "SECRET_KEY": cls.SECRET_KEY,
            "DATABASE_URL / POSTGRES_PASSWORD": f"{cls.DATABASE_URL or ''} {cls.POSTGRES_PASSWORD or ''}",
            "S3_SECRET_ACCESS_KEY": cls.S3_SECRET_ACCESS_KEY or os.environ.get("AWS_SECRET_ACCESS_KEY", ""),
        }
        for nom, valeur in valeurs.items():
            if any(publie in (valeur or "") for publie in SECRETS_PUBLIES):
                errors.append(f"{nom} utilise une valeur publiée dans le dépôt : à remplacer (docs/16_RUNBOOK_PLATEFORME.md, § 5).")

        # 4. Garde d'accès globale
        if not cls.AUTH_REQUIRED:
            errors.append("AUTH_REQUIRED doit rester vrai en production.")
                
        if errors:
            msg = "Erreur fatale de configuration de Production (12-factor) :\n  - " + "\n  - ".join(errors)
            raise ValueError(msg)


# Registre des configurations disponibles
CONFIG_MAP = {
    "development": DevConfig,
    "dev": DevConfig,
    "testing": TestConfig,
    "test": TestConfig,
    "staging": StagingConfig,
    "production": ProdConfig,
    "prod": ProdConfig,
}


def get_config(env_name: Optional[str] = None):
    """
    Retourne la classe de configuration active selon les variables d'environnement.
    Ordre de détection :
    1. Paramètre `env_name` explicite
    2. Variable `FLASK_ENV`
    3. Variable `ENVIRONMENT`
    4. Défaut : 'development'
    """
    selected_name = env_name or os.environ.get("ENVIRONMENT") or os.environ.get("FLASK_ENV") or "development"
    config_cls = CONFIG_MAP.get(selected_name.lower(), DevConfig)
    
    # Valider systématiquement si on est en prod
    if issubclass(config_cls, ProdConfig) or config_cls.ENVIRONMENT == "production":
        config_cls.validate()
        
    return config_cls


# ---------------------------------------------------------------------------
# Compatibilité descendante (CLI & Orchestration)
# ---------------------------------------------------------------------------

CONFIG_KEYS = [
    "project",
    "scenario_name",
    "inp",
    "pump_id",
    "node_id",
    "mode_pompe",
    "seuil",
    "seuil_max",
    "seuil_vitesse_min",
    "seuil_vitesse_max",
    "speed_start",
    "speed_min",
    "speed_max",
    "speed_step",
    "time_step_s",
    "etat_start",
    "max_rounds",
    "log_technique",
    "log_exploitation",
    "rapport_decision",
    "rapport_listing_non_conformites",
    "generer_listing_non_conformites",
    "seuil_listing_non_conformites",
    "carte_reseau",
    "carte_reseau_futur",
    "seuil_recurrence_pression",
    "seuil_recurrence_energie",
    "seuil_recurrence_vitesse",
    "courbes_dir",
    "skip_courbes",
    "comparatif_scope",
    "rapport_audit_hydraulique",
    "skip_audit_hydraulique",
    "console_compact",
    "scenarios_dir",
]


def load_config_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_parser():
    parser = argparse.ArgumentParser(
        description="Orchestration multi-agents Énergie <-> Pression pour aide à la décision."
    )
    parser.add_argument("--inp", default="data/reseau_test.inp", help="Chemin du fichier .inp")
    parser.add_argument("--project", default=None, help="Répertoire projet (projects/<nom>).")

    parser.add_argument("--scenario-name", default=None, help="Nom du scenario utilise pour cette simulation.")
    parser.add_argument("--pump-id", default=None, help="ID de la pompe (auto si omis)")
    parser.add_argument("--node-id", default=None, help="Nœud focus (auto si omis)")
    parser.add_argument("--mode-pompe", choices=["onoff", "speed"], default="onoff")
    parser.add_argument("--seuil", type=float, default=20.0)
    parser.add_argument("--seuil-max", type=float, default=70.0)
    parser.add_argument("--seuil-vitesse-min", type=float, default=0.30)
    parser.add_argument("--seuil-vitesse-max", type=float, default=2.00)
    parser.add_argument("--speed-start", type=float, default=0.80)
    parser.add_argument("--speed-min", type=float, default=0.40)
    parser.add_argument("--speed-max", type=float, default=1.20)
    parser.add_argument("--speed-step", type=float, default=0.05)
    parser.add_argument("--time-step-s", type=float, default=0.0, help="Pas de temps hydraulique en secondes (0 = INP)")
    parser.add_argument("--etat-start", type=int, default=1)
    parser.add_argument("--max-rounds", type=int, default=8)
    parser.add_argument("--list-elements", action="store_true")
    parser.add_argument("--log-technique", default=DEFAULT_TECH_LOG_PATH)
    parser.add_argument("--log-exploitation", default=DEFAULT_EXPLOIT_LOG_PATH)
    parser.add_argument("--rapport-decision", default=DEFAULT_DECISION_REPORT_PATH)
    parser.add_argument("--rapport-listing-non-conformites", default="reports/rapports/non_conformites_listing.txt")
    parser.add_argument("--generer-listing-non-conformites", action="store_true")
    parser.add_argument("--seuil-listing-non-conformites", type=float, default=20.0)
    parser.add_argument("--carte-reseau", default=DEFAULT_NETWORK_MAP_PATH)
    parser.add_argument("--carte-reseau-futur", default=DEFAULT_NETWORK_MAP_FUTURE_PATH)
    parser.add_argument("--seuil-recurrence-pression", type=float, default=0.20)
    parser.add_argument("--seuil-recurrence-energie", type=float, default=0.20)
    parser.add_argument("--seuil-recurrence-vitesse", type=float, default=0.20)
    parser.add_argument("--courbes-dir", default=DEFAULT_PRESSURE_VELOCITY_DIR)
    parser.add_argument("--skip-courbes", action="store_true")
    parser.add_argument("--comparatif-scope", choices=["demand-only", "all"], default="demand-only")
    parser.add_argument("--rapport-audit-hydraulique", default=DEFAULT_HYDRAULIC_AUDIT_PATH)
    parser.add_argument("--skip-audit-hydraulique", action="store_true")
    parser.add_argument("--profile", choices=available_profiles(), default=None)
    parser.add_argument("--config-json", default=None)
    parser.add_argument("--save-config-json", default=None)
    parser.add_argument("--launcher", action="store_true")
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--no-console-output", action="store_true")
    parser.add_argument("--console-compact", action="store_true")
    return parser
