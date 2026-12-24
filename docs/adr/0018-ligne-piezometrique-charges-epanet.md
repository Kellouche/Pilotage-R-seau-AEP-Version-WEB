# ADR 0018 — La ligne piézométrique relie les charges calculées par EPANET, le long du trajet de l'eau

- **Décision feuille de route :** ligne piézométrique (roadmap, session de vérification des calculs)
- **Statut :** Acceptée
- **Date :** 2026-12-24

## Contexte

La ligne piézométrique partait de la charge du réservoir et soustrayait les pertes de charge de chaque conduite. La remontée
des pompes n'y figurait pas. Mesuré le 24/12/2026 contre EPANET : sur ky9, les 15 lignes étaient fausses, jusqu'à 331 m d'écart ;
sur SC2026-Base et demo-model, sans pompe, l'écart restait sous 2 m. La page proposait en outre tous les chemins analysés, sans
hiérarchie. Le propriétaire a demandé une ligne purement hydraulique, cinq chemins au plus, et le choix d'une source et d'un nœud.

## Décision

1. À chaque nœud, la charge est la cote du modèle plus la pression calculée par EPANET à l'heure affichée. Aucune perte n'est
   recalculée : une pompe fait monter la ligne, une vanne la fait descendre, une conduite l'incline.
2. L'eau va des charges hautes vers les charges basses. Le trajet affiché est le plus rapide d'après les vitesses d'EPANET, d'un
   réservoir ou d'une bâche jusqu'au nœud d'arrivée.
3. Une pompe est franchie quand EPANET la donne en marche. Une vanne est franchie si l'eau circule dans la conduite qui la prolonge,
   car son diamètre est souvent fictif dans les modèles. Une conduite fermée ne l'est jamais.
4. Les points proposés sont les abonnés à la pression la plus basse, chacun à sa plus mauvaise heure : cinq au plus. Deux nœuds dont
   les trajets partagent au moins la moitié de leurs tronçons comptent pour un seul. Une altitude douteuse n'est pas retenue.
5. L'utilisateur choisit librement le nœud d'arrivée, la source et l'heure. Une source dont l'eau n'arrive pas au nœud à cette heure
   est montrée, mais ne peut pas être choisie.
6. Une pression est jugée par la règle unique de l'ADR [0016](0016-une-seule-regle-pour-juger-une-pression.md).

## Conséquences

- La page de résultats et la galerie partagent `static/js/hp-trajet.js` ; la figure de publication suit la même règle dans
  `core/trajet_eau.py`. Un test vérifie que les deux donnent le même trajet.
- Charge au départ + pompes − conduites − vannes − altitude = pression à l'arrivée : le bilan affiché est exact par construction.
- Calculs EPANET, agents, verdict et Golden Master inchangés. Les conduites goulots des agents restent consultables, repliées.
- Les images de publication d'un calcul antérieur gardent l'ancien tracé jusqu'au calcul suivant ; la galerie ne les montre plus.
