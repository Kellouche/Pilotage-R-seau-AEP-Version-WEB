# ADR 0029 — Classes de diamètre normalisées sur le plan

- **Décision feuille de route :** choisir les ouvrages à arrêter sur une carte ; classes normalisées demandées par le propriétaire
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

Le plan de la page « Arrêt d'ouvrage » colore les conduites par diamètre. Des classes tirées de chaque réseau changeraient d'un projet à
l'autre. Aucune norme ne fixe de classes : ISO 6708 donne une série de diamètres nominaux (DN), sans les regrouper.

## Décision

Les six classes sont celles de la caractérisation nationale des réseaux d'eau potable français, confiée à l'Irstea par le ministère chargé de
l'environnement et l'Agence française pour la biodiversité (2016-2018). Elles se lisent sur le **diamètre intérieur**, celui qu'EPANET utilise.

| Diamètre intérieur (mm) | Classe |
|---|---|
| 55 et moins | DN 50 et moins |
| plus de 55, jusqu'à 90 | DN 60 à 80 |
| plus de 90, jusqu'à 113 | DN 100 |
| plus de 113, jusqu'à 175 | DN 125 à 150 |
| plus de 175, jusqu'à 275 | DN 200 à 250 |
| plus de 275 | DN 300 et plus |

Source : [« Mieux connaître le réseau d'eau potable français »](https://www.eaufrance.fr/sites/default/files/2021-10/MemoSurLeau_Maquette_VersionFinale_compresse.pdf),
tableau « Caractéristiques techniques uniformisées ». Autre découpage examiné : l'étude de l'Utah State University sur 400 000 miles de conduites (décembre
2023) sépare 3 à 8, 10 à 12 et 14 à 24 pouces ; trop large pour les petits diamètres de distribution.

## Conséquences

- Une couleur désigne la même classe dans tous les projets ; la légende ne montre que les classes présentes.
- Un modèle en pouces est classé sans ambiguïté : 2, 3, 4, 6, 8 et 12 pouces tombent chacun dans une classe différente.
- Au-delà de DN 300, un réseau d'adduction n'a qu'une couleur ; le survol donne le diamètre exact.
- Les classes servent à l'affichage : aucun calcul ne les utilise. La page « Qualité du modèle » reste descriptive.
