# ADR 0037 — Sécheresse : sources qui donnent moins d'eau et réponses de l'exploitant

- **Décision feuille de route :** page « Sécheresse », forme et règles acceptées par le propriétaire sur maquette (26/12/2026)
- **Statut :** Acceptée
- **Date :** 2026-12-26

## Contexte

L'ancien scénario « sécheresse » changeait la demande ou la pression de tout le réseau sans dire quelle eau manque ni que faire. L'exploitant
veut savoir qui manque d'eau quand une source en donne moins, et ce que change chacune des réponses possibles. La page doit valoir pour tout
modèle : aucun nom de source ou de conduite, ni aucun cas particulier d'un réseau, n'est écrit dans le code.

## Décision

1. **Sources lues dans le modèle** : celles qui donnent de l'eau un jour normal. Une source qui ne fait qu'en remplir une autre n'est pas
   proposée : son eau serait comptée deux fois. Une source fermée dans le modèle est un point d'arrivée possible du nouvel apport. Un point où le
   modèle fait entrer de l'eau par une demande négative est une source comme les autres.
2. **Manque d'eau** : 10, 20, 30, 40 ou 50 % de moins, paliers de la loi californienne (Water Code, article 10632). Nous n'avons pas trouvé de
   texte algérien équivalent, et la page le dit. L'utilisateur choisit les sources touchées et si les autres peuvent donner davantage.
3. **La source dans EPANET** : un limiteur de débit entre la source et ses départs. Heure après heure, elle donne au plus sa part habituelle moins
   le manque ; ce qu'elle n'a pas donné reste disponible. Abaisser son niveau, première idée, ne dit pas combien d'eau manque : écarté.
4. **Pompes** : un limiteur devant une pompe la fait aspirer sous le vide, ce qui n'existe pas. Dans ce cas, les pompes marchent à leur débit
   ordinaire jusqu'à ce que l'eau de l'heure soit prise, puis s'arrêtent, avec les surpresseurs qu'elles alimentent. La page donne la durée
   d'arrêt. Une aspiration sous le vide qui subsiste, absente d'un jour normal, est signalée « à confirmer ».
5. **Réponses**, calculées ensemble : ne rien faire ; réduire la consommation de tout le réseau de l'eau qui manque ; nouvel apport ; tour d'eau.
6. **Nouvel apport** : un volume par jour, à débit constant, à un point quelconque. Il arrive à la pression habituelle du point, et au moins à la
   pression requise ; si le réseau en prend moins, la page donne le volume pris. Par défaut, il vaut l'eau qui manque.
7. **Tour d'eau** : proposé seulement si au moins deux secteurs, alimentés chacun par une seule conduite, couvrent 95 % des points. Tours de
   6 heures. Sinon, la page dit pourquoi elle ne le propose pas. C'est un dernier recours : la distribution intermittente augmente le risque de
   contamination.
8. **Mesure** : part reçue, c'est-à-dire l'eau livrée à un point divisée par sa demande d'un jour normal, sur une journée. Elle est arrondie vers
   le bas, pour que le plan et les phrases comptent les mêmes points. Demande dépendante de la pression et simulation normale exigée : ADR 0028.

## Conséquences

- Aucun résultat existant ne change ; rien n'est écrit dans le projet ; le Golden Master est inchangé.
- Contrôle : le manque et l'apport, écrits à la main dans un autre fichier EPANET (limiteur et demande négative), donnent la même part à chaque
  point. Sur les réseaux d'essai sans réservoir, l'eau distribuée est égale à l'eau entrée.
- Une seule journée est calculée, à partir des niveaux de réservoirs du modèle : une sécheresse plus longue les viderait davantage.
- Si les réservoirs suffisent pour la journée et qu'aucune source ne donne d'eau, la page le dit et ne calcule rien.
- L'eau stockée chez les abonnés, les fuites et la qualité de l'eau ne sont pas calculées.
