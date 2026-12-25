# ADR 0023 — Seuls les chemins critiques se tracent

- **Décision feuille de route :** chemins critiques de la page de résultats et de la galerie
- **Statut :** Acceptée (demande du propriétaire le 25/12/2026) ; remplace le point 5 de l'ADR [0018](0018-ligne-piezometrique-charges-epanet.md)
- **Date :** 2026-12-25

## Contexte

L'ADR 0018 laissait choisir n'importe quel nœud d'arrivée, au clavier ou d'un clic sur le plan. Un thème nommé « Chemins critiques »
montrait donc aussi des trajets sans défaut. Les teintes du graphe étaient en outre trop proches,
et la légende ne montrait qu'une des quatre couleurs de la perte de charge.

## Décision

1. Les cinq points les plus défavorables du réseau restent proposés en premier. L'utilisateur choisit ensuite une source, puis l'un de
   ses chemins les plus critiques : cinq au plus, un par trajet, le plus bas d'abord, à sa plus mauvaise heure. Un chemin appartient à la
   source dont l'eau arrive la première. Énumérer tous les abonnés sous le minimum (366 sur un projet réel) n'aide pas à décider.
2. « Sous le minimum » suit la règle unique de l'ADR [0016](0016-une-seule-regle-pour-juger-une-pression.md). Un nœud sans abonné ou à
   l'altitude douteuse n'est pas proposé.
3. L'utilisateur choisit aussi l'heure affichée. Il ne saisit plus de nœud et le plan n'en choisit plus.
4. Les deux seuils de pression sont en pointillés ; le graphe ne porte aucun texte de plus. Ses couleurs sont distinctes (pression admise en vert clair, terrain sable, pertes en violet)
   et la légende les reprend à l'identique, avec les quatre classes de perte de charge.

## Conséquences

- Une source sans chemin critique est montrée, mais ne peut pas être choisie.
- Les cinq points, la note, les calculs EPANET et le Golden Master sont inchangés.
