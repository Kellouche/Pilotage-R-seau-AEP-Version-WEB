# ADR 0014 — Deux limites de pression : le service et la pression nominale des conduites

- **Décision feuille de route :** pressions élevées (roadmap, session de vérification des calculs)
- **Statut :** Acceptée
- **Date :** 2026-12-24

## Contexte

L'application comparait tous les nœuds à une seule limite, la pression maximale de service (70 m par défaut). Sur ky9
(24 h), elle affichait 272 m et 709 nœuds en surpression, comme si le réseau était aberrant. Mesuré avec EPANET :

- 107,5 m au plus chez les abonnés, dont 602 nœuds sur 1 030 au-dessus de 70 m (réseau en relief) ;
- jusqu'à 200,4 m aux sorties de pompe et à l'amont des vannes, sans abonné ;
- 272 m à J-74, dont l'altitude vaut 0 dans le fichier : valeur fausse.

La pression nominale (PN) des conduites n'existe pas dans le format EPANET.

## Décision

1. **Deux limites séparées** : la pression maximale de service protège l'abonné ; la PN protège le tuyau
   (1 bar = 10,197 m, donc PN10 ≈ 102 m et PN16 ≈ 163 m). L'une ne remplace jamais l'autre.
2. **PN saisie par l'utilisateur**, facultative (PN6, 10, 16, 20, 25), la plus faible si les classes diffèrent. Sans PN,
   l'application écrit « non vérifié », sans supposer de valeur.
3. **Limite de service jamais modifiée à la place de l'utilisateur.** À partir de 10 % de nœuds desservis au-dessus, un
   avertissement l'invite à la revoir, ou à réduire la pression.
4. **Nœuds desservis** : ceux qui ont une demande pendant le calcul. Les autres points sont comptés à part.
5. **Altitude douteuse** : jonction à 0 m quand 95 % des autres dépassent 20 m. Sa pression n'est comparée à aucune limite.
6. **Une seule rédaction** (`core/limites_pression.py`), reprise par l'atelier, les résultats, la note, la galerie et les
   rapports texte.

## Conséquences

- Les calculs, les agents, le verdict et le Golden Master sont inchangés : ces contrôles s'ajoutent au calcul.
- Les agents comptent toujours tous les nœuds au-dessus de la limite de service, abonnés ou non.
- Une conduite est jugée sur la pression de ses extrémités, hors coups de bélier, avec une seule PN pour tout le réseau.
- Un calcul antérieur n'a pas ces informations : il faut le relancer.
