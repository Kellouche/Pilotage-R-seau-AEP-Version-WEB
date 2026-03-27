# Base de Données HydroPilot - Schéma en Étoile

## 📋 Vue d'ensemble

Ce dossier contient le schéma en étoile PostgreSQL pour l'enregistrement et l'analyse des KPIs HydroPilot dans Power BI.

## 🗂️ Fichiers

- **`schema_star.sql`** : Script SQL de création du schéma complet
- **`init_database.py`** : Script Python d'initialisation automatique
- **`README.md`** : Ce fichier

## 🚀 Installation Rapide

### Prérequis

1. PostgreSQL installé et démarré
2. Paramètres de connexion configurés dans `core/database.py`:
   - Serveur: `localhost`
   - Port: `5440`
   - Base de données: `postgres`
   - Utilisateur: `postgres`
   - Mot de passe: `mysecretpassword`

### Méthode 1 : Script Python (Recommandé)

```bash
python database/init_database.py
```

Le script va:
- ✅ Tester la connexion PostgreSQL
- ✅ Créer toutes les tables et vues
- ✅ Vérifier l'intégrité du schéma
- ✅ Afficher un rapport détaillé

### Méthode 2 : Exécution SQL Manuelle

```bash
psql -U postgres -d postgres -f database/schema_star.sql
```

## 📊 Structure du Schéma

### Tables de Dimension

| Table | Description | Clé Primaire |
|-------|-------------|--------------|
| `dim_calendrier` | Dimension temporelle | `id_date` |
| `dim_projet` | Projets/réseaux | `id_projet` |
| `dim_scenario` | Scénarios de simulation | `id_scenario` |
| `dim_verdict` | Référentiel verdicts | `id_verdict` |

### Table de Faits

| Table | Description | Clé Primaire |
|-------|-------------|--------------|
| `fait_simulation_kpi` | KPIs de simulation | `id_simulation` |

**25 KPIs mesurés:**
- 6 KPIs Service (steps, conformité, verdict)
- 7 KPIs Hydraulique (pression, récurrence)
- 5 KPIs Vitesse/Risque (vitesse, procédures)
- 7 KPIs Comparatif Futur (gains variantes)

### Tables de Détail

| Table | Description | Clé Primaire |
|-------|-------------|--------------|
| `detail_non_conformite_pression` | Détails par nœud (pression) | `id_detail` |
| `detail_non_conformite_vitesse` | Détails par nœud (vitesse) | `id_detail` |
| `detail_variantes_futur` | Variantes d'investissement | `id_variante` |

### Vues Métier (Power BI)

| Vue | Description | Usage |
|-----|-------------|-------|
| `vue_tableau_bord` | Vue principale complète | Dashboard général |
| `vue_top_noeuds_pression` | Nœuds critiques pression | Analyse détaillée |
| `vue_top_noeuds_vitesse` | Nœuds critiques vitesse | Analyse détaillée |
| `vue_evolution_temporelle` | Évolution KPIs | Tendances |

## 🔄 Utilisation

### 1. Enregistrement Automatique

Les KPIs sont **automatiquement enregistrés** après chaque simulation HydroPilot.

Le processus:
1. Simulation lancée via HydroPilot
2. KPIs calculés par le moteur
3. Fonction `_write_kpis_to_database()` appelée
4. Données insérées dans le schéma en étoile
5. Confirmation affichée dans la console

### 2. Messages de Statut

Le système affiche des messages clairs à chaque étape:

```
================================================================================
📊 ENREGISTREMENT DES KPIs EN BASE DE DONNÉES
================================================================================

[1/8] Connexion à la base de données PostgreSQL...
✅ Connexion base de données OK - Schéma en étoile présent

[2/8] Vérification du schéma en étoile...
✓ Calendrier: Date 2026-03-16 créée avec succès (ID: 20260316)

[3/8] Extraction des informations du projet...
   Projet: mon_reseau

[4/8] Gestion des dimensions...
✓ Projet: 'mon_reseau' créé avec succès (ID: 1)
✓ Scénario: 'Scenario_Standard' créé avec succès (ID: 1)
✓ Verdict: 'ALERTE' trouvé (ID: 2)

[5/8] Préparation des KPIs pour la table de faits...
   KPIs Service: 6 indicateurs
   KPIs Hydraulique: 7 indicateurs
   KPIs Vitesse: 5 indicateurs

[6/8] Insertion dans la table de faits...
✅ Table de faits: Simulation enregistrée (ID: 42)

[7/8] Insertion des tables de détail...
✓ Détail Pression: 15 nœuds insérés pour simulation 42
✓ Détail Vitesse: 8 nœuds insérés pour simulation 42
✓ Variantes: 3 variantes insérées pour simulation 42

[8/8] Résumé de l'enregistrement...
================================================================================
✅ ENREGISTREMENT RÉUSSI
================================================================================
   ID Simulation: 42
   Projet: mon_reseau (ID: 1)
   Scénario: Scenario_Standard (ID: 1)
   Verdict: ALERTE (ID: 2)
   Date: 2026-03-16 14:30:00 (ID: 20260316)
   Détails pression: 15 nœuds
   Détails vitesse: 8 nœuds
   Variantes futures: 3 variantes
================================================================================
```

