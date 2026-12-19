# ADR 0009 — Demande dépendante de la pression pour les scénarios « source seule »

- **Décision feuille de route :** session de vérification des calculs (roadmap, backlog « Calcul en demande dépendant de la pression »)
- **Statut :** Acceptée (paramètres validés par le propriétaire le 19/12/2026)
- **Date :** 2026-12-19

## Contexte

L'analyse des chemins critiques simule, pour chaque source, un scénario « source seule » : les conduites qui touchent
les autres sources sont fermées dans une copie temporaire du `.inp`, puis EPANET est relancé
(`scripts/visualize_branches_critiques.py`, `core/profils_critiques.py`). Le calcul utilise le mode par défaut
d'EPANET, **à demande imposée** (DDA) : chaque nœud reçoit toute sa consommation, quelle que soit la pression.

Quand la source restante ne peut pas fournir la demande, ce mode ne réduit pas le débit : il calcule la perte de
charge qu'il faudrait pour le faire passer. Diagnostic du 19/12/2026 sur AKID_LOTFI13, scénario « wNode_7 seule »,
9 h :

| Grandeur | Demande imposée (DDA, actuel) | Demande dépendante de la pression (PDA, essai) |
|---|---|---|
| Débit fourni par wNode_7 | 313,8 m³/h (toute la demande) | 38,0 m³/h (12 % de la demande) |
| Conduite wLink_13 (DN 70, 172 m) | 22,6 m/s ; perte de charge 1 772 m | 2,74 m/s ; perte de charge 26,7 m |
| Pression à BD2203 | −2 162,1 m | −3,0 m (nœud non servi) |
| Jonctions en pression négative | 644 sur 644 | 409 sur 644 |
| Avertissement EPANET | « negative pressures » aux 25 instants | — |

L'essai PDA prend une pression minimale de 0 m, une pression requise de 20 m (seuil du projet) et un exposant de 0,5.

Le même défaut existe sur le projet de référence SC2026-Base (« wNode_4 seule » : pressions négatives aux
25 instants). Les valeurs DDA ne sont pas physiques. Depuis le commit `8128961`, la galerie les remplace par
« demande non satisfaite » sous la pression de vapeur (−10 m). Mais elle ne peut pas dire à l'exploitant ce qu'il
attend : **quel débit la source livre réellement, quel déficit en résulte, et quels quartiers sont servis**.

EPANET 2.2 et suivants proposent un mode **à demande dépendante de la pression** (PDA). Le débit livré à un nœud
dépend de la pression P, selon trois paramètres : la pression minimale Pmin, la pression requise Preq et
l'exposant e.

- Si P ≤ Pmin : aucun débit n'est livré.
- Si P ≥ Preq : la demande est livrée en entier.
- Entre les deux : le débit livré est D × ((P − Pmin) / (Preq − Pmin))^e, D étant la demande du nœud.

L'environnement du projet (epyt, EPANET 2.3.05) dispose de ce mode (`setDemandModel`) ; l'essai ci-dessus l'a utilisé.

## Décision

1. **Périmètre.** Les scénarios où des sources sont volontairement arrêtées passent en PDA : « source seule »
   aujourd'hui, « scénario de secours » demain. Le **scénario de base reste en demande imposée**. Les calculs, les
   agents, le scoring et le Golden Master `SC2026-Base/reference.json` restent inchangés.
