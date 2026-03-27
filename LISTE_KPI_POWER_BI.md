# Liste Exhaustive des KPIs HydroPilot pour Power BI

## 📊 Vue d'ensemble

Ce document liste tous les indicateurs (KPIs) calculés par HydroPilot et disponibles pour l'intégration dans Power BI via la base de données PostgreSQL.

---

## 🎯 1. KPIs de Service et Performance Globale

### 1.1 Indicateurs de simulation
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Pas de temps total** | `steps_total` | Integer | Nombre total de pas de temps simulés | - |
| **Pas de temps valides** | `steps_valid` | Integer | Nombre de pas de temps convergés | - |
| **Pas de temps invalides** | `steps_invalid` | Integer | Nombre de pas de temps non convergés | - |
| **Pas de temps non conformes** | `steps_non_ok` | Integer | Nombre de pas de temps avec problèmes hydrauliques | - |

### 1.2 Conformité globale
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Conformité pression** | `pressure_conformity_pct` | Float | Pourcentage de conformité pression sur toute la simulation | % |
| **Verdict global** | `verdict_global` | String | Verdict final (OK / ALERTE / CRITIQUE) | - |
| **Heure critique** | `critical_hour_h` | Float | Heure du pas de temps le plus critique | heures |
| **Score KPI global** | Calculé | Float | (KPI Pression × 2 + KPI Vitesse) ÷ 3 | % |

---

## 💧 2. KPIs Hydrauliques - Pression

### 2.1 Indicateurs au pas critique
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœuds en sous-pression** | `node_under_count_critical_step` | Integer | Nombre de nœuds < 20m au pas critique | - |
| **Nœuds en surpression** | `node_over_count_critical_step` | Integer | Nombre de nœuds > 70m au pas critique | - |
| **Nœud pire pression** | `worst_pressure_node` | String | ID du nœud avec la pression minimale | - |
| **Pression minimale** | `worst_pressure_m` | Float | Valeur de pression minimale observée | m |

### 2.2 Récurrence et persistance
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Ratio récurrence pression** | `pressure_recurrence_ratio_pct` | Float | Pourcentage de récurrence des problèmes de pression | % |
| **Nœuds sous-pression persistants** | `persistent_under_nodes_count` | Integer | Nombre de nœuds en sous-pression récurrente (>20% du temps) | - |
| **Nœuds surpression persistants** | `persistent_over_nodes_count` | Integer | Nombre de nœuds en surpression récurrente (>20% du temps) | - |

### 2.3 Non-conformité par nœud
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœud** | `node` | String | Identifiant du nœud | - |
| **Taux non-conformité** | `rate_pct` | Float | % de temps en non-conformité pour ce nœud | % |
| **Occurrences non-conformes** | `non_ok_count` | Integer | Nombre de pas de temps non conformes | - |
| **Occurrences sous-pression** | `under_count` | Integer | Nombre de pas de temps < 20m | - |
| **Occurrences surpression** | `over_count` | Integer | Nombre de pas de temps > 70m | - |
| **Pas de temps analysés** | `steps` | Integer | Nombre de pas de temps valides pour ce nœud | - |

### 2.4 KPIs agrégés non-conformité pression
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœud max non-conformité** | `max_node` | String | Nœud avec le plus fort taux de non-conformité | - |
| **Taux max non-conformité** | `max_rate` | Float | Taux de non-conformité maximal | % |
| **Nœud min non-conformité** | `min_node` | String | Nœud avec le plus faible taux de non-conformité | - |
| **Taux min non-conformité** | `min_rate` | Float | Taux de non-conformité minimal | % |
| **Taux moyen non-conformité** | `mean_rate` | Float | Taux moyen de non-conformité sur tous les nœuds | % |

### 2.5 Pointes de soutirage
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Heure début pointe** | `start_hour` | Float | Heure de début de la période de sous-pression | h |
| **Heure fin pointe** | `end_hour` | Float | Heure de fin de la période de sous-pression | h |
| **Durée pointe** | `duration_h` | Float | Durée de la période de sous-pression | h |
| **Écart pression max** | `max_gap_m` | Float | Écart maximal par rapport au seuil (20m) | m |
| **Nœuds affectés** | `top_nodes` | Array | Liste des 5 nœuds les plus affectés | - |

---

## 🌊 3. KPIs Vitesse et Risques

