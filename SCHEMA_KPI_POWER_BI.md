# Schéma Base de Données KPI HydroPilot - Power BI

## 🎯 Architecture en Étoile (Star Schema)

Ce document décrit le schéma en étoile pour la base de données PostgreSQL, contenant **uniquement les KPIs réellement calculés et écrits** par HydroPilot.

---

## 📊 Table des Faits : `FAIT_SIMULATION_KPI`

Table centrale contenant les mesures (KPIs) de chaque simulation.

### Structure SQL

```sql
CREATE TABLE FAIT_SIMULATION_KPI (
    -- Clés étrangères (dimensions)
    id_simulation SERIAL PRIMARY KEY,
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
    
    -- === KPIs COMPARATIF FUTUR (si disponible) ===
    comparatif_futur_pressure_gain_max_pct DECIMAL(5,2),
    comparatif_futur_pressure_gain_min_pct DECIMAL(5,2),
    comparatif_futur_pressure_gain_mean_pct DECIMAL(5,2),
    comparatif_futur_velocity_gain_max_pct DECIMAL(5,2),
    comparatif_futur_velocity_gain_min_pct DECIMAL(5,2),
    comparatif_futur_velocity_gain_mean_pct DECIMAL(5,2),
    comparatif_futur_has_gain BOOLEAN,
    
    -- Clés étrangères
    FOREIGN KEY (id_projet) REFERENCES DIM_PROJET(id_projet),
    FOREIGN KEY (id_date) REFERENCES DIM_CALENDRIER(id_date),
    FOREIGN KEY (id_scenario) REFERENCES DIM_SCENARIO(id_scenario),
    FOREIGN KEY (id_verdict) REFERENCES DIM_VERDICT(id_verdict)
);

CREATE INDEX idx_fait_projet ON FAIT_SIMULATION_KPI(id_projet);
CREATE INDEX idx_fait_date ON FAIT_SIMULATION_KPI(id_date);
CREATE INDEX idx_fait_timestamp ON FAIT_SIMULATION_KPI(simulation_timestamp);
```

---

## 📅 Dimension : `DIM_CALENDRIER`

Table de dimension temporelle pour analyses chronologiques.

```sql
CREATE TABLE DIM_CALENDRIER (
    id_date INTEGER PRIMARY KEY,
    date_complete DATE NOT NULL,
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
    periode_journee VARCHAR(20), -- 'Nuit', 'Matin', 'Midi', 'Après-midi', 'Soirée'
    
    UNIQUE(date_complete)
);

-- Index pour performances
CREATE INDEX idx_cal_annee_mois ON DIM_CALENDRIER(annee, mois);
CREATE INDEX idx_cal_semaine ON DIM_CALENDRIER(semaine);
```

---

## 🏗️ Dimension : `DIM_PROJET`

Table de dimension des projets/réseaux analysés.

```sql
CREATE TABLE DIM_PROJET (
    id_projet SERIAL PRIMARY KEY,
    project_id VARCHAR(255) NOT NULL UNIQUE,
    nom_projet VARCHAR(255),
    reseau_nom VARCHAR(255),
    date_creation TIMESTAMP,
    date_derniere_simulation TIMESTAMP,
    
    -- Caractéristiques réseau (si disponibles)
    nombre_noeuds INTEGER,
    nombre_jonctions INTEGER,
    nombre_conduites INTEGER,
    nombre_reservoirs INTEGER,
    nombre_pompes INTEGER,
    
    -- Métadonnées
    actif BOOLEAN DEFAULT TRUE,
    description TEXT
);

CREATE INDEX idx_projet_id ON DIM_PROJET(project_id);
```

---

## 🎬 Dimension : `DIM_SCENARIO`

Table de dimension des scénarios de simulation.

```sql
CREATE TABLE DIM_SCENARIO (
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

CREATE INDEX idx_scenario_name ON DIM_SCENARIO(scenario_name);
```

---

## ⚖️ Dimension : `DIM_VERDICT`

Table de dimension des verdicts (statuts).

