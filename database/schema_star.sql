-- ============================================================================
-- Schéma en Étoile pour HydroPilot - Base de Données KPI
-- ============================================================================
-- Description: Schéma en étoile pour l'analyse des KPIs de simulation hydraulique
-- Version: 1.0
-- Date: 2026-03-16
-- ============================================================================

-- Supprimer les tables existantes (ordre inverse des dépendances)
DROP VIEW IF EXISTS vue_evolution_temporelle CASCADE;
DROP VIEW IF EXISTS vue_top_noeuds_vitesse CASCADE;
DROP VIEW IF EXISTS vue_top_noeuds_pression CASCADE;
DROP VIEW IF EXISTS vue_tableau_bord CASCADE;

DROP TABLE IF EXISTS detail_variantes_futur CASCADE;
DROP TABLE IF EXISTS detail_non_conformite_vitesse CASCADE;
DROP TABLE IF EXISTS detail_non_conformite_pression CASCADE;
DROP TABLE IF EXISTS fait_simulation_kpi CASCADE;

DROP TABLE IF EXISTS dim_verdict CASCADE;
DROP TABLE IF EXISTS dim_scenario CASCADE;
DROP TABLE IF EXISTS dim_projet CASCADE;
DROP TABLE IF EXISTS dim_calendrier CASCADE;

-- ============================================================================
-- TABLES DE DIMENSION
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Dimension Calendrier
-- ----------------------------------------------------------------------------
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
);

CREATE INDEX idx_cal_annee_mois ON dim_calendrier(annee, mois);
CREATE INDEX idx_cal_semaine ON dim_calendrier(semaine);
CREATE INDEX idx_cal_date ON dim_calendrier(date_complete);

COMMENT ON TABLE dim_calendrier IS 'Dimension temporelle pour analyses chronologiques';
COMMENT ON COLUMN dim_calendrier.periode_journee IS 'Nuit, Matin, Midi, Après-midi, Soirée';

-- ----------------------------------------------------------------------------
-- Dimension Projet
-- ----------------------------------------------------------------------------
CREATE TABLE dim_projet (
    id_projet SERIAL PRIMARY KEY,
    project_id VARCHAR(255) NOT NULL UNIQUE,
    nom_projet VARCHAR(255),
    reseau_nom VARCHAR(255),
    date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    date_derniere_simulation TIMESTAMP,
    
    -- Caractéristiques réseau
    nombre_noeuds INTEGER,
    nombre_jonctions INTEGER,
    nombre_conduites INTEGER,
    nombre_reservoirs INTEGER,
    nombre_pompes INTEGER,
    
    -- Métadonnées
    actif BOOLEAN DEFAULT TRUE,
    description TEXT
);

CREATE INDEX idx_projet_id ON dim_projet(project_id);
CREATE INDEX idx_projet_actif ON dim_projet(actif);

COMMENT ON TABLE dim_projet IS 'Dimension des projets/réseaux hydrauliques analysés';
COMMENT ON COLUMN dim_projet.nombre_noeuds IS 'Total des nœuds (jonctions + réservoirs + tanks)';
COMMENT ON COLUMN dim_projet.nombre_jonctions IS 'Points de consommation uniquement';

-- ----------------------------------------------------------------------------
-- Dimension Scénario
-- ----------------------------------------------------------------------------
CREATE TABLE dim_scenario (
    id_scenario SERIAL PRIMARY KEY,
    scenario_name VARCHAR(255) NOT NULL UNIQUE,
    profile VARCHAR(100),
    mode_pompe VARCHAR(50),
    
    -- Paramètres de simulation
    time_step_s DECIMAL(8,2),
    max_rounds INTEGER,
    seuil_pression_min DECIMAL(5,2),
    seuil_pression_max DECIMAL(5,2),
    seuil_vitesse_min DECIMAL(5,3),
    seuil_vitesse_max DECIMAL(5,3),
    seuil_recurrence_pression DECIMAL(5,3),
    seuil_recurrence_energie DECIMAL(5,3),
    seuil_recurrence_vitesse DECIMAL(5,3),
    
    -- Configuration
    comparatif_scope VARCHAR(50),
    skip_courbes BOOLEAN,
    skip_audit_hydraulique BOOLEAN,
    inlet_demand_multiplier DECIMAL(5,3),
    
    -- Métadonnées
    date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    description TEXT
);

