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
from alembic.util import CommandError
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


class BaseIncompatible(RuntimeError):
    """La base vient d'une version plus récente, et il y manque ce dont ce code a besoin."""


def objet_suivi(objet, nom, genre, reflechi, compare_a) -> bool:
    """Une table présente en base mais absente du modèle (ex. `simulation_kpis`) n'est jamais proposée à la suppression."""
    return not (genre == "table" and reflechi and compare_a is None)


def version_attendue() -> str:
    return ScriptDirectory.from_config(_config()).get_current_head()


def version_actuelle(connexion: Connection) -> str | None:
    return MigrationContext.configure(connexion).get_current_revision()


def _version_connue(version: str) -> bool:
    try:
        return ScriptDirectory.from_config(_config()).get_revision(version) is not None
    except CommandError:
        return False


def _incompatibilites(connexion: Connection) -> list[str]:
    """Ce qui empêche ce code de travailler sur une base plus récente : objet disparu, ou colonne obligatoire qu'il ignore."""
    manques = []
    for e in ecarts(connexion):
        if not isinstance(e, tuple):
            continue
        if e[0] == "add_table":
            manques.append(f"table {e[1].name} absente")
        elif e[0] == "add_column":
            manques.append(f"colonne {e[2]}.{e[3].name} absente")
        elif e[0] == "remove_column" and not e[3].nullable and e[3].server_default is None:
            manques.append(f"colonne {e[2]}.{e[3].name} obligatoire et inconnue de ce code")
    return manques


def mettre_a_jour(moteur: Engine) -> bool:
    """
    Applique les migrations manquantes ; rend True si la base a changé de version.
    Une base plus récente que le code (retour à une version antérieure) n'est jamais modifiée : le serveur démarre si tout ce
    dont il a besoin s'y trouve, sinon BaseIncompatible dit ce qui manque.
    """
    attendue = version_attendue()
    with moteur.begin() as c:
        if c.dialect.name == "postgresql":
            c.execute(text("SELECT pg_advisory_xact_lock(:n)"), {"n": VERROU})
        avant = version_actuelle(c)
        if avant == attendue:
            return False
        if avant and not _version_connue(avant):
            manques = _incompatibilites(c)
            if manques:
                raise BaseIncompatible(f"Base en version {avant}, plus récente que ce code ({attendue}) : {' ; '.join(manques)}. "
                                       "Remettre la version récente du code ou restaurer la sauvegarde d'avant la mise à jour.")
            logger.warning("Base en version %s, plus récente que ce code (%s) : laissée telle quelle.", avant, attendue)
            return False
        command.upgrade(_config(c), "head")
    logger.info("Schéma de la base : version %s (avant : %s)", attendue, avant or "aucune")
    return True


def ecarts(connexion: Connection) -> list:
    """Différences entre la base et le modèle ; vide si toutes les évolutions du modèle ont leur migration."""
    from core.models import Base
    contexte = MigrationContext.configure(connexion, opts={"include_object": objet_suivi, "compare_type": True})
    return compare_metadata(contexte, Base.metadata)
