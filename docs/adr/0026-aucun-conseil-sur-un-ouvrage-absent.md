# ADR 0026 — Aucun conseil sur un ouvrage que le réseau n'a pas

- **Décision feuille de route :** essai du calcul complet sur 38 réseaux de référence
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

Relevé le 25/12/2026 sur les réseaux de référence calculés : sur huit réseaux sans aucune pompe, les agents parlaient de
« la pompe principale », de variateur ou de consigne ; sur des réseaux sans vanne, ils demandaient de contrôler le réglage
des PRV et des vannes de régulation. Ces phrases ne regardaient pas l'inventaire du réseau.

## Décision

1. Un conseil de pompage n'est donné que si le modèle contient une pompe ou si un pompage extérieur est déclaré.
2. Le réglage des vannes de régulation n'est cité que si le modèle en contient une.
3. Sans pompe ni vanne, une surpression appelle à réduire la pression d'alimentation du secteur.
4. Deux consignes ne sont dites opposées que si elles parlent toutes deux d'une consigne : « augmenter le renouvellement de
   l'eau » et « abaisser la consigne » étaient comptées comme une contradiction, qui retirait 10 points de confiance.
5. Un inventaire inconnu ne prouve pas une absence : les phrases d'avant sont alors gardées.

## Conséquences

- Les seuils, les verdicts, les variantes et leurs notes sont inchangés, le Golden Master aussi.
- L'indice de confiance remonte là où la contradiction était fausse : 12 à 22 sur Net2.
- Proposer d'ajouter une vanne ou un renforcement reste possible : ce sont des ouvrages à créer, présentés comme tels.
- Un projet déjà calculé garde ses anciennes phrases jusqu'à son prochain calcul.