CREATE INDEX idx_scenario_name ON dim_scenario(scenario_name);

COMMENT ON TABLE dim_scenario IS 'Dimension des scénarios de simulation avec paramètres';

-- ----------------------------------------------------------------------------
-- Dimension Verdict
-- ----------------------------------------------------------------------------
CREATE TABLE dim_verdict (
    id_verdict SERIAL PRIMARY KEY,
    verdict_code VARCHAR(20) NOT NULL UNIQUE,
    verdict_libelle VARCHAR(100),
    verdict_couleur VARCHAR(20),
    verdict_ordre INTEGER,
    verdict_description TEXT
);

-- Données de référence
INSERT INTO dim_verdict (verdict_code, verdict_libelle, verdict_couleur, verdict_ordre, verdict_description) VALUES
('OK', 'Conforme', 'green', 1, 'Réseau performant, aucun problème détecté'),
('ALERTE', 'Alerte', 'orange', 2, 'Problèmes modérés détectés, surveillance requise'),
('CRITIQUE', 'Critique', 'red', 3, 'Problèmes graves, intervention urgente nécessaire');

COMMENT ON TABLE dim_verdict IS 'Référentiel des verdicts de simulation';

-- ============================================================================
-- TABLE DE FAITS
-- ============================================================================

CREATE TABLE fait_simulation_kpi (
    -- Clé primaire
    id_simulation SERIAL PRIMARY KEY,
    
    -- Clés étrangères (dimensions)
    id_projet INTEGER NOT NULL,
    id_date INTEGER NOT NULL,
    id_scenario INTEGER NOT NULL,
    id_verdict INTEGER NOT NULL,
    
    -- Timestamp
    simulation_timestamp TIMESTAMP NOT NULL,
    
    -- === KPIs SERVICE ===
    service_steps_total INTEGER,
    service_steps_valid INTEGER,
    service_steps_non_ok INTEGER,
    service_pressure_conformity_pct DECIMAL(5,2),
    service_verdict_global VARCHAR(20),
    service_critical_hour_h DECIMAL(5,2),
    
    -- === KPIs HYDRAULIQUE ===
    hydraulique_node_under_count_critical_step INTEGER,
    hydraulique_node_over_count_critical_step INTEGER,
    hydraulique_worst_pressure_node VARCHAR(100),
    hydraulique_worst_pressure_m DECIMAL(6,2),
    hydraulique_pressure_recurrence_ratio_pct DECIMAL(5,2),
    hydraulique_persistent_under_nodes_count INTEGER,
    hydraulique_persistent_over_nodes_count INTEGER,
    
    -- === KPIs VITESSE/RISQUE ===
    vitesse_risque_velocity_non_ok_nodes_count INTEGER,
    vitesse_risque_velocity_steps_non_ok INTEGER,
    vitesse_risque_persistent_low_velocity_nodes_count INTEGER,
    vitesse_risque_persistent_high_velocity_nodes_count INTEGER,
    vitesse_risque_procedure_declenchee BOOLEAN,
    
    -- === KPIs COMPARATIF FUTUR (optionnels) ===
    comparatif_futur_pressure_gain_max_pct DECIMAL(5,2),
    comparatif_futur_pressure_gain_min_pct DECIMAL(5,2),
    comparatif_futur_pressure_gain_mean_pct DECIMAL(5,2),
    comparatif_futur_velocity_gain_max_pct DECIMAL(5,2),
    comparatif_futur_velocity_gain_min_pct DECIMAL(5,2),
    comparatif_futur_velocity_gain_mean_pct DECIMAL(5,2),
    comparatif_futur_has_gain BOOLEAN,
    
    -- Contraintes de clés étrangères
    FOREIGN KEY (id_projet) REFERENCES dim_projet(id_projet),
    FOREIGN KEY (id_date) REFERENCES dim_calendrier(id_date),
    FOREIGN KEY (id_scenario) REFERENCES dim_scenario(id_scenario),
    FOREIGN KEY (id_verdict) REFERENCES dim_verdict(id_verdict)
);

