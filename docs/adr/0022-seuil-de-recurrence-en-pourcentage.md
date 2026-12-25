# ADR 0022 — Le seuil de récurrence est lu en pourcentage du temps

- **Décision feuille de route :** session de vérification des calculs, suite de la correction des variantes
- **Statut :** Acceptée (décision du propriétaire le 25/12/2026, mise à jour du Golden Master comprise)
- **Date :** 2026-12-25

## Contexte

Un nœud est « en défaut persistant » quand il sort de la plage de pression pendant une part du temps au moins égale au seuil de
récurrence. La page envoie ce seuil en pourcentage (30 par défaut). Le diagnostic le comparait à une proportion comprise entre 0 et 1 :
le seuil n'était jamais atteint. Mesuré le 25/12/2026, au seuil de 30 % :

| Projet | Nœuds en sous-pression persistante avant | Après |
|---|---|---|
| AKID_LOTFI13-Copie6c2 | 0 | 327 |
| SC2026-Base_future_pilotage | 0 | 101 |

L'agent Pression répondait donc « OK » sur des réseaux en déficit, et aucun renforcement de conduite n'était proposé. L'erreur est
dans le code d'HydroPilot. EPANET ne reçoit pas ce seuil et ses résultats ne sont pas en cause.

## Décision

1. Le seuil est converti en proportion à un seul endroit, `part_du_temps` dans `core/simulation_pipeline.py`. Une valeur d'au moins 1
   est un pourcentage, comme dans la page ; en dessous, c'est une proportion, comme dans les profils de calcul (0,10 à 0,25).
2. Les cartes et les rapports écrivent le seuil en pourcentage.
3. La photo de référence change sur quatre points de décision, inscrits avec leur ancienne valeur dans `meta.evolutions` :

| Point | Avant | Après |
|---|---|---|
| Statut de l'agent Pression | OK | ALERTE |
| Statut de l'agent Énergie | OK | ALERTE |
| Indice de confiance | 34 | 22 |
| Variante retenue | Variante 1 - Pilotage Hydraulique | Variante 1 - Investissement Hydraulique |

## Conséquences

- Les 4 228 autres points sont identiques, dont toutes les pressions et toutes les vitesses.
- Un projet calculé avant cette date garde ses anciens verdicts jusqu'au prochain calcul. Les résultats enregistrés de `SC2026-Base`
  ne sont pas retouchés : ils sont relus avec les valeurs en vigueur à leur date.
- Le rejeu de la simulation, qui fait partie de la suite de tests, exige les nouvelles valeurs.
