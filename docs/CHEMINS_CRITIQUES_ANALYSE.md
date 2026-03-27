# 🔍 Analyse Avancée des Chemins Hydrauliques Critiques

## Vue d'ensemble

Le module `core/hydraulic_path_analysis.py` identifie automatiquement les **conduites limitantes** (goulots d'étranglement) sur les chemins hydrauliques critiques du réseau.

## Fonctionnalités

### 1. Détection des Conduites Limitantes

Pour chaque chemin critique (source → nœud critique), le module identifie:

- **Diamètre insuffisant** (DN < 150mm)
- **Perte de charge excessive** (> 10 m/km)
- **Rugosité élevée** (coefficient C > 130)
- **Longueur excessive** (> 2 km)

### 2. Score de Goulot d'Étranglement

Algorithme pondéré pour classer les conduites:

```
Score = (Perte_charge_par_km × 0.4) + 
        (Pénalité_diamètre × 0.3) + 
        (Facteur_longueur × 0.2) + 
        (Facteur_rugosité × 0.1)
```

**Interprétation:**
- Score > 15 : Conduite très limitante (priorité haute)
- Score 10-15 : Conduite limitante (priorité moyenne)
- Score < 10 : Conduite peu limitante

### 3. Recommandations Automatiques

Le module génère des recommandations d'actions concrètes:

**Exemples:**
```
✓ Remplacer la conduite P-1234 (DN100) par DN150 sur 850m
✓ Nettoyer/réhabiliter la conduite P-5678 (rugosité élevée C=140)
✓ Étudier un by-pass pour court-circuiter la conduite P-9012 (2.5 km)
✓ Surveiller également 3 autre(s) conduite(s) avec pertes significatives
```

## Intégration dans HydroPilot

### Pipeline de Simulation

Le module est automatiquement appelé après la génération des cartes de branches critiques:

```python
# core/simulation_pipeline.py (ligne 780-819)
critical_paths_analysis = analyze_critical_hydraulic_paths(
    inp_path=args.inp,
    pressure_results=pressure_results,
    critical_nodes=critical_nodes,  # Top 10 nœuds sous-pression
    sources=sources,                # Réservoirs
    time_hours=time_hours,
)
```

### Résultats dans results.json

Les résultats sont ajoutés dans `decision_intelligence.critical_paths_analysis`:

```json
{
  "decision_intelligence": {
    "critical_paths_analysis": {
      "BD1339": {
        "source": "wNode_7",
        "target": "BD1339",
        "path_length_m": 2450,
        "total_head_loss_m": 23.94,
        "bottleneck_pipe": "P-1234",
        "bottleneck_reason": "Diamètre insuffisant (DN100) + Perte de charge excessive (12.5 m/km)",
        "recommended_actions": [
          "Remplacer la conduite P-1234 (DN100) par DN150 sur 850m",
          "Nettoyer/réhabiliter la conduite P-1234 (rugosité élevée C=135)"
        ],
        "segments": [
          {
            "pipe_id": "P-1234",
            "diameter_mm": 100,
            "length_m": 850,
            "head_loss_m": 10.6,
            "head_loss_per_km": 12.5,
            "bottleneck_score": 18.3
          }
        ]
      }
    }
  }
}
```

### Rapport Texte

Un rapport synthétique est généré dans `outputs/rapports/chemins_critiques_analyse.txt`:

```
=== ANALYSE DES CHEMINS HYDRAULIQUES CRITIQUES ===

1. Chemin: wNode_7 → BD1339
   Longueur totale: 2.45 km
   Perte de charge totale: 23.94 m
   Conduite limitante: P-1234
   Raison: Diamètre insuffisant (DN100) + Perte de charge excessive (12.5 m/km)
   Recommandations:
   - Remplacer la conduite P-1234 (DN100) par DN150 sur 850m
   - Nettoyer/réhabiliter la conduite P-1234 (rugosité élevée C=135)
```

## Utilisation

### Via Interface Web

L'analyse est automatiquement exécutée lors de chaque simulation. Les résultats sont disponibles dans:

1. **Onglet Résultats** → Section "Chemins Critiques"
2. **Rapport HydroPilot** → Annexe "Conduites Limitantes"
3. **Fichier JSON** → `decision_intelligence.critical_paths_analysis`

### Via Ligne de Commande

```bash
python -m core.simulation_pipeline \
  --inp "projects/MonProjet/data/reseau.inp" \
  --profile Domestique \
  --scenario Normal \
  --duration 24 \
  --project "projects/MonProjet"
```

Le rapport sera généré dans `projects/MonProjet/outputs/rapports/chemins_critiques_analyse.txt`

## Algorithme Détaillé

### Étape 1: Identification des Nœuds Critiques

```python
# Top 10 nœuds avec sous-pression persistante
critical_nodes = [node for node in persistent_under_nodes[:10]]
```

### Étape 2: Calcul du Chemin le Plus Court

Pour chaque nœud critique, calcul du chemin hydraulique depuis la source la plus proche (algorithme de Dijkstra).

### Étape 3: Analyse Segment par Segment

Pour chaque conduite du chemin:
- Extraction des propriétés (DN, L, C)
- Calcul de la perte de charge
- Calcul du score de goulot d'étranglement

### Étape 4: Identification du Goulot Principal

La conduite avec le score le plus élevé est identifiée comme goulot principal.

### Étape 5: Génération des Recommandations

Recommandations basées sur:
- Remplacement DN si diamètre < 200mm
- Nettoyage si rugosité > 110
- By-pass si longueur > 1.5 km

## Critères de Dimensionnement

### Diamètres Recommandés

| DN Actuel | DN Recommandé | Facteur |
|-----------|---------------|---------|
| < 100mm   | 150mm         | 1.5x    |
| 100-150mm | 200mm         | 1.5x    |
| 150-200mm | 250mm         | 1.5x    |
| > 200mm   | 300mm         | 1.5x    |

Les DN sont arrondis aux standards: 100, 125, 150, 200, 250, 300, 400, 500, 600mm

### Seuils de Rugosité

| Coefficient C | État          | Action              |
|---------------|---------------|---------------------|
| < 110         | Bon           | Surveillance        |
| 110-130       | Moyen         | Nettoyage préventif |
| > 130         | Dégradé       | Réhabilitation      |

### Pertes de Charge Acceptables

| Perte (m/km) | Niveau    | Action                |
|--------------|-----------|----------------------|
| < 5          | Normal    | Aucune               |
| 5-10         | Élevé     | Surveillance         |
| > 10         | Critique  | Remplacement urgent  |

## Évolutions Futures

### Phase 2: Visualisation Interactive

- Carte avec tracé des chemins critiques
- Mise en évidence des conduites limitantes
- Info-bulles avec recommandations

### Phase 3: Optimisation Multi-Critères

- Prise en compte du coût des travaux
- Priorisation selon budget disponible
- Simulation de l'impact des remplacements

### Phase 4: IA Générative

- Consignes d'exploitation détaillées
- Procédures d'intervention pas-à-pas
- Estimation coûts/délais

## Références

- Module: `core/hydraulic_path_analysis.py`
- Intégration: `core/simulation_pipeline.py` (ligne 780-819)
- Payload web: `web_core/web_simulation_pipeline.py` (ligne 757)
- Documentation: `docs/CHEMINS_CRITIQUES_ANALYSE.md`

---

**Auteur:** Dr Kellouche Abdelhakim  
**Version:** 1.0  
**Date:** Mars 2026