```sql
CREATE TABLE DIM_VERDICT (
    id_verdict SERIAL PRIMARY KEY,
    verdict_code VARCHAR(20) NOT NULL UNIQUE,
    verdict_libelle VARCHAR(100),
    verdict_couleur VARCHAR(20),
    verdict_ordre INTEGER,
    verdict_description TEXT
);

-- Données de référence
INSERT INTO DIM_VERDICT (verdict_code, verdict_libelle, verdict_couleur, verdict_ordre, verdict_description) VALUES
('OK', 'Conforme', 'green', 1, 'Réseau performant, aucun problème détecté'),
('ALERTE', 'Alerte', 'orange', 2, 'Problèmes modérés détectés, surveillance requise'),
('CRITIQUE', 'Critique', 'red', 3, 'Problèmes graves, intervention urgente nécessaire');
```

---

## 📋 Table de Détail : `DETAIL_NON_CONFORMITE_PRESSION`

Table de détail pour les non-conformités pression par nœud.

```sql
CREATE TABLE DETAIL_NON_CONFORMITE_PRESSION (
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
    
    FOREIGN KEY (id_simulation) REFERENCES FAIT_SIMULATION_KPI(id_simulation) ON DELETE CASCADE
);

CREATE INDEX idx_detail_pression_sim ON DETAIL_NON_CONFORMITE_PRESSION(id_simulation);
CREATE INDEX idx_detail_pression_node ON DETAIL_NON_CONFORMITE_PRESSION(node);
```

---

## 🌊 Table de Détail : `DETAIL_NON_CONFORMITE_VITESSE`

Table de détail pour les non-conformités vitesse par nœud.

```sql
CREATE TABLE DETAIL_NON_CONFORMITE_VITESSE (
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
    
    FOREIGN KEY (id_simulation) REFERENCES FAIT_SIMULATION_KPI(id_simulation) ON DELETE CASCADE
);

CREATE INDEX idx_detail_vitesse_sim ON DETAIL_NON_CONFORMITE_VITESSE(id_simulation);
CREATE INDEX idx_detail_vitesse_node ON DETAIL_NON_CONFORMITE_VITESSE(node);
```

---

## 🔮 Table de Détail : `DETAIL_VARIANTES_FUTUR`

Table de détail pour les variantes d'investissement.

```sql
CREATE TABLE DETAIL_VARIANTES_FUTUR (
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
    
    FOREIGN KEY (id_simulation) REFERENCES FAIT_SIMULATION_KPI(id_simulation) ON DELETE CASCADE
);

CREATE INDEX idx_variante_sim ON DETAIL_VARIANTES_FUTUR(id_simulation);
```

---

## 📊 Vues Métier pour Power BI

### Vue : Tableau de Bord Principal

```sql
CREATE VIEW VUE_TABLEAU_BORD AS
SELECT 
    f.id_simulation,
    f.simulation_timestamp,
    p.project_id,
    p.nom_projet,
    c.date_complete,
    c.annee,
    c.mois_nom,
    c.jour_semaine_nom,
    s.scenario_name,
    s.profile,
    v.verdict_libelle,
    v.verdict_couleur,
    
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
    ROUND((100 - f.service_pressure_conformity_pct) * 2 / 3, 2) AS kpi_global_estime
    
FROM FAIT_SIMULATION_KPI f
INNER JOIN DIM_PROJET p ON f.id_projet = p.id_projet
INNER JOIN DIM_CALENDRIER c ON f.id_date = c.id_date
INNER JOIN DIM_SCENARIO s ON f.id_scenario = s.id_scenario
INNER JOIN DIM_VERDICT v ON f.id_verdict = v.id_verdict
WHERE p.actif = TRUE;
```

### Vue : Top Nœuds Critiques Pression

```sql
CREATE VIEW VUE_TOP_NOEUDS_PRESSION AS
SELECT 
    d.id_simulation,
    p.project_id,
    p.nom_projet,
    f.simulation_timestamp,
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
    END AS type_probleme
FROM DETAIL_NON_CONFORMITE_PRESSION d
INNER JOIN FAIT_SIMULATION_KPI f ON d.id_simulation = f.id_simulation
INNER JOIN DIM_PROJET p ON f.id_projet = p.id_projet
WHERE d.rate_pct > 0
ORDER BY d.rate_pct DESC;
```

### Vue : Top Nœuds Critiques Vitesse

