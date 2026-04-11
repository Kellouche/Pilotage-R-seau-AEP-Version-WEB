"""
Fonctions helper pour gérer le schéma en étoile PostgreSQL.

Ce module fournit des fonctions pour insérer et récupérer des données
dans les tables de dimension du schéma en étoile, avec gestion complète
des erreurs et messages clairs.
"""

import pandas as pd
from datetime import datetime
from pathlib import Path
from sqlalchemy import text
from typing import Optional, Dict, Any, Tuple


class DatabaseStarError(Exception):
    """Exception personnalisée pour les erreurs du schéma en étoile."""
    pass


def _safe_execute(engine, query, params=None, operation_name="Opération"):
    """
    Exécute une requête SQL avec gestion d'erreur complète.
    
    Args:
        engine: Moteur SQLAlchemy
        query: Requête SQL à exécuter
        params: Paramètres de la requête (optionnel)
        operation_name: Nom de l'opération pour les messages d'erreur
    
    Returns:
        Résultat de la requête
    
    Raises:
        DatabaseStarError: En cas d'erreur d'exécution
    """
    try:
        with engine.connect() as conn:
            result = conn.execute(text(query), params or {})
            conn.commit()
            return result
    except Exception as e:
        error_msg = f"❌ ERREUR [{operation_name}]: {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def get_or_create_calendrier(engine, date_obj: datetime) -> int:
    """
    Récupère ou crée une entrée dans dim_calendrier.
    
    Args:
        engine: Moteur SQLAlchemy
        date_obj: Objet datetime
    
    Returns:
        id_date (clé primaire)
    
    Raises:
        DatabaseStarError: En cas d'erreur de connexion ou d'insertion
    """
    try:
        date_complete = date_obj.date()
        id_date = int(date_obj.strftime('%Y%m%d'))
        
        # Vérifier si la date existe déjà
        query_check = """
            SELECT id_date FROM dim_calendrier 
            WHERE id_date = :id_date
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(query_check), {'id_date': id_date})
            existing = result.fetchone()
            
            if existing:
                print(f"✓ Calendrier: Date {date_complete} existe déjà (ID: {id_date})")
                return id_date
            
            # Créer la nouvelle entrée
            mois_noms = ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
                        'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre']
            jour_noms = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche']
            
            periode_journee = 'Nuit'
            heure = date_obj.hour
            if 6 <= heure < 12:
                periode_journee = 'Matin'
            elif 12 <= heure < 14:
                periode_journee = 'Midi'
            elif 14 <= heure < 18:
                periode_journee = 'Après-midi'
            elif 18 <= heure < 22:
                periode_journee = 'Soirée'
            
            query_insert = """
                INSERT INTO dim_calendrier (
                    id_date, date_complete, annee, trimestre, mois, mois_nom,
                    semaine, jour_mois, jour_semaine, jour_semaine_nom,
                    est_weekend, est_jour_ferie, heure, minute, periode_journee
                ) VALUES (
                    :id_date, :date_complete, :annee, :trimestre, :mois, :mois_nom,
                    :semaine, :jour_mois, :jour_semaine, :jour_semaine_nom,
                    :est_weekend, :est_jour_ferie, :heure, :minute, :periode_journee
                )
            """
            
            params = {
                'id_date': id_date,
                'date_complete': date_complete,
                'annee': date_obj.year,
                'trimestre': (date_obj.month - 1) // 3 + 1,
                'mois': date_obj.month,
                'mois_nom': mois_noms[date_obj.month],
                'semaine': date_obj.isocalendar()[1],
                'jour_mois': date_obj.day,
                'jour_semaine': date_obj.weekday() + 1,
                'jour_semaine_nom': jour_noms[date_obj.weekday()],
                'est_weekend': date_obj.weekday() >= 5,
                'est_jour_ferie': False,
                'heure': date_obj.hour,
                'minute': date_obj.minute,
                'periode_journee': periode_journee
            }
            
            conn.execute(text(query_insert), params)
            conn.commit()
            
            print(f"✓ Calendrier: Date {date_complete} créée avec succès (ID: {id_date})")
            return id_date
            
    except Exception as e:
        error_msg = f"❌ ERREUR [Calendrier]: Impossible de créer/récupérer la date {date_obj}: {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def get_or_create_projet(engine, project_id: str, result_data: Dict[str, Any]) -> int:
    """
    Récupère ou crée une entrée dans dim_projet.
    
    Args:
        engine: Moteur SQLAlchemy
        project_id: Identifiant du projet
        result_data: Données de résultat de simulation (pour extraire les caractéristiques)
    
    Returns:
        id_projet (clé primaire)
    
    Raises:
        DatabaseStarError: En cas d'erreur de connexion ou d'insertion
    """
    try:
        # Vérifier si le projet existe déjà
        query_check = """
            SELECT id_projet FROM dim_projet 
            WHERE project_id = :project_id
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(query_check), {'project_id': project_id})
            existing = result.fetchone()
            
            if existing:
                id_projet = existing[0]
                
                # Mettre à jour la date de dernière simulation
                query_update = """
                    UPDATE dim_projet 
                    SET date_derniere_simulation = CURRENT_TIMESTAMP
                    WHERE id_projet = :id_projet
                """
                conn.execute(text(query_update), {'id_projet': id_projet})
                conn.commit()
                
                print(f"✓ Projet: '{project_id}' existe déjà (ID: {id_projet}), date mise à jour")
                return id_projet
            
            # Créer le nouveau projet
            network_name = result_data.get('network', project_id)
            
            query_insert = """
                INSERT INTO dim_projet (
                    project_id, nom_projet, reseau_nom, 
                    date_creation, date_derniere_simulation, actif
                ) VALUES (
                    :project_id, :nom_projet, :reseau_nom,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, TRUE
                )
                RETURNING id_projet
            """
            
            params = {
                'project_id': project_id,
                'nom_projet': project_id,
                'reseau_nom': network_name
            }
            
            result = conn.execute(text(query_insert), params)
            conn.commit()
            id_projet = result.fetchone()[0]
            
            print(f"✓ Projet: '{project_id}' créé avec succès (ID: {id_projet})")
            return id_projet
            
    except Exception as e:
        error_msg = f"❌ ERREUR [Projet]: Impossible de créer/récupérer le projet '{project_id}': {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def get_or_create_scenario(engine, scenario_name: str, args) -> int:
    """
    Récupère ou crée une entrée dans dim_scenario.
    
    Args:
        engine: Moteur SQLAlchemy
        scenario_name: Nom du scénario
        args: Arguments de simulation (contient les paramètres)
    
    Returns:
        id_scenario (clé primaire)
    
    Raises:
        DatabaseStarError: En cas d'erreur de connexion ou d'insertion
    """
    try:
        # Vérifier si le scénario existe déjà
        query_check = """
            SELECT id_scenario FROM dim_scenario 
            WHERE scenario_name = :scenario_name
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(query_check), {'scenario_name': scenario_name})
            existing = result.fetchone()
            
            if existing:
                id_scenario = existing[0]
                print(f"✓ Scénario: '{scenario_name}' existe déjà (ID: {id_scenario})")
                return id_scenario
            
            # Créer le nouveau scénario
            query_insert = """
                INSERT INTO dim_scenario (
                    scenario_name, profile, mode_pompe,
                    time_step_s, max_rounds,
                    seuil_pression_min, seuil_pression_max,
                    seuil_vitesse_min, seuil_vitesse_max,
                    seuil_recurrence_pression, seuil_recurrence_energie, seuil_recurrence_vitesse,
                    comparatif_scope, skip_courbes, skip_audit_hydraulique,
                    inlet_demand_multiplier
                ) VALUES (
                    :scenario_name, :profile, :mode_pompe,
                    :time_step_s, :max_rounds,
                    :seuil_pression_min, :seuil_pression_max,
                    :seuil_vitesse_min, :seuil_vitesse_max,
                    :seuil_recurrence_pression, :seuil_recurrence_energie, :seuil_recurrence_vitesse,
                    :comparatif_scope, :skip_courbes, :skip_audit_hydraulique,
                    :inlet_demand_multiplier
                )
                RETURNING id_scenario
            """
            
            params = {
                'scenario_name': scenario_name,
                'profile': getattr(args, 'profile', None),
                'mode_pompe': getattr(args, 'mode_pompe', None),
                'time_step_s': float(getattr(args, 'time_step_s', 0) or 0),
                'max_rounds': int(getattr(args, 'max_rounds', 0)),
                'seuil_pression_min': float(getattr(args, 'seuil', 0)),
                'seuil_pression_max': float(getattr(args, 'seuil_max', 0)),
                'seuil_vitesse_min': float(getattr(args, 'seuil_vitesse_min', 0)),
                'seuil_vitesse_max': float(getattr(args, 'seuil_vitesse_max', 0)),
                'seuil_recurrence_pression': float(getattr(args, 'seuil_recurrence_pression', 0)),
                'seuil_recurrence_energie': float(getattr(args, 'seuil_recurrence_energie', 0)),
                'seuil_recurrence_vitesse': float(getattr(args, 'seuil_recurrence_vitesse', 0)),
                'comparatif_scope': getattr(args, 'comparatif_scope', None),
                'skip_courbes': bool(getattr(args, 'skip_courbes', False)),
                'skip_audit_hydraulique': bool(getattr(args, 'skip_audit_hydraulique', False)),
                'inlet_demand_multiplier': 1.0
            }
            
            result = conn.execute(text(query_insert), params)
            conn.commit()
            id_scenario = result.fetchone()[0]
            
            print(f"✓ Scénario: '{scenario_name}' créé avec succès (ID: {id_scenario})")
            return id_scenario
            
    except Exception as e:
        error_msg = f"❌ ERREUR [Scénario]: Impossible de créer/récupérer le scénario '{scenario_name}': {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def get_verdict_id(engine, verdict_code: str) -> int:
    """
    Récupère l'ID d'un verdict depuis dim_verdict.
    
    Args:
        engine: Moteur SQLAlchemy
        verdict_code: Code du verdict (OK, ALERTE, CRITIQUE)
    
    Returns:
        id_verdict (clé primaire)
    
    Raises:
        DatabaseStarError: Si le verdict n'existe pas
    """
    try:
        # Normaliser le code verdict
        verdict_normalized = str(verdict_code).upper().strip()
        
        query = """
            SELECT id_verdict FROM dim_verdict 
            WHERE verdict_code = :verdict_code
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(query), {'verdict_code': verdict_normalized})
            row = result.fetchone()
            
            if row:
                id_verdict = row[0]
                print(f"✓ Verdict: '{verdict_normalized}' trouvé (ID: {id_verdict})")
                return id_verdict
            else:
                error_msg = f"❌ ERREUR [Verdict]: Code verdict '{verdict_normalized}' introuvable dans dim_verdict"
                print(error_msg)
                print(f"   Codes valides: OK, ALERTE, CRITIQUE")
                raise DatabaseStarError(error_msg)
                
    except DatabaseStarError:
        raise
    except Exception as e:
        error_msg = f"❌ ERREUR [Verdict]: Impossible de récupérer le verdict '{verdict_code}': {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def insert_detail_pression(engine, id_simulation: int, result_data: Dict[str, Any]) -> int:
    """
    Insère les détails de non-conformité pression dans la table de détail.
    
    Args:
        engine: Moteur SQLAlchemy
        id_simulation: ID de la simulation (clé étrangère)
        result_data: Données de résultat contenant final_analysis
    
    Returns:
        Nombre de lignes insérées
    
    Raises:
        DatabaseStarError: En cas d'erreur d'insertion
    """
    try:
        final_analysis = result_data.get('final_analysis', {})
        node_non_conformity = final_analysis.get('node_non_conformity', [])
        
        if not node_non_conformity:
            print(f"✓ Détail Pression: Aucune non-conformité à insérer pour simulation {id_simulation}")
            return 0
        
        # Préparer les données pour insertion en batch
        records = []
        for item in node_non_conformity:
            records.append({
                'id_simulation': id_simulation,
                'node': item.get('node'),
                'rate_pct': float(item.get('rate_pct', 0.0)),
                'non_ok_count': int(item.get('non_ok_count', 0)),
                'under_count': int(item.get('under_count', 0)),
                'over_count': int(item.get('over_count', 0)),
                'steps': int(item.get('steps', 0))
            })
        
        # Insertion en batch via pandas
        df = pd.DataFrame(records)
        df.to_sql('detail_non_conformite_pression', engine, if_exists='append', index=False)
        
        print(f"✓ Détail Pression: {len(records)} nœuds insérés pour simulation {id_simulation}")
        return len(records)
        
    except Exception as e:
        error_msg = f"❌ ERREUR [Détail Pression]: Impossible d'insérer les détails pour simulation {id_simulation}: {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def insert_detail_vitesse(engine, id_simulation: int, result_data: Dict[str, Any]) -> int:
    """
    Insère les détails de non-conformité vitesse dans la table de détail.
    
    Args:
        engine: Moteur SQLAlchemy
        id_simulation: ID de la simulation (clé étrangère)
        result_data: Données de résultat contenant final_analysis
    
    Returns:
        Nombre de lignes insérées
    
    Raises:
        DatabaseStarError: En cas d'erreur d'insertion
    """
    try:
        final_analysis = result_data.get('final_analysis', {})
        node_velocity_non_conformity = final_analysis.get('node_velocity_non_conformity', [])
        
        if not node_velocity_non_conformity:
            print(f"✓ Détail Vitesse: Aucune non-conformité à insérer pour simulation {id_simulation}")
            return 0
        
        # Préparer les données pour insertion en batch
        records = []
        for item in node_velocity_non_conformity:
            records.append({
                'id_simulation': id_simulation,
                'node': item.get('node'),
                'rate_pct': float(item.get('rate_pct', 0.0)),
                'non_ok_count': int(item.get('non_ok_count', 0)),
                'low_count': int(item.get('low_count', 0)),
                'high_count': int(item.get('high_count', 0)),
                'steps': int(item.get('steps', 0))
            })
        
        # Insertion en batch via pandas
        df = pd.DataFrame(records)
        df.to_sql('detail_non_conformite_vitesse', engine, if_exists='append', index=False)
        
        print(f"✓ Détail Vitesse: {len(records)} nœuds insérés pour simulation {id_simulation}")
        return len(records)
        
    except Exception as e:
        error_msg = f"❌ ERREUR [Détail Vitesse]: Impossible d'insérer les détails pour simulation {id_simulation}: {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def insert_variantes(engine, id_simulation: int, result_data: Dict[str, Any]) -> int:
    """
    Insère les variantes futures dans la table de détail.
    
    Args:
        engine: Moteur SQLAlchemy
        id_simulation: ID de la simulation (clé étrangère)
        result_data: Données de résultat contenant future_variants
    
    Returns:
        Nombre de lignes insérées
    
    Raises:
        DatabaseStarError: En cas d'erreur d'insertion
    """
    try:
        future_variants = result_data.get('future_variants', [])
        
        if not future_variants:
            print(f"✓ Variantes: Aucune variante à insérer pour simulation {id_simulation}")
            return 0
        
        # Préparer les données pour insertion en batch
        records = []
        for variant in future_variants:
            pressure_kpi = variant.get('pressure_kpi', {})
            velocity_kpi = variant.get('velocity_kpi', {})
            
            records.append({
                'id_simulation': id_simulation,
                'variant_key': variant.get('key'),
                'variant_label': variant.get('label'),
                'score': float(variant.get('score', 0.0)),
                'pressure_kpi_max_node': pressure_kpi.get('max_node'),
                'pressure_kpi_max_rate': float(pressure_kpi.get('max_rate', 0.0)),
                'pressure_kpi_mean_rate': float(pressure_kpi.get('mean_rate', 0.0)),
                'velocity_kpi_max_node': velocity_kpi.get('max_node'),
                'velocity_kpi_max_rate': float(velocity_kpi.get('max_rate', 0.0)),
                'velocity_kpi_mean_rate': float(velocity_kpi.get('mean_rate', 0.0))
            })
        
        # Insertion en batch via pandas
        df = pd.DataFrame(records)
        df.to_sql('detail_variantes_futur', engine, if_exists='append', index=False)
        
        print(f"✓ Variantes: {len(records)} variantes insérées pour simulation {id_simulation}")
        return len(records)
        
    except Exception as e:
        error_msg = f"❌ ERREUR [Variantes]: Impossible d'insérer les variantes pour simulation {id_simulation}: {str(e)}"
        print(error_msg)
        raise DatabaseStarError(error_msg) from e


