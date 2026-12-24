# ADR 0021 — Tous les chemins critiques suivent le trajet réel de l'eau

- **Décision feuille de route :** session de vérification des calculs, « unifier les deux analyses de chemins critiques »
- **Statut :** Acceptée
- **Date :** 2026-12-24

## Contexte

La page de résultats suit le trajet de l'eau depuis l'ADR [0018](0018-ligne-piezometrique-charges-epanet.md). Les cartes, les profils,
les fichiers CSV et le rapport texte prenaient encore le chemin le plus court, sans regarder d'où l'eau vient. Mesuré le 24/12/2026 :

- ky9 (24 h, profil du fichier) : les 10 chemins du CSV avaient une chute de 0,000 m et sortaient par ordre alphabétique ; leur source
  était une bâche alors que l'eau venait d'un réservoir ;
- SC2026-Base : bonne source, mais 3 trajets sur 5 différents de celui de l'eau.

L'analyse des tronçons critiques lisait en outre les profils avant que le calcul en cours ne les ait écrits : aucun au premier calcul
d'un projet, ceux du calcul précédent ensuite.

## Décision

1. Une seule règle, `core/trajet_eau.py` : le trajet que suit l'eau d'après EPANET, à l'heure où la pression d'arrivée est la plus basse.
2. Les profils partent de la source qui alimente réellement le nœud, réservoir compris : cinq sources au plus, cinq chemins par source,
   les plus fortes pertes d'abord.
3. La perte cumulée ne compte que les conduites. Une pompe relève la charge et une vanne la réduit par réglage : ce ne sont pas des pertes.
4. Les profils du calcul en cours sont écrits avant l'analyse des tronçons critiques. En cas d'échec, il n'y en a aucun plutôt que
   d'anciens. Les sorties d'une source absente du nouveau calcul sont retirées, dans le dossier du projet et dans l'espace de l'organisation.
5. Un point du trajet sous la limite physique (ADR [0020](0020-pression-de-vapeur-selon-altitude.md)) est signalé, sans déclarer
   « non alimentée » une arrivée dont la pression est normale.

## Conséquences

- Golden Master inchangé, référence non modifiée : la simulation rejouée sur un projet neuf redonne les 4 232 valeurs figées.
- La référence note « profil DOMESTIQUE », mais ses valeurs viennent du profil du fichier : avant le 23/12/2026, le profil demandé n'était
  pas appliqué. Le rejeu demande donc le profil du fichier. Il fait désormais partie de la suite de tests.
- Sur ky9, le calcul passe d'environ 35 à 39 s : cinq images de profil au lieu de deux.
- Un calcul antérieur garde ses anciennes figures jusqu'au calcul suivant.
