#!/usr/bin/env python3
"""
Script de correction du schéma PostgreSQL.
Utilise psycopg2 directement pour garantir la persistance des tables.
"""

import psycopg2
from psycopg2 import sql

def create_schema():
    """Crée le schéma en étoile avec psycopg2."""
    
    print("="*80)
    print("🔧 CORRECTION DU SCHÉMA POSTGRESQL")
    print("="*80)
    
    try:
        # Connexion directe avec psycopg2
        print("\n[1/3] Connexion à PostgreSQL...")
        conn = psycopg2.connect(
            host='localhost',
            port=5440,
            database='postgres',
            user='postgres',
            password='mysecretpassword'
        )
        
        # IMPORTANT: Activer autocommit pour que les changements soient permanents
        conn.autocommit = True
        cursor = conn.cursor()
        
        print("✅ Connexion établie (autocommit activé)")
        
        # Vérifier les tables existantes
        print("\n[2/3] Vérification des tables existantes...")
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """)
        existing_tables = [row[0] for row in cursor.fetchall()]
        print(f"Tables actuelles: {existing_tables}")
        
        # Supprimer les anciennes tables
        print("\n[3/3] Création du schéma en étoile...")
        
        print("  Suppression des vues...")
        cursor.execute("DROP VIEW IF EXISTS vue_evolution_temporelle CASCADE")
        cursor.execute("DROP VIEW IF EXISTS vue_top_noeuds_vitesse CASCADE")
        cursor.execute("DROP VIEW IF EXISTS vue_top_noeuds_pression CASCADE")
        cursor.execute("DROP VIEW IF EXISTS vue_tableau_bord CASCADE")
        
        print("  Suppression des tables de détail...")
        cursor.execute("DROP TABLE IF EXISTS detail_variantes_futur CASCADE")
        cursor.execute("DROP TABLE IF EXISTS detail_non_conformite_vitesse CASCADE")
        cursor.execute("DROP TABLE IF EXISTS detail_non_conformite_pression CASCADE")
        
        print("  Suppression de la table de faits...")
        cursor.execute("DROP TABLE IF EXISTS fait_simulation_kpi CASCADE")
        
        print("  Suppression des dimensions...")
        cursor.execute("DROP TABLE IF EXISTS dim_verdict CASCADE")
        cursor.execute("DROP TABLE IF EXISTS dim_scenario CASCADE")
        cursor.execute("DROP TABLE IF EXISTS dim_projet CASCADE")
        cursor.execute("DROP TABLE IF EXISTS dim_calendrier CASCADE")
        
        # Créer les tables
        print("\n  Création dim_calendrier...")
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
        
        print("  Création dim_projet...")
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
        
        print("  Création dim_scenario...")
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
        
        print("  Création dim_verdict...")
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
        
        print("  Création fait_simulation_kpi...")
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
        cursor.execute("CREATE INDEX idx_fait_timestamp ON fait_simulation_kpi(simulation_timestamp)")
        
        print("  Création detail_non_conformite_pression...")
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
        
        print("  Création detail_non_conformite_vitesse...")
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
        
        print("  Création detail_variantes_futur...")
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
        
        # Vérification finale
        print("\n" + "="*80)
        print("🔍 VÉRIFICATION FINALE")
        print("="*80)
        
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """)
        final_tables = [row[0] for row in cursor.fetchall()]
        
        expected = [
            'dim_calendrier', 'dim_projet', 'dim_scenario', 'dim_verdict',
            'fait_simulation_kpi',
            'detail_non_conformite_pression', 'detail_non_conformite_vitesse',
            'detail_variantes_futur'
        ]
        
        print("\nTables créées:")
        all_ok = True
        for table in expected:
            if table in final_tables:
                print(f"  ✅ {table}")
            else:
                print(f"  ❌ {table} - MANQUANTE!")
                all_ok = False
        
        # Compter les enregistrements dans dim_verdict
        cursor.execute("SELECT COUNT(*) FROM dim_verdict")
        verdict_count = cursor.fetchone()[0]
        print(f"\nDonnées de référence:")
        print(f"  ✅ dim_verdict: {verdict_count} verdicts")
        
        cursor.close()
        conn.close()
        
        if all_ok:
            print("\n" + "="*80)
            print("✅ SCHÉMA CRÉÉ AVEC SUCCÈS ET PERSISTANT")
            print("="*80)
            print("\nProchaine étape: Lancez une simulation HydroPilot")
            print("Les KPIs seront automatiquement enregistrés dans la base.")
            print("="*80 + "\n")
            return True
        else:
            print("\n❌ Certaines tables n'ont pas été créées")
            return False
        
    except Exception as e:
        print(f"\n❌ ERREUR: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    import sys
    success = create_schema()
    sys.exit(0 if success else 1)
