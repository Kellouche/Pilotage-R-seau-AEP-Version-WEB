"""
Module pour la gestion de la base de données (PostgreSQL).

Ce module centralise la configuration de la connexion et fournit des fonctions
utilitaires pour interagir avec la base de données des KPIs.
"""

import os
import json
import pandas as pd
from sqlalchemy import create_engine, text

from core.app_config import get_config

def get_db_engine():
    """
    Crée et retourne un moteur de connexion SQLAlchemy pour PostgreSQL.
    
    La configuration est lue depuis le module de configuration 12-factor (get_config).
    """
    config = get_config()
    db_url = config.get_database_url()
    
    try:
        engine = create_engine(db_url)
        # Tester la connexion
        with engine.connect() as connection:
            print("Connexion à la base de données PostgreSQL réussie.")
        return engine
    except Exception as e:
        print(f"Erreur de connexion à la base de données: {e}")
        return None

def write_kpis_to_db(df: pd.DataFrame, table_name: str = "simulation_kpis"):
    """
    Écrit un DataFrame pandas dans une table de la base de données PostgreSQL.
    
    La table sera créée si elle n'existe pas. Les données seront ajoutées.

    Args:
        df (pd.DataFrame): Le DataFrame contenant les KPIs à enregistrer.
        table_name (str): Le nom de la table de destination.
    """
    if df.empty:
        print("Le DataFrame de KPIs est vide, rien à enregistrer.")
        return

    engine = get_db_engine()
    if engine is None:
        print("Moteur de base de données non disponible, l'enregistrement des KPIs est annulé.")
        return

    try:
        # Convertir les colonnes contenant des listes ou des dictionnaires en chaînes JSON
        for col in df.columns:
            if df[col].apply(lambda x: isinstance(x, (dict, list))).any():
                df[col] = df[col].apply(lambda x: json.dumps(x) if isinstance(x, (dict, list)) else x)

        print(f"Écriture de {len(df)} ligne(s) de KPIs dans la table '{table_name}'...")
        df.to_sql(table_name, engine, if_exists='append', index=False)
        print("KPIs enregistrés avec succès dans la base de données.")
    except Exception as e:
        print(f"Erreur lors de l'écriture des KPIs dans la base de données: {e}")