### 3.1 Indicateurs globaux vitesse
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœuds vitesse non-OK** | `velocity_non_ok_nodes_count` | Integer | Nombre de nœuds avec vitesse hors plage | - |
| **Pas vitesse non-OK** | `velocity_steps_non_ok` | Integer | Nombre de pas de temps avec problèmes de vitesse | - |
| **Nœuds vitesse faible persistante** | `persistent_low_velocity_nodes_count` | Integer | Nœuds avec vitesse < 0.3 m/s récurrente | - |
| **Nœuds vitesse élevée persistante** | `persistent_high_velocity_nodes_count` | Integer | Nœuds avec vitesse > 2.0 m/s récurrente | - |
| **Procédure déclenchée** | `procedure_declenchee` | Boolean | Indique si une procédure d'urgence a été déclenchée | - |

### 3.2 Non-conformité vitesse par nœud
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœud** | `node` | String | Identifiant du nœud | - |
| **Taux non-conformité vitesse** | `rate_pct` | Float | % de temps en vitesse non conforme | % |
| **Occurrences non-conformes** | `non_ok_count` | Integer | Nombre de pas de temps hors plage | - |
| **Occurrences vitesse faible** | `low_count` | Integer | Nombre de pas de temps < 0.3 m/s | - |
| **Occurrences vitesse élevée** | `high_count` | Integer | Nombre de pas de temps > 2.0 m/s | - |
| **Pas de temps analysés** | `steps` | Integer | Nombre de pas de temps valides | - |

### 3.3 KPIs agrégés non-conformité vitesse
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœud max non-conformité** | `max_node` | String | Nœud avec le plus fort taux de non-conformité vitesse | - |
| **Taux max non-conformité** | `max_rate` | Float | Taux de non-conformité vitesse maximal | % |
| **Nœud min non-conformité** | `min_node` | String | Nœud avec le plus faible taux de non-conformité vitesse | - |
| **Taux min non-conformité** | `min_rate` | Float | Taux de non-conformité vitesse minimal | % |
| **Taux moyen non-conformité** | `mean_rate` | Float | Taux moyen de non-conformité vitesse | % |

### 3.4 Points chauds vitesse (Velocity Hotspots)
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœud** | `node` | String | Identifiant du nœud | - |
| **Vitesse moyenne** | `avg_velocity` | Float | Vitesse moyenne sur la simulation | m/s |
| **Vitesse minimale** | `min_velocity` | Float | Vitesse minimale observée | m/s |
| **Vitesse maximale** | `max_velocity` | Float | Vitesse maximale observée | m/s |
| **Occurrences vitesse faible** | `low_count` | Integer | Nombre de pas < 0.3 m/s | - |
| **Occurrences vitesse élevée** | `high_count` | Integer | Nombre de pas > 2.0 m/s | - |
| **Plages horaires faibles** | `low_ranges` | Array | Périodes avec vitesse faible | - |
| **Plages horaires élevées** | `high_ranges` | Array | Périodes avec vitesse élevée | - |

---

## ⚡ 4. KPIs Énergie et Pompage

### 4.1 Contexte de pompage
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Pompe présente** | `has_pump` | Boolean | Indique si le réseau possède une pompe | - |
| **ID pompe** | `pump_id` | String | Identifiant de la pompe principale | - |
| **Mode pompe** | `mode_pompe` | String | Mode de fonctionnement (onoff / speed) | - |
| **Consigne finale** | `consigne` | Float/String | Consigne appliquée (vitesse ou MARCHE/ARRÊT) | - |
| **Nombre de pompes** | `pump_count` | Integer | Nombre total de pompes dans le réseau | - |

### 4.2 Diagnostic énergie
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Récurrence problèmes** | `recurrence` | Boolean | Problèmes récurrents malgré ajustements | - |
| **Consigne bloquée** | `stuck_consigne` | Boolean | Consigne figée sans amélioration | - |
| **Oscillation** | `oscillation` | Boolean | Oscillations de consigne détectées | - |
| **Alerte capacité** | `capacity_warning` | Boolean | Pompe ne peut délivrer débit/pression requis | - |
| **Récurrence vitesse faible** | `low_velocity_recurrence` | Boolean | Vitesses faibles récurrentes | - |
| **Récurrence vitesse élevée** | `high_velocity_recurrence` | Boolean | Vitesses élevées récurrentes | - |

---