-- Index pour performances
CREATE INDEX idx_fait_projet ON fait_simulation_kpi(id_projet);
CREATE INDEX idx_fait_date ON fait_simulation_kpi(id_date);
CREATE INDEX idx_fait_scenario ON fait_simulation_kpi(id_scenario);
CREATE INDEX idx_fait_verdict ON fait_simulation_kpi(id_verdict);
CREATE INDEX idx_fait_timestamp ON fait_simulation_kpi(simulation_timestamp);

COMMENT ON TABLE fait_simulation_kpi IS 'Table de faits centrale contenant les KPIs de simulation';

-- ============================================================================
-- TABLES DE DÉTAIL
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Détail Non-Conformité Pression (par nœud)
-- ----------------------------------------------------------------------------
CREATE TABLE detail_non_conformite_pression (
    id_detail SERIAL PRIMARY KEY,
    id_simulation INTEGER NOT NULL,
    
    -- Identification nœud
    node VARCHAR(100) NOT NULL,
    
    -- Métriques
    rate_pct DECIMAL(5,2),
    non_ok_count INTEGER,
    under_count INTEGER,
    over_count INTEGER,
    steps INTEGER,
    
    FOREIGN KEY (id_simulation) REFERENCES fait_simulation_kpi(id_simulation) ON DELETE CASCADE
);

CREATE INDEX idx_detail_pression_sim ON detail_non_conformite_pression(id_simulation);
CREATE INDEX idx_detail_pression_node ON detail_non_conformite_pression(node);
CREATE INDEX idx_detail_pression_rate ON detail_non_conformite_pression(rate_pct DESC);

COMMENT ON TABLE detail_non_conformite_pression IS 'Détails des non-conformités pression par nœud';

-- ----------------------------------------------------------------------------
-- Détail Non-Conformité Vitesse (par nœud)
-- ----------------------------------------------------------------------------
CREATE TABLE detail_non_conformite_vitesse (
    id_detail SERIAL PRIMARY KEY,
    id_simulation INTEGER NOT NULL,
    
    -- Identification nœud
    node VARCHAR(100) NOT NULL,
    
    -- Métriques
    rate_pct DECIMAL(5,2),
    non_ok_count INTEGER,
    low_count INTEGER,
    high_count INTEGER,
    steps INTEGER,
    
    FOREIGN KEY (id_simulation) REFERENCES fait_simulation_kpi(id_simulation) ON DELETE CASCADE
);

CREATE INDEX idx_detail_vitesse_sim ON detail_non_conformite_vitesse(id_simulation);
CREATE INDEX idx_detail_vitesse_node ON detail_non_conformite_vitesse(node);
CREATE INDEX idx_detail_vitesse_rate ON detail_non_conformite_vitesse(rate_pct DESC);

COMMENT ON TABLE detail_non_conformite_vitesse IS 'Détails des non-conformités vitesse par nœud';

-- ----------------------------------------------------------------------------
-- Détail Variantes Futur
-- ----------------------------------------------------------------------------
CREATE TABLE detail_variantes_futur (
    id_variante SERIAL PRIMARY KEY,
    id_simulation INTEGER NOT NULL,
    
    -- Identification variante
    variant_key VARCHAR(50),
    variant_label VARCHAR(255),
    
    -- Score
    score DECIMAL(8,3),
    
    -- KPIs pression
    pressure_kpi_max_node VARCHAR(100),
    pressure_kpi_max_rate DECIMAL(5,2),
    pressure_kpi_mean_rate DECIMAL(5,2),
    
    -- KPIs vitesse
    velocity_kpi_max_node VARCHAR(100),
    velocity_kpi_max_rate DECIMAL(5,2),
    velocity_kpi_mean_rate DECIMAL(5,2),
    
    FOREIGN KEY (id_simulation) REFERENCES fait_simulation_kpi(id_simulation) ON DELETE CASCADE
);

CREATE INDEX idx_variante_sim ON detail_variantes_futur(id_simulation);
CREATE INDEX idx_variante_key ON detail_variantes_futur(variant_key);

COMMENT ON TABLE detail_variantes_futur IS 'Détails des variantes d''investissement futures';

-- ============================================================================
-- VUES MÉTIER
-- ============================================================================

