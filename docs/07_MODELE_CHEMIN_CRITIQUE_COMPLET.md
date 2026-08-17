# Modélisation du Cheminement Critique dans les Réseaux Hydrauliques

## Cahier des Charges — Analyse Hybride Sous Pression / Surface Libre

---

## Présentation - HydroPilot

**HydroPilot** est une plateforme numérique d'aide à la décision pour l'exploitation des réseaux d'Alimentation en Eau Potable (AEP). Elle permet aux gestionnaires, ingénieurs et décideurs d'optimiser le fonctionnement de leurs infrastructures hydrauliques.

### Cibles

- Entreprises délégataires de gestion de l'eau
- Régies communales et intercommunales
- Collectivités territoriales responsables du service AEP
- Bureaux d'études en hydraulique urbaine

---

## Phase 1 — Extraction et Exposition des Critères du Programme

### 1.1 Cadre Normatif et Références

L'analyse du cheminement critique dans un réseau hydraulique s'appuie sur un ensemble de référentiels нормативiques et de formules établies. Le présent cahier des charges intègre les textes suivants :

- **ISO 1828** : Conduites d'eau — Principes de calcul des réseaux d'alimentation
- **NF EN 805** : Alimentation en eau — Exigences pour les réseaux de distribution
- **NF P 98-332** : Instructions pour le calcul des conduites d'assainissement
- **DTU 60.11** : Règles de calcul des installations de plomberie
- **Guide Technique AGHTM** : Réseaux d'adduction d'eau potable

Les formulae de calcul retenues sont :

- **Darcy-Weisbach** : $h_f = f \cdot \frac{L}{D} \cdot \frac{v^2}{2g}$ — Formule universelle pour les pertes de charge linéaires
- **Hazen-Williams** : $h_f = 10.67 \cdot L \cdot Q^{1.852} / (C^{1.852} \cdot D^{4.87}$) — Formule historique adaptée aux réseaux d'eau potable
- **Manning-Strickler** : $Q = K \cdot R_h^{2/3} \cdot I^{1/2} \cdot S$ — Formule pour les écoulements à surface libre
- **Colebrook-White** : $\frac{1}{\sqrt{f}} = -2 \log\left(\frac{\varepsilon/D}{3.7} + \frac{2.51}{Re \sqrt{f}}\right)$ — Formule pour le régime turbulentrugueux

### 1.2 Critères de Détermination du Chemin Critique

Le cheminement critique est défini comme le parcours hydraulique maximal entre une source d'approvisionnement et un nœud de consommation, qui génère la perte de charge cumulée la plus élevée tout en satisfaisant aux contraintes de service. Cette définition intègre les critères suivants, organisés par nature physique :

#### 1.2.1 Perte de Charge Unitaire (J)

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associée |
|---------|-----------------|------------------------------|------|----------------|
| Perte de charge linéique | Perte d'énergie par frottement | Seuil d'alerte : > 5 m/km — Seuil critique : > 10 m/km | Indicateur principal du coût énergétique et de la capacité d'alimentation | Darcy-Weisbach, Hazen-Williams |
| Perte de charge singulière | Perte d'énergie aux singularités | Coefficient K compris entre 0.1 et 1.5 selon type | Identifie les points de perte localisée (coudes, vannes, raccords) | Méthode des coefficients K |

La perte de charge unitaire constitue le premier indicateur de la limitation hydraulique d'un tronçon. Elle dépend directement du diamètre intérieur, de la rugosité effective de la paroi, du débit transitant et de la viscosité du fluide. Pour les réseaux d'eau potable, la formule de Hazen-Williams demeure la plus utilisée en raison de sa simplicité et de sa calibration historique, bien que Darcy-Weisbach offre une précision supérieure pour les régimes de transition.

#### 1.2.2 Vitesse Locale (v)

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associée |
|---------|-----------------|------------------------------|------|----------------|
| Vitesse d'écoulement | Cinématique du fluide | Plage optimale : 0.5 — 1.5 m/s — Seuil minimal : < 0.3 m/s (stagnation) — Seuil maximal : > 2.0 m/s (usure) | Garantit la qualité de l'eau (vitesse minimale) et la durabilité des conduites (vitesse maximale) | NF EN 805, DTU 60.11 |