## 🔄 5. KPIs Comparatif Futur (Variantes)

### 5.1 Comparaison pression actuel vs futur
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Gain max pression** | `gain_max_pct` | Float | Amélioration du taux max de non-conformité | % |
| **Gain min pression** | `gain_min_pct` | Float | Amélioration du taux min de non-conformité | % |
| **Gain moyen pression** | `gain_mean_pct` | Float | Amélioration du taux moyen de non-conformité | % |
| **KPI pression actuel** | `current.max_rate` | Float | Taux max non-conformité situation actuelle | % |
| **KPI pression futur** | `future.max_rate` | Float | Taux max non-conformité après travaux | % |

### 5.2 Comparaison vitesse actuel vs futur
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Gain max vitesse** | `gain_max_pct` | Float | Amélioration du taux max de non-conformité vitesse | % |
| **Gain min vitesse** | `gain_min_pct` | Float | Amélioration du taux min de non-conformité vitesse | % |
| **Gain moyen vitesse** | `gain_mean_pct` | Float | Amélioration du taux moyen de non-conformité vitesse | % |
| **KPI vitesse actuel** | `current.max_rate` | Float | Taux max non-conformité vitesse actuelle | % |
| **KPI vitesse futur** | `future.max_rate` | Float | Taux max non-conformité vitesse après travaux | % |

### 5.3 Évaluation variantes
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Clé variante** | `key` | String | Identifiant de la variante (pilotage/renforcement/investissement) | - |
| **Label variante** | `label` | String | Nom descriptif de la variante | - |
| **Score variante** | `score` | Float | Score composite (2×pression + 0.35×vitesse) | - |
| **Gain global** | `has_gain` | Boolean | Indique si la variante apporte un gain significatif | - |

---

## 🗺️ 6. KPIs Topologie et Réseau

### 6.1 Inventaire réseau
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nombre de nœuds** | `nodes_count` | Integer | Nombre total de nœuds dans le réseau | - |
| **Nombre de jonctions** | `junctions_count` | Integer | Nombre de jonctions (nœuds de demande) | - |
| **Nombre de conduites** | `pipes_count` | Integer | Nombre de conduites | - |
| **Nombre de réservoirs** | `reservoirs_count` | Integer | Nombre de réservoirs | - |
| **Nombre de châteaux d'eau** | `tanks_count` | Integer | Nombre de châteaux d'eau | - |
| **Nombre de vannes** | `valves_count` | Integer | Nombre de vannes | - |

### 6.2 Caractéristiques réseau
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Longueur totale conduites** | Calculé | Float | Somme des longueurs de toutes les conduites | m |
| **Diamètre moyen** | Calculé | Float | Diamètre moyen des conduites | mm |
| **Rugosité moyenne** | Calculé | Float | Rugosité moyenne (coefficient C) | - |
| **Élévation min** | Calculé | Float | Élévation minimale du réseau | m |
| **Élévation max** | Calculé | Float | Élévation maximale du réseau | m |

---

## 🔍 7. KPIs Analyse Croisement Temporel-Spatial

### 7.1 Croisement critique
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Heures critiques** | `critical_hours` | Integer | Nombre d'heures avec croisement pression/vitesse | - |
| **Segments critiques** | `critical_segments` | Integer | Nombre de segments avec problèmes simultanés | - |
| **Ratio croisement** | Calculé | Float | % d'heures critiques / heures totales | % |

### 7.2 Profils de chute de pression
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Segment** | `segment` | String | Identifiant du segment (source → nœud) | - |
| **Perte de charge** | `delta_p` | Float | Chute de pression sur le segment | m |
| **Distance** | `distance` | Float | Distance hydraulique source → nœud | m |
| **Gradient pression** | `gradient` | Float | Perte de charge par mètre | m/m |
| **Nœuds affectés** | `affected_nodes` | Array | Liste des nœuds sur le chemin critique | - |

---

## 🛠️ 8. KPIs Chemins Hydrauliques Critiques

### 8.1 Analyse des chemins
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nœud critique** | `critical_node` | String | Nœud de destination du chemin | - |
| **Source** | `source` | String | Réservoir source du chemin | - |
| **Longueur chemin** | `path_length` | Float | Longueur totale du chemin | m |
| **Nombre de conduites** | `pipe_count` | Integer | Nombre de conduites sur le chemin | - |
| **Perte charge totale** | `total_head_loss` | Float | Perte de charge totale sur le chemin | m |

