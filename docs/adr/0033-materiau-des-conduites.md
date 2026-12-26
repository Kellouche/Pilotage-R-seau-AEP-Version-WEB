# ADR 0033 — Matériau des conduites : lu dans le modèle, jamais déduit

- **Décision feuille de route :** répartition du linéaire par vitesse, diamètre et matériau (demande du propriétaire, 26/12/2026)
- **Statut :** Acceptée
- **Date :** 2026-12-26

## Contexte

Le propriétaire demande que la figure « Répartition du linéaire » montre trois répartitions : vitesse, diamètre et matériau. Un fichier
EPANET donne le diamètre et la rugosité de chaque conduite, mais n'a pas de champ « matériau ». Certains modèles le nomment dans la
description de la conduite, par exemple MICROPOLIS (« main;ductile iron »). Une même rugosité convient à plusieurs matériaux, et change
avec l'âge : elle ne permet pas de retrouver le matériau.

## Décision

1. Le matériau est lu dans la description de la conduite, quand elle le nomme en clair : PEHD, PVC, fonte ductile, fonte, acier,
   amiante-ciment, béton, plastique (noms français et anglais).
2. Si au moins la moitié des conduites le nomment, la troisième répartition est par matériau, avec une ligne « Non indiqué » pour le reste.
3. Sinon, elle est par rugosité, avec les valeurs du modèle, et une remarque explique comment ajouter le matériau sous EPANET.
4. Les diamètres suivent les classes de l'ADR 0029, avec les mêmes couleurs que le plan « Arrêt d'ouvrage ».

## Conséquences

- Aucun matériau n'est inventé ; la plupart des modèles d'exemple affichent la rugosité.
- Le matériau sert à l'affichage : aucun calcul ne l'utilise.