La vitesse d'écoulement conditionne simultanément la qualité microbiologique de l'eau (une vitesse insuffisante favorise la stagnation et le développement bactérien) et l'usure hydro-abrasive des conduite (une vitesse excessive accélère la corrosion galvanique et l'érosion des parois). Le dimensionnement hydraulique doit maintenir la vitesse dans une plage intermédiaire garantissant ces deux exigences contradictoires.

#### 1.2.3 Nombre de Froude (Fr)

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associée |
|---------|-----------------|------------------------------|------|----------------|
| Régime d'écoulement | Rapport forces d'inertie / forces de gravité | Fr < 1 : régime fluvial — Fr = 1 : régime critique — Fr > 1 : régime torrentiel | Caractérise le régime d'écoulement en charge et détermine les conditions de remous | Théorie hydraulique classique |

Le nombre de Froude permet de classifier le comportement hydraulique de l'écoulement. Pour les réseaux sous pression, ce critère est principalement pertinent lors des transitions vers les écoulements à surface libre (déversoirs, siphons, canaux). Il intervient également dans la détermination des zones de transition laminaire-turbulent par le nombre de Reynolds.

#### 1.2.4 Pente Hydraulique (I)

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associés |
|---------|-----------------|------------------------------|------|----------------|
| Pente de la ligne de charge | Perte de charge rapportée à la longueur | Pente minimale recommended : 0.001 — Pente maximale : 0.05 (terrain) | Conditionne l'autocurage et la vitesse minimale | NF P 98-332, guide assainissement |

La pente hydraulique représente la perte de charge linéique réelle du tronçon. Elle doit être suffisante pour garantir l'autocurage des conduites d'assainissement tout en restant compatible avec la topographie du terrain. Pour les réseaux d'adduction, la pente conditionne également la position de la ligne piézométrique par rapport au terrain naturel.

#### 1.2.5 Débit Résiduel (Qr)

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associée |
|---------|-----------------|------------------------------|------|----------------|
| Débit de circulation | Quantité d'eau transitant | Débit minimal de service : Q > 0 — Taux de remplissage < 0.5 pour les réseaux gravitaires | Détermine la charge hydraulique disponible | NF EN 805 |

Le débit transitant dans chaque tronçon constitue la grandeur d'entrée principale pour le calcul des pertes de charge. Il est déterminé par la demande des nœuds aval, pondérée par les coefficients de simultanéité définis dans les règles de dimensionnement (méthode de Fu Abrams, méthode de Fairhip-Harris).

#### 1.2.6 Rugosité (ε ou C)

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associée |
|---------|-----------------|------------------------------|------|----------------|
| Rugosité effective | Irrégularités de la paroi interne | Coefficient C (Hazen-Williams) : 110-140 — ε (Darcy) : 0.1-1.0 mm | Conditionne le coefficient de frottement et l'évolution temporelle des performances | Colebrook-White, Hazen-Williams |

La rugosité évolue dans le temps sous l'effet de l'incrustation, de la corrosion et des dépôts. Cette évolution justifie la prise en compte d'un coefficient de sécurité dans le dimensionnement initial et impose un suivi régulier des performances hydrauliques du réseau.

#### 1.2.7 Singularités

| Critère | Nature physique | Valeur seuil / Plage critique | Rôle | Norme associée |
|---------|-----------------|------------------------------|------|----------------|
| Coefficients de singularité | Pertes de charge localisées | Coudes (K = 0.2-0.9), Réductions (K = 0.1-0.5), Vannes (K = 0.1-2.0), Raccords (K = 0.1-0.5) | Quantifie les pertes supplémentaires aux points de discontinuité géométrique | Méthode des coefficients K (Idelchik) |

Les singularités génèrent des pertes de charge localisées qui s'ajoutent aux pertes linéaires. Leur identification le long du cheminement critique permet de quantifier précisément la disponibilité en charge à chaque nœud et d'évaluer l'opportunité d'interventions ciblées (suppression de coudes inutiles, remplacement de vannes partiellement fermées).