### 8.2 Conduites limitantes
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **ID conduite** | `pipe_id` | String | Identifiant de la conduite limitante | - |
| **Diamètre** | `diameter` | Float | Diamètre de la conduite | mm |
| **Longueur** | `length` | Float | Longueur de la conduite | m |
| **Rugosité** | `roughness` | Float | Coefficient de rugosité C | - |
| **Perte charge** | `head_loss` | Float | Perte de charge sur cette conduite | m |
| **% perte totale** | `loss_pct` | Float | % de la perte totale du chemin | % |
| **Débit** | `flow` | Float | Débit dans la conduite | m³/h |
| **Vitesse** | `velocity` | Float | Vitesse dans la conduite | m/s |

---

## 📋 9. KPIs Qualité des Données et Décision

### 9.1 Maturité décisionnelle
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Statut données** | `status` | String | indicatif_uniquement / decisionnel_prudent / decisionnel_plein | - |
| **Score maturité** | `score` | Float | Score de maturité des données (0-100) | % |
| **Niveau confiance** | `confidence_level` | String | Niveau de confiance de la décision | - |

### 9.2 Vérifications données
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Modèle INP OK** | `inp_model.ok` | Boolean | Modèle hydraulique présent et valide | - |
| **Chronique pression OK** | `pressure_timeseries.ok` | Boolean | Série temporelle pression ≥ 3 points | - |
| **Points pression** | `pressure_timeseries.count` | Integer | Nombre de points de mesure pression | - |
| **Chronique débit OK** | `inlet_flow_timeseries.ok` | Boolean | Série temporelle débit entrant présente | - |
| **Points débit** | `inlet_flow_timeseries.count` | Integer | Nombre de points de mesure débit | - |
| **Profil horaire OK** | `hourly_demand_pattern.ok` | Boolean | Profil de consommation 24h présent | - |

### 9.3 Contexte débit entrant
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Débit moyen** | `avg_m3_h` | Float | Débit entrant moyen mesuré | m³/h |
| **Points utilisés** | `used_count` | Integer | Nombre de mesures utilisées | - |
| **Points valides** | `valid_count` | Integer | Nombre de mesures qualifiées | - |
| **Points rejetés** | `rejected_out_of_bounds` | Integer | Mesures hors bornes métier | - |
| **Borne min** | `bounds.global.min_m3_h` | Float | Borne minimale acceptable | m³/h |
| **Borne max** | `bounds.global.max_m3_h` | Float | Borne maximale acceptable | m³/h |

---

## 🤖 10. KPIs Agents et Recommandations

### 10.1 Conférence des agents
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nombre de rounds** | `rounds_count` | Integer | Nombre d'itérations de dialogue | - |
| **Convergence atteinte** | `converged` | Boolean | Agents ont convergé vers une solution | - |
| **Nombre de thèses** | `theses_count` | Integer | Nombre de thèses émises par les agents | - |
| **Contradictions** | `contradictions_count` | Integer | Nombre de contradictions détectées | - |

### 10.2 Actions recommandées
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Actions immédiates** | `immediate_count` | Integer | Nombre d'actions horizon H0 (0-4h) | - |
| **Actions court terme** | `short_term_count` | Integer | Nombre d'actions horizon H1 (4-24h) | - |
| **Actions moyen terme** | `medium_term_count` | Integer | Nombre d'actions horizon H2 (1-7j) | - |
| **Actions long terme** | `long_term_count` | Integer | Nombre d'actions horizon H3 (>7j) | - |
| **Actions techniques** | `technical_count` | Integer | Nombre d'actions techniques (infrastructure) | - |
| **Actions exploitation** | `operational_count` | Integer | Nombre d'actions d'exploitation | - |

---

## 📊 11. KPIs Paramètres de Simulation

