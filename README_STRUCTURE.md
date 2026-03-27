# Structure des Projets HydroPilot

## 📁 Structure Recommandée

Pour simplifier la gestion et maintenir la compatibilité, chaque projet doit avoir cette structure minimale :

```
projects/
└── [NOM_PROJET]/
    ├── data/
    │   └── [FICHIER].inp          # Fichier EPANET original
    └── results.json                  # Résultats WebDashboard
```

## 📁 Structure Actuelle (trop complexe)

```
projects/AKID_LOTFI/
├── AKID LOTFI.pdf                    # ❌ Rapport PDF (non utilisé)
├── diagram.svg                        # ❌ Diagramme (non utilisé)
├── config/ (3 fichiers)               # ❌ Configuration complexe
├── data/ (2 fichiers)                # ✅ Nécessaire
│   ├── AKID LOTFI13-Base.inp
│   └── AKID LOTFI13-Base_future_investissement.inp
├── inputs/ (vide)                     # ❌ Vide
└── outputs/ (21 fichiers)             # ❌ Trop complexe
    ├── cartes/ (4 fichiers)            # Non utilisés par web
    ├── courbes/ (7 fichiers)            # Non utilisés par web  
    ├── logs/ (2 fichiers)               # Non utilisés par web
    ├── reports/ (5 fichiers)            # Non utilisés par web
    └── scenarios/ (3 fichiers)          # Non utilisés par web
```

## ✅ Fichiers Essentiels

| Dossier/Fichier | Utilité | Statut |
|----------------|----------|--------|
| `data/[FICHIER].inp` | ✅ Source EPANET | **Essentiel** |
| `results.json` | ✅ Résultats WebDashboard | **Essentiel** |

## ❌ Fichiers Non Essentiels

| Dossier/Fichier | Utilité | Action |
|----------------|----------|--------|
| `outputs/` complet | Rapports legacy | Peut être supprimé |
| `config/` | Configuration originale | Peut être supprimé |
| `inputs/` vide | Inutilisé | Peut être supprimé |
| `*.pdf` | Rapport PDF | Peut être supprimé |
| `diagram.svg` | Diagramme | Peut être supprimé |
| `logs/` | Logs anciens | Peut être supprimé |

## 🎯 Recommandation

**Garder uniquement** :
- `data/[FICHIER].inp` - Le fichier source
- `results.json` - Les résultats du WebDashboard

**Supprimer pour simplifier** :
- Tout le dossier `outputs/` (rapports legacy)
- Tout le dossier `config/` (configuration complexe)
- Le dossier `inputs/` (vide)
- Les fichiers PDF et SVG

## 🚀 Avantages

- **Structure claire** : Uniquement 2 fichiers par projet
- **Performance** : Moins de fichiers à gérer
- **Maintenance** : Facile à nettoyer et sauvegarder
- **Compatibilité** : Fonctionne avec WebDashboard
- **Portabilité** : Facile à déplacer et partager