### 1.3 Algorithme d'Identification du Chemin Critique

L'identification du cheminement critique repose sur un algorithme de recherche de plus court chemin dans un graphe pondéré. La méthodologie suivante est appliquée :

```
Pour chaque nœud critique (nœud sous-pression) :
    Pour chaque source du réseau :
        Calculer le chemin hydraulique par l'algorithme de Dijkstra
        Pondérer les arcs par la perte de charge unitaire
        Identifier le chemin de perte de charge maximale
    Retenir le chemin le plus défavorable parmi toutes les sources
    
Classifier les tronçons par score de criticité :
    Score = (J × 0.4) + (Pénalité_diamètre × 0.3) + (Facteur_longueur × 0.2) + (Facteur_rugosité × 0.1)
```

---

## Phase 2 — Profil Hydraulique Détaillé

### 2.1 Ligne Piézométrique et Ligne de Charge Totale

Le profil longitudinal constitue la représentation graphique fondamentale de la distribution spatiale de l'énergie hydraulique le long du cheminement critique. Il intègre deux lignes distinctes :

**Ligne piézométrique (LP)** : Représente la hauteur de pression en каждый point, calculée par :
$$z + \frac{p}{\gamma}$$

où $z$ est l'élévation du point, $p$ la pression relative et $\gamma$ le poids volumique de l'eau. Cette ligne correspond à la surface libre d'un fluide au repos dans un tube piézométrique.

**Ligne de charge totale (LCT)** : Représente l'énergie totale par unité de poids, calculée par :
$$z + \frac{p}{\gamma} + \frac{v^2}{2g}$$

Cette ligne est horizontale en régime permanent pour un écoulement sans perte. Elle permet de visualiser l'énergie disponible à chaque nœud et d'identifier les zones où la pression résiduelle devient insuffisante.

### 2.2 Zones de Surpression et de Dépression

L'analyse du profil hydraulique permet d'identifier deux types de zones critiques :

**Zones de surpression** : Elles apparaissent lorsque la ligne piézométrique se situe significativement au-dessus du terrain naturel. Ces zones présentent un risque de rupture par effort circonférentiel accru. Les tronçons concernés requièrent une vigilance particulière lors des opérations de purge et de remise en service.

**Zones de dépression** : Elles correspondent aux points où la ligne piézométrique s'approche ou passe sous le terrain naturel. Ces zones sont prioritaires pour l'installation de ventouses automatiques et la surveillance des entrées d'air.

### 2.3 Points de Rebroussement Hydraulique

Les points de rebroussement hydraulique se produisent aux intersections entre plusieurs branches du réseau où les lignes de charge convergent. Ils se manifestent par :

- Des zones de faible variation de pression entre deux nœuds consécutifs
- Des inversions potentielles de sens d'écoulement selon les conditions de demande
- Des zones d'accumulation des sédiments en cas de faibles vitesses

### 2.4 Singularités le long du Profil

Chaque singularité identifiée dans le réseau doit être représentée sur le profil hydraulique avec son coefficient de perte de charge localisée. La géométrie类型 suivante est distinguée :

| Type de singularité | Representation graphique | Effet sur le profil |
|---------------------|-------------------------|---------------------|
| Coude à 45° | Marche d'escalier descendante (K ≈ 0.2) | Perte locale progressive |
| Coude à 90° | Marche d'escalier descendante (K ≈ 0.5) | Perte locale significative |
| Réduction concentrique | Chute brutale de la LCT | Perte proportionnelle au rapport de section |
| Vanne | Segment horizontal (K variable) | Perte modulable selon l'état d'ouverture |
| Raccord en T | Divergence de la LP | Perte à débit divisé |

### 2.5 Pente Hydraulique Locale et Globale

La pente hydraulique locale est calculée entre deux points consécutifs par :
$$i_{local} = \frac{\Delta H}{\Delta L}$$

