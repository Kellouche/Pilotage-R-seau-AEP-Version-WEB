# 🚀 Guide Rapide - KPIs HydroPilot pour Power BI

## ✅ Statut : Schéma Opérationnel

Le schéma en étoile PostgreSQL est **créé et vérifié** avec succès !

---

## 📋 Tables Créées (8 tables)

### Dimensions (4)
- ✅ `dim_calendrier` - Dimension temporelle
- ✅ `dim_projet` - Projets/réseaux
- ✅ `dim_scenario` - Scénarios de simulation
- ✅ `dim_verdict` - Verdicts (OK, ALERTE, CRITIQUE)

### Table de Faits (1)
- ✅ `fait_simulation_kpi` - **25 KPIs** par simulation

### Tables de Détail (3)
- ✅ `detail_non_conformite_pression` - Détails par nœud
- ✅ `detail_non_conformite_vitesse` - Détails par nœud
- ✅ `detail_variantes_futur` - Variantes d'investissement

---

## 🎯 Utilisation

### 1. Lancer une Simulation HydroPilot

Les KPIs sont **automatiquement enregistrés** après chaque simulation.

**Console affichera :**
```
================================================================================
📊 ENREGISTREMENT DES KPIs EN BASE DE DONNÉES
================================================================================

[1/8] Connexion à la base de données PostgreSQL...
✅ Connexion base de données OK - Schéma en étoile présent

[2/8] Vérification du schéma en étoile...
✓ Calendrier: Date 2026-03-16 créée avec succès

[3/8] Extraction des informations du projet...
   Projet: mon_reseau

[4/8] Gestion des dimensions...
✓ Projet: 'mon_reseau' créé avec succès (ID: 1)
✓ Scénario: 'Scenario_Standard' créé avec succès (ID: 1)
✓ Verdict: 'ALERTE' trouvé (ID: 2)

[5/8] Préparation des KPIs...
   KPIs Service: 6 indicateurs
   KPIs Hydraulique: 7 indicateurs
   KPIs Vitesse: 5 indicateurs

[6/8] Insertion dans la table de faits...
✅ Table de faits: Simulation enregistrée (ID: 1)

[7/8] Insertion des tables de détail...
✓ Détail Pression: 15 nœuds insérés
✓ Détail Vitesse: 8 nœuds insérés
✓ Variantes: 3 variantes insérées

[8/8] Résumé...
================================================================================
✅ ENREGISTREMENT RÉUSSI
================================================================================
```

### 2. Connecter Power BI

**Paramètres de connexion :**
```
Type de source : PostgreSQL
Serveur        : localhost:5440
Base de données: postgres
Utilisateur    : postgres
Mot de passe   : mysecretpassword
```

**Tables à importer :**
- `fait_simulation_kpi` (table principale avec 25 KPIs)
- `dim_calendrier` (dates)
- `dim_projet` (projets)
- `dim_scenario` (scénarios)
- `dim_verdict` (verdicts)

**Optionnel (détails) :**
- `detail_non_conformite_pression`
- `detail_non_conformite_vitesse`
- `detail_variantes_futur`

### 3. Créer les Relations dans Power BI

```
dim_calendrier[id_date] ➜ fait_simulation_kpi[id_date]
dim_projet[id_projet] ➜ fait_simulation_kpi[id_projet]
dim_scenario[id_scenario] ➜ fait_simulation_kpi[id_scenario]
dim_verdict[id_verdict] ➜ fait_simulation_kpi[id_verdict]

fait_simulation_kpi[id_simulation] ➜ detail_non_conformite_pression[id_simulation]
fait_simulation_kpi[id_simulation] ➜ detail_non_conformite_vitesse[id_simulation]
fait_simulation_kpi[id_simulation] ➜ detail_variantes_futur[id_simulation]
```

---

## 📊 KPIs Disponibles (25 indicateurs)

### Service (6 KPIs)
- `service_steps_total` - Nombre total de pas de temps
- `service_steps_valid` - Pas de temps convergés
- `service_steps_non_ok` - Pas de temps avec problèmes
- `service_pressure_conformity_pct` - % conformité pression
- `service_verdict_global` - Verdict (OK/ALERTE/CRITIQUE)
- `service_critical_hour_h` - Heure critique

