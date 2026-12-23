# ADR 0011 — Modifier le débit : la demande change dans le modèle, EPANET calcule tout

- **Décision feuille de route :** ajout de consommation (roadmap, retour du propriétaire du 23/12/2026)
- **Statut :** Acceptée (condition du propriétaire, 23/12/2026 : aucun calcul hydraulique hors du moteur EPANET)
- **Date :** 2026-12-23

## Contexte

Un débit saisi dans les données terrain **remplace** une valeur ou sert de comparaison (ADR 0010). Il ne s'ajoute pas à
la demande du modèle. Il manquait un réglage pour ajouter ou retirer un débit, sur tout le réseau ou à un nœud.

EPANET le prévoit : un nœud peut porter plusieurs demandes dans la section `[DEMANDS]`, chacune avec son motif horaire,
et le moteur les additionne. Dès qu'un nœud y figure, sa demande de `[JUNCTIONS]` est ignorée.

## Décision

1. **Réglage de l'atelier**, séparé des relevés : tout le réseau ou un nœud, débit moyen en l/s, ajouté ou retiré. Il vaut
   pour un seul calcul et n'est pas enregistré avec le projet.
2. **Un nœud** : une demande de plus est inscrite dans `[DEMANDS]`, après report de la demande de `[JUNCTIONS]` si besoin.
   Elle suit le motif horaire du nœud, sinon celui du modèle, sinon elle est constante.
3. **Tout le réseau** : les demandes sont multipliées par (M + X) / M, où M est la demande moyenne calculée par EPANET.
   Chaque nœud garde sa part et son profil. Les gros consommateurs mesurés (ADR 0010) ne changent pas.
4. **Appliqué en dernier**, après profil, calage, facteur de scénario, gros consommateurs et durée : 2 l/s demandés font
   2 l/s ajoutés, quel que soit le scénario.
5. **Aucune formule hydraulique dans l'application.** Elle écrit la demande dans une copie temporaire du `.inp`, convertit
   les unités et calcule des moyennes. Pressions, vitesses et débits des sources, avant et après, viennent de deux
   calculs EPANET.
6. **Refus expliqués** : retirer plus que la consommation moyenne ; modifier une source ; modifier tout le réseau quand le
   modèle est en demande dépendante de la pression (passer alors nœud par nœud).

## Conséquences

- L'aperçu de l'atelier et le calcul complet utilisent le même code : mêmes chiffres.
- Un calcul avec modification lance deux simulations EPANET de plus.
- Les résultats et la note rappellent la modification : une sortie ne peut pas être prise pour l'état actuel du réseau.
