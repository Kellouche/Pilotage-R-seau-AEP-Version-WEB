# ADR 0010 — Données terrain : comparaison par défaut, calage de la demande sur choix explicite

- **Décision feuille de route :** refonte de l'écran « Données terrain » (roadmap)
- **Statut :** Acceptée (principes et tolérances validés par le propriétaire le 22/12/2026)
- **Date :** 2026-12-22

## Contexte

L'ancien volet demandait pression **et** débit au même nœud. La moyenne de ces débits servait de débit entrant et
donnait un multiplicateur de demande, borné entre 0,1 et 3 sans avertissement. Ce multiplicateur n'atteignait que les
agents : les séries affichées et les chemins critiques venaient du modèle non calé. Une même page de résultats
mélangeait donc deux réseaux. Sur le projet d'essai, il annulait aussi le facteur des scénarios jour, nuit et pointe.

Dans EPANET, la pression d'un nœud et le débit d'une conduite sont des **résultats**. Des relevés servent à les
comparer au calcul, pas à les imposer
([modèle de réseau](https://usepa.github.io/EPANET2.2/3_network_model.html),
[données de calage](https://usepa.github.io/EPANET2.2/5_projects.html)).

## Décision

1. **Une grandeur par élément** : pression à un nœud (m), débit dans une conduite, débit entrant à une source (l/s).
2. **Un relevé ne modifie jamais le calcul par défaut.** Il est comparé au scénario normal, avec interpolation entre
   deux pas de temps.
3. **Le calage de la demande est un choix explicite.** Il exige un débit relevé à toutes les sources, aux mêmes heures.
   Coefficient = (Σ mesuré − Σ gros consommateurs) / (Σ demande du modèle hors gros consommateurs). Il est refusé, et
   non borné, hors de 0,1 à 3, et refusé si le modèle est en demande dépendante de la pression.
4. **Gros consommateur** : la consommation mesurée remplace la demande du nœud. Ni le calage ni les facteurs de
   scénario ne la modifient.
5. **Un seul modèle par calcul** : profil, calage, facteur de scénario et gros consommateurs sont inscrits dans une copie
   temporaire du `.inp`, utilisée par les agents, les séries et les chemins critiques.
6. **Tolérances affichées** :
   [guide CWMAG 2020](https://cwmagblog.wordpress.com/wp-content/uploads/2020/11/cwmag-best-practice-guide-to-hydraulic-modelling_nov20_v4.pdf),
   sections 5.2 et 5.4. Débits : 85 % des relevés à ± 5 % et 95 % à ± 10 %. Pressions : le guide donne une plage (85 à
   100 % des points, ± 1 à ± 2 m) ; HydroPilot la lit comme 85 % à ± 1 m et 100 % à ± 2 m.
7. **Aucune valeur inventée** : la route qui remplissait les relevés avec des valeurs fixes quand un document n'en
   contenait pas est retirée. L'import lit un tableau CSV ou Excel et refuse les lignes fausses.

## Conséquences

- Les résultats des projets qui avaient des débits enregistrés changent : ils correspondent au modèle non modifié tant
  que le calage n'est pas activé. Le Golden Master `SC2026-Base` est inchangé.
- Les débits saisis autrefois à un nœud sont ignorés et signalés ; l'enregistrement suivant les retire.
- L'aperçu s'exécute dans un processus à part, car la bibliothèque EPANET n'ouvre qu'un réseau par processus.
- **Mode décisionnel** : en plus des quatre données déjà requises, les pressions et les débits relevés doivent être dans
  les tolérances (`concordance_requise` dans `config/rules_minimum_decision.json`). Sinon le mode reste indicatif.