La perte de charge totale du cheminement critique est la somme des pertes locales et singulières. La pente hydraulique globale peut s'exprimer comme :
$$i_{globale} = \frac{H_{source} - H_{nœud\_final}}{L_{totale}}$$

où $H_{source}$ est la charge disponible au réservoir et $H_{nœud\_final}$ la charge minimale admissible au nœud le plus défavorisé.

---

## Phase 3 — Double Représentation Cartographique et Graphique

### 3.1 Carte du Réseau (Vue en Plan)

La carte du réseau constitue la représentation bidimensionnelle的空间elle de l'infrastructure. Elle doit intégrer les éléments suivants :

**Tracé du cheminement critique** : Le chemin critique est représenté par un trait distinctif avec les caractéristiques suivantes :

- Épaisseur : 3 à 5 px (supérieure au trait standard)
- Couleur : Rouge vif (#E63946) ou orange警告 (#F4A261) selon le niveau de criticité
- Style : Continu avec symboles aux extrémités (source et nœud critique)

**Nœuds critiques** : Les nœuds présentant des conditions de pression déficitaires sont matérialisés par :

- Cercles de rayon proportionnel au déficit de pression
- Code couleur : Rouge (déficit > 50% du seuil), Orange (déficit 20-50%), Jaune (déficit < 20%)

**Tronçons critiques** : Les conduites limitant le capacité d'alimentation sont représentées avec :

- Couleur adaptative selon le type de limitation (diamètre, rugosité, longueur)
- Symbole spécifique en cas de goulot d'étranglement identifié

**Zones de vulnérabilité** : Les zones géographiques présentant une accumulation de contraintes (multiples tronçons critiques, historique d'incidents) sont encadrées en 已禁用。

### 3.2 Graphe Bi-Axes

Le graphique à deux axes constitue l'outil d'analyse dimensionnant pour l'étude du cheminement critique. Il intègre :

**Axe Y gauche — Pression (mCE ou bar)** :

- Échelle adaptative selon la plage de pression du réseau
- Seuils de référence matérialisés par des lignes horizontales :
  - Pression maximale admissible (trait rouge-pointillé)
  - Pression de service nominale (trait vert)
  - Pression minimale admissible (trait rouge)
  - Pression de marginale (trait orange)

**Axe Y droit — Vitesse (m/s)** :

- Échelle fixe de 0 à 3 m/s pour les réseaux d'adduction
- Ligne de vitesse critique à 2.0 m/s
- Ligne de vitesse minimale à 0.3 m/s (seuil de stagnation)

**Axe X — Abscisse curviligne (km)** :

- Distance cumulée depuis la source la plus proche
- Marqueurs aux points de singularité
- Étiquettes des principaux nœuds

**Coloration des zones hypercritiques** :

- Zone rouge (fond rouge translucent) : Pression < pression minimale OU vitesse > vitesse critique
- Zone orange (fond orange translucent) : Zone de transition (risque de cavitation si pression < 2 mCE au-dessus de la tension de vapeur)
- Zone jaune (fond jaune translucent) : Régime turbulent intense (Re > 100 000)

**Identification visuelle des zones de transition** :

- Repère graphique distinct (symbole triangulaire) aux points de changement de régime
- Annotation du nombre de Reynolds et du coefficient de frottement à chaque transition

---

## Phase 4 — Enrichissement Stratégique de la Vision

### 4.1 Indicateurs de Criticité Composites

L'indice de criticité composite (ICC) combine plusieurs paramètres en un indicateur unique permettant le classement des tronçons. La formula proposée intègre :

$$ICC = \alpha \cdot \frac{P_{admissible} - P_{réelle}}{P_{admissible}} + \beta \cdot \frac{V_{réelle}}{V_{critique}} + \gamma \cdot \frac{J_{réelle}}{J_{max}} + \delta \cdot Age_{normalisé}$$

avec :

- $\alpha = 0.35$ (poids de la pression)
- $\beta = 0.25$ (poids de la vitesse)
- $\gamma = 0.30$ (poids de la perte de charge)
- $\delta = 0.10$ (poids de l'âge)

| Valeur ICC | Niveau de criticité | Action recommandée |
|------------|--------------------|--------------------|
| ICC > 0.75 | Critique | Intervention urgente |
| 0.50 < ICC ≤ 0.75 | Élevé | Surveillance renforcée + programmation travaux |
| 0.25 < ICC ≤ 0.50 | Modéré | Inclusion plan de maintenance |
| ICC ≤ 0.25 | Faible | Surveillance стандарт |

### 4.2 Matrice de Vulnerabilité Croisée (Tronçon × Mode de Défaillance)

La matrice croisée identifie les modes de défaillance potentiels pour chaque tronçon du cheminement critique :

| Mode de défaillance | Description | Indicateurs precursors |
|--------------------|-------------|----------------------|
| Rupture par surpression | Éclatement suite à dépassement de la pression de service | Pression maximale > 80% PS, возраст > 20 ans, historique fractures |
| Colmatage | Réduction du diamètre effectif par dépôts | Perte de charge croissante, débit résiduel décroissant |
| Corrosion | Détérioration de la paroi interne | Vitesse > 1.5 m/s, pH < 6.5 ou > 9.0, conductivity élevée |
| Fuite | Perétanchéité du réseau | Taux de perte erhöht, pression nighttime anormale |
| Entrée d'air | Aspiration d'air par depression | Point bas sans ventouse, vitesse > 1.0 m/s en pompage |

### 4.3 Hiérarchisation des Tronçons par Degré de Criticité

La hiérarchisation est réalisée selon une classification à quatre niveaux avec code couleur normalisé :

| Niveau | Couleur | Description | Tracé graphique |
|--------|---------|-------------|-----------------|
| Niveau 1 — Critique | Rouge (#E63946) | Tronçon avec ICC > 0.75 | Trait plein rouge, épais |
| Niveau 2 — Élevé | Orange (#F4A261) | Tronçon avec 0.50 < ICC ≤ 0.75 | Trait orange, épais |
| Niveau 3 — Modéré | Jaune (#E9C46A) | Tronçon avec 0.25 < ICC ≤ 0.50 | Trait jaune, moyen |
| Niveau 4 — Faible | Vert (#2A9D8F) | Tronçon avec ICC ≤ 0.25 | Trait vert, fin |

### 4.4 Scénarios d'Extrapolation

L'analyse prospective intègre plusieurs scénarios d'évolution du réseau :

**Scénario 1 — Vieillissement** :

- Augmentation de la rugosity de 10% tous les 5 ans
- Réduction progressive du diamètre effectif
- Impact : +15% à +30% de perte de charge à horizon 10 ans

**Scénario 2 — Surcharge** :

- Augmentation de la demande de 20% (croissance démographique)
- Nouvelles pointes de consommation
- Impact : +20% à +40% de perte de charge, risque de sous-pression accru

**Scénario 3 — Contamination rétrograde** :

- Retour d'eau usée par différentiel de pression négatif
- Risque sanitaire majeur
- Impact : Identifié par analyse des débits inverses potentiels

### 4.5 Analyse de Sensibilité Multi-Paramètres

L'analyse de sensibilité évalue l'impact des variations des paramètres clés sur les performances hydrauliques :

| Paramètre | Plage de variation | Impact sur le cheminement critique |
|-----------|-------------------|-----------------------------------|
| Diamètre | ± 20% | Impact квадратичный sur les pertes de charge |
| Rugosité | 0.1 à 1.0 mm | Impact linéaire sur le coefficient de frottement |
| Débit | ± 30% | Impact квадратиrique sur les pertes de charge |
| Pression source | ± 10 mCE | Translation parallèle de la ligne piézométrique |
| Température | 5°C à 25°C | Variation viscosité → Impact sur nombre de Reynolds |

### 4.6 Table de Décision pour le Dimensionnement

| Situation constatée | Action recommandée | Priorité | Délai |
|--------------------|-------------------|----------|-------|
| J > 10 m/km + DN < 100 mm | Remplacement DN+1 ou DN+2 | Haute | < 6 mois |
| J > 10 m/km + DN ≥ 100 mm | Réhabilitation / Nettoyage | Moyenne | 6-12 mois |
| V > 2.0 m/s | Réduction de diamètre + by-pass | Haute | < 6 mois |
| V < 0.3 m/s + Age > 15 ans | Surveillance qualité eau + rinçage | Moyenne | 12 mois |
| P < P_min persistante | Augmentation source / renforcement | Haute | < 3 mois |
| Singularité avec K élevé | Suppression / simplification | Basse | > 12 mois |

---

## Phase 5 — Évaluation Stratégique

### 5.1 Capacité d'Anticipation des Défaillances

La méthodologie proposée offre une capacité d'anticipation significative grâce à plusieurs mécanismes complémentaires :

**Détection précoce des tendances** : Le suivi de l'évolution temporelle de l'ICC permet d'identifier les tronçons dont la dégradation s'accélère, anticipe les défaillances potentielles et déclenche des interventions préventives.

**Modélisation prospective** : Les scénarios d'extrapolation (vieillissement, surcharge) projettent l'état futur du réseau et évaluent l'adéquation des investissements计划és.

**Identification des points faibles** : La matrice de vulnérabilité croisée établit le lien entre les contraintes hydrauliques actuelles et les modes de défaillance historiques, permettant une maintenance prédictive。

### 5.2 Priorisation des Investissements

L'approche fournit un outil de hiérarchisation objectif des investissements de maintenance et de renforcement :

- L'ICC permet le classement uniforme de tous les tronçons, quel que soit leur diamètre ou leur longueur
- La pondération différenciée des paramètres (α, β, γ, δ) peut être ajustée selon les priorités de l'exploitant
- La table de décision traduce directement les indicateurs en actions concrètes avec des délais associés

### 5.3 Aide à la Décision Robuste et Reproductible

La méthodologie satisfies aux exigences de robustesse et de reproductibilité :

- Formules、数学 bases établies et documentées (Darcy-Weisbach, Hazen-Williams)
- Seuils calibrés sur les нормatives françaises et européennes
- Traitement automatisé permettant la comparaison diachronique de plusieurs états du réseau
- Indépendance de l'opérateur : les mêmes données d'entrée produisent les mêmes résultats

### 5.4 Cadre Réglementaire et Normatif

L'intégration dans un cadre réglementaire est satisfaite :

- Références aux normes NF EN 805, ISO 1828, DTU 60.11
- Conformité aux exigences de l'ARS (Agence Régionale de Santé) pour la qualité de distribution
- Traçabilité complète des calculs et des hypothèses
- Rapports standardisés compatibles avec les exigences d'assurabilité

### 5.5 Évolutivité vers un Jumeau Numérique

La méthodologie constitue une base solide pour l'évolution vers un jumeau numérique du réseau :

**Phase 1 — Modèle statique** : État actuel du réseau, calcul en régime permanent (ensemble du présent cahier des charges)

**Phase 2 — Modèle dynamique** : Intégration des variations temporelles de demande, calibration en temps réel à partir des mesures SCADA

**Phase 3 — Modèle prédictif** : Couplage avec les données météorologiques et démographiques, simulation des scénarios d'évolution

**Phase 4 — Modèle optimisé** : Intégration de l'apprentissage automatique pour l'optimisation des consignes d'exploitation et la planification des investissements

### 5.6 Conclusion Stratégique

La vision proposée présente un caractère indéniablement stratégique pour la gestion des réseaux hydrauliques. Elle répond aux exigences fondamentales d'un système d'aide à la décision moderne :

- **Anticipation** : Identification précoce des risques avant défaillance
- **Priorisation** : Classement objectif des interventions
- **Traçabilité** : Documentation complète des calculs et hypothèses
- **Évolutivité** : Architecture modulable vers le jumeau numérique
- **Conformité** : Alignment avec les référentiels normatifs en vigueur

La mise en œuvre de cette méthodologie dans le cadre du projet HydroPilot permettra de doter l'exploitant d'un outil performant pour l'optimisation de la gestion patrimoniale de son réseau d'adduction d'eau potable.

---

**Document établi par le Pôle Hydraulique — Version 1.0 — Mars 2026**