def test_database_connection(engine) -> Tuple[bool, str]:
    """
    Teste la connexion à la base de données et vérifie que le schéma existe.
    
    Args:
        engine: Moteur SQLAlchemy
    
    Returns:
        Tuple (succès: bool, message: str)
    """
    try:
        with engine.connect() as conn:
            # Tester la connexion
            result = conn.execute(text("SELECT 1"))
            result.fetchone()
            
            # Vérifier que les tables existent
            tables_required = [
                'dim_calendrier', 'dim_projet', 'dim_scenario', 'dim_verdict',
                'fait_simulation_kpi',
                'detail_non_conformite_pression', 'detail_non_conformite_vitesse',
                'detail_variantes_futur'
            ]
            
            query = """
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name IN :tables
            """
            
            result = conn.execute(text(query), {'tables': tuple(tables_required)})
            existing_tables = [row[0] for row in result.fetchall()]
            
            missing_tables = set(tables_required) - set(existing_tables)
            
            if missing_tables:
                msg = f"❌ Tables manquantes dans le schéma: {', '.join(missing_tables)}"
                print(msg)
                print("   Veuillez exécuter le script database/schema_star.sql")
                return False, msg
            
            msg = "✅ Connexion base de données OK - Schéma en étoile présent"
            print(msg)
            return True, msg
            
    except Exception as e:
        msg = f"❌ ERREUR [Connexion BD]: {str(e)}"
        print(msg)
        print("   Vérifiez les paramètres de connexion PostgreSQL")
        return False, msg