```sql
CREATE VIEW VUE_TOP_NOEUDS_VITESSE AS
SELECT 
    d.id_simulation,
    p.project_id,
    p.nom_projet,
    f.simulation_timestamp,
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
    END AS type_probleme
FROM DETAIL_NON_CONFORMITE_VITESSE d
INNER JOIN FAIT_SIMULATION_KPI f ON d.id_simulation = f.id_simulation
INNER JOIN DIM_PROJET p ON f.id_projet = p.id_projet
WHERE d.rate_pct > 0
ORDER BY d.rate_pct DESC;
```

### Vue : Évolution Temporelle

```sql
CREATE VIEW VUE_EVOLUTION_TEMPORELLE AS
SELECT 
    c.date_complete,
    c.annee,
    c.mois,
    c.semaine,
    p.project_id,
    p.nom_projet,
    v.verdict_libelle,
    COUNT(*) AS nombre_simulations,
    AVG(f.service_pressure_conformity_pct) AS conformite_pression_moyenne,
    AVG(f.hydraulique_persistent_under_nodes_count) AS noeuds_sous_pression_moyen,
    AVG(f.vitesse_risque_velocity_non_ok_nodes_count) AS noeuds_vitesse_nok_moyen,
    SUM(CASE WHEN f.vitesse_risque_procedure_declenchee THEN 1 ELSE 0 END) AS procedures_declenchees
FROM FAIT_SIMULATION_KPI f
INNER JOIN DIM_PROJET p ON f.id_projet = p.id_projet
INNER JOIN DIM_CALENDRIER c ON f.id_date = c.id_date
INNER JOIN DIM_VERDICT v ON f.id_verdict = v.id_verdict
GROUP BY c.date_complete, c.annee, c.mois, c.semaine, p.project_id, p.nom_projet, v.verdict_libelle
ORDER BY c.date_complete DESC;
```

---

## 🔄 Script d'Insertion des Données

### Fonction Python pour écrire dans le schéma en étoile

