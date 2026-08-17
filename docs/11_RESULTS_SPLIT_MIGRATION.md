# Migration des Fichiers de Résultats - HydroPilot

## Présentation

**HydroPilot** est une plateforme numérique d'aide à la décision pour l'exploitation des réseaux d'Alimentation en Eau Potable (AEP).

Ce document décrit la structure des fichiers de résultats générés par HydroPilot.

---

## Contexte

Depuis la version 2.x, les fichiers de résultats ont été splités pour améliorer les performances.

## Ancienne organisation

```
projects/PROJECT_ID/results.json    # ~16MB (fichier unique)
```

## Nouvelle organisation

```
projects/PROJECT_ID/
├── results_core.json     # ~100KB (KPIs, summary, metadata)
└── results_export.json # ~16MB  (séries temporelles)
```

## Formats

### results_core.json

Contient les données principales pour l'affichage rapide:

- `project_info`: Informations du projet
- `params_used`: Paramètres utilisés
- `workflow`: Statut du workflow
- `summary`: Résumé des KPIs
- `simulation_metadata`: Métadonnées de simulation
- `simulation.network`: Nom du réseau (sans les séries)
- `analysis`: Résultats d'analyse
- `agents`: Résultats des agents
- `variants`: Variantes comparées
- `recommendations`: Recommandations
- `decision_intelligence`: Données de décision
- `visualizations`: Configuration des visualisations
- `outputs`: Chemins des fichiers générés
- `desktop_result`: Résultats desktop
- `workflow_auto`: Workflow automatique

### results_export.json

Contient les données pour export CSV et génération PNG:

```json
{
  "simulation": {
    "pressures": [...],
    "velocities": [...],
    "pressure_node_ids": [...],
    "velocity_link_ids": [...],
    "time_hours": [...],
    "node_pressure_ts": {...},
    "link_velocity_ts": {...},
    "node_pressure_stats": {...},
    "link_velocity_stats": {...},
    "node_velocity_stats": {...},
    "node_distances_km": {...},
    "node_avg_velocity": {...}
  }
}
```

## Utilisation programme

### Lecture standard (KPIs uniquement)

```python
from core.results_manager import load_results_core

results = load_results_core(project_path)
print(results["summary"]["overall_status"])
```

### Lecture avec export (CSV/PNG)

```python
from core.results_manager import load_results

results = load_results(project_path, load_export=True)
pressures = results["simulation"]["pressures"]
```

### Migration automatique depuis l'ancien format

```python
from core.results_manager import migrate_legacy_results

migrate_legacy_results(project_path)
```

## Options de configuration

Via `config_overrides` lors de l'appel de simulation:

```python
config = {
    "export_csv": False,      # Ne pas générer results_export.json
    "generate_png": True,   # Générer les graphiques
}
result = run_web_simulation(project_id, inp_path, config_overrides=config)
```

## Codes d'erreur

- `ResultsNotFoundError`: Fichier non trouvé
- `ResultsFormatError`: Format JSON invalide

## Compatibilité backward

Le système détecte automatiquement les anciens fichiers `results.json` et les convertit à la demande via `migrate_legacy_results()`.

## Tests

```bash
python -m pytest tests/test_results_manager.py -v
```