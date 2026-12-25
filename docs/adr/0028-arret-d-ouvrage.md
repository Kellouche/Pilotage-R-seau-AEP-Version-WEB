# ADR 0028 — Arrêt d'ouvrage : comparer le réseau sans et avec l'arrêt

- **Décision feuille de route :** « Arrêter un ouvrage », page à part choisie par le propriétaire
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

L'exploitant veut savoir ce que provoque l'arrêt d'une conduite, d'une pompe, d'une vanne, d'une source ou d'un réservoir : qui manque
d'eau, combien, quand, et quel créneau gêne le moins. Le calcul normal suppose toute la demande servie, même sans pression : avec lui,
une conduite de SC2026-Base semblait toucher 189 points alors qu'elle n'en prive qu'un.

## Décision

1. **Demande dépendante de la pression dans les deux cas**, sans et avec l'arrêt, avec les paramètres de l'ADR 0019. L'écart ne vient que
   de l'arrêt. La simulation normale du projet reste la référence affichée et n'est pas modifiée.
2. **Simulation normale exigée** : scénario normal, profil du modèle ou profil mesuré, sans modification de débit, plus récente que le modèle
   et les données terrain. Sinon l'utilisateur accepte d'en lancer une ; ses limites de pression et de vitesse sont conservées. Le modèle
   calculé est celui de cette simulation (ADR 0010 et 0013).
3. **Seuls les ouvrages choisis sont fermés.** Le modèle ne dit pas quelles vannes isolent une conduite ; le rapport l'écrit. Arrêter une
   source ou un réservoir ferme toutes ses liaisons. Une panne est calculée une fois l'ouvrage isolé, sans l'eau perdue par la fuite.
4. **L'arrêt dure de 1 à 24 heures et peut passer minuit.** Une fin inconnue est calculée sur 24 heures.
5. **Rien ne rouvre l'ouvrage** pendant l'arrêt : commandes, règles et courbes de marche du modèle sont sans effet sur lui. Ensuite, il
   reprend l'état qu'il a au même instant sans l'arrêt. Un débit résiduel arrête le calcul avec un message.
6. **Pompe privée d'eau par l'arrêt** : EPANET peut la laisser bloquée après le retour de l'eau, un débit nul restant une solution numérique
   d'une pompe décrite par sa puissance. Elle est relancée si elle marche au même instant sans l'arrêt.
7. **Réseau à réservoirs** : les 24 heures qui suivent la remise en service sont comptées, car les réservoirs retardent les effets.
8. **Définitions.** Point : jonction qui a une demande. Sans eau : reçoit au plus 1 % de sa demande pendant une heure. Passe sous le seuil :
   au-dessus sans l'arrêt, en dessous avec. Aggravé : déjà dessous, et baisse de plus de 0,1 m. Seuil : pression minimale du projet.
9. **Meilleur créneau** : les 24 heures de début sont calculées ; d'abord le moins de points sans eau, puis le moins d'eau non fournie.
   Au-delà de 10 secondes estimées, seulement si l'utilisateur le demande.
10. **Étude** : chaque ouvrage est arrêté seul, puis classé du plus gênant au moins gênant ; 50 ouvrages au plus.
11. **Rien n'est écrit dans le projet.** Un lecteur et une démonstration peuvent donc comparer.

## Conséquences

- Aucun résultat existant ne change ; le Golden Master est inchangé.
- Contrôle : mêmes volumes et mêmes pressions que des arrêts écrits en commandes horaires dans un fichier EPANET, sur SC2026-Base, Net1, Net3,
  ky3, ky10, ky14 et Micropolis. Seule différence voulue : la relance des pompes du point 6 (ky3, ky10, ky14).
- Quand EPANET ne trouve pas d'équilibre à certaines heures, la page les cite ; un modèle qui demande l'arrêt du calcul dans ce cas est
  poursuivi, avec ce même avertissement.
- Les zones isolées par des vannes, les fuites et la qualité de l'eau ne sont pas calculées.
