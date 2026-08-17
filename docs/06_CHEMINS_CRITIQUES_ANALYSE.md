# Analyse des Chemins Hydrauliques Critiques - HydroPilot

## Vue d'ensemble

Le module `core/hydraulic_path_analysis.py` identifie automatiquement les **conduites limitantes** (goulots d'étranglement) sur les chemins hydrauliques critiques du réseau. Cette analyse est intégrée dans le pipeline de simulation HydroPilot pour fournir des recommandations techniques précises aux gestionnaires de réseaux AEP.

---

## 1. Fonctionnalités Principales

### 1.1 Détection des Conduites Limitantes

Pour chaque chemin critique (source → nœud critique), le module identifie :

| Critère | Seuil | Description |
|---------|-------|-------------|
| **Diamètre insuffisant** | DN < 150mm | Conduite sous-dimensionnée |
| **Perte de charge excessive** | > 10 m/km | Frottement élevé |
| **Rugosité élevée** | Coefficient C > 130 | Paroi dégradée |
| **Longueur excessive** | > 2 km | Trajet trop long |

### 1.2 Score de Goulot d'Étranglement

Algorithme pondéré pour classer les conduites :

```
Score = (Perte_charge_par_km × 0.4) + 
        (Pénalité_diamètre × 0.3) + 
        (Facteur_longueur × 0.2) + 
        (Facteur_rugosité × 0.1)
```

**Interprétation :**

| Score | Niveau | Priorité |
|-------|--------|----------|
| > 15 | Très limitant | Haute |
| 10-15 | Limitant | Moyenne |
| < 10 |Peu limitant | Basse |

### 1.3 Recommandations Automatiques

Le module génère des recommandations d'actions concrètes :

- **Remplacer** la conduite par un diamètre supérieur
- **Nettoyer/réhabiliter** la conduite (rugosité élevée)
- **Étudier un by-pass** pour court-circuiter les longs tronçons
- **Surveiller** les conduites avec pertes significatives

---

## 2. Intégration dans HydroPilot

### 2.1 Pipeline de Simulation

Le module est automatiquement appelé après la génération des cartes de branches critiques :

```python
# core/simulation_pipeline.py
critical_paths_analysis = analyze_critical_hydraulic_paths(
    inp_path=args.inp,
    pressure_results=pressure_results,
    critical_nodes=critical_nodes,
    sources=sources,
    time_hours=time_hours,
)
```

### 2.2 Résultats dans results.json

Les résultats sont stockés dans `decision_intelligence.critical_paths_analysis` :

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

---

## 3. Algorithme Détaillé

### Étape 1 : Identification des Nœuds Critiques

Sélection des top 10 nœuds avec sous-pression persistante.

### Étape 2 : Calcul du Chemin le Plus Court

Pour chaque nœud critique, calcul du chemin hydraulique depuis la source la plus proche (algorithme de Dijkstra).

### Étape 3 : Analyse Segment par Segment

Pour chaque conduite du chemin :
- Extraction des propriétés (DN, L, C)
- Calcul de la perte de charge
- Calcul du score de goulot d'étranglement

### Étape 4 : Identification du Goulot Principal

La conduite avec le score le plus élevé est identifiée comme goulot principal.

### Étape 5 : Génération des Recommandations

| Condition | Recommandation |
|-----------|----------------|
| DN < 200mm | Remplacement par DN supérieur |
| Rugosité > 110 | Nettoyage/réhabilitation |
| Longueur > 1.5 km | Étude de by-pass |

---

## 4. Critères de Dimensionnement

### 4.1 Diamètres Recommandés

| DN Actuel | DN Recommandé | Facteur |
|-----------|---------------|---------|
| < 100mm   | 150mm         | 1.5x    |
| 100-150mm | 200mm         | 1.5x    |
| 150-200mm | 250mm         | 1.5x    |
| > 200mm   | 300mm         | 1.5x    |

### 4.2 Seuils de Rugosité

| Coefficient C | État | Action |
|---------------|------|--------|
| < 110         | Bon  | Surveillance |
| 110-130       | Moyen | Nettoyage préventif |
| > 130         | Dégradé | Réhabilitation |

### 4.3 Pertes de Charge Acceptables

| Perte (m/km) | Niveau | Action |
|--------------|--------|--------|
| < 5          | Normal | Aucune |
| 5-10         | Élevé  | Surveillance |
| > 10         | Critique | Remplacement urgent |

---

## 5. Utilisation

### Via Interface Web

L'analyse est automatiquement exécutée lors de chaque simulation. Les résultats sont disponibles dans :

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

---

## 6. Références

- **Module** : `core/hydraulic_path_analysis.py`
- **Intégration** : `core/simulation_pipeline.py`
- **Payload web** : `web_core/web_simulation_pipeline.py`
- **Documentation** : `docs/CHEMINS_CRITIQUES_ANALYSE.md`

---

**Auteur :** Dr KELLOUCHE Abdelhakim  
**Version :** 2.0  
**Date :** Avril 2026