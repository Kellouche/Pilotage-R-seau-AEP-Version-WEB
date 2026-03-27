#!/usr/bin/env python3
"""
Script d'initialisation de la base de données PostgreSQL pour HydroPilot.

Ce script:
1. Vérifie la connexion à PostgreSQL
2. Exécute le script SQL de création du schéma en étoile
3. Vérifie que toutes les tables ont été créées correctement
4. Affiche un rapport de statut

Usage:
    python database/init_database.py
"""

import sys
from pathlib import Path
from datetime import datetime

# Ajouter le répertoire parent au path pour les imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.database import get_db_engine
from sqlalchemy import text


def print_header(title):
    """Affiche un en-tête formaté."""
    print("\n" + "="*80)
    print(f"  {title}")
    print("="*80)


def print_step(step_num, total_steps, message):
    """Affiche une étape numérotée."""
    print(f"\n[{step_num}/{total_steps}] {message}")


def print_success(message):
    """Affiche un message de succès."""
    print(f"✅ {message}")


def print_error(message):
    """Affiche un message d'erreur."""
    print(f"❌ {message}")


def print_warning(message):
    """Affiche un avertissement."""
    print(f"⚠️  {message}")


def test_connection():
    """
    Teste la connexion à PostgreSQL.
    
    Returns:
        tuple: (success: bool, engine or None)
    """
    print_step(1, 4, "Test de connexion à PostgreSQL...")
    
    try:
        engine = get_db_engine()
        
        if engine is None:
            print_error("Impossible de créer le moteur de connexion")
            print("   Vérifiez les paramètres dans core/database.py:")
            print("   - Serveur: localhost:5440")
            print("   - Base de données: postgres")
            print("   - Utilisateur: postgres")
            print("   - Mot de passe: mysecretpassword")
            return False, None
        
        # Tester la connexion
        with engine.connect() as conn:
            result = conn.execute(text("SELECT version()"))
            version = result.fetchone()[0]
            print_success("Connexion établie avec succès")
            print(f"   Version PostgreSQL: {version.split(',')[0]}")
        
        return True, engine
        
    except Exception as e:
        print_error(f"Erreur de connexion: {str(e)}")
        print("\n   Vérifications à effectuer:")
        print("   1. PostgreSQL est-il installé et démarré?")
        print("   2. Le port 5440 est-il correct?")
        print("   3. L'utilisateur 'postgres' existe-t-il?")
        print("   4. Le mot de passe 'mysecretpassword' est-il correct?")
        print("   5. La base 'postgres' existe-t-elle?")
        return False, None


