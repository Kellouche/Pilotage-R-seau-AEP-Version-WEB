# ADR 0016 — Une seule règle pour juger une pression

- **Décision feuille de route :** cohérence des pressions affichées (roadmap, session de vérification des calculs)
- **Statut :** Acceptée ; corrige une conséquence des ADR [0014](0014-deux-limites-de-pression.md) et [0015](0015-lecture-automatique-des-graphes.md)
- **Date :** 2026-12-24

## Contexte

L'application annonçait que le seuil des abonnés ne s'applique pas à une entrée de pompe, puis comptait ce point hors plage. Sur ky9,
la page affichait 737 nœuds hors plage alors que les agents en retenaient 609.

Les ADR 0014 et 0015 écrivent que les agents et le verdict comptent tous les nœuds. **C'est inexact** : l'orchestrateur ne leur donne
que les nœuds qui ont une demande (tous, si aucun n'en a). Seul l'affichage se contredisait. Le propriétaire demande que
l'application soit conforme avec elle-même.

## Décision

1. **Le seuil du projet ne juge que les nœuds desservis**, comme le font déjà les agents. Un modèle sans aucune demande garde
   toutes ses jonctions jugées.
2. **Un point sans abonné** est en défaut si sa pression est négative ou si elle dépasse la PN connue. Il est compté à part.
3. **Une conduite fermée** n'est pas comptée comme trop lente.
4. **Même règle partout** : résultats, plans, atelier, note, galerie, figures à 300 DPI, bilan de débit et CSV par jonction. À
   l'écran, elle est écrite une seule fois, dans `static/js/hp-lecture.js`.
5. **Les réservoirs et les bâches** ne sont jamais des nœuds jugés. Un calcul ancien qui ne les liste pas les lit dans son modèle.
6. **Un thème porte le statut du calcul**, couleur et mot ensemble.

## Conséquences

- Calculs, agents, verdict et Golden Master inchangés.
- ky9 : 609 nœuds desservis hors plage sur 1 030, et 31 points sans abonné en défaut, dont 7 en pression négative.
  SC2026-Base : 349 sur 350.
- Le CSV des pressions par jonction ne contient plus les réservoirs ; deux statuts s'ajoutent, `SANS_ABONNE` et `PRESSION_NEGATIVE`.
- Les images et les CSV déjà produits gardent l'ancien décompte jusqu'à ce qu'ils soient refaits.
