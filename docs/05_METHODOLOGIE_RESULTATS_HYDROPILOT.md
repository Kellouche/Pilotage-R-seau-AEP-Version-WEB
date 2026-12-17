# Méthodologie de calcul et d'interprétation des résultats — HydroPilot

> [!IMPORTANT]
> **Règle impérative de maintenance documentaire** : Ce document constitue la référence contractuelle et technique exhaustive de tous les calculs, algorithmes et modèles prédictifs d'HydroPilot. Il **doit obligatoirement être mis à jour à chaque modification ou évolution** apportée aux moteurs hydrauliques, aux fonctions de scoring, aux pipelines de simulation ou aux formats de restitution.

## 1) Objectif du document

Ce document détaille, pour chaque résultat produit par la plateforme HydroPilot (rapports web, indicateurs de performance clés KPI, courbes de dynamique hydraulique, cartographies, chemins critiques, recommandations d'ingénierie et journalisation textuelle) :
- **Son origine physique et logique** (source de données, mesure terrain, résultat de résolution ou formulation dérivée),
- **Sa formulation mathématique exacte** et ses pondérations d'ingénierie,
- **Son interprétation opérationnelle** pour l'exploitant et le bureau d'études.

Ce guide est destiné aux :
- **Gestionnaires de réseaux AEP** et directions techniques
- **Régies communales** et entreprises de gestion des eaux
- **Ingénieurs hydrauliciens** et techniciens d'exploitation
- **Bureaux d'études (BET)** et consultants en modélisation
- **Chercheurs et étudiants** en génie hydraulique et urbain

### Portée des calculs et modules logiciels

- `core/simulation_pipeline.py` — Pipeline de simulation hydraulique principal (EPANET)
- `core/hydraulic_path_analysis.py` — Analyse des chemins critiques, scoring des goulots d'étranglement et recommandations
- `core/hydraulic_utils.py` — Utilitaires de calcul hydraulique et formatage des résumés techniques
- `core/critical_paths.py` — Algorithme de détection et parcours de graphe orienté
- `core/performance_curves.py` — Synthèse des séries temporelles et enveloppes de performance
- `core/critical_crossing.py` — Analyse de croisement temporel-spatial (heures et segments critiques)
- `core/decision_intelligence.py` — Moteur d'intelligence décisionnelle multi-agents
- `core/decision_readiness.py` — Évaluation de la complétude et maturité des données d'entrée
- `core/network_map.py` — Génération des cartes thématiques et couches géospatiales
- `core/results_manager.py` / `core/results_manager_saas.py` — Découpage et structuration des résultats (`results_core.json`, `results_export.json`)
- `web_core/web_simulation_pipeline.py` — Orchestration web et préparation du payload applicatif
- `templates/outputs_viewer.html` — Visualiseur de résultats, cartes, courbes et rapports textuels
- `templates/simulation_v2/` — Cockpit de simulation interactive et cartographie dynamique

---

## 2) Chaîne de production des résultats (vue globale)

1. **Simulation hydraulique EPANET** : Résolution du système d'équations non-linéaires en régime étendu (pressions nodales, débits, vitesses et pertes de charge).
2. **Analyse des non-conformités de service** : Détection des dépassements de seuils admissibles de pression et de vitesse à chaque pas de temps ($P < P_{\min}$, $P > P_{\max}$, $V < V_{\min}$, $V > V_{\max}$).
3. **Analyse des chemins hydrauliques critiques** : Remontée topologique depuis les nœuds critiques vers les sources, identification de la conduite limitante principale et inventaire précis de toutes les conduites à surveiller.
4. **Croisement temporel-spatial** : Rapprochement des heures critiques de pointe et des segments de réseau soumis à de fortes chutes de charge.
5. **Génération et comparaison des variantes futures** : Évaluation multicritère des scénarios de renforcement (redimensionnement, régulation, sectorisation).
6. **Synthèse graphique et cartographique** : Production des enveloppes statistiques, profils de charge piézométrique et cartes thématiques géoréférencées.
7. **Intelligence décisionnelle multi-agents** : Calcul des scores de confiance, consensus, détection de contradictions et formulation d'actions hiérarchisées.
8. **Enregistrement et exposition** : Persistance découpée (`results_core.json` pour consultation instantanée, `results_export.json` pour séries complètes, et fichiers de synthèse dans `outputs/rapports/chemins_critiques_analyse.txt`).

---

## 3) Sources de données: mesure vs formule

## 3.1 Données de base (simulation/mesure)

Nature: **mesure simulée** (issue du moteur hydraulique EPANET, pas une formule métier inventée).

- Pressions temporelles par nœud.
- Vitesses temporelles par conduite (puis projection nœud).
- Débits, temps de simulation, états hydrauliques.

Ces séries sont la base de tous les indicateurs.

## 3.2 Données dérivées (formules d'analyse)

Nature: **calculs/formules métiers** appliqués aux séries de base:
- taux de non-conformité,
- scores de sévérité,
- scoring de variante,
- score de confiance décisionnelle,
- classements de criticité.

---

## 4) Indicateurs: définition, formule, utilité, lecture

## 4.1 Indicateurs de non-conformité pression (par nœud)

Entrées:
- série de pression du nœud `P(t)`
- seuils `P_min`, `P_max`

Formules (sur `N_valid` pas valides):
- `under_count = nombre de t tels que P(t) < P_min`
- `over_count = nombre de t tels que P(t) > P_max`
- `non_ok_count = under_count + over_count`
- `pressure_under_pct = 100 * under_count / N_valid`
- `pressure_over_pct = 100 * over_count / N_valid`
- `pressure_non_conforme_pct = 100 * non_ok_count / N_valid`

Objectif:
- quantifier la fréquence des non-conformités de service pression.

Comment lire:
- `0%` = conforme sur toute la fenêtre.
- `>20%` = non-conformité fréquente à investiguer.
- `>50%` = nœud fortement dégradé.

## 4.2 Indicateurs de non-conformité vitesse

Entrées:
- série de vitesse `V(t)`
- seuils `V_min` (stagnation) et `V_max` (risque pertes de charge)

Formules analogues:
- `low_count = nombre de t tels que V(t) < V_min`
- `high_count = nombre de t tels que V(t) > V_max`
- `velocity_non_conforme_pct = 100 * (low_count + high_count) / N_valid`

Objectif:
- détecter stagnation et régimes excessifs.

Lecture:
- forte part `< V_min`: risque qualité d'eau (stagnation).
- forte part `> V_max`: risque énergétique/pertes de charge/usure.

## 4.3 KPI agrégés de service (résumé global)

Dans `core/simulation_pipeline.py`, section `kpis.service`:

- `steps_total`: nombre total de pas simulés.
- `steps_valid`: pas exploitables.
- `steps_non_ok`: pas non conformes.
- `pressure_conformity_pct`:
  - `100 * max(0, 1 - steps_non_ok / max(1, steps_valid))`
- `critical_hour_h`: heure la plus critique.
- `verdict_global`: état global (OK/ALERTE/CRITIQUE selon logique pipeline).

Objectif:
- synthèse de conformité temporelle globale.

Lecture:
- `pressure_conformity_pct` proche de `100%`: réseau stable.
- chute de ce taux: multiplication d'épisodes non conformes.

## 4.4 KPI hydrauliques de criticité

Exemples dans `kpis.hydraulique`:
- `node_under_count_critical_step`
- `node_over_count_critical_step`
- `worst_pressure_node`
- `worst_pressure_m`
- `pressure_recurrence_ratio_pct`

Objectif:
- qualifier l'intensité du pire instant et la persistance des écarts.

Lecture:
- `worst_pressure_m` très bas + récurrence élevée = problème structurel probable.

## 4.5 KPI de variantes futures

Pour chaque variante (A/B/C), calcul dans `core/simulation_pipeline.py`:
- `pressure_kpi.mean_rate` (moyenne des taux non conformes pression)
- `velocity_kpi.mean_rate` (idem vitesse)
- score de variante:
  - `score = 2.0 * pressure_mean_rate + 0.35 * velocity_mean_rate`

La meilleure variante est celle avec le **score minimal**.

Objectif:
- comparer objectivement les scénarios d'amélioration.

Lecture:
- le poids pression est volontairement dominant.
- une variante peut améliorer la pression tout en dégradant la vitesse (à arbitrer).

## 4.6 Gains futur vs actuel

Calculés sur max/min/moyenne:
- `gain = valeur_actuelle - valeur_future`

Exemples:
- `gain_p_mean_pct = pressure_current.mean_rate - pressure_future.mean_rate`
- `gain_v_mean_pct = velocity_current.mean_rate - velocity_future.mean_rate`

Objectif:
- quantifier l'amélioration attendue.

Lecture:
- gain positif = amélioration.
- gain négatif = dégradation.

## 4.7 Croisement temporel-spatial (heures/segments critiques)

Dans `core/critical_crossing.py`:

### a) Score de sévérité horaire
- `pressure_severity = nb sous-pressions + nb surpressions`
- `velocity_severity = nb vitesses hors plage`
- `total_score = 2 * pressure_severity + velocity_severity`

Objectif:
- prioriser les heures les plus critiques.

### b) Segments critiques spatiaux
- segment critique si `max_drop >= delta_p_threshold`

### c) Croisement
- rapprochement heures critiques et segments (tolérance temporelle).
- ajout possible de cas `GLOBAL` si problème horaire non localisé.

### d) Cas global non localisé
Côté web (`web_core/web_simulation_pipeline.py`):
- `critical_segments_localized` = nombre de segments non-`GLOBAL`.
- `has_only_global_crossings = true` si croisements présents mais sans segment localisé.
- si `critical_segments == 0` et croisements présents, correction à `1` pour refléter un risque réel global.

Objectif:
- éviter un faux message "aucune branche critique" quand le risque est diffus/global.

Lecture:
- `has_only_global_crossings=true` = problème avéré mais localisation encore diffuse.

## 4.8 Confiance décisionnelle multi-agents

Dans `core/decision_intelligence.py`, base `100`, puis pénalités:
- `-35` si statut readiness = `indicatif_uniquement`
- `-min(30, missing_inputs * 8)`
- `-min(20, contradictions_count * 10)`
- `-6` si récurrence pression
- `-6` si récurrence énergie
- robustesse courbes:
  - pénalité selon `score_0_100` ou `min_points_per_series`

Puis clamp `[0,100]`, et niveau:
- `high >= 75`, `medium >= 50`, sinon `low`.

Objectif:
- donner une fiabilité pratique de la décision proposée.

Lecture:
- score élevé avec peu de données manquantes = décision plus exploitable.

## 4.9 Robustesse des courbes

Construction dans `core/decision_intelligence.py`:
- `length_score`
- `continuity_ratio`
- `variability_norm`
- `coherence_inter_series`

Score composite:
- `score_0_100 = 30*length + 25*continuity + 25*(1-variability_norm) + 20*coherence`

Objectif:
- évaluer la qualité des séries utilisées pour décider.

Lecture:
- faible score: interprétation prudente des conclusions.

## 4.10 Readiness des données

Dans `core/decision_readiness.py`, contrôle de disponibilité minimale:
- modèle INP,
- série pression (>= 3 points),
- débit entrant,
- profil de demande horaire.

Objectif:
- distinguer une décision pleinement exploitable d'une décision indicative.

Lecture:
- statut `indicatif_uniquement` = recommandations utiles mais à confirmer terrain/données.

## 4.11 Analyse des chemins hydrauliques critiques et détection des goulots d'étranglement

Implémentée dans [`core/hydraulic_path_analysis.py`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/core/hydraulic_path_analysis.py) et [`core/hydraulic_utils.py`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/core/hydraulic_utils.py).

### a) Objectif métier
Fournir à l'ingénieur et à l'exploitant un diagnostic causal précis : lorsqu'un nœud est en déficit de pression, quelle est la chaîne d'alimentation responsable, quelle est la conduite limitante principale à remplacer en priorité, et quelles sont les autres conduites du chemin qui génèrent des pertes de charge pénalisantes ?

### b) Algorithme de détection amont-aval
1. **Sélection des nœuds cibles les plus dégradés** : Tri des nœuds par taux de non-conformité et pression minimale observée.
2. **Recherche de chemin de moindre impédance (Dijkstra)** : Pour chaque nœud critique, le système remonte le graphe orienté du réseau jusqu'au réservoir ou à la bâche de distribution alimentant ce secteur.
3. **Identification du pas de temps le plus défavorable** : Détermination de l'instant de pire pression $t_{\text{worst}}$ pour évaluer les charges à l'heure de pointe de soutirage.

### c) Calcul physique par segment
Pour chaque conduite traversée le long du chemin (du nœud amont `node_from` vers le nœud aval `node_to`) :
- Charge amont : $H_{\text{from}} = P_{\text{from}} + Z_{\text{from}}$ (m)
- Charge aval : $H_{\text{to}} = P_{\text{to}} + Z_{\text{to}}$ (m)
- Perte de charge du segment : $\Delta H = \max(0, H_{\text{from}} - H_{\text{to}})$ (m)
- Perte de charge linéique :
  $$J = \frac{\Delta H}{L / 1000} \quad (\text{en m/km})$$
- Vitesse d'écoulement $V$ (m/s) et statut cinématique associé :
  - *Excessive* : $V > 2.0\text{ m/s}$ (surcoût énergétique et usure abrasive)
  - *Haute* : $1.5 < V \le 2.0\text{ m/s}$
  - *Stagnation* : $V < 0.3\text{ m/s}$ (risque de dégradation microbiologique)
  - *Normale* : $0.3 \le V \le 1.5\text{ m/s}$

### d) Formulation exacte du score de goulot d'étranglement (`bottleneck_score`)
Le score combine de manière pondérée cinq composantes physiques et géométriques :

$$\text{Score} = \underbrace{0.4 \times J}_{\text{Pertes linéiques (40\%)}} + \underbrace{0.3 \times P_{\text{DN}}}_{\text{Sous-dimensionnement (30\%)}} + \underbrace{0.2 \times F_L}_{\text{Allongement (20\%)}} + \underbrace{0.1 \times F_C}_{\text{Rugosité (10\%)}} + B_V$$

Où :
- **Pénalité de diamètre** :
  $$P_{\text{DN}} = \max\left(0, \frac{200 - \text{DN}}{200}\right) \times 15 \quad (\text{pour } \text{DN} < 200\text{ mm})$$
- **Facteur d'allongement** :
  $$F_L = \min\left(\frac{L}{5000}, 1.0\right) \times 10 \quad (\text{appliqué si } L > 500\text{ m})$$
- **Facteur de rugosité** :
  $$F_C = \min\left(\frac{C}{150}, 1.0\right) \times 5 \quad (\text{appliqué si } C > 100)$$
- **Bonus cinématique d'anomalie de vitesse** $B_V$ :
  - $+3.0$ si vitesse excessive ($> 2.0\text{ m/s}$)
  - $+2.0$ si stagnation ($< 0.3\text{ m/s}$)
  - $+1.0$ si vitesse haute ($> 1.5\text{ m/s}$)
  - $0.0$ si régime nominal

### e) Classification des conduites du chemin
- **Conduite limitante principale (goulot d'étranglement)** : Conduite présentant le score maximal $\max(\text{Score})$. En cas d'égalité, le départage s'effectue sur la perte de charge absolue $\Delta H$ la plus élevée.
- **Conduites secondaires à surveiller** : Tous les autres segments du chemin pour lesquels :
  $$\text{Score} > 5.0 \quad \text{et} \quad \text{ID} \neq \text{conduite limitante}$$
  Ces conduites sont obligatoirement extraites, triées par score décroissant et consignées avec l'ensemble de leurs paramètres réels ($DN$, $L$, $\Delta H$, $J$, $V$, Score).

### f) Algorithmes de prescription d'ingénierie
1. **Redimensionnement de diamètre** :
   - Si $\text{DN} < 200\text{ mm}$, le diamètre cible est calculé par la règle : $\text{DN}_{\text{cible}} = \text{DN} \times 1.5$.
   - Projection automatique sur le diamètre nominal standardisé le plus proche :
     $$\text{DN}_{\text{recommandé}} = \arg\min_{d \in \{100, 125, 150, 200, 250, 300, 400, 500, 600\}} |d - \text{DN}_{\text{cible}}|$$
   - Recommandation formulée : *Remplacer la conduite ID (DN courant) par DN recommandé sur L mètres*.
2. **Réhabilitation / curage pour rugosité excessive** :
   - Si coefficient de Hazen-Williams $C > 110$ : *Nettoyer / réhabiliter la conduite ID (rugosité élevée C=...)*.
3. **Étude de by-pass hydraulique** :
   - Si la longueur $L > 1500\text{ m}$ : *Étudier un by-pass pour court-circuiter la conduite ID (... km)*.
4. **Régulation de régime cinématique** :
   - Si vitesse excessive ($> 2.0\text{ m/s}$) : action de réduction de vitesse (calage de vanne ou renforcement).
   - Si vitesse de stagnation ($< 0.3\text{ m/s}$) : alerte sur le suivi de désinfection résiduelle et temps de séjour.
5. **Inventaire des conduites sous surveillance** :
   - Énumération exhaustive sous la mention : *Surveiller également N autre(s) conduite(s) avec pertes de charge significatives :*
   - Chaque conduite secondaire est présentée avec ses attributs complets :
     `• Conduite ID (DN..., L=...m) : perte=...m (... m/km), vitesse=... m/s [score=...]`

### g) Restitution et consultation
- **Rapport textuel téléchargeable et visualisable** : Fichier [`outputs/rapports/chemins_critiques_analyse.txt`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/projects/model/outputs/rapports/chemins_critiques_analyse.txt) accessible d'un clic via la modale de lecture intégrée sur la page `/outputs_viewer/<project_id>`.
- **Base de données / JSON de résultats** : Stocké dans `results_core.json` sous la clé `decision_intelligence.critical_paths_analysis`.
- **Interface interactive** : Cartes des chemins critiques dans le visualiseur de simulation (`simulation_v2`).

---

## 5) Graphes/courbes: type, objectif, mode de lecture

Les courbes sont générées par `core/performance_curves.py` (sorties dans `outputs/courbes/pression_vitesse`).

## 5.1 `pressure_time_series.png` (enveloppe réseau pression)

Type:
- courbe médiane + bande percentile 5-95, avec seuils pression.

Objectif:
- visualiser la dynamique globale de pression sur 24h.

Comment lire:
- bande au-dessus/au-dessous des seuils = phases à risque.
- largeur de bande = hétérogénéité spatiale.

## 5.2 `velocity_time_series.png` (enveloppe réseau vitesse)

Type:
- médiane vitesse + bande 5-95 + repères `0.3` et `2.0 m/s`.

Objectif:
- voir simultanément stagnation et régimes élevés.

Lecture:
- bande sous `0.3`: stagnation probable.
- bande au-dessus `2.0`: risque hydraulique/énergétique.

## 5.3 `top_noeuds_critiques.png`

Type:
- barres horizontales, score mixte:
  - `score = 0.7 * pressure_non_ok_pct + 0.3 * velocity_non_ok_pct`

Objectif:
- prioriser les nœuds d'action terrain.

Lecture:
- ordre décroissant = priorité d'intervention.

## 5.4 `pressure_nonconformity_heatmap.png`

Type:
- heatmap nœuds prioritaires vs temps, valeur = écart aux seuils pression.

Objectif:
- localiser les épisodes non conformes dans le temps.

Lecture:
- intensité couleur forte = écart fort.
- lignes persistantes = problème chronique sur un nœud.

## 5.5 `zone_balance_overview.png`

Type:
- nuage de points:
  - X = `% non-conformité pression`
  - Y = `vitesse moyenne`
  - Couleur = `pression moyenne`

Objectif:
- positionner les nœuds dans un espace de risque combiné.

Lecture:
- droite (X élevé) + bas (Y faible) = zone critique pression + stagnation.

## 5.6 Profils de chute de pression

Fichiers:
- `profils_chute_pression.png`
- `profils_chute_pression_ensemble.png`
- `profils_chute_pression_<source>.png`

Objectif:
- comprendre la perte de charge le long des branches critiques.

Lecture:
- pente forte / `ΔP` élevé = tronçon potentiellement limitant.

## 5.7 Courbes détaillées nœud/conduite

Format possible `*_pression_vitesse_temps.png`.

Objectif:
- diagnostic fin local au pas de temps.

Lecture:
- dépassement des seuils + marqueurs de stagnation/survitesse.

---

## 6) Cartes: type, objectif, lecture

Génération via `core/network_map.py` + profils critiques.

## 6.1 Carte actuelle (`outputs.maps.current`)

Nom courant: carte des non-conformités pression.

Couleur des jonctions:
- taux de non-conformité pression (`rate_pct`) par classes.

Objectif:
- spatialiser la conformité actuelle.

Lecture:
- zones chaudes = priorités d'investigation.

## 6.2 Carte future (`outputs.maps.future`)

Nom rapport: **Carte des interventions / scénario futur**.

Contenu:
- même base réseau + marqueurs de recommandations (PRV/PSV, booster/VSD, etc.).

Objectif:
- montrer le plan d'action spatial proposé.

Lecture:
- symbole = type d'action.
- concentration de symboles = zones d'intervention lourde.

## 6.3 Carte branches critiques ensemble

Nom rapport: **Branches critiques - Ensemble**.

Objectif:
- visualiser les branches cumulées critiques sur l'ensemble du réseau.

## 6.4 Cartes branches critiques par source

Nom rapport: **Branches critiques - Source <source>**.

Objectif:
- isoler les criticités par source hydraulique.

Lecture:
- comparaison inter-sources pour cibler l'origine dominante des problèmes.

---

## 7) Traçabilité, actions et rôle des agents

## 7.1 Actions traçables

Dans `core/decision_intelligence.py`:
- chaque action est reliée à:
  - `agent_source`,
  - `horizon` (immédiat/court terme/structurel),
  - `evidence`,
  - `expected_impact`.

Objectif:
- justifier chaque recommandation par une base explicite.

## 7.2 Contradictions multi-agents

Détection par paires de mots contradictoires (ex: augmenter vs abaisser).

Objectif:
- signaler les incohérences dans les consignes.

Impact:
- les contradictions diminuent la confiance décisionnelle.

## 7.3 Valorisation de l'agent hydraulicien

Présence explicite côté web (`agents.hydraulic`) et dans les sections rapport:
- synthèse croisement,
- segments critiques,
- actions et salle d'exploitation.

Objectif:
- rendre visible son apport dans l'analyse et la décision.

---

## 8) Où retrouver chaque résultat dans les fichiers

## 8.1 Fichiers JSON de résultats (architecture SaaS découpée)
Conformément à l'ADR de performance, les résultats d'un projet sont scindés en deux niveaux de persistance :
- `projects/<project_id>/results_core.json` : Fichier allégé chargé instantanément par les vues web (KPI de service, scores, intelligence décisionnelle, recommandations d'ingénierie et dictionnaire complet `critical_paths_analysis`).
- `projects/<project_id>/results_export.json` : Séries chronologiques brutes (pressions et vitesses complètes au pas horaire sur 24h ou 168h), tables géométriques et exports tabulaires volumineux.
- `projects/<project_id>/results.json` : Fichier agrégé rétro-compatible conservé pour les outils de script externes.

Champs clés dans `results_core.json` :
- `summary`
- `analysis.performance`
- `analysis.velocity`
- `analysis.crossing.temporal_spatial_crossing`
- `agents`
- `variants`
- `decision_intelligence` (dont `critical_paths_analysis`)
- `outputs`

## 8.2 Courbes et graphiques
- `projects/<project_id>/outputs/courbes/pression_vitesse/`
- `projects/<project_id>/outputs/graphiques_300_dpi/` (versions haute résolution pour publication)

## 8.3 Cartes géoréférencées
- `projects/<project_id>/outputs/cartes/`

## 8.4 Rapports texte et journaux d'exploitation
- `projects/<project_id>/outputs/rapports/chemins_critiques_analyse.txt` : Analyse textuelle des chemins critiques et liste détaillée des conduites sous surveillance.
- `projects/<project_id>/reports/rapports/decision_report_*.txt` : Journal d'audit et décisions des agents.
- `projects/<project_id>/outputs/logs/epanet_simulation.log` : Rapport brut de convergence du solveur EPANET.

---

## 9) Guide de lecture rapide (opérationnel)

1. Lire `summary` + `kpis.service` pour le statut global.
2. Vérifier `decision_confidence` et `readiness` (qualité de décision).
3. Identifier top nœuds critiques (`top_noeuds_critiques.png`).
4. Vérifier si problème localisé ou global (`has_only_global_crossings`).
5. Lire la carte future pour le plan d'intervention.
6. Prioriser les actions traçables `immediat_0_24h`.

---

## 10) Limites et précautions

- Les résultats dépendent de la qualité des données d'entrée (INP + séries terrain).
- Un statut `indicatif_uniquement` implique prudence avant décision d'exploitation forte.
- Un croisement `GLOBAL` peut indiquer un problème diffus sans localisation fine immédiate.
- Les pondérations des scores sont des choix métier: elles doivent être revues si les priorités d'exploitation changent.

---

## 11) Résumé "résultat -> origine"

- KPI pression/vitesse: **formules** appliquées aux séries simulées.
- Heures critiques: **score de sévérité** (`2*pression + vitesse`).
- Segments critiques: **seuil de perte de charge** (`ΔP >= seuil`).
- Confiance décisionnelle: **score composite pénalisé** (données/contradictions/récurrence/robustesse).
- Cartes: **projection spatiale** des taux non conformes et recommandations.
- Variantes futures: **simulation comparative** + **fonction de score**.

Ce document est la référence pour expliquer **comment chaque résultat du rapport est produit, pourquoi il existe, et comment l'interpréter**.