2. **Paramètres : ceux d'EPANET, et le seuil du projet là où EPANET n'a pas de norme.** HydroPilot ne fixe
   aucune valeur lui-même.
   - Pmin = 0 m et e = 0,5 : les valeurs par défaut d'EPANET, lues dans le moteur installé (2.3.05). L'exposant
     0,5 est la loi d'un orifice, la référence classique de ce mode de calcul (Wagner et al., 1988).
   - Preq = seuil minimal de pression du projet (`params_used.seuil`). La valeur par défaut d'EPANET (0,1 m) est
     technique et n'est pas une norme : EPANET attend que l'utilisateur fixe la pression de service. La pratique
     reconnue retient la pression de service minimale, et c'est ce que représente le seuil du projet.
   - Sans seuil défini dans le projet, le scénario n'est pas calculé en PDA : la galerie l'indique, sans valeur de repli.

   Effet du choix de Preq (AKID_LOTFI13, « wNode_7 seule », 9 h, Pmin 0 m, e 0,5) :

   | Preq | Débit livré (environ 314 m³/h demandés) | Jonctions servies en entier | Jonctions non servies |
   |---|---|---|---|
   | 0,1 m (valeur par défaut d'EPANET) | 124,5 m³/h, soit 39 % | 219 | 404 sur 644 |
   | 20 m (seuil du projet, retenu) | 38,0 m³/h, soit 12 % | 0 | 409 sur 644 |

   Avec 0,1 m, un nœud à 0,2 m de pression compterait comme servi en entier : le débit livré serait surestimé.
3. **Grandeurs produites par scénario et par instant**, conservées à côté des profils :
   - débit demandé, débit livré, déficit (m³/h et %) ;
   - nombre de jonctions servies en entier, en partie, et pas du tout ;
   - avertissements EPANET.
4. **Lecture des pressions en PDA.** Une pression ≤ Pmin signifie « nœud non servi », pas une pression à
   afficher. Les profils et les cartes reprennent la règle actuelle « demande non satisfaite » pour ces nœuds. Les
   autres pressions sont tracées.
5. **Affichage.** Le panneau de lecture de la galerie donne en tête le débit livré et le déficit. Les chemins
   critiques restent tracés pour les nœuds servis.
6. **Traçabilité.** Le mode de demande et ses paramètres sont écrits dans le bilan du scénario et dans le rapport.

## Alternatives écartées

- **Garder la demande imposée et seulement signaler** (état actuel, commit `8128961`). C'est honnête mais
  insuffisant : l'exploitant ne sait ni ce qui est livré ni où.
- **Passer tout le calcul en PDA, scénario de base compris.** Cela changerait les pressions, les verdicts des
  agents et le Golden Master pour tous les projets. Ce serait un changement physique de grande portée, à décider
  séparément s'il se justifie un jour.
- **Plafonner les pressions affichées ou réduire la demande à la main.** Ce serait une valeur inventée, contraire
  à la règle « chiffres mesurés uniquement ».
- **Preq fixé par HydroPilot** (par exemple 20 m pour tous) : contraire à la règle « aucun seuil par défaut ». Le
  seuil appartient au projet.

## Critères de succès

- Sur AKID_LOTFI13, « wNode_7 seule » affiche un débit livré et un déficit en m³/h, et aucune pression sous −10 m
  n'apparaît comme une valeur.
- Le Golden Master `SC2026-Base` reste PASS sans nouvelle référence, puisque le scénario de base est inchangé.
- Un test vérifie, sur un petit réseau à deux sources, que le débit livré en PDA est inférieur ou égal à la demande
  et que le déficit est égal à la demande moins le débit livré.
- Les paramètres PDA utilisés apparaissent dans le bilan et dans le rapport.

## Conséquences

- Les scénarios « source seule » deviennent exploitables pour la décision : capacité réelle d'une source et
  quartiers à secourir. Ils servent de base au « scénario de secours » du backlog.
- Les profils PDA et les profils actuels ne sont plus comparables. Les anciens calculs gardent leur affichage
  « demande non satisfaite » jusqu'à une nouvelle simulation.
- Les chemins critiques du scénario « source seule » peuvent changer, puisque les pressions changent. Les deux
  analyses de chemins critiques restent à unifier (backlog, autre décision).
- Durée de calcul : un essai PDA par source, du même ordre que le calcul actuel (à mesurer pendant la mise en œuvre).