-- ----------------------------------------------------------------------------
-- Vue : Tableau de Bord Principal
-- ----------------------------------------------------------------------------
CREATE VIEW vue_tableau_bord AS
SELECT 
    f.id_simulation,
    f.simulation_timestamp,
    p.project_id,
    p.nom_projet,
    p.reseau_nom,
    c.date_complete,
    c.annee,
    c.mois,
    c.mois_nom,
    c.jour_semaine_nom,
    c.periode_journee,
    s.scenario_name,
    s.profile,
    s.mode_pompe,
    v.verdict_libelle,
    v.verdict_couleur,
    v.verdict_ordre,
    
    -- KPIs Service
    f.service_steps_total,
    f.service_steps_valid,
    f.service_steps_non_ok,
    f.service_pressure_conformity_pct,
    f.service_critical_hour_h,
    
    -- KPIs Hydraulique
    f.hydraulique_node_under_count_critical_step,
    f.hydraulique_node_over_count_critical_step,
    f.hydraulique_worst_pressure_node,
    f.hydraulique_worst_pressure_m,
    f.hydraulique_pressure_recurrence_ratio_pct,
    f.hydraulique_persistent_under_nodes_count,
    f.hydraulique_persistent_over_nodes_count,
    
    -- KPIs Vitesse
    f.vitesse_risque_velocity_non_ok_nodes_count,
    f.vitesse_risque_velocity_steps_non_ok,
    f.vitesse_risque_persistent_low_velocity_nodes_count,
    f.vitesse_risque_persistent_high_velocity_nodes_count,
    f.vitesse_risque_procedure_declenchee,
    
    -- KPIs Calculés
    ROUND(CAST(f.service_steps_valid AS DECIMAL) / NULLIF(f.service_steps_total, 0) * 100, 2) AS taux_convergence_pct,
    ROUND(CAST(f.service_steps_non_ok AS DECIMAL) / NULLIF(f.service_steps_valid, 0) * 100, 2) AS taux_defaillance_pct,
    ROUND((f.service_pressure_conformity_pct * 2 + 
           (100 - COALESCE(f.hydraulique_pressure_recurrence_ratio_pct, 0))) / 3, 2) AS kpi_global_estime,
    
    -- Caractéristiques réseau
    p.nombre_noeuds,
    p.nombre_jonctions,
    p.nombre_conduites,
    p.nombre_reservoirs,
    p.nombre_pompes
    
FROM fait_simulation_kpi f
INNER JOIN dim_projet p ON f.id_projet = p.id_projet
INNER JOIN dim_calendrier c ON f.id_date = c.id_date
INNER JOIN dim_scenario s ON f.id_scenario = s.id_scenario
INNER JOIN dim_verdict v ON f.id_verdict = v.id_verdict
WHERE p.actif = TRUE;

COMMENT ON VIEW vue_tableau_bord IS 'Vue principale pour tableau de bord Power BI';

-- ----------------------------------------------------------------------------
-- Vue : Top Nœuds Critiques Pression
-- ----------------------------------------------------------------------------
CREATE VIEW vue_top_noeuds_pression AS
SELECT 
    d.id_simulation,
    p.project_id,
    p.nom_projet,
    f.simulation_timestamp,
    v.verdict_libelle,
    d.node,
    d.rate_pct,
    d.under_count,
    d.over_count,
    d.non_ok_count,
    d.steps,
    CASE 
        WHEN d.under_count > d.over_count THEN 'Sous-pression'
        WHEN d.over_count > d.under_count THEN 'Surpression'
        ELSE 'Mixte'
    END AS type_probleme,
    ROUND(CAST(d.non_ok_count AS DECIMAL) / NULLIF(d.steps, 0) * 100, 2) AS taux_non_conformite_pct
FROM detail_non_conformite_pression d
INNER JOIN fait_simulation_kpi f ON d.id_simulation = f.id_simulation
INNER JOIN dim_projet p ON f.id_projet = p.id_projet
INNER JOIN dim_verdict v ON f.id_verdict = v.id_verdict
WHERE d.rate_pct > 0
ORDER BY d.rate_pct DESC;

COMMENT ON VIEW vue_top_noeuds_pression IS 'Nœuds les plus critiques en pression';