```python
def _write_kpis_to_star_schema(result_data, args, run_dt):
    """
    Écrit les KPIs dans le schéma en étoile PostgreSQL.
    """
    from core.database import get_db_engine
    import pandas as pd
    
    engine = get_db_engine()
    if engine is None:
        print("Moteur de base de données non disponible.")
        return
    
    try:
        # 1. Insérer/récupérer le projet
        project_name = "unknown_project"
        if getattr(args, "project", None):
            project_name = Path(getattr(args, "project")).name
        
        id_projet = _get_or_create_projet(engine, project_name, result_data)
        
        # 2. Insérer/récupérer la date
        id_date = _get_or_create_date(engine, run_dt)
        
        # 3. Insérer/récupérer le scénario
        scenario_name = result_data.get("scenario_name", "default")
        id_scenario = _get_or_create_scenario(engine, scenario_name, args)
        
        # 4. Récupérer le verdict
        verdict = result_data.get("verdict", "OK")
        id_verdict = _get_verdict_id(engine, verdict)
        
        # 5. Préparer les KPIs de la table de faits
        kpis = result_data.get("kpis", {})
        service = kpis.get("service", {})
        hydraulique = kpis.get("hydraulique", {})
        vitesse = kpis.get("vitesse_risque", {})
        comparatif = kpis.get("comparatif_futur", {})
        
        fait_data = {
            'id_projet': id_projet,
            'id_date': id_date,
            'id_scenario': id_scenario,
            'id_verdict': id_verdict,
            'simulation_timestamp': run_dt,
            
            # Service
            'service_steps_total': service.get('steps_total'),
            'service_steps_valid': service.get('steps_valid'),
            'service_steps_non_ok': service.get('steps_non_ok'),
            'service_pressure_conformity_pct': service.get('pressure_conformity_pct'),
            'service_verdict_global': service.get('verdict_global'),
            'service_critical_hour_h': service.get('critical_hour_h'),
            
            # Hydraulique
            'hydraulique_node_under_count_critical_step': hydraulique.get('node_under_count_critical_step'),
            'hydraulique_node_over_count_critical_step': hydraulique.get('node_over_count_critical_step'),
            'hydraulique_worst_pressure_node': hydraulique.get('worst_pressure_node'),
            'hydraulique_worst_pressure_m': hydraulique.get('worst_pressure_m'),
            'hydraulique_pressure_recurrence_ratio_pct': hydraulique.get('pressure_recurrence_ratio_pct'),
            'hydraulique_persistent_under_nodes_count': hydraulique.get('persistent_under_nodes_count'),
            'hydraulique_persistent_over_nodes_count': hydraulique.get('persistent_over_nodes_count'),
            
            # Vitesse
            'vitesse_risque_velocity_non_ok_nodes_count': vitesse.get('velocity_non_ok_nodes_count'),
            'vitesse_risque_velocity_steps_non_ok': vitesse.get('velocity_steps_non_ok'),
            'vitesse_risque_persistent_low_velocity_nodes_count': vitesse.get('persistent_low_velocity_nodes_count'),
            'vitesse_risque_persistent_high_velocity_nodes_count': vitesse.get('persistent_high_velocity_nodes_count'),
            'vitesse_risque_procedure_declenchee': vitesse.get('procedure_declenchee'),
            
            # Comparatif futur (si disponible)
            'comparatif_futur_pressure_gain_max_pct': comparatif.get('pressure', {}).get('gain_max_pct'),
            'comparatif_futur_pressure_gain_min_pct': comparatif.get('pressure', {}).get('gain_min_pct'),
            'comparatif_futur_pressure_gain_mean_pct': comparatif.get('pressure', {}).get('gain_mean_pct'),
            'comparatif_futur_velocity_gain_max_pct': comparatif.get('velocity', {}).get('gain_max_pct'),
            'comparatif_futur_velocity_gain_min_pct': comparatif.get('velocity', {}).get('gain_min_pct'),
            'comparatif_futur_velocity_gain_mean_pct': comparatif.get('velocity', {}).get('gain_mean_pct'),
            'comparatif_futur_has_gain': comparatif.get('has_gain'),
        }
        
        # 6. Insérer dans la table de faits
        df_fait = pd.DataFrame([fait_data])
        df_fait.to_sql('fait_simulation_kpi', engine, if_exists='append', index=False)
        
        # Récupérer l'ID de la simulation insérée
        with engine.connect() as conn:
            result = conn.execute(text("SELECT currval('fait_simulation_kpi_id_simulation_seq')"))
            id_simulation = result.scalar()
        
        # 7. Insérer les détails non-conformité pression
        _insert_detail_pression(engine, id_simulation, result_data)
        
        # 8. Insérer les détails non-conformité vitesse
        _insert_detail_vitesse(engine, id_simulation, result_data)
        
        # 9. Insérer les variantes futures
        _insert_variantes(engine, id_simulation, result_data)
        
        print(f"✅ KPIs enregistrés avec succès (ID simulation: {id_simulation})")
        
    except Exception as e:
        import traceback
        print(f"❌ Erreur lors de l'enregistrement des KPIs: {e}")
        print(traceback.format_exc())
```

---

## 📈 KPIs Disponibles - Liste Exhaustive

### 1. KPIs Service (6 indicateurs)
- `service_steps_total` - Nombre total de pas de temps
- `service_steps_valid` - Nombre de pas de temps convergés
- `service_steps_non_ok` - Nombre de pas de temps avec problèmes
- `service_pressure_conformity_pct` - % de conformité pression
- `service_verdict_global` - Verdict global (OK/ALERTE/CRITIQUE)
- `service_critical_hour_h` - Heure critique (en heures)

### 2. KPIs Hydraulique (7 indicateurs)
- `hydraulique_node_under_count_critical_step` - Nœuds en sous-pression au pas critique
- `hydraulique_node_over_count_critical_step` - Nœuds en surpression au pas critique
- `hydraulique_worst_pressure_node` - Nœud avec pire pression
- `hydraulique_worst_pressure_m` - Valeur de la pire pression (m)
- `hydraulique_pressure_recurrence_ratio_pct` - Ratio de récurrence des problèmes (%)
- `hydraulique_persistent_under_nodes_count` - Nœuds en sous-pression persistante
- `hydraulique_persistent_over_nodes_count` - Nœuds en surpression persistante

