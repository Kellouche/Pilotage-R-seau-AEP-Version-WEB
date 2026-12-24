# ADR 0015 — Lecture automatique des graphes horaires

- **Décision feuille de route :** interprétation des courbes (roadmap, session de vérification des calculs)
- **Statut :** Acceptée
- **Date :** 2026-12-24

## Contexte

Les graphes montraient une courbe et le seuil du projet, sans explication. Sur ky9, l'entrée de la pompe 13 était comparée au
seuil minimal des abonnés : toute la courbe était rouge et le vrai défaut (pression négative de 1 h 15 à 9 h 45) ne ressortait pas.
Le propriétaire demande que toute anomalie détectée soit signalée, par exemple un seuil qui ne s'applique pas.

## Décision

1. **Règles fixes, aucun nouveau calcul** : `static/js/hp-lecture.js` lit les séries déjà produites par EPANET. Les résultats et la
   note emploient les mêmes règles et les mêmes textes ; un calcul antérieur en profite sans être relancé.
2. **Repère selon le rôle du point.** Un nœud qui dessert des abonnés est jugé à la plage du projet. Une entrée ou une sortie de
   pompe, l'amont ou l'aval d'une vanne et un nœud de passage sont jugés à une pression positive, et à la PN si elle est connue. Le
   seuil non applicable est annoncé.
3. **Anomalies d'une pression** : négative ; sous −10 m (impossible) ; hors plage chez l'abonné ; PN dépassée ; altitude douteuse ;
   changement brusque ; variations répétées ; fin de journée différente du début.
4. **Anomalies d'une vitesse** : trop élevée ; trop lente ; nulle dans une conduite ouverte ; conduite fermée (seuil non
   applicable) ; plus de 5 m/s (diamètre à vérifier).
5. **Anomalies du réseau**, en tête des résultats et de la note : pressions négatives, seuils non applicables, au moins 10 % des
   abonnés sous le seuil minimal, vitesses inhabituelles, conduites fermées, consommation constante.
6. **Changement brusque** : au moins 5 m (0,3 m/s), 15 % de l'amplitude et quatre fois la variation habituelle. Il est rapproché
   des démarrages, des arrêts et des niveaux relevés à la même heure : « au même moment », jamais « à cause de ».

## Conséquences

- Calculs, agents, verdict, compteurs et Golden Master inchangés. Les compteurs et le plan comptent encore les points sans abonné
  au seuil des abonnés ; un avertissement le précise.
- Un calcul antérieur à l'ADR 0014 emploie les demandes du modèle, et ne signale pas les altitudes douteuses.
- Les seuils des règles sont des repères de lecture, pas des critères normatifs.