### 11.1 Configuration utilisée
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Profil** | `profile` | String | Profil de simulation utilisé | - |
| **Nom scénario** | `scenario_name` | String | Nom du scénario simulé | - |
| **Pas de temps** | `time_step_s` | Float | Pas de temps hydraulique | secondes |
| **Rounds max** | `max_rounds` | Integer | Nombre maximum d'itérations | - |
| **Seuil pression min** | `seuil` | Float | Seuil minimal de pression | m |
| **Seuil pression max** | `seuil_max` | Float | Seuil maximal de pression | m |
| **Seuil vitesse min** | `seuil_vitesse_min` | Float | Seuil minimal de vitesse | m/s |
| **Seuil vitesse max** | `seuil_vitesse_max` | Float | Seuil maximal de vitesse | m/s |
| **Seuil récurrence pression** | `seuil_recurrence_pression` | Float | Seuil de récurrence problèmes pression | - |
| **Seuil récurrence énergie** | `seuil_recurrence_energie` | Float | Seuil de récurrence problèmes énergie | - |
| **Seuil récurrence vitesse** | `seuil_recurrence_vitesse` | Float | Seuil de récurrence problèmes vitesse | - |

### 11.2 Métadonnées simulation
| KPI | Nom technique | Type | Description | Unité |
|-----|---------------|------|-------------|-------|
| **Nom réseau** | `network` | String | Nom du fichier .inp | - |
| **Date simulation** | `timestamp` | DateTime | Date/heure d'exécution | - |
| **Durée simulation** | `simulation_duration` | Float | Durée totale simulée | heures |
| **Multiplicateur demande** | `inlet_demand_multiplier` | Float | Facteur d'ajustement de la demande | - |

---

## 📈 12. KPIs Calculés et Dérivés (pour Power BI)

### 12.1 Indicateurs de performance
| KPI | Formule | Description | Unité |
|-----|---------|-------------|-------|
| **Taux de convergence** | `steps_valid / steps_total × 100` | % de pas de temps convergés | % |
| **Taux de défaillance** | `steps_non_ok / steps_valid × 100` | % de pas de temps avec problèmes | % |
| **Score pression** | `100 - mean_rate (pression)` | Score de conformité pression | % |
| **Score vitesse** | `100 - mean_rate (vitesse)` | Score de conformité vitesse | % |
| **KPI Global HydroPilot** | `(Score_pression × 2 + Score_vitesse) / 3` | KPI global pondéré | % |
| **Sévérité réseau** | `persistent_under_nodes + persistent_over_nodes` | Nombre total de nœuds problématiques | - |
| **Efficacité variante** | `(gain_mean_pression + gain_mean_vitesse) / 2` | Gain moyen de la variante | % |

### 12.2 Ratios et tendances
| KPI | Formule | Description | Unité |
|-----|---------|-------------|-------|
| **Ratio sous/surpression** | `node_under_count / node_over_count` | Équilibre des problèmes de pression | - |
| **Densité problèmes** | `velocity_non_ok_nodes / junctions_count × 100` | % de nœuds avec problèmes vitesse | % |
| **Intensité pointes** | `Σ(duration_h × max_gap_m)` | Intensité cumulée des pointes de soutirage | m·h |
| **Taux utilisation pompe** | `steps_pump_on / steps_total × 100` | % du temps pompe en marche | % |

---

## 🎨 13. Dimensions pour Power BI

### 13.1 Dimensions temporelles
- **Heure de la journée** (0-24h)
- **Pas de temps** (index)
- **Période** (Pointe matin / Midi / Pointe soir / Nuit)
- **Jour de la semaine**
- **Date de simulation**