### 3. KPIs Vitesse/Risque (5 indicateurs)
- `vitesse_risque_velocity_non_ok_nodes_count` - Nœuds avec vitesse non conforme
- `vitesse_risque_velocity_steps_non_ok` - Pas de temps avec problèmes de vitesse
- `vitesse_risque_persistent_low_velocity_nodes_count` - Nœuds vitesse faible persistante
- `vitesse_risque_persistent_high_velocity_nodes_count` - Nœuds vitesse élevée persistante
- `vitesse_risque_procedure_declenchee` - Procédure d'urgence déclenchée (booléen)

### 4. KPIs Comparatif Futur (7 indicateurs - optionnels)
- `comparatif_futur_pressure_gain_max_pct` - Gain max pression (%)
- `comparatif_futur_pressure_gain_min_pct` - Gain min pression (%)
- `comparatif_futur_pressure_gain_mean_pct` - Gain moyen pression (%)
- `comparatif_futur_velocity_gain_max_pct` - Gain max vitesse (%)
- `comparatif_futur_velocity_gain_min_pct` - Gain min vitesse (%)
- `comparatif_futur_velocity_gain_mean_pct` - Gain moyen vitesse (%)
- `comparatif_futur_has_gain` - Gain significatif détecté (booléen)

### 5. Détails Non-Conformité Pression (par nœud)
- `node` - Identifiant du nœud
- `rate_pct` - Taux de non-conformité (%)
- `non_ok_count` - Nombre d'occurrences non conformes
- `under_count` - Nombre de sous-pressions
- `over_count` - Nombre de surpressions
- `steps` - Nombre de pas de temps analysés

### 6. Détails Non-Conformité Vitesse (par nœud)
- `node` - Identifiant du nœud
- `rate_pct` - Taux de non-conformité (%)
- `non_ok_count` - Nombre d'occurrences non conformes
- `low_count` - Nombre de vitesses faibles
- `high_count` - Nombre de vitesses élevées
- `steps` - Nombre de pas de temps analysés

### 7. Variantes Futures (par variante)
- `variant_key` - Clé de la variante (pilotage/renforcement/investissement)
- `variant_label` - Libellé de la variante
- `score` - Score composite
- `pressure_kpi_max_node` - Nœud max pression
- `pressure_kpi_max_rate` - Taux max pression (%)
- `pressure_kpi_mean_rate` - Taux moyen pression (%)
- `velocity_kpi_max_node` - Nœud max vitesse
- `velocity_kpi_max_rate` - Taux max vitesse (%)
- `velocity_kpi_mean_rate` - Taux moyen vitesse (%)

---

## 🔗 Connexion Power BI

### Paramètres de connexion

```
Type: PostgreSQL
Serveur: localhost
Port: 5440
Base de données: postgres
Utilisateur: postgres
Mot de passe: mysecretpassword
```

### Requête Power Query - Charger les données

```powerquery
let
    Source = PostgreSQL.Database("localhost:5440", "postgres"),
    VueTableauBord = Source{[Schema="public",Item="vue_tableau_bord"]}[Data]
in
    VueTableauBord
```

---

## 📊 Mesures DAX Recommandées

### KPI Global

```dax
KPI_Global = 
VAR ScorePression = [Mesure_Conformite_Pression]
VAR ScoreVitesse = 100 - AVERAGE(DETAIL_NON_CONFORMITE_VITESSE[rate_pct])
RETURN
    (ScorePression * 2 + ScoreVitesse) / 3
```

### Taux de Convergence

```dax
Taux_Convergence = 
DIVIDE(
    SUM(FAIT_SIMULATION_KPI[service_steps_valid]),
    SUM(FAIT_SIMULATION_KPI[service_steps_total]),
    0
) * 100
```

### Nombre Total de Nœuds Critiques

```dax
Noeuds_Critiques_Total = 
SUM(FAIT_SIMULATION_KPI[hydraulique_persistent_under_nodes_count]) +
SUM(FAIT_SIMULATION_KPI[hydraulique_persistent_over_nodes_count])
```

---

**Total KPIs : 25 indicateurs principaux + détails par nœud + variantes**

*Document généré à partir du code source HydroPilot*  
*Version: 1.0*  
*Date: 2026-03-16*
