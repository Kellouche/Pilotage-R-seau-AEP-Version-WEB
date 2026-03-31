# Walkthrough Final — Test Browser (Chrome) HydroPilot Web Dashboard

Date: 2026-03-28
Projet testé: **SC2026-Base**

---

## 1. Lancement du serveur

Le serveur Flask (`app.py`) démarre sur `http://localhost:5000`.  
Le test automatisé utilise le client de test Flask (`app.test_client()`) pour simuler les requêtes navigateur sans nécessiter un navigateur physique.

## 2. Page d'accueil (`/`)

- **Statut :** OK — 9 315 octets
- La page d'accueil avec le formulaire d'upload se charge correctement.

## 3. Liste des projets (`/projects`)

- **Statut :** OK
- Le projet **SC2026-Base** apparaît bien dans la liste des projets.

## 4. Chargement du projet (`/load_project/SC2026-Base`)

- **Statut :** OK — 13 clés de simulation chargées
- Les résultats (`results.json`) sont accessibles et contiennent les données de simulation.

## 5. Données réseau (`/network_data/SC2026-Base`)

- **Statut :** OK
- **423 nœuds** et **462 conduites** parsés depuis le fichier INP.

## 6. Liste des outputs (`/get_outputs_list/SC2026-Base`)

- **Statut :** OK — 31 fichiers au total (cartes, courbes, rapports).

## 7. Page Outputs Viewer (`/outputs_viewer/SC2026-Base`)

- **Statut :** OK — 22 086 octets
- Le bouton d'export CSV (`exportToCsv`) est présent dans la page.

## 8. Export CSV via API (`POST /export_csv/SC2026-Base`)

- **Statut :** OK
- **Fichier :** `pressure_time_series` → `export_pressure_time_series.csv`
- **Contenu :** 13 colonnes, 25 lignes de données, 60 valeurs numériques vérifiées
- Le séparateur est `;` (point-virgule).
- L'en-tête contient `Heure (h)` + 12 identifiants de nœuds.
- Les valeurs de pression sont des floats valides sur les 24 heures de simulation.

## 9. Résumé

| Test                        | Résultat |
|-----------------------------|----------|
| Page d'accueil              | ✅ OK     |
| Liste des projets           | ✅ OK     |
| Chargement projet           | ✅ OK     |
| Données réseau              | ✅ OK     |
| Liste outputs               | ✅ OK     |
| Page outputs viewer         | ✅ OK     |
| Export CSV API              | ✅ OK     |
| Vérification contenu CSV   | ✅ OK     |

**Résultat final : 8/8 tests passés.**

---

## Fichiers de test

- `tests/verify_browser_test.py` — Script de test browser automatisé
- `tests/verify_csv_api.py` — Script de test API export CSV
- `tests/verify_trace_gen.py` — Script de test génération de trace
- `tests/exported_pressure_time_series.csv` — Fichier CSV exporté lors du test

## Commande d'exécution

```bash
python tests/verify_browser_test.py
```
