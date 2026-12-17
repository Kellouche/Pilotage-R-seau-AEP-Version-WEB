# Analyse des chemins hydrauliques critiques — HydroPilot

> [!IMPORTANT]
> **Règle impérative de maintenance documentaire** : Ce document constitue la spécification technique et méthodologique de référence pour le module d'analyse des chemins hydrauliques critiques. Il **doit obligatoirement être mis à jour à chaque modification ou évolution** de l'algorithme de parcours, des critères de scoring ou des formats de restitution des résultats.

---

## 1. Vue d'ensemble

Le module [`core/hydraulic_path_analysis.py`](file:///d:/Pilotage-Réseau-AEP-Version-WEB-main/core/hydraulic_path_analysis.py) identifie automatiquement :
1. Les **chemins hydrauliques complets** reliant les sources d'approvisionnement (réservoirs, bâches) aux nœuds les plus défavorisés en pression.
2. La **conduite limitante principale** (goulot d'étranglement majeur) responsable du déficit de charge.
3. L'ensemble des **conduites secondaires à surveiller** situées sur le chemin qui présentent des pertes de charge ou des caractéristiques pénalisantes.
4. Les **recommandations techniques chiffrées** (redimensionnement au diamètre nominal supérieur normalisé, réhabilitation, étude de dérivation/by-pass, régulation de vitesse).

---

## 2. Formulation mathématique et scoring

### 2.1 Calcul de la perte de charge piézométrique segmentée

Pour chaque tronçon reliant le nœud amont $A$ au nœud aval $B$ à l'heure la plus critique de la simulation ($t_{\text{worst}}$) :
- Charge amont : $H_A = P_A + Z_A$ (mètres)
- Charge aval : $H_B = P_B + Z_B$ (mètres)
- Perte de charge absolue du segment :
  $$\Delta H = \max(0, H_A - H_B) \quad (\text{en m})$$
- Perte de charge linéique (pente motrice) :
  $$J = \frac{\Delta H}{L / 1000} \quad (\text{en m/km})$$

### 2.2 Formule intégrale du score de goulot d'étranglement (`bottleneck_score`)

Chaque conduite reçoit un score de sévérité multicritère :

$$\text{Score} = 0.4 \times J + 0.3 \times P_{\text{DN}} + 0.2 \times F_L + 0.1 \times F_C + B_V$$

| Composante | Pondération | Formulation mathématique | Objectif physique |
| :--- | :---: | :--- | :--- |
| **Perte linéique ($J$)** | $40\%$ | $J \times 0.4$ | Pénalise les pertes d'énergie par frottement ($J > 5\text{ m/km}$) |
| **Pénalité diamètre ($P_{\text{DN}}$)** | $30\%$ | $\max\left(0, \frac{200 - \text{DN}}{200}\right) \times 15 \times 0.3$ | Cible les étranglements sur conduites étroites ($\text{DN} < 200\text{ mm}$) |
| **Facteur longueur ($F_L$)** | $20\%$ | $\min\left(\frac{L}{5000}, 1.0\right) \times 10 \times 0.2$ | Prend en compte la résistance globale des longs tronçons ($L > 500\text{ m}$) |
| **Facteur rugosité ($F_C$)** | $10\%$ | $\min\left(\frac{C}{150}, 1.0\right) \times 5 \times 0.1$ | Détecte les parois dégradées ou entartrées ($C > 100$) |
| **Bonus cinématique ($B_V$)** | Ajustement | $+3.0$ si $V > 2.0\text{ m/s}$<br>$+2.0$ si $V < 0.3\text{ m/s}$<br>$+1.0$ si $V > 1.5\text{ m/s}$ | Sanctionne l'érosion/surpression ou le risque de stagnation |

### 2.3 Interprétation du score

| Score obtenu | Niveau de criticité | Diagnostic opérationnel | Priorité d'intervention |
| :---: | :--- | :--- | :---: |
| **$> 15$** | Goulot très limitant | Perte de charge rédhibitoire ou diamètre très sous-dimensionné | Haute (immédiate) |
| **$10 - 15$** | Goulot limitant | Perte significative influençant le service aval | Moyenne (court terme) |
| **$5 - 10$** | Segment sensible | Perte notable à surveiller pour éviter une dégradation | Surveillance active |
| **$< 5$** | Écoulement fluide | Conduite dimensionnée adéquatement pour le débit transité | Entretien standard |

---

## 3. Classification et traitement des conduites

### 3.1 Conduite limitante principale
La conduite du chemin qui obtient le plus fort score de criticité :
$$\text{Conduite limitante} = \arg\max_{c \in \text{Chemin}} \text{Score}(c)$$
En cas d'égalité stricte, la conduite avec la perte de charge absolue $\Delta H$ la plus forte est sélectionnée.

### 3.2 Conduites secondaires sous surveillance
Le système extrait automatiquement l'ensemble des conduites vérifiant la double condition :
$$\text{Score} > 5.0 \quad \text{et} \quad \text{Pipe ID} \neq \text{Conduite limitante}$$
Ces segments sont triés par score décroissant et stockés dans la clé `other_critical_segments`.  
Le rapport technique liste pour chacune : son identifiant, son DN, sa longueur, sa perte en mètres et en m/km, sa vitesse et son score.

---

## 4. Règles de recommandation technique

1. **Remplacement par diamètre supérieur** :
   - Appliqué si $\text{DN} < 200\text{ mm}$.
   - Diamètre théorique cible : $\text{DN}_{\text{cible}} = \text{DN} \times 1.5$.
   - Arrondi au DN standardisé le plus proche parmi : $\{100, 125, 150, 200, 250, 300, 400, 500, 600\}\text{ mm}$.
   - *Exemple :* `Remplacer la conduite wLink_13 (DN70) par DN100 sur 172m`.
2. **Réhabilitation / curage pour rugosité** :
   - Appliqué si coefficient $C > 110$.
   - *Exemple :* `Nettoyer/réhabiliter la conduite P-123 (rugosité élevée C=135)`.
3. **Étude de by-pass** :
   - Appliqué si la longueur du tronçon $L > 1500\text{ m}$.
   - *Exemple :* `Étudier un by-pass pour court-circuiter la conduite BD45 (2.10 km)`.
4. **Surveillance cinématique** :
   - Si $V > 2.0\text{ m/s}$ : `Réduire la vitesse dans ... (actuellement ... m/s > 2.0 m/s)`.
   - Si $V < 0.3\text{ m/s}$ : `Surveiller la qualité de l'eau dans ... (vitesse stagnation: ... m/s)`.
5. **Inventaire des conduites sous surveillance** :
   - `Surveiller également N autre(s) conduite(s) avec pertes de charge significatives :`
   - Suivi d'une puce technique par conduite :
     `• Conduite ID (DN..., L=...m) : perte=...m (... m/km), vitesse=... m/s [score=...]`

---

## 5. Restitution et intégration logicielle

### 5.1 Fichier texte de rapport d'exploitation
Généré par `format_critical_paths_summary()` dans :
`projects/<project_id>/outputs/rapports/chemins_critiques_analyse.txt`

Exemple de rendu textuel pour l'ingénieur :
```text
=== ANALYSE DES CHEMINS HYDRAULIQUES CRITIQUES ===

1. Chemin: wNode_7 → BD2478
   Longueur totale: 0.86 km
   Perte de charge totale: 10.79 m
   Conduite limitante: BD631
   Raison: Diamètre très faible (DN34) + Perte de charge excessive (34.9 m/km)
   Recommandations:
   - Remplacer la conduite BD631 (DN34) par DN100 sur 1m
   - Surveiller également 6 autre(s) conduite(s) avec pertes de charge significatives :
     • Conduite wLink_13 (DN70, L=172m) : perte=5.88m (34.2 m/km), vitesse=1.27 m/s [score=16.6]
     • Conduite BD632 (DN35, L=82m) : perte=2.54m (31.1 m/km), vitesse=0.75 m/s [score=16.2]
     • Conduite BD633 (DN35, L=11m) : perte=0.30m (27.0 m/km), vitesse=0.70 m/s [score=14.5]
     • Conduite BD634 (DN35, L=13m) : perte=0.34m (25.9 m/km), vitesse=0.68 m/s [score=14.1]
     • Conduite BD635 (DN35, L=41m) : perte=0.33m (8.1 m/km), vitesse=0.37 m/s [score=6.9]
     • Conduite BD647 (DN35, L=0m) : perte=0.00m (0.9 m/km), vitesse=0.11 m/s [score=6.1]
```

### 5.2 Visualiseur web de résultats (`/outputs_viewer/<project_id>`)
- Section **Rapports et journaux** : clic sur `chemins_critiques_analyse.txt`.
- Ouverture immédiate de la modale de lecture haute résolution en texte monospacé avec boutons **Copier** et **Télécharger**.

### 5.3 Cockpit interactif (`simulation_v2`)
- Affichage des cartes des chemins critiques.
- Mise en valeur des conduites sous surveillance avec puces visuelles spécifiques d'avertissement.
