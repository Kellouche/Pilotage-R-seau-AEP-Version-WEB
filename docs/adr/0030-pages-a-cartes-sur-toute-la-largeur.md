# ADR 0030 — Pages à cartes sur toute la largeur de l'écran

- **Décision feuille de route :** utiliser toute la largeur de l'écran pour les cartes et les graphes (demande du propriétaire)
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

Les pages étaient plafonnées à 1 440 px (1 180 px pour « Résultats »). Sur « Arrêt d'ouvrage », le formulaire gardait 320 px à gauche
après le calcul. Les petits graphes de « Résultats » étaient des dessins de taille fixe réduits à leur place : à 1 366 px de large, leurs
textes tombaient à 6 px environ.

## Décision

1. « Arrêt d'ouvrage », « Résultats » et « Qualité du modèle » n'ont plus de largeur maximale. Les phrases gardent une ligne de 72 caractères.
2. « Arrêt d'ouvrage » : après un calcul, le formulaire se range. L'en-tête rappelle l'arrêt ; « Modifier l'arrêt » rouvre les choix. Ils
   restent ouverts tant que les résultats affichés ne leur correspondent plus.
3. « Résultats » : sous 1 600 px, le nom de l'étape (constat, preuve, détail) passe au-dessus de son contenu.
4. Un graphe est tracé à la largeur de sa place et retracé quand elle change (`HPAnalyse.ajuster`). Ses textes gardent leur taille.
5. Une carte de « Résultats » ou d'« Arrêt d'ouvrage » ne dépasse jamais la hauteur de l'écran.

## Conséquences

| Largeur d'une carte | Avant, 1 366 px | Après, 1 366 px | Avant, 1 920 px | Après, 1 920 px |
|---|---|---|---|---|
| Arrêt d'ouvrage (deux cartes côte à côte) | 421 | 591 | 497 | 868 |
| Résultats, plan des pressions | 450 | 577 | 532 | 842 |
| Qualité du modèle | 733 | 790 | 826 | 1 329 |

Mesures du 25/12/2026 sur SC2026-Base, menu réduit. Toute nouvelle page à cartes suit ces règles ; les pages de texte et de formulaires
gardent leur largeur maximale.
