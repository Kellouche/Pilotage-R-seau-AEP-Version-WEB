# ADR 0032 — Profils de demande de référence, repris de sources publiées

- **Décision feuille de route :** profils de référence pour un modèle sans courbe horaire (demande du propriétaire, 25/12/2026)
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

Un fichier EPANET peut ne contenir aucune courbe : la demande est alors la même à toute heure. C'est le cas de onze des modèles
d'exemple. Le calcul est juste, mais l'heure de pointe n'y est pas représentée. L'ADR 0031 a retiré les profils types sans source ; il ne
restait que la saisie des 24 coefficients. « Données terrain » proposait encore un profil résidentiel tiré d'un support de formation,
sans le dire à l'écran, et l'enregistrait comme une mesure.

## Sources retenues

1. **Biskra, usage domestique.** R. Masmoudi, A. Kettab et B. Brémond, « Évaluation des paramètres de fonctionnement et de performance des
   systèmes de distribution d'eau potable en Algérie. Cas de la région de Biskra », tableau 4 et figure 4 (142 abonnés, eau en continu) :
   <https://iwra.org/proceedings/congress/resource/abs354_article.pdf>. Le document ne porte pas le nom du congrès ; il est publié dans les
   actes de l'IWRA avec ceux de Montpellier (septembre 2008).
   0-7 h : 0,40 ; 7-10 h : 1,40 ; 10-13 h : 2,10 ; 13-20 h : 1,30 ; 20-24 h : 0,40.
2. **Ville de 10 000 à 50 000 habitants.** S. Guergazi, « Les réservoirs », cours d'alimentation en eau potable, Université de Biskra,
   2024-2025, tableau 1. Mêmes valeurs dans M. Benariba, mémoire d'ingénieur, Université de Tlemcen, 2013, tableau 12. Aucun des deux ne
   cite l'origine de la table : le profil est donc présenté comme une valeur de dimensionnement, pas comme une mesure.

Écartés : articles italiens (Pouilles, Naples), qui ne publient leurs courbes qu'en graphique, et un article mexicain dont le texte n'a pas
pu être lu.

## Décision

1. Les deux profils figurent dans la liste « Profil de demande », sous « Profils de référence », avec leur description et un lien vers la
   source. Les coefficients sont repris sans retouche ; leur moyenne vaut 1, le volume journalier du modèle ne change pas.
2. Ils ne sont jamais appliqués d'office. On peut les comparer sans rien enregistrer. Modifiés, ils perdent la mention et s'enregistrent
   sous un autre nom.
3. Les résultats et la note citent la source complète tant que la courbe est, à l'identique, celle qui est publiée.
4. Une courbe publiée n'est pas une donnée terrain : le profil résidentiel quitte « Données terrain », et le contrôle des données lit le
   modèle d'origine, pas la copie de calcul où la courbe choisie est écrite.
5. Si la demande est constante, l'atelier le dit. Si le fichier ne prévoit qu'un seul instant et que la demande choisie varie, 24 h sont
   proposées : à un seul instant, EPANET ne calculerait que la demande de 0 h.
6. Tout ajout exige d'avoir lu les valeurs dans le document cité.

## Conséquences

- Sur le modèle d'exemple « Extended Hanoi », le profil de Biskra calculé à un seul instant donnait « Vigilance » ; sur 24 h, « Critique ».
- Un profil résidentiel déjà enregistré dans « Données terrain » reste en place, comme profil saisi.
- Le profil de Biskra porte sur des abonnés, sans les pertes : la demande totale d'un réseau qui fuit est plus régulière.
