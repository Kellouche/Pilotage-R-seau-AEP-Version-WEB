# ADR 0031 — Profil de demande : multiplicateur et courbe, comme dans EPANET

- **Décision feuille de route :** profil de demande de l'atelier (accord du propriétaire sur maquette, 25/12/2026)
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

L'atelier proposait deux listes : des scénarios (normal, jour, nuit, pointe, été, hiver, dans 10 ans) et des profils types (constant,
domestique, industriel, commercial). Leurs facteurs étaient écrits dans HydroPilot : ils ne venaient ni du fichier EPANET ni de mesures.
EPANET ne connaît que trois choses : une demande de base par nœud, une courbe horaire et un multiplicateur de demande pour tout le réseau.

La courbe affichée comme « celle du modèle » n'était lue que dans la courbe par défaut du fichier. Sur SC2026-Base, où la courbe 13 est
donnée nœud par nœud, l'écran montrait une demande plate. Le calcul, lui, était juste.

## Décision

1. Les deux listes sont remplacées par un **profil de demande** : un multiplicateur (supérieur à 0, 10 au plus) et, au besoin, une courbe
   de 24 coefficients (de 0 à 20) appliquée telle quelle à la demande de base, sans la ramener à une moyenne de 1.
2. « Celui du modèle » (multiplicateur 1, courbes du fichier ou profil mesuré) existe toujours et reste le choix par défaut. Tant que la
   courbe n'est pas modifiée, chaque nœud garde la sienne ; une courbe modifiée s'applique à tous les nœuds.
3. L'utilisateur enregistre un profil sous le nom de son choix, le recharge, le met à jour, le renomme ou le supprime. Les profils sont
   propres au projet (`profils_demande.json`). Les valeurs affichées servent au calcul même sans être enregistrées.
4. Ordre des étapes du calcul : courbe choisie, sinon profil mesuré, sinon courbes du modèle ; puis multiplicateur, multiplié par le
   coefficient de calage s'il est activé ; puis gros consommateurs mesurés, jamais multipliés. Le calage et le bilan des relevés se font
   toujours sur la demande ordinaire, jamais sur un profil d'essai.
5. La comparaison porte sur 2 à 4 profils enregistrés, celui du modèle compris. Leurs valeurs sont figées au lancement.
6. Un code (`NORMAL`, `P1`, `PROFIL`) nomme les fichiers et les dossiers ; le nom choisi n'est qu'affiché. Un code ne resert jamais.
7. La page « Arrêt d'ouvrage » part toujours de la demande du modèle : un calcul fait avec un profil ne lui sert pas de référence.
8. La courbe du modèle affichée est la moyenne des courbes de chaque nœud, pondérée par sa demande de base.

## Conséquences

- Les résultats calculés avec les anciens scénarios restent lisibles. Un réglage enregistré avec « Pointe » ou « Domestique » se recharge
  avec les mêmes valeurs : le calcul est le même.
- Demande lue dans le fichier et demande calculée par EPANET : égales à 0,02 m³/h près sur le réseau de test (deux courbes, `[DEMANDS]`,
  multiplicateur du fichier). SC2026-Base : 4 619 m³ par jour, pointe de 228 m³/h à 10 h.
- Le Golden Master est inchangé : sans profil, le calcul suit le même chemin qu'avant.
- « Incendie » et « Sécheresse » ne sont pas des profils de demande : ils auront leur propre page.
