# ADR 0013 — Le pas de calcul est affiné quand des réservoirs voisins oscillent sans raison physique

- **Décision feuille de route :** pas de calcul (roadmap, session de vérification des calculs)
- **Statut :** Acceptée
- **Date :** 2026-12-24

## Contexte

EPANET tient les débits constants pendant un pas de calcul. Deux réservoirs proches, reliés par une conduite courte, se
vident alors l'un dans l'autre si le pas est trop grand : le niveau monte et descend à chaque pas, sans raison physique.

Mesuré le 24/12/2026 sur ky9 (24 h) : au pas d'une heure du fichier, T-9 et T-10, reliés par 11,5 m de conduite,
échangent environ 200 l/s dans un sens puis dans l'autre, pour une demande totale de 103 l/s au plus. La pression la plus
basse des nœuds desservis passe de −13,0 m au pas d'une heure à 16,1 m au pas de 5 minutes, et les nœuds desservis sous
20 m de 49 à 8.
Sur les réseaux d'essai, ky8, ky9, ky10 et ky13 sont concernés.

## Décision

1. **Détection par EPANET** (`core/pas_de_calcul.py`) : un réservoir dont le niveau alterne à chaque pas est comparé à un
   calcul au pas d'une minute. S'il y parcourt nettement moins de chemin, l'oscillation est artificielle. Les cycles réels
   d'une pompe gardent le même parcours à tous les pas : ils ne déclenchent rien.
2. **Pas automatique par défaut** : celui du modèle, sinon le plus grand pas parmi 15, 5 et 1 minute dont les niveaux
   restent vrais. Un pas choisi par l'utilisateur est respecté, et signalé dans les résultats s'il est trop grand.
3. **Un seul modèle** : le pas est écrit dans la copie calculée (ADR 0010), donc commun aux agents, séries, cartes et
   réseaux futurs. Le fichier du client n'est jamais modifié.
4. **Instants gardés** : EPANET calcule tous les pas, mais seuls les quarts d'heure sont enregistrés après affinage, pour
   garder des résultats de taille raisonnable (97 instants sur 24 h).

## Conséquences

- Un réseau sans oscillation garde son modèle et ses résultats à l'identique ; le Golden Master est inchangé.
- L'atelier imposait une heure à tous les calculs des agents ; en automatique, le pas du modèle s'applique désormais.
  Un modèle dont le pas n'est pas d'une heure peut donc voir ses résultats changer.
- Les projets concernés calculés avant cette date sont à relancer.
- Le calcul s'allonge de quelques secondes sur 24 h, davantage sur une semaine.
