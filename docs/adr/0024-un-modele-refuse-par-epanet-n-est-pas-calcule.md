# ADR 0024 — Un modèle refusé par EPANET n'est ni importé ni calculé

- **Décision feuille de route :** import des modèles et ouverture d'un réseau
- **Statut :** Acceptée (application de la règle du propriétaire : EPANET fait autorité)
- **Date :** 2026-12-25

## Contexte

EPyT rouvre un modèle fautif en mode tolérant : les lignes refusées sont sautées ou reçoivent une valeur par défaut.
Le logiciel calculait donc un autre réseau que celui du fichier, sans le dire. Mesuré sur un réseau de deux conduites :

| Défaut du fichier | Ce qui était calculé |
|---|---|
| Nœud J2 absent | Conduite retirée ; J1 à 41,4 m au lieu de 24,5 m |
| Diamètre négatif | Diamètre de 10 mm ; J2 à −129 686 m |
| Longueur illisible | Longueur de 330 m et diamètre de 10 mm |

À l'inverse, un modèle valide était refusé si ses accents étaient écrits par l'EPANET classique de Windows.

## Décision

1. EPANET lit le fichier à l'import. S'il le refuse, rien n'est créé et l'utilisateur voit les lignes en cause, cinq au plus.
2. Le même contrôle précède chaque ouverture : un projet déjà importé avec un modèle fautif n'est plus calculé.
3. Une section inconnue d'EPANET (`[VSD_PUMPS]`) n'est pas un refus. Un titre presque juste (`[PIPE]`) en est un, car tout son
   contenu serait perdu.
4. À l'import, le fichier est réécrit en UTF-8 et ses titres de section en majuscules. Aucune valeur n'est modifiée et un fichier déjà
   propre reste identique à l'octet près.
5. Le logiciel ne corrige pas le modèle à la place de l'utilisateur.

## Conséquences

- Le contrôle a duré moins d'une demi-seconde sur chacun des 139 modèles essayés ; il n'est fait qu'une fois par modèle et par processus.
- Tous les modèles du propriétaire sont acceptés ; seul l'exemple volontairement cassé `Net1broken.inp` est refusé.
- Les résultats des modèles valides et le Golden Master sont inchangés.