-- ----------------------------------------------------------------------------
-- Vue : Top Nœuds Critiques Vitesse
-- ----------------------------------------------------------------------------
CREATE VIEW vue_top_noeuds_vitesse AS
SELECT 
    d.id_simulation,
    p.project_id,
    p.nom_projet,
    f.simulation_timestamp,
    v.verdict_libelle,
    d.node,
    d.rate_pct,
    d.low_count,
    d.high_count,
    d.non_ok_count,
    d.steps,
    CASE 
        WHEN d.low_count > d.high_count THEN 'Vitesse faible'
        WHEN d.high_count > d.low_count THEN 'Vitesse élevée'
        ELSE 'Mixte'
    END AS type_probleme,
    ROUND(CAST(d.non_ok_count AS DECIMAL) / NULLIF(d.steps, 0) * 100, 2) AS taux_non_conformite_pct
FROM detail_non_conformite_vitesse d
INNER JOIN fait_simulation_kpi f ON d.id_simulation = f.id_simulation
INNER JOIN dim_projet p ON f.id_projet = p.id_projet
INNER JOIN dim_verdict v ON f.id_verdict = v.id_verdict
WHERE d.rate_pct > 0
ORDER BY d.rate_pct DESC;

COMMENT ON VIEW vue_top_noeuds_vitesse IS 'Nœuds les plus critiques en vitesse';

-- ----------------------------------------------------------------------------
-- Vue : Évolution Temporelle
-- ----------------------------------------------------------------------------
CREATE VIEW vue_evolution_temporelle AS
SELECT 
    c.date_complete,
    c.annee,
    c.mois,
    c.mois_nom,
    c.semaine,
    p.project_id,
    p.nom_projet,
    v.verdict_libelle,
    v.verdict_couleur,
    COUNT(*) AS nombre_simulations,
    ROUND(AVG(f.service_pressure_conformity_pct), 2) AS conformite_pression_moyenne,
    ROUND(AVG(f.hydraulique_persistent_under_nodes_count), 2) AS noeuds_sous_pression_moyen,
    ROUND(AVG(f.vitesse_risque_velocity_non_ok_nodes_count), 2) AS noeuds_vitesse_nok_moyen,
    SUM(CASE WHEN f.vitesse_risque_procedure_declenchee THEN 1 ELSE 0 END) AS procedures_declenchees,
    MIN(f.simulation_timestamp) AS premiere_simulation,
    MAX(f.simulation_timestamp) AS derniere_simulation
FROM fait_simulation_kpi f
INNER JOIN dim_projet p ON f.id_projet = p.id_projet
INNER JOIN dim_calendrier c ON f.id_date = c.id_date
INNER JOIN dim_verdict v ON f.id_verdict = v.id_verdict
GROUP BY c.date_complete, c.annee, c.mois, c.mois_nom, c.semaine, 
         p.project_id, p.nom_projet, v.verdict_libelle, v.verdict_couleur
ORDER BY c.date_complete DESC;

COMMENT ON VIEW vue_evolution_temporelle IS 'Évolution des KPIs dans le temps';

-- ============================================================================
-- GRANTS (Permissions)
-- ============================================================================

-- Accorder les permissions à l'utilisateur postgres
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO postgres;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO postgres;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO postgres;

-- ============================================================================
-- FIN DU SCRIPT
-- ============================================================================

-- Afficher un résumé
DO $$
BEGIN
    RAISE NOTICE '============================================================================';
    RAISE NOTICE 'Schéma en étoile HydroPilot créé avec succès !';
    RAISE NOTICE '============================================================================';
    RAISE NOTICE 'Tables de dimension : 4 (dim_calendrier, dim_projet, dim_scenario, dim_verdict)';
    RAISE NOTICE 'Table de faits : 1 (fait_simulation_kpi)';
    RAISE NOTICE 'Tables de détail : 3 (detail_non_conformite_pression, detail_non_conformite_vitesse, detail_variantes_futur)';
    RAISE NOTICE 'Vues métier : 4 (vue_tableau_bord, vue_top_noeuds_pression, vue_top_noeuds_vitesse, vue_evolution_temporelle)';
    RAISE NOTICE '============================================================================';
END $$;
