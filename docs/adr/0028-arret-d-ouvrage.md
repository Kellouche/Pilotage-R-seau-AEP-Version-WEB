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
8. **Définitions.** Point : jonction qui a une demande. Sans eau : reçoit au plus 1 % de sa demande pendant une heure. Mal desservi : sous
   le seuil ou sans eau pendant au moins une heure de la période. Passe sous le seuil : bien desservi sans l'arrêt, sous le seuil avec. Aggravé :
   déjà mal desservi sans l'arrêt, qui passe sous le seuil à d'autres heures ou baisse encore de plus de 0,1 m. Seuil : pression minimale du
   projet. (Modifié le 25/12/2026 : « passe » comptait des points déjà mal desservis à d'autres heures ; 135 sur 188 pour GD379.)
9. **Meilleur créneau** : les 24 heures de début sont calculées ; d'abord le moins de points sans eau, puis le moins d'eau non fournie.
   Au-delà de 10 secondes estimées, seulement si l'utilisateur le demande.
10. **Étude** : chaque ouvrage est arrêté seul, puis classé du plus gênant au moins gênant ; 50 ouvrages au plus.
11. **Rien n'est écrit dans le projet.** Un lecteur et une démonstration peuvent donc comparer.

12. **Instant sans équilibre** (ajout du 25/12/2026). Des pompes décrites par leur seule puissance font osciller EPANET quand l'eau manque ; il
    rend alors des pressions sans rapport avec le réseau (−6 655 933 m sur ky9). L'instant est recalculé avec 200 essais et un
    amortissement de 0,1, puis de 10. S'il reste sans équilibre, il n'est pas compté ; si toute l'heure l'est, ses valeurs sont gardées et la
    page le dit. Le calcul en demande imposée, qui doit rester celui de la simulation normale, n'est pas repris.
13. **Pression bornée à 0 m** : en dessous, le point ne reçoit plus d'eau et la valeur d'EPANET ne décrit plus rien.
14. **Recherche du créneau par lots** (ajout du 25/12/2026) : la page demande les heures de début par lots d'environ 40 secondes, montre
    l'avancement et peut s'arrêter puis reprendre. Une seule demande dépassait le délai du serveur : sur ky9, les 24 créneaux prennent environ
    5 minutes. Le calcul n'est pas simplifié pour aller plus vite : chaque créneau donne les chiffres qu'aurait sa propre comparaison.
15. **Un seul décompte** : par défaut les cartes couvrent toute la période. Celle de gauche montre le pire état sans l'arrêt, celle de droite ce
    que l'arrêt change ; le total affiché suit le point 20. Une heure précise reste au choix.
16. **Couleurs des cartes** (accord du propriétaire, 25/12/2026). La seconde carte garde les couleurs de la première, gris, orange et rouge,
    partout où l'arrêt ne dégrade rien. Deux couleurs nouvelles montrent son effet : violet, moins bien desservi (passe sous le seuil ou aggravé) ;
    noir, sans eau. La légende sépare les points touchés des autres et donne leur nombre ; le total est celui des points du
    réseau. (Remplace le même jour cinq couleurs où l'orange n'avait pas le même sens sur les deux cartes.)
17. **Pompe calée** (ajout du 25/12/2026, complète le point 6). Une pompe peut aussi rester « ouverte » avec un débit nul, ou être retenue par un
    clapet anti-retour que rien ne rouvre. Est relancée toute pompe bloquée, ou qui débite moins de 5 % de son débit au même instant sans
    l'arrêt ; contrôle à la remise en service, puis toutes les heures. Pour la relancer, son débit normal est pris à l'aspiration et rendu au
    refoulement le temps d'un équilibre dont rien n'est gardé ; elle repart ensuite seule. Sur ky9, arrêt de la source R-1 pendant 6 heures à
    partir de 2 h : 15,5 m³ non fournis au lieu de 120,7, la pompe restée calée après la remise en service expliquant l'écart.
18. **Réservoir plein ou vide** : l'état d'une liaison près d'un réservoir est jugé sur son niveau à cet instant, et non sur le niveau initial.
19. **Modèle qui se vide seul** : si, sans aucun arrêt, le manque d'eau du lendemain dépasse 1 % de la demande et le double du premier jour, la
    page le dit : les effets comptés après la remise en service et le meilleur créneau en dépendent.
20. **Le total avec l'arrêt comprend le cas normal** (demande du propriétaire, 25/12/2026). La carte, le verdict, le tableau et le rapport
    donnent d'abord les points mal desservis : ceux du cas normal, plus ceux que l'arrêt ajoute. Le détail vient ensuite : ajoutés, puis
    aggravés. Ce total égale la somme des points colorés de la seconde carte et n'est jamais inférieur au cas normal. Un point qui remonte
    au-dessus du seuil pendant l'arrêt reste compté, et la page le dit. (Remplace « 461 points touchés » en face de « 600 mal desservis ».)
21. **Choix sur le plan** (demande du propriétaire, 26/12/2026). Les cinq listes d'ouvrages disparaissent. On clique sur le plan, ou l'on cherche un
    ouvrage par son nom ou son genre au-dessus de lui ; l'ouvrage trouvé est ajouté à l'arrêt et montré. Sans coordonnées dans le modèle, la
    recherche reste dans le formulaire.
22. **Chaque carte décrit son cas** (demande du propriétaire, 26/12/2026). L'infobulle de gauche donne l'état du point sans l'arrêt ; celle de
    droite, ce que l'arrêt lui fait, avec les mots de la légende. La liste « Période affichée » nomme les heures de l'arrêt et donne l'eau non
    fournie à chaque heure. (Remplace « Toute la période » et « il manque le plus d'eau », vrai dans le créneau mais lu comme un défaut du créneau.)

## Conséquences

- Aucun résultat existant ne change ; le Golden Master est inchangé.
- Contrôle : mêmes volumes et mêmes pressions que des arrêts écrits en commandes horaires dans un fichier EPANET, sur SC2026-Base, Net1, Net3,
  ky3, ky10, ky14 et Micropolis. Seule différence voulue : la relance des pompes du point 6 (ky3, ky10, ky14).
- Sur 39 réseaux d'essai calculés sur 48 heures, la reprise du point 12 trouve un équilibre à chaque instant.
  Un modèle qui demande l'arrêt du calcul sans équilibre est poursuivi.
- Les zones isolées par des vannes, les fuites et la qualité de l'eau ne sont pas calculées.