### 3. Gestion des Erreurs

Le système détecte et signale clairement les erreurs:

#### Erreur de Connexion
```
❌ ERREUR CRITIQUE: Impossible de se connecter à la base de données
   Vérifiez les paramètres dans core/database.py:
   - Serveur: localhost:5440
   - Base: postgres
   - Utilisateur: postgres
   - Mot de passe: mysecretpassword
```

#### Schéma Non Initialisé
```
❌ ERREUR: Le schéma en étoile n'est pas initialisé
   Exécutez le script: database/schema_star.sql
   Commande: psql -U postgres -d postgres -f database/schema_star.sql
```

#### Erreur d'Insertion
```
❌ ERREUR [Détail Pression]: Impossible d'insérer les détails pour simulation 42
   Violation de contrainte de clé étrangère
```

## 🔗 Connexion Power BI

### Paramètres de Connexion

```
Type de source: PostgreSQL
Serveur: localhost:5440
Base de données: postgres
Mode de connexion: Base de données
Nom d'utilisateur: postgres
Mot de passe: mysecretpassword
```

### Requête Power Query Recommandée

```powerquery
let
    Source = PostgreSQL.Database("localhost:5440", "postgres"),
    VueTableauBord = Source{[Schema="public",Item="vue_tableau_bord"]}[Data]
in
    VueTableauBord
```

### Tables à Importer

Pour un tableau de bord complet:
1. **`vue_tableau_bord`** - Vue principale (obligatoire)
2. **`vue_top_noeuds_pression`** - Détails pression (optionnel)
3. **`vue_top_noeuds_vitesse`** - Détails vitesse (optionnel)
4. **`vue_evolution_temporelle`** - Tendances (optionnel)

## 🧪 Tests et Vérification

### Vérifier les Données

```sql
-- Nombre de simulations enregistrées
SELECT COUNT(*) FROM fait_simulation_kpi;

-- Dernières simulations
SELECT * FROM vue_tableau_bord 
ORDER BY simulation_timestamp DESC 
LIMIT 10;

-- Projets actifs
SELECT project_id, nom_projet, date_derniere_simulation
FROM dim_projet 
WHERE actif = TRUE;

-- Top 10 nœuds critiques (pression)
SELECT * FROM vue_top_noeuds_pression 
LIMIT 10;
```

### Statistiques du Schéma

```sql
-- Nombre d'enregistrements par table
SELECT 
    'fait_simulation_kpi' as table_name,
    COUNT(*) as nb_lignes
FROM fait_simulation_kpi
UNION ALL
SELECT 
    'detail_non_conformite_pression',
    COUNT(*)
FROM detail_non_conformite_pression
UNION ALL
SELECT 
    'detail_non_conformite_vitesse',
    COUNT(*)
FROM detail_non_conformite_vitesse;
```

## 🛠️ Maintenance

### Réinitialiser le Schéma

Pour repartir de zéro:

```bash
# Méthode 1: Via script Python
python database/init_database.py

# Méthode 2: Via SQL
psql -U postgres -d postgres -f database/schema_star.sql
```

### Sauvegarder les Données

```bash
# Sauvegarder toute la base
pg_dump -U postgres -d postgres > backup_hydropilot.sql

# Sauvegarder uniquement les données (sans schéma)
pg_dump -U postgres -d postgres --data-only > backup_data.sql
```

### Restaurer les Données

```bash
psql -U postgres -d postgres < backup_hydropilot.sql
```

## 📚 Documentation Complémentaire

- **`SCHEMA_KPI_POWER_BI.md`** : Documentation complète du schéma
- **`LISTE_KPI_POWER_BI.md`** : Liste exhaustive des KPIs disponibles
- **`core/database_star_helpers.py`** : Code source des fonctions helper

## ⚠️ Dépannage

### Problème: Tables non créées

**Solution:**
```bash
# Vérifier que PostgreSQL est démarré
pg_isready -h localhost -p 5440

# Réexécuter le script
python database/init_database.py
```

### Problème: Erreur de connexion

**Solution:**
1. Vérifier que PostgreSQL écoute sur le port 5440
2. Vérifier le fichier `postgresql.conf`
3. Vérifier le fichier `pg_hba.conf` (authentification)

### Problème: Données non insérées

**Solution:**
1. Vérifier les logs de simulation HydroPilot
2. Vérifier que `skip_db_write` n'est pas à `True`
3. Consulter les messages d'erreur détaillés dans la console

## 📞 Support

En cas de problème:
1. Consulter les messages d'erreur détaillés
2. Vérifier les logs PostgreSQL
3. Exécuter `python database/init_database.py` pour diagnostiquer
4. Consulter la documentation PostgreSQL

---

**Version:** 1.0  
**Date:** 2026-03-16  
**Auteur:** HydroPilot Team
