"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Met le schéma de la base au niveau du code, par les migrations de core/migrations (PostgreSQL et SQLite).
        Une base créée avant les migrations est reprise telle quelle : tables et colonnes manquantes ajoutées, données gardées.
"""

from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

logger = logging.getLogger(__name__)
logging.getLogger("alembic").setLevel(logging.WARNING)   # la version atteinte est déjà écrite ci-dessous

DOSSIER = Path(__file__).resolve().parent / "migrations"
VERROU = 20261225   # deux processus qui démarrent ensemble ne migrent pas en même temps


def _config(connexion: Connection | None = None) -> Config:
    config = Config()
    config.set_main_option("script_location", str(DOSSIER).replace("%", "%%"))
    config.attributes["connexion"] = connexion
    return config


def objet_suivi(objet, nom, genre, reflechi, compare_a) -> bool:
    """Une table présente en base mais absente du modèle (ex. `simulation_kpis`) n'est jamais proposée à la suppression."""
    return not (genre == "table" and reflechi and compare_a is None)


def version_attendue() -> str:
    return ScriptDirectory.from_config(_config()).get_current_head()


def version_actuelle(connexion: Connection) -> str | None:
    return MigrationContext.configure(connexion).get_current_revision()


def mettre_a_jour(moteur: Engine) -> bool:
    """Applique les migrations manquantes ; rend True si la base a changé de version."""
    attendue = version_attendue()
    with moteur.begin() as c:
        if c.dialect.name == "postgresql":
            c.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": VERROU})
        avant = version_actuelle(c)
        if avant == attendue:
            return False
        command.upgrade(_config(c), "head")
    logger.info("Schéma de la base : version %s (avant : %s)", attendue, avant or "aucune")
    return True


def ecarts(connexion: Connection) -> list:
    """Différences entre la base et le modèle ; vide si toutes les évolutions du modèle ont leur migration."""
    from core.models import Base
    contexte = MigrationContext.configure(connexion, opts={"include_object": objet_suivi, "compare_type": True})
    return compare_metadata(contexte, Base.metadata)
