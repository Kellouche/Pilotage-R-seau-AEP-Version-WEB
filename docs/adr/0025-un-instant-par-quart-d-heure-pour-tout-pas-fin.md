# ADR 0025 — Un instant gardé par quart d'heure, quel que soit l'auteur du pas fin

- **Décision feuille de route :** essai du calcul complet sur 38 réseaux de référence
- **Statut :** Acceptée ; complète le point 4 de l'[ADR 0013](0013-pas-de-calcul-affine.md)
- **Date :** 2026-12-25

## Contexte

L'ADR 0013 garde un instant par quart d'heure quand HydroPilot affine le pas. Un modèle dont l'auteur a lui-même choisi un
pas inférieur au quart d'heure gardait, lui, tous ses instants.

Mesuré le 25/12/2026 sur ky15 (659 nœuds, pas d'une minute, 24 h) : 1 448 instants, un fichier de résultats de 248 Mo,
155 s de calcul et une page qui s'affiche en une vingtaine de secondes.

## Décision

Dès que le pas de calcul est inférieur au quart d'heure, un instant par quart d'heure est gardé, que ce pas vienne du modèle,
de l'utilisateur ou de l'affinage automatique. EPANET calcule toujours tous les pas : les valeurs gardées sont les siennes.

## Conséquences

- ky15 : 97 instants, 18 Mo, 33 s.
- Un pic qui dure moins d'un quart d'heure peut ne pas être vu. Sur ky15, au plus 1,2 m d'écart sur la pression maximale d'un
  nœud ; 295 nœuds en surpression au lieu de 300.
- L'affichage du pas indique que les instants sont pris tous les quarts d'heure.
- Un modèle au pas d'un quart d'heure ou plus n'est pas touché : le Golden Master est inchangé, et les projets présents dans
  l'installation locale, tous au pas d'une heure, aussi.
