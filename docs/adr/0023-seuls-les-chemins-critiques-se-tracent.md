# ADR 0023 — Seuls les chemins critiques se tracent

- **Décision feuille de route :** chemins critiques de la page de résultats et de la galerie
- **Statut :** Acceptée (demande du propriétaire le 25/12/2026) ; remplace le point 5 de l'ADR [0018](0018-ligne-piezometrique-charges-epanet.md)
- **Date :** 2026-12-25

## Contexte

L'ADR 0018 laissait choisir n'importe quel nœud d'arrivée, au clavier ou d'un clic sur le plan. Un thème nommé « Chemins critiques »
montrait donc aussi des trajets sans défaut. La bande de pression admise n'était nommée que dans la légende, sous le graphe.

## Décision

1. Les cinq points les plus défavorables restent proposés en premier. Une liste déroulante donne tous les autres chemins critiques, et
   eux seuls : les abonnés dont la pression passe sous le minimum du projet, chacun à sa plus mauvaise heure, rangés par trajet.
2. « Sous le minimum » suit la règle unique de l'ADR [0016](0016-une-seule-regle-pour-juger-une-pression.md). Un nœud sans abonné ou à
   l'altitude douteuse n'est pas proposé.
3. L'utilisateur choisit la source et l'heure affichée. Il ne saisit plus de nœud et le plan n'en choisit plus.
4. La bande de pression admise porte son nom et ses limites sur le graphe. Son bord supérieur n'est pas tracé quand il sort du graphe.

## Conséquences

- Sans autre chemin critique, la liste est inactive et le dit.
- Les cinq points, la note, les calculs EPANET et le Golden Master sont inchangés.