def execute_schema_script(engine):
    """
    Exécute le script SQL de création du schéma.
    
    Args:
        engine: Moteur SQLAlchemy
    
    Returns:
        bool: Succès de l'exécution
    """
    print_step(2, 4, "Exécution du script de création du schéma...")
    
    try:
        # Localiser le fichier SQL
        script_path = Path(__file__).parent / "schema_star.sql"
        
        if not script_path.exists():
            print_error(f"Script SQL introuvable: {script_path}")
            return False
        
        print(f"   Lecture du script: {script_path.name}")
        
        # Lire le script SQL
        with open(script_path, 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        print(f"   Exécution du script complet...")
        
        # Exécuter le script complet en une seule fois
        # Utiliser raw_connection() pour accéder au driver psycopg2 directement
        raw_conn = engine.raw_connection()
        try:
            cursor = raw_conn.cursor()
            
            # Activer autocommit pour éviter les problèmes de transaction
            raw_conn.autocommit = True
            
            # Exécuter le script complet
            cursor.execute(sql_content)
            
            cursor.close()
            print_success("Script SQL exécuté avec succès")
            return True
            
        except Exception as e:
            print_error(f"Erreur lors de l'exécution: {str(e)}")
            import traceback
            print("\n   Trace complète:")
            print(traceback.format_exc())
            return False
        finally:
            raw_conn.close()
        
    except Exception as e:
        print_error(f"Erreur lors de la lecture du script: {str(e)}")
        import traceback
        print("\n   Trace complète:")
        print(traceback.format_exc())
        return False


def verify_schema(engine):
    """
    Vérifie que toutes les tables ont été créées.
    
    Args:
        engine: Moteur SQLAlchemy
    
    Returns:
        bool: Toutes les tables existent
    """
    print_step(3, 4, "Vérification du schéma créé...")
    
    try:
        # Tables attendues
        expected_tables = {
            'dim_calendrier': 'Dimension Calendrier',
            'dim_projet': 'Dimension Projet',
            'dim_scenario': 'Dimension Scénario',
            'dim_verdict': 'Dimension Verdict',
            'fait_simulation_kpi': 'Table de Faits',
            'detail_non_conformite_pression': 'Détail Pression',
            'detail_non_conformite_vitesse': 'Détail Vitesse',
            'detail_variantes_futur': 'Détail Variantes'
        }
        
        # Vérifier l'existence des tables
        query = """
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(query))
            existing_tables = {row[0] for row in result.fetchall()}
        
        # Vérifier les tables attendues
        all_present = True
        print("\n   Tables créées:")
        for table_name, description in expected_tables.items():
            if table_name in existing_tables:
                print_success(f"{description} ({table_name})")
            else:
                print_error(f"{description} ({table_name}) - MANQUANTE")
                all_present = False
        
        # Vérifier les vues
        query_views = """
            SELECT table_name 
            FROM information_schema.views 
            WHERE table_schema = 'public'
            ORDER BY table_name
        """
        
        with engine.connect() as conn:
            result = conn.execute(text(query_views))
            existing_views = [row[0] for row in result.fetchall()]
        
        if existing_views:
            print("\n   Vues créées:")
            for view_name in existing_views:
                print_success(f"Vue: {view_name}")
        
        return all_present
        
    except Exception as e:
        print_error(f"Erreur lors de la vérification: {str(e)}")
        return False


def check_verdict_data(engine):
    """
    Vérifie que les données de référence des verdicts sont présentes.
    
    Args:
        engine: Moteur SQLAlchemy
    
    Returns:
        bool: Données présentes
    """
    print_step(4, 4, "Vérification des données de référence...")
    
    try:
        query = "SELECT verdict_code, verdict_libelle FROM dim_verdict ORDER BY verdict_ordre"
        
        with engine.connect() as conn:
            result = conn.execute(text(query))
            verdicts = result.fetchall()
        
        if not verdicts:
            print_error("Aucun verdict trouvé dans dim_verdict")
            return False
        
        print("\n   Verdicts disponibles:")
        for code, libelle in verdicts:
            print_success(f"{code} - {libelle}")
        
        return True
        
    except Exception as e:
        print_error(f"Erreur lors de la vérification des verdicts: {str(e)}")
        return False


def main():
    """Fonction principale."""
    print_header("🚀 INITIALISATION BASE DE DONNÉES HYDROPILOT")
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 1. Test de connexion
    success, engine = test_connection()
    if not success:
        print_header("❌ ÉCHEC DE L'INITIALISATION")
        print("Impossible de se connecter à PostgreSQL")
        return 1
    
    # 2. Exécution du script SQL
    success = execute_schema_script(engine)
    if not success:
        print_header("❌ ÉCHEC DE L'INITIALISATION")
        print("Erreur lors de l'exécution du script SQL")
        return 1
    
    # 3. Vérification du schéma
    success = verify_schema(engine)
    if not success:
        print_header("⚠️  INITIALISATION PARTIELLE")
        print("Certaines tables sont manquantes")
        return 1
    
    # 4. Vérification des données de référence
    success = check_verdict_data(engine)
    if not success:
        print_header("⚠️  INITIALISATION PARTIELLE")
        print("Données de référence manquantes")
        return 1
    
    # Succès complet
    print_header("✅ INITIALISATION RÉUSSIE")
    print("\nLe schéma en étoile est prêt à l'emploi!")
    print("\nProchaines étapes:")
    print("  1. Lancez une simulation HydroPilot")
    print("  2. Les KPIs seront automatiquement enregistrés")
    print("  3. Connectez Power BI à PostgreSQL (localhost:5440)")
    print("  4. Utilisez les vues métier pour vos tableaux de bord")
    print("\nVues disponibles:")
    print("  - vue_tableau_bord : Vue principale pour dashboards")
    print("  - vue_top_noeuds_pression : Nœuds critiques en pression")
    print("  - vue_top_noeuds_vitesse : Nœuds critiques en vitesse")
    print("  - vue_evolution_temporelle : Évolution des KPIs dans le temps")
    print("="*80 + "\n")
    
    return 0


if __name__ == "__main__":
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\n⚠️  Initialisation interrompue par l'utilisateur")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ ERREUR FATALE: {str(e)}")
        import traceback
        print(traceback.format_exc())
        sys.exit(1)
