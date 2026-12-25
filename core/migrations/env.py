"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Point d'entrée d'Alembic. La connexion est fournie par core/schema_base.py, ou ouverte ici depuis la ligne de commande.
"""

from alembic import context

from core.models import Base
from core.schema_base import objet_suivi


def _migrer(connexion) -> None:
    # render_as_batch : SQLite ne sait pas modifier une colonne ; Alembic recopie alors la table.
    context.configure(connection=connexion, target_metadata=Base.metadata, include_object=objet_suivi,
                      render_as_batch=connexion.dialect.name == "sqlite", compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


connexion = context.config.attributes.get("connexion")
if context.is_offline_mode():
    raise SystemExit("Mode hors ligne non pris en charge : la première migration doit lire la base existante.")
if connexion is not None:
    _migrer(connexion)
else:
    from core.database import get_db_engine
    with get_db_engine().begin() as c:
        _migrer(c)
