"""
Module pour la gestion de la base de données (PostgreSQL / SQLite fallback).

Centralise la configuration SQLAlchemy 2.0, les sessions et l'initialisation des tables.
"""

from contextlib import contextmanager
import json
import logging
import os
from typing import Generator, Optional

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from core.app_config import get_config
from core.models import Base

logger = logging.getLogger("hydropilot.database")

MOT_DE_PASSE_DEV = "Admin2026!"

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker] = None
_current_db_url: Optional[str] = None


def reset_db_engine() -> None:
    """Réinitialise le moteur singleton pour forcer la reconnexion."""
    global _engine, _session_factory, _current_db_url
    if _engine is not None:
        try:
            _engine.dispose()
        except Exception:
            pass
    _engine = None
    _session_factory = None
    _current_db_url = None


def url_de_repli() -> Optional[str]:
    """Adresse SQLite si le serveur s'est replié dessus, sinon None. Transmise aux processus de calcul,
    pour qu'ils n'attendent pas à leur tour une base PostgreSQL déjà reconnue injoignable."""
    return _current_db_url if (_current_db_url or "").startswith("sqlite") else None


def get_db_engine(url_override: Optional[str] = None, echo: bool = False) -> Engine:
    """
    Retourne le moteur SQLAlchemy (singleton réutilisable).
    En test/dev sans Postgres actif, permet le repli automatique sur SQLite.
    """
    global _engine, _session_factory, _current_db_url

    config = get_config()
    db_url = url_override or os.environ.get("DATABASE_URL") or config.get_database_url()

    if _engine is not None and url_override is None and _current_db_url == db_url:
        return _engine

    if _engine is not None:
        try:
            _engine.dispose()
        except Exception:
            pass
        _engine = None
        _session_factory = None

    try:
        # Configuration avec pool_pre_ping pour résilience des connexions
        engine = create_engine(
            db_url,
            echo=echo,
            pool_pre_ping=True if not db_url.startswith("sqlite") else False,
        )
        # Tester la connexion
        with engine.connect():
            pass
        _engine = engine
        _current_db_url = db_url
        _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
        return _engine
    except Exception as e:
        # En production, une base locale vide ferait disparaître les comptes et perdrait les saisies :
        # l'erreur est levée, et la connexion retentée à la prochaine demande.
        if get_config().ENVIRONMENT == "production":
            logger.error("Base de données de production injoignable : %s", type(e).__name__)
            raise
        logger.warning("Connexion PostgreSQL impossible (%s). Repli sur le fichier SQLite hydropilot_local.db.", e)
        fallback_url = "sqlite:///hydropilot_local.db"
        engine = create_engine(fallback_url, echo=echo)
        _engine = engine
        _current_db_url = fallback_url
        _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
        return _engine


def get_session_factory(engine: Optional[Engine] = None) -> sessionmaker:
    """Retourne la factory de session SQLAlchemy."""
    global _session_factory
    if _session_factory is None or engine is not None:
        eng = engine or get_db_engine()
        _session_factory = sessionmaker(bind=eng, expire_on_commit=False)
    return _session_factory


@contextmanager
def get_db_session(engine: Optional[Engine] = None) -> Generator[Session, None, None]:
    """Fournit un gestionnaire de contexte transactionnel pour les sessions."""
    factory = get_session_factory(engine)
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _identifiants_superadmin(production: bool) -> Optional[tuple[str, str]]:
    """(adresse, mot de passe) du premier super-administrateur, ou None si la production ne les fournit pas."""
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    mot_de_passe = os.environ.get("ADMIN_PASSWORD", "")
    if production:
        # Le mot de passe de développement est lisible dans le dépôt : il ne protège rien.
        if not email or not mot_de_passe or mot_de_passe == MOT_DE_PASSE_DEV:
            return None
        return email, mot_de_passe
    return email or "kellouche@test-hydropilot.com", mot_de_passe or MOT_DE_PASSE_DEV


