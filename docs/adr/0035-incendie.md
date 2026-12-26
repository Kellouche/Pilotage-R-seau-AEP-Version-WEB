# ADR 0035 — Incendie : débit disponible à des poteaux choisis et effet sur le réseau

- **Décision feuille de route :** page « Incendie », valeurs et choix des poteaux donnés par le propriétaire (26/12/2026)
- **Statut :** Acceptée
- **Date :** 2026-12-26

## Contexte

L'ancien scénario « incendie » multipliait la demande de tout le réseau : il ne disait ni quel poteau est défendu, ni ce qu'un incendie
coûte aux abonnés. L'exploitant a besoin du débit qu'un poteau peut donner, à une pression et pendant une durée données.

## Décision

1. **Valeurs de départ** : 60 m³/h pendant 2 heures en gardant 1 bar (10 m). Elles sont modifiables et la page renvoie à la protection civile :
   ce n'est pas une règle nationale.
2. **Poteaux choisis un par un**, sur le plan ou par leur nom, 30 au plus. Le modèle ne les connaît pas. Le navigateur retient le choix ; rien
   n'est écrit dans le projet, si bien qu'un lecteur et une démonstration peuvent vérifier.
3. **Un seul incendie à la fois**, placé à l'heure où le réseau consomme le plus. Plusieurs poteaux choisis sont vérifiés l'un après l'autre,
   chacun dans son propre calcul ; leurs débits ne s'ajoutent jamais. L'heure d'un incendie est imprévisible : la page ne la demande pas
   (décision du propriétaire, 26/12/2026) ; le rapport cite cette hypothèse. EPANET ne prescrit ni l'heure ni le nombre d'incendies ; sa
   méthode (altitude augmentée de la pression à garder) est celle du point 4. Les règles consultées ajoutent l'incendie à la journée de
   plus forte consommation (État de Washington, WAC 246-290-230) : l'heure de pointe de la journée simulée est plus sévère que sa moyenne.
   **Un seul poteau par incendie** (décision du propriétaire, 26/12/2026) : la réserve d'incendie des réservoirs, 120 m³, est celle d'un
   poteau de 60 m³/h pendant 2 heures. L'usage de deux poteaux pour un même incendie, admis par certains règlements, n'est pas vérifié.
4. **Le poteau dans EPANET** : un limiteur de débit, puis un clapet vers un niveau fixe, « altitude du point + pression à garder ». Le point
   donne le débit demandé si sa pression le permet, sinon ce qu'il peut donner à cette pression, jamais davantage. Il n'est ouvert que
   pendant l'incendie : les réservoirs et les pompes réagissent comme ils le feraient.
5. **Débit disponible** : mesuré à chaque heure du jour, réservoirs à leur niveau normal, sans limiteur. La même mesure à tous les points donne la
   carte ; elle est laissée de côté si elle demande plus de 30 secondes ou si le réseau a plus de 3 000 points, et la page le dit.
6. **Verdict** : un poteau suffit si l'incendie simulé reçoit le débit demandé à chaque pas de calcul. Le débit mesuré à l'heure ne suffit pas à
   conclure : un réservoir peut se vider avant la fin.
7. **Effet sur les abonnés** : mêmes définitions, même demande dépendante de la pression, même simulation normale exigée et même décompte que
   l'ADR 0028 (le total comprend le cas normal). Il porte sur les autres points, et seulement sur la durée de l'incendie : au-delà, un modèle qui
   se vide de lui-même fausserait les chiffres.
8. **Affichage** : un débit est arrondi vers le bas, et au-delà de 500 m³/h la page écrit « plus de 500 m³/h », car le poteau limite alors le
   débit avant le réseau.

## Conséquences

- Aucun résultat existant ne change ; le Golden Master est inchangé.
- Contrôle : le débit trouvé, pris par une demande ordinaire dans un autre calcul EPANET, laisse la pression demandée à moins de 1 cm près sur
  SC2026-Base, AKID_LOTFI13, ky3 et Net3.
- Les pertes du branchement et du poteau, les fuites et la remise en charge après l'incendie ne sont pas calculées.
