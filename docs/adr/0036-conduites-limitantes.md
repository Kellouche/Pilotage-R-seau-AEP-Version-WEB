# ADR 0036 — Agrandir les conduites limitantes : une variante dont chaque travail est essayé dans EPANET

- **Décision feuille de route :** accord du propriétaire pour que l'agent hydraulicien propose la conduite limitante (26/12/2026)
- **Statut :** Acceptée
- **Date :** 2026-12-26

## Contexte

Les variantes appliquaient un facteur fixe (1,25 ou 1,45) à 3, 8 ou 15 conduites, presque toujours avec une réduction de la demande de tout
le réseau. Sur SC2026-Base, la variante retenue réduisait la demande alors qu'agrandir une seule conduite, déjà désignée par les chemins
critiques, suffit.

## Décision

1. **Une variante de plus**, « Agrandissement des conduites limitantes », ajoutée aux autres dès qu'un point passe sous la pression minimale.
   Elle ne touche ni à la demande, ni aux pompes, ni à la rugosité, ni aux réservoirs.
2. **Recherche par essais** : à chaque étape, les 6 conduites où se perd le plus de pression en amont des points en déficit sont essayées avec
   les 3 diamètres nominaux suivants (série DN d'ISO 6708). L'agrandissement retenu est le plus petit (longueur × DN) qui supprime tout
   déficit, sinon le plus petit qui donne 90 % du meilleur gain. Le gain est la baisse du manque moyen de pression ; une pression négative
   compte comme zéro.
3. **Arrêt** : plus aucun point en déficit, 8 conduites, ou un gain de moins de 2 % sans point de moins en déficit.
4. **Jamais de surpression en plus** : un agrandissement qui augmente le nombre de points au-delà de la pression maximale est écarté.
5. **Effet annoncé** : le modèle est enregistré, relu et calculé après chaque travail, comme il sera livré. Un réseau dont les pompes ou les
   clapets hésitent entre deux états peut répondre autrement aux essais en mémoire ; si l'effet ne s'y retrouve pas, rien n'est proposé.
6. **Choix de la variante** : score inchangé. L'avis de l'agent (nombre de conduites, longueur, points avant et après) figure dans la page de
   résultats même quand une autre variante est retenue.
7. **Grand modèle** : la recherche s'arrête quand points × instants × calculs dépasse 5 millions, et l'avis le dit.

## Conséquences

- L'état actuel, les verdicts et les confiances ne changent pas. Dans le Golden Master, seuls le nombre de variantes (1 → 2) et la variante
  retenue changent, inscrits comme évolution datée.
- Un calcul dure quelques secondes de plus quand le réseau manque de pression (SC2026-Base : 2 s ; AKID_LOTFI13-Base : 9 s).
- Aucun prix n'est donné : le produit longueur × DN ne sert qu'à départager deux diamètres.
- Une conduite du modèle est un tronçon : un même chantier peut en compter plusieurs à la suite.
- Les projets déjà calculés gardent leur variante jusqu'au prochain calcul.