def init_db(engine: Optional[Engine] = None, production: bool = False) -> None:
    """Crée toutes les tables définies dans Base si elles n'existent pas encore et applique les ajouts de colonnes."""
    eng = engine or get_db_engine()
    Base.metadata.create_all(bind=eng)

    # Pour SQLite local dev/tests : migration automatique des colonnes manquantes
    if eng.dialect.name == "sqlite":
        from sqlalchemy import text
        with eng.connect() as conn:
            try:
                cols = [r[1] for r in conn.execute(text("PRAGMA table_info(organizations)")).fetchall()]
                if cols and "billing_status" not in cols:
                    conn.execute(text("ALTER TABLE organizations ADD COLUMN billing_status VARCHAR(50) DEFAULT 'trial'"))
                if cols and "license_valid_until" not in cols:
                    conn.execute(text("ALTER TABLE organizations ADD COLUMN license_valid_until DATETIME"))

                cols_po = [r[1] for r in conn.execute(text("PRAGMA table_info(purchase_orders)")).fetchall()]
                if cols_po and "activated_at" not in cols_po:
                    conn.execute(text("ALTER TABLE purchase_orders ADD COLUMN activated_at DATETIME"))
                if cols_po and "activation_deadline" not in cols_po:
                    conn.execute(text("ALTER TABLE purchase_orders ADD COLUMN activation_deadline DATETIME"))
                conn.commit()
            except Exception as e:
                logger.warning("Migration SQLite auto-colonne non bloquante : %s", e)

    # Initialisation automatique du compte SuperAdmin initial en production (si aucun superadmin n'existe)
    try:
        from core.auth import hash_password
        from core.models import User
        from sqlalchemy import select
        identifiants = _identifiants_superadmin(production)
        admin_name = os.environ.get("ADMIN_NAME", "Dr Kellouche").strip()

        with Session(bind=eng) as session:
            superadmin_exists = session.execute(
                select(User).where(User.is_superadmin.is_(True))
            ).scalars().first()

            if not superadmin_exists and identifiants is None:
                logger.error(
                    "Aucun super-administrateur créé : définir ADMIN_EMAIL et un ADMIN_PASSWORD "
                    "propre à cette installation, puis redémarrer."
                )
            elif not superadmin_exists:
                admin_email, admin_password = identifiants
                existing_user = session.execute(
                    select(User).where(User.email == admin_email)
                ).scalar_one_or_none()

                if existing_user:
                    existing_user.is_superadmin = True
                    existing_user.is_active = True
                    existing_user.email_verified = True
                else:
                    new_admin = User(
                        email=admin_email,
                        password_hash=hash_password(admin_password),
                        full_name=admin_name,
                        is_superadmin=True,
                        is_active=True,
                        email_verified=True,
                    )
                    session.add(new_admin)
                session.commit()
                logger.info("Compte SuperAdmin initial vérifié/créé : %s", admin_email)
    except Exception as e:
        logger.warning("Vérification du compte superadmin initial ignorée : %s", e)

    logger.info("Schéma de base de données synchronisé.")


def write_kpis_to_db(df: pd.DataFrame, table_name: str = "simulation_kpis"):
    """
    Écrit un DataFrame pandas dans une table de la base de données (rétro-compatibilité).
    """
    if df.empty:
        logger.info("Le DataFrame de KPIs est vide, rien à enregistrer.")
        return

    engine = get_db_engine()
    try:
        for col in df.columns:
            if df[col].apply(lambda x: isinstance(x, (dict, list))).any():
                df[col] = df[col].apply(lambda x: json.dumps(x) if isinstance(x, (dict, list)) else x)

        df.to_sql(table_name, engine, if_exists="append", index=False)
        logger.info("KPIs enregistrés avec succès dans la table '%s'.", table_name)
    except Exception as e:
        logger.error("Erreur lors de l'écriture des KPIs dans la base de données : %s", e)
