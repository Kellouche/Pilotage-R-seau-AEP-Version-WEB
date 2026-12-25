"""
Tests unitaires pour la configuration 12-factor (core/app_config.py).
"""

import os
import pytest
from core.app_config import (
    BaseConfig,
    DevConfig,
    TestConfig,
    ProdConfig,
    get_config,
    build_parser,
    load_config_json,
)


def test_dev_config():
    """Vérifie les attributs par défaut de la configuration de développement."""
    assert DevConfig.DEBUG is True
    assert DevConfig.TESTING is False
    assert DevConfig.ENVIRONMENT == "development"
    assert "postgresql://" in DevConfig.get_database_url()


def test_test_config():
    """Vérifie la configuration de test."""
    assert TestConfig.TESTING is True
    assert TestConfig.DEBUG is False
    assert TestConfig.ENVIRONMENT == "testing"


def test_prod_config_validation_fails_on_default_secret(monkeypatch):
    """En production, le système doit refuser de démarrer avec un secret par défaut."""
    monkeypatch.setattr(ProdConfig, "SECRET_KEY", "dev-secret-key-change-in-production")
    monkeypatch.setattr(ProdConfig, "DATABASE_URL", None)
    monkeypatch.setattr(ProdConfig, "POSTGRES_PASSWORD", "strong_password_123")
    
    with pytest.raises(ValueError, match="SECRET_KEY est manquante ou utilise une valeur de développement"):
        ProdConfig.validate()


def test_prod_config_validation_fails_on_default_db_password(monkeypatch):
    """En production, le mot de passe de base de données par défaut doit être rejeté."""
    monkeypatch.setattr(ProdConfig, "SECRET_KEY", "un_vrai_secret_de_production_très_long_12345")
    monkeypatch.setattr(ProdConfig, "DATABASE_URL", None)
    monkeypatch.setattr(ProdConfig, "POSTGRES_PASSWORD", "mysecretpassword")
    
    with pytest.raises(ValueError, match="POSTGRES_PASSWORD est manquant ou utilise le mot de passe par défaut"):
        ProdConfig.validate()


def test_prod_config_validation_passes_with_strong_secrets(monkeypatch):
    """En production, la validation réussit si les secrets sont valides."""
    monkeypatch.setattr(ProdConfig, "SECRET_KEY", "un_vrai_secret_de_production_très_long_12345")
    monkeypatch.setattr(ProdConfig, "DATABASE_URL", None)
    monkeypatch.setattr(ProdConfig, "POSTGRES_PASSWORD", "strong_dedicated_password_987!")
    
    # Ne doit lever aucune exception
    ProdConfig.validate()


@pytest.mark.parametrize("reglage, valeur", [
    ("SECRET_KEY", "hydropilot_prod_secret_key_change_in_real_prod_2026"),
    ("DATABASE_URL", "postgresql://hydropilot:hydropilot_secret_2026@postgres:5432/hydropilot"),
    ("S3_SECRET_ACCESS_KEY", "minioadmin_secret_2026"),
])
def test_secret_publie_dans_le_depot_refuse_en_production(monkeypatch, reglage, valeur):
    monkeypatch.setattr(ProdConfig, "SECRET_KEY", "un_vrai_secret_de_production_très_long_12345")
    monkeypatch.setattr(ProdConfig, "DATABASE_URL", "postgresql://hydropilot:4f1c9e@postgres:5432/hydropilot")
    monkeypatch.setattr(ProdConfig, "S3_SECRET_ACCESS_KEY", "")
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    ProdConfig.validate()
    monkeypatch.setattr(ProdConfig, reglage, valeur)
    with pytest.raises(ValueError, match="publiée dans le dépôt") as erreur:
        ProdConfig.validate()
    assert valeur not in str(erreur.value)   # le message ne recopie pas le secret


def test_get_config_selection(monkeypatch):
    """Vérifie la sélection dynamique selon les variables d'environnement."""
    monkeypatch.setenv("ENVIRONMENT", "testing")
    config = get_config()
    assert config == TestConfig

    monkeypatch.setenv("ENVIRONMENT", "development")
    config = get_config()
    assert config == DevConfig


def test_backward_compatibility_build_parser():
    """Vérifie que la fonction legacy build_parser() continue de fonctionner."""
    parser = build_parser()
    assert parser is not None
    args = parser.parse_args(["--inp", "test.inp"])
    assert args.inp == "test.inp"
