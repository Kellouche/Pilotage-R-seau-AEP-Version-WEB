# ADR 0020 — Limite physique des pressions négatives selon l'altitude du réseau

- **Décision feuille de route :** seuil de pression de vapeur (roadmap, phase 6)
- **Statut :** Acceptée
- **Date :** 2026-12-24

## Contexte

EPANET ne borne pas les pressions négatives. HydroPilot distingue la « dépression » de la pression « impossible en réalité », sous
laquelle l'eau se vaporise. Cette limite était fixée à −10 m partout. Or elle dépend de la pression atmosphérique : sur un réseau à
1 000 m d'altitude, elle est proche de −9 m.

## Décision

1. Limite = pression de vapeur de l'eau à 20 °C (2,338 kPa) moins pression atmosphérique, en mètres d'eau, au dixième.
2. Pression atmosphérique : équation 7 du bulletin FAO d'irrigation et de drainage n° 56,
   P = 101,3 × ((293 − 0,0065 z) / 293)^5,26 (exemple de la FAO : 81,8 kPa à 1 800 m).
3. z est l'altitude médiane des nœuds du modèle, sans les nœuds à 0 m.
4. Une seule limite par réseau, calculée par le serveur (`core/pression_vapeur.py`), transmise aux pages avec le plan
   (`/network_data`) et aux figures. −10 m reste employé quand l'altitude est illisible.

## Conséquences

- Résultats existants : la nouvelle limite s'applique à l'affichage sans relancer de calcul ; le classement des pompes, au prochain calcul.
- Aucun changement des pressions d'EPANET, des agents, du verdict ni du Golden Master : la limite qualifie, elle ne calcule pas.
- La limite suppose une eau à 20 °C ; entre 5 et 30 °C, l'écart est inférieur à 0,2 m.