### Hydraulique (7 KPIs)
- `hydraulique_node_under_count_critical_step` - Nœuds sous-pression
- `hydraulique_node_over_count_critical_step` - Nœuds surpression
- `hydraulique_worst_pressure_node` - Nœud pire pression
- `hydraulique_worst_pressure_m` - Valeur pire pression (m)
- `hydraulique_pressure_recurrence_ratio_pct` - Ratio récurrence (%)
- `hydraulique_persistent_under_nodes_count` - Sous-pression persistante
- `hydraulique_persistent_over_nodes_count` - Surpression persistante

### Vitesse/Risque (5 KPIs)
- `vitesse_risque_velocity_non_ok_nodes_count` - Nœuds vitesse non conforme
- `vitesse_risque_velocity_steps_non_ok` - Pas de temps problèmes vitesse
- `vitesse_risque_persistent_low_velocity_nodes_count` - Vitesse faible persistante
- `vitesse_risque_persistent_high_velocity_nodes_count` - Vitesse élevée persistante
- `vitesse_risque_procedure_declenchee` - Procédure urgence (booléen)

### Comparatif Futur (7 KPIs - optionnels)
- `comparatif_futur_pressure_gain_max_pct` - Gain max pression (%)
- `comparatif_futur_pressure_gain_min_pct` - Gain min pression (%)
- `comparatif_futur_pressure_gain_mean_pct` - Gain moyen pression (%)
- `comparatif_futur_velocity_gain_max_pct` - Gain max vitesse (%)
- `comparatif_futur_velocity_gain_min_pct` - Gain min vitesse (%)
- `comparatif_futur_velocity_gain_mean_pct` - Gain moyen vitesse (%)
- `comparatif_futur_has_gain` - Gain significatif (booléen)

---

## 🔧 Maintenance

### Réinitialiser le Schéma

Si besoin de recréer les tables :

```bash
python database/fix_schema.py
```

### Vérifier l'État du Schéma

```bash
python -c "from core.database_star_helpers import test_database_connection; from core.database import get_db_engine; engine = get_db_engine(); test_database_connection(engine)"
```

### Consulter les Données

```sql
-- Nombre de simulations
SELECT COUNT(*) FROM fait_simulation_kpi;

-- Dernières simulations
SELECT 
    id_simulation,
    simulation_timestamp,
    service_verdict_global,
    service_pressure_conformity_pct
FROM fait_simulation_kpi
ORDER BY simulation_timestamp DESC
LIMIT 10;

-- Projets actifs
SELECT project_id, nom_projet, date_derniere_simulation
FROM dim_projet
WHERE actif = TRUE;
```

---

## 📈 Exemples de Mesures DAX

### KPI Global
```dax
KPI_Global = 
VAR ScorePression = [service_pressure_conformity_pct]
VAR ScoreRecurrence = 100 - [hydraulique_pressure_recurrence_ratio_pct]
RETURN
    (ScorePression * 2 + ScoreRecurrence) / 3
```

### Taux de Convergence
```dax
Taux_Convergence = 
DIVIDE(
    SUM(fait_simulation_kpi[service_steps_valid]),
    SUM(fait_simulation_kpi[service_steps_total]),
    0
) * 100
```

### Nombre de Nœuds Critiques
```dax
Noeuds_Critiques = 
SUM(fait_simulation_kpi[hydraulique_persistent_under_nodes_count]) +
SUM(fait_simulation_kpi[hydraulique_persistent_over_nodes_count])
```

---

## ❌ Dépannage

### Problème : Tables non visibles dans Power BI

**Solution :**
1. Vérifier la connexion PostgreSQL (port 5440)
2. Actualiser la liste des tables dans Power BI
3. Vérifier que le schéma est "public"

### Problème : Aucune donnée dans les tables

**Solution :**
1. Lancer une simulation HydroPilot
2. Vérifier les messages dans la console
3. Vérifier que `skip_db_write` n'est pas à `True`

### Problème : Erreur de connexion Power BI

**Solution :**
1. Installer le driver PostgreSQL pour Power BI
2. Vérifier que PostgreSQL écoute sur 0.0.0.0:5440
3. Vérifier le fichier `pg_hba.conf` (autoriser connexions)

---

## 📚 Documentation Complète

- **`SCHEMA_KPI_POWER_BI.md`** - Documentation détaillée du schéma
- **`database/README.md`** - Guide d'installation et maintenance
- **`core/database_star_helpers.py`** - Code source des fonctions

---

**Version :** 1.0  
**Date :** 2026-03-16  
**Statut :** ✅ Opérationnel
