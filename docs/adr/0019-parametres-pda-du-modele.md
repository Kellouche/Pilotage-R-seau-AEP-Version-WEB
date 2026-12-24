# ADR 0019 — Scénario « source seule » : pression minimale et exposant du fichier EPANET

- **Décision feuille de route :** paramètres de la demande dépendante de la pression (roadmap, session de vérification des calculs)
- **Statut :** Acceptée — complète l'[ADR 0009](0009-demande-dependante-pression-scenarios-source-seule.md), décision 2
- **Date :** 2026-12-24

## Contexte

L'ADR 0009 fixe Pmin = 0 m et e = 0,5, valeurs par défaut d'EPANET. Un fichier `.inp` peut pourtant contenir ses propres valeurs
(`MINIMUM PRESSURE`, `PRESSURE EXPONENT`) : elles étaient ignorées. Vérifié aussi dans le moteur installé (2.3.05) : quand Preq ne
dépasse pas Pmin d'au moins 0,1, EPANET renvoie l'erreur 208, transmise comme simple avertissement, et garde la demande imposée. Un
projet au seuil de 0 m affichait donc « demande dépendante de la pression » pour un calcul qui ne l'était pas.

Références officielles : manuel d'EPANET 2.2 (section `[OPTIONS]`, valeurs par défaut 0 ; 0,1 ; 0,5) et boîte à outils OWA-EPANET 2.3
(`EN_setdemandmodel` : Preq supérieur à Pmin d'au moins 0,1).

## Décision

1. Pmin et l'exposant viennent du fichier s'ils y figurent, convertis selon son unité de pression ; sinon, ceux d'EPANET.
2. Preq reste la pression minimale du projet (ADR 0009). Un `REQUIRED PRESSURE` du fichier est déjà proposé comme telle dans l'atelier.
3. Si le Pmin du fichier atteint la pression minimale du projet, 0 m est retenu et l'utilisateur en est averti.
4. Si la pression minimale du projet est inférieure à 0,1 m, Preq vaut 0,1 m, le plus petit écart admis, et c'est écrit.
5. Après réglage, le mode est relu dans le moteur : un refus d'EPANET arrête le scénario au lieu de passer inaperçu.
6. Quand le fichier demande lui-même la demande dépendante de la pression, le bilan le dit avec les valeurs du moteur.

## Conséquences

- Aucun changement pour un fichier sans ces options et un projet au seuil d'au moins 0,1 m : mêmes paramètres qu'avant.
- La galerie indique « (fichier EPANET) » à côté des valeurs qui en viennent.
- Scénario de base, agents, verdict et Golden Master inchangés.
