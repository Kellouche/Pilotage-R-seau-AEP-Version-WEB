# ADR 0017 — L'analyse « une source seule » se fait à la demande

- **Décision feuille de route :** durée d'une simulation (roadmap, session de vérification des calculs)
- **Statut :** Acceptée ; précise l'ADR [0009](0009-demande-dependante-pression-scenarios-source-seule.md), dont la méthode est inchangée
- **Date :** 2026-12-24

## Contexte

Chaque simulation relançait EPANET une fois par source, les autres fermées, et dessinait les cartes correspondantes. Sur ky9
(4 sources, 24 h au pas de 1 min), cela prenait plus de la moitié du calcul. Ni le verdict, ni les agents, ni les indicateurs
n'utilisent ces sorties : elles n'alimentent que la galerie. Le propriétaire refuse qu'une simulation normale soit allongée par
des calculs qu'il n'a pas demandés.

## Décision

1. Une simulation n'analyse que le réseau tel qu'il fonctionne, toutes sources en service.
2. L'option « Analyser aussi chaque source seule » (`sources_seules`, décochée) ajoute les calculs et les cartes par source.
   Elle vaut aussi pour la comparaison des quatre scénarios.
3. Sans l'option, les sorties « source seule » d'un calcul antérieur sont retirées : elles ne correspondent plus au calcul affiché.
4. Un processus de calcul reprend la base SQLite sur laquelle le serveur s'est replié, au lieu d'attendre PostgreSQL à son tour.

## Conséquences

- ky9, 24 h, poste de développement au repos : 90 s → 37 s pour le calcul, 41 s du clic au résultat ; 331 650 valeurs comparées, identiques.
- Calculs, agents, verdict et Golden Master inchangés.
- La galerie ne montre les cartes par source que si l'option était cochée.