### 13.2 Dimensions spatiales
- **Nœud** (ID)
- **Type de nœud** (Jonction / Réservoir / Château d'eau)
- **Zone** (si sectorisation disponible)
- **Source d'alimentation** (réservoir parent)
- **Conduite** (ID)
- **Segment critique** (source → nœud)

### 13.3 Dimensions catégorielles
- **Verdict** (OK / ALERTE / CRITIQUE)
- **Type de problème** (Sous-pression / Surpression / Vitesse faible / Vitesse élevée)
- **Horizon d'action** (H0 / H1 / H2 / H3)
- **Type d'action** (Technique / Exploitation)
- **Variante** (Pilotage / Renforcement / Investissement)
- **Statut données** (Indicatif / Décisionnel prudent / Décisionnel plein)

---

## 💾 Structure de la Base de Données PostgreSQL

### Table principale: `simulation_kpis`

```sql
CREATE TABLE simulation_kpis (
    -- Métadonnées
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP,
    network VARCHAR(255),
    scenario_name VARCHAR(255),
    project_id VARCHAR(255),
    
    -- KPIs Service
    steps_total INTEGER,
    steps_valid INTEGER,
    steps_invalid INTEGER,
    steps_non_ok INTEGER,
    pressure_conformity_pct FLOAT,
    verdict_global VARCHAR(50),
    critical_hour_h FLOAT,
    
    -- KPIs Hydrauliques
    node_under_count_critical_step INTEGER,
    node_over_count_critical_step INTEGER,
    worst_pressure_node VARCHAR(100),
    worst_pressure_m FLOAT,
    pressure_recurrence_ratio_pct FLOAT,
    persistent_under_nodes_count INTEGER,
    persistent_over_nodes_count INTEGER,
    
    -- KPIs Vitesse
    velocity_non_ok_nodes_count INTEGER,
    velocity_steps_non_ok INTEGER,
    persistent_low_velocity_nodes_count INTEGER,
    persistent_high_velocity_nodes_count INTEGER,
    procedure_declenchee BOOLEAN,
    
    -- KPIs Énergie
    mode_pompe VARCHAR(50),
    consigne VARCHAR(50),
    has_pump BOOLEAN,
    pump_id VARCHAR(100),
    
    -- Paramètres
    profile VARCHAR(100),
    time_step_s FLOAT,
    seuil FLOAT,
    seuil_max FLOAT,
    seuil_vitesse_min FLOAT,
    seuil_vitesse_max FLOAT,
    
    -- JSON pour données complexes
    node_non_conformity JSONB,
    node_velocity_non_conformity JSONB,
    withdrawal_peaks JSONB,
    velocity_hotspots JSONB,
    critical_paths JSONB,
    future_variants JSONB,
    comparatif_futur JSONB,
    agent_actions JSONB,
    data_readiness JSONB
);
```

---

## 📊 Exemples de Visualisations Power BI

### Tableaux de bord recommandés

1. **Vue d'ensemble Performance**
   - Jauge KPI Global (0-100%)
   - Carte verdict (OK/ALERTE/CRITIQUE)
   - Évolution temporelle conformité
   - Top 10 nœuds critiques

2. **Analyse Pression**
   - Carte réseau avec gradient pression
   - Histogramme distribution pression
   - Timeline des pointes de soutirage
   - Matrice nœuds × heures critiques

3. **Analyse Vitesse**
   - Points chauds vitesse (heatmap)
   - Courbes vitesse par nœud
   - Répartition vitesses faibles/élevées
   - Tendance récurrence problèmes

4. **Comparatif Variantes**
   - Radar chart scores variantes
   - Barres gains pression/vitesse
   - ROI estimé par variante
   - Priorisation actions

5. **Qualité Décision**
   - Indicateur maturité données
   - Checklist vérifications
   - Niveau de confiance
   - Traçabilité actions

---

## 🔗 Connexion Power BI

### Chaîne de connexion PostgreSQL

```
Serveur: localhost
Port: 5440
Base de données: postgres
Utilisateur: postgres
Mot de passe: mysecretpassword
```

### Requête DAX exemple - KPI Global

```dax
KPI_Global = 
VAR ScorePression = 100 - [Taux_Moyen_NonConformite_Pression]
VAR ScoreVitesse = 100 - [Taux_Moyen_NonConformite_Vitesse]
RETURN
    (ScorePression * 2 + ScoreVitesse) / 3
```

### Requête SQL exemple - Top nœuds critiques

```sql
SELECT 
    node,
    rate_pct,
    under_count,
    over_count,
    steps
FROM (
    SELECT 
        jsonb_array_elements(node_non_conformity) as node_data
    FROM simulation_kpis
    WHERE scenario_name = 'Scenario_Actuel'
    ORDER BY timestamp DESC
    LIMIT 1
) t,
LATERAL jsonb_to_record(node_data) AS (
    node TEXT,
    rate_pct FLOAT,
    under_count INTEGER,
    over_count INTEGER,
    steps INTEGER
)
ORDER BY rate_pct DESC
LIMIT 10;
```

---

## 📝 Notes Importantes

1. **Tous les KPIs sont calculés automatiquement** lors de chaque simulation HydroPilot
2. **Les données JSON** permettent de stocker des structures complexes (listes de nœuds, variantes, etc.)
3. **La granularité temporelle** dépend du pas de temps configuré (typiquement 1 heure)
4. **Les seuils** sont configurables selon les normes locales
5. **L'historique** est conservé pour analyse de tendances

---

**Document généré par HydroPilot**  
*Version: 1.0*  
*Date: 2026-03-16*
