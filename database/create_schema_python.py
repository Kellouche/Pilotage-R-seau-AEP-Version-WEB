#!/usr/bin/env python3
"""
Création du schéma en étoile via SQLAlchemy (méthode Python pure).
Alternative au script SQL pour éviter les problèmes d'exécution.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.database import get_db_engine
from sqlalchemy import text


def create_star_schema():
    """Crée le schéma en étoile PostgreSQL."""
    
    print("="*80)
    print("🚀 CRÉATION DU SCHÉMA EN ÉTOILE HYDROPILOT")
    print("="*80)
    
    engine = get_db_engine()
    if engine is None:
        print("❌ Impossible de se connecter à PostgreSQL")
        return False
    
    print("✅ Connexion établie")
    
    # Obtenir une connexion raw pour autocommit
    raw_conn = engine.raw_connection()
    raw_conn.autocommit = True
    cursor = raw_conn.cursor()
    
    try:
        # 1. Supprimer les vues
        print("\n[1/9] Suppression des vues existantes...")
        cursor.execute("DROP VIEW IF EXISTS vue_evolution_temporelle CASCADE")
        cursor.execute("DROP VIEW IF EXISTS vue_top_noeuds_vitesse CASCADE")
        cursor.execute("DROP VIEW IF EXISTS vue_top_noeuds_pression CASCADE")
        cursor.execute("DROP VIEW IF EXISTS vue_tableau_bord CASCADE")
        print("✅ Vues supprimées")
        
        # 2. Supprimer les tables de détail
        print("\n[2/9] Suppression des tables de détail...")
        cursor.execute("DROP TABLE IF EXISTS detail_variantes_futur CASCADE")
        cursor.execute("DROP TABLE IF EXISTS detail_non_conformite_vitesse CASCADE")
        cursor.execute("DROP TABLE IF EXISTS detail_non_conformite_pression CASCADE")
        print("✅ Tables de détail supprimées")
        
        # 3. Supprimer la table de faits
        print("\n[3/9] Suppression de la table de faits...")
        cursor.execute("DROP TABLE IF EXISTS fait_simulation_kpi CASCADE")
        print("✅ Table de faits supprimée")
        
        # 4. Supprimer les dimensions
        print("\n[4/9] Suppression des tables de dimension...")
        cursor.execute("DROP TABLE IF EXISTS dim_verdict CASCADE")
        cursor.execute("DROP TABLE IF EXISTS dim_scenario CASCADE")
        cursor.execute("DROP TABLE IF EXISTS dim_projet CASCADE")
        cursor.execute("DROP TABLE IF EXISTS dim_calendrier CASCADE")
        print("✅ Tables de dimension supprimées")
        
        # 5. Créer dim_calendrier
        print("\n[5/9] Création de dim_calendrier...")
        cursor.execute("""
            CREATE TABLE dim_calendrier (
                id_date INTEGER PRIMARY KEY,
                date_complete DATE NOT NULL UNIQUE,
                annee INTEGER NOT NULL,
                trimestre INTEGER NOT NULL,
                mois INTEGER NOT NULL,
                mois_nom VARCHAR(20),
                semaine INTEGER NOT NULL,
                jour_mois INTEGER NOT NULL,
                jour_semaine INTEGER NOT NULL,
                jour_semaine_nom VARCHAR(20),
                est_weekend BOOLEAN,
                est_jour_ferie BOOLEAN,
                heure INTEGER,
                minute INTEGER,
                periode_journee VARCHAR(20)
            )
        """)
        cursor.execute("CREATE INDEX idx_cal_annee_mois ON dim_calendrier(annee, mois)")
        cursor.execute("CREATE INDEX idx_cal_semaine ON dim_calendrier(semaine)")
        cursor.execute("CREATE INDEX idx_cal_date ON dim_calendrier(date_complete)")
        
        # Vérifier que la table existe
        cursor.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'dim_calendrier'")
        if cursor.fetchone()[0] == 0:
            raise Exception("dim_calendrier n'a pas été créée!")
        print("✅ dim_calendrier créée et vérifiée")
        
        # 6. Créer dim_projet
        print("\n[6/9] Création de dim_projet...")
        cursor.execute("""
            CREATE TABLE dim_projet (
                id_projet SERIAL PRIMARY KEY,
                project_id VARCHAR(255) NOT NULL UNIQUE,
                nom_projet VARCHAR(255),
                reseau_nom VARCHAR(255),
                date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                date_derniere_simulation TIMESTAMP,
                nombre_noeuds INTEGER,
                nombre_jonctions INTEGER,
                nombre_conduites INTEGER,
                nombre_reservoirs INTEGER,
                nombre_pompes INTEGER,
                actif BOOLEAN DEFAULT TRUE,
                description TEXT
            )
        """)
        cursor.execute("CREATE INDEX idx_projet_id ON dim_projet(project_id)")
        cursor.execute("CREATE INDEX idx_projet_actif ON dim_projet(actif)")
        
        # Vérifier que la table existe
        cursor.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'dim_projet'")
        if cursor.fetchone()[0] == 0:
            raise Exception("dim_projet n'a pas été créée!")
        print("✅ dim_projet créée et vérifiée")
        
        # 7. Créer dim_scenario
        print("\n[7/9] Création de dim_scenario...")
        cursor.execute("""
            CREATE TABLE dim_scenario (
                id_scenario SERIAL PRIMARY KEY,
                scenario_name VARCHAR(255) NOT NULL UNIQUE,
                profile VARCHAR(100),
                mode_pompe VARCHAR(50),
                time_step_s DECIMAL(8,2),
                max_rounds INTEGER,
                seuil_pression_min DECIMAL(5,2),
                seuil_pression_max DECIMAL(5,2),
                seuil_vitesse_min DECIMAL(5,3),
                seuil_vitesse_max DECIMAL(5,3),
                seuil_recurrence_pression DECIMAL(5,3),
                seuil_recurrence_energie DECIMAL(5,3),
                seuil_recurrence_vitesse DECIMAL(5,3),
                comparatif_scope VARCHAR(50),
                skip_courbes BOOLEAN,
                skip_audit_hydraulique BOOLEAN,
                inlet_demand_multiplier DECIMAL(5,3),
                date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                description TEXT
            )
        """)
        cursor.execute("CREATE INDEX idx_scenario_name ON dim_scenario(scenario_name)")
        print("✅ dim_scenario créée")
        
        # 8. Créer dim_verdict
        print("\n[8/9] Création de dim_verdict...")
        cursor.execute("""
            CREATE TABLE dim_verdict (
                id_verdict SERIAL PRIMARY KEY,
                verdict_code VARCHAR(20) NOT NULL UNIQUE,
                verdict_libelle VARCHAR(100),
                verdict_couleur VARCHAR(20),
                verdict_ordre INTEGER,
                verdict_description TEXT
            )
        """)
        cursor.execute("""
            INSERT INTO dim_verdict (verdict_code, verdict_libelle, verdict_couleur, verdict_ordre, verdict_description) VALUES
            ('OK', 'Conforme', 'green', 1, 'Réseau performant, aucun problème détecté'),
            ('ALERTE', 'Alerte', 'orange', 2, 'Problèmes modérés détectés, surveillance requise'),
            ('CRITIQUE', 'Critique', 'red', 3, 'Problèmes graves, intervention urgente nécessaire')
        """)
        print("✅ dim_verdict créée avec données de référence")
        
        # 9. Créer fait_simulation_kpi
        print("\n[9/9] Création de fait_simulation_kpi...")
        cursor.execute("""
            CREATE TABLE fait_simulation_kpi (
                id_simulation SERIAL PRIMARY KEY,
                id_projet INTEGER NOT NULL,
                id_date INTEGER NOT NULL,
                id_scenario INTEGER NOT NULL,
                id_verdict INTEGER NOT NULL,
                simulation_timestamp TIMESTAMP NOT NULL,
                
                service_steps_total INTEGER,
                service_steps_valid INTEGER,
                service_steps_non_ok INTEGER,
                service_pressure_conformity_pct DECIMAL(5,2),
                service_verdict_global VARCHAR(20),
                service_critical_hour_h DECIMAL(5,2),
                
                hydraulique_node_under_count_critical_step INTEGER,
                hydraulique_node_over_count_critical_step INTEGER,
                hydraulique_worst_pressure_node VARCHAR(100),
                hydraulique_worst_pressure_m DECIMAL(6,2),
                hydraulique_pressure_recurrence_ratio_pct DECIMAL(5,2),
                hydraulique_persistent_under_nodes_count INTEGER,
                hydraulique_persistent_over_nodes_count INTEGER,
                
                vitesse_risque_velocity_non_ok_nodes_count INTEGER,
                vitesse_risque_velocity_steps_non_ok INTEGER,
                vitesse_risque_persistent_low_velocity_nodes_count INTEGER,
                vitesse_risque_persistent_high_velocity_nodes_count INTEGER,
                vitesse_risque_procedure_declenchee BOOLEAN,
                
                comparatif_futur_pressure_gain_max_pct DECIMAL(5,2),
                comparatif_futur_pressure_gain_min_pct DECIMAL(5,2),
                comparatif_futur_pressure_gain_mean_pct DECIMAL(5,2),
                comparatif_futur_velocity_gain_max_pct DECIMAL(5,2),
                comparatif_futur_velocity_gain_min_pct DECIMAL(5,2),
                comparatif_futur_velocity_gain_mean_pct DECIMAL(5,2),
                comparatif_futur_has_gain BOOLEAN,
                
                FOREIGN KEY (id_projet) REFERENCES dim_projet(id_projet),
                FOREIGN KEY (id_date) REFERENCES dim_calendrier(id_date),
                FOREIGN KEY (id_scenario) REFERENCES dim_scenario(id_scenario),
                FOREIGN KEY (id_verdict) REFERENCES dim_verdict(id_verdict)
            )
        """)
        cursor.execute("CREATE INDEX idx_fait_projet ON fait_simulation_kpi(id_projet)")
        cursor.execute("CREATE INDEX idx_fait_date ON fait_simulation_kpi(id_date)")
        cursor.execute("CREATE INDEX idx_fait_scenario ON fait_simulation_kpi(id_scenario)")
        cursor.execute("CREATE INDEX idx_fait_verdict ON fait_simulation_kpi(id_verdict)")
        cursor.execute("CREATE INDEX idx_fait_timestamp ON fait_simulation_kpi(simulation_timestamp)")
        print("✅ fait_simulation_kpi créée")
        
        # 10. Créer detail_non_conformite_pression
        print("\n[10/12] Création de detail_non_conformite_pression...")
        cursor.execute("""
            CREATE TABLE detail_non_conformite_pression (
                id_detail SERIAL PRIMARY KEY,
                id_simulation INTEGER NOT NULL,
                node VARCHAR(100) NOT NULL,
                rate_pct DECIMAL(5,2),
                non_ok_count INTEGER,
                under_count INTEGER,
                over_count INTEGER,
                steps INTEGER,
                FOREIGN KEY (id_simulation) REFERENCES fait_simulation_kpi(id_simulation) ON DELETE CASCADE
            )
        """)
        cursor.execute("CREATE INDEX idx_detail_pression_sim ON detail_non_conformite_pression(id_simulation)")
        cursor.execute("CREATE INDEX idx_detail_pression_node ON detail_non_conformite_pression(node)")
        cursor.execute("CREATE INDEX idx_detail_pression_rate ON detail_non_conformite_pression(rate_pct DESC)")
        print("✅ detail_non_conformite_pression créée")
        
        # 11. Créer detail_non_conformite_vitesse
        print("\n[11/12] Création de detail_non_conformite_vitesse...")
        cursor.execute("""
            CREATE TABLE detail_non_conformite_vitesse (
                id_detail SERIAL PRIMARY KEY,
                id_simulation INTEGER NOT NULL,
                node VARCHAR(100) NOT NULL,
                rate_pct DECIMAL(5,2),
                non_ok_count INTEGER,
                low_count INTEGER,
                high_count INTEGER,
                steps INTEGER,
                FOREIGN KEY (id_simulation) REFERENCES fait_simulation_kpi(id_simulation) ON DELETE CASCADE
            )
        """)
        cursor.execute("CREATE INDEX idx_detail_vitesse_sim ON detail_non_conformite_vitesse(id_simulation)")
        cursor.execute("CREATE INDEX idx_detail_vitesse_node ON detail_non_conformite_vitesse(node)")
        cursor.execute("CREATE INDEX idx_detail_vitesse_rate ON detail_non_conformite_vitesse(rate_pct DESC)")
        print("✅ detail_non_conformite_vitesse créée")
        
        # 12. Créer detail_variantes_futur
        print("\n[12/12] Création de detail_variantes_futur...")
        cursor.execute("""
            CREATE TABLE detail_variantes_futur (
                id_variante SERIAL PRIMARY KEY,
                id_simulation INTEGER NOT NULL,
                variant_key VARCHAR(50),
                variant_label VARCHAR(255),
                score DECIMAL(8,3),
                pressure_kpi_max_node VARCHAR(100),
                pressure_kpi_max_rate DECIMAL(5,2),
                pressure_kpi_mean_rate DECIMAL(5,2),
                velocity_kpi_max_node VARCHAR(100),
                velocity_kpi_max_rate DECIMAL(5,2),
                velocity_kpi_mean_rate DECIMAL(5,2),
                FOREIGN KEY (id_simulation) REFERENCES fait_simulation_kpi(id_simulation) ON DELETE CASCADE
            )
        """)
        cursor.execute("CREATE INDEX idx_variante_sim ON detail_variantes_futur(id_simulation)")
        cursor.execute("CREATE INDEX idx_variante_key ON detail_variantes_futur(variant_key)")
        print("✅ detail_variantes_futur créée")
        
        # VÉRIFICATION FINALE - Lister toutes les tables créées
        print("\n" + "="*80)
        print("🔍 VÉRIFICATION FINALE DU SCHÉMA")
        print("="*80)
        
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """)
        tables_in_db = [row[0] for row in cursor.fetchall()]
        
        expected_tables = [
            'dim_calendrier', 'dim_projet', 'dim_scenario', 'dim_verdict',
            'fait_simulation_kpi',
            'detail_non_conformite_pression', 'detail_non_conformite_vitesse',
            'detail_variantes_futur'
        ]
        
        print("\nTables présentes dans la base de données:")
        all_present = True
        for table in expected_tables:
            if table in tables_in_db:
                print(f"  ✅ {table}")
            else:
                print(f"  ❌ {table} - MANQUANTE!")
                all_present = False
        
        if not all_present:
            raise Exception("Certaines tables n'ont pas été créées correctement!")
        
        print("\n" + "="*80)
        print("✅ SCHÉMA EN ÉTOILE CRÉÉ AVEC SUCCÈS")
        print("="*80)
        print("\nTables créées et vérifiées:")
        print("  - 4 dimensions (calendrier, projet, scenario, verdict)")
        print("  - 1 table de faits (fait_simulation_kpi)")
        print("  - 3 tables de détail (pression, vitesse, variantes)")
        print(f"\nTotal: {len(tables_in_db)} tables dans le schéma public")
        print("\nProchaine étape: Lancez une simulation HydroPilot")
        print("="*80 + "\n")
        
        return True
        
    except Exception as e:
        print(f"\n❌ ERREUR: {str(e)}")
        import traceback
        print(traceback.format_exc())
        return False
        
    finally:
        cursor.close()
        raw_conn.close()


if __name__ == "__main__":
    success = create_star_schema()
    sys.exit(0 if success else 1)
