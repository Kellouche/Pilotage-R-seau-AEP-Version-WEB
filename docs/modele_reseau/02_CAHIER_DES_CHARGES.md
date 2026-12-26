# Module « Modèle du réseau » — cahier des charges

- **Statut :** proposition, à relire par le propriétaire
- **Date :** 2026-12-26
- **Objet :** ce que le module doit faire, et comment on vérifiera qu'il le fait. Le pourquoi est dans la [fiche](01_FICHE.md),
  l'ordre des travaux dans la [feuille de route](03_FEUILLE_DE_ROUTE.md).

Chaque exigence porte un numéro, repris dans la feuille de route : **F** pour la fenêtre, **M** pour la mise à jour
des objets, **E** pour le respect d'EPANET, **V** pour l'effet et les versions, **O** pour l'option commerciale, **A** pour
l'autonomie du module, **Q** pour la qualité.

## 1. Périmètre

**Première version :** consulter tout le modèle, modifier ses valeurs et mettre à jour ses objets : ajouter, supprimer, renommer,
déplacer, relier autrement.

**Plus tard, si le besoin se confirme :** modifier plusieurs objets à la fois, couper une conduite en deux, tracer les coudes d'une
conduite sur le plan.

**Exclus :** changer les unités du modèle, ce que fait déjà la page « Qualité du modèle » ; importer d'autres formats que `.inp`.

## 2. La fenêtre

| N° | Exigence |
|---|---|
| F1 | La liste de gauche reprend les données d'EPANET : points, sources, réservoirs, conduites, pompes, vannes, profils horaires, courbes, commandes, règles, durées et pas de temps, options de calcul. Chaque ligne donne le nombre d'objets. |
| F2 | Le plan montre tous les objets. Un clic en sélectionne un ; une recherche par nom aussi. Les ouvrages fermés au départ sont en rouge pointillé. |
| F3 | La fiche de l'objet choisi donne ses propriétés, avec l'équivalent métrique si le modèle est en unités américaines. |
| F4 | Un ouvrage qui change d'état pendant le calcul le dit en français (« Démarre après 1 h de calcul »), avec un lien vers la commande, la règle ou le profil en cause. |
| F5 | Profils et courbes se modifient valeur par valeur, avec leur graphique. Commandes et règles se modifient dans leur écriture EPANET. |
| F6 | L'onglet « Fichier .inp » montre le texte complet, en lecture seule, avec chaque ligne changée avant et après. |
| F7 | L'onglet « Changements » liste chaque changement en attente : objet, propriété, avant, après. Le dernier changement s'annule. |
| F8 | Une valeur impossible (texte à la place d'un nombre, diamètre négatif) est signalée dans le champ et n'est pas prise en compte. |
| F9 | Quitter la page avec des changements non enregistrés demande une confirmation. |
| F10 | La fenêtre s'utilise à 1366 × 768 sans défilement de la page, et sur un téléphone de 390 points de large. |

## 3. La mise à jour des objets

Elle vaut pour les points, sources, réservoirs, conduites, pompes, vannes, profils et courbes.

| N° | Exigence |
|---|---|
| M1 | **Ajouter.** Le bouton « Ajouter » vaut pour la liste ouverte. Un point, une source ou un réservoir se place d'un clic sur le plan ; une conduite, une pompe ou une vanne se trace en cliquant ses deux points, ou en tapant leurs noms. Un profil ou une courbe part des valeurs d'un autre. |
| M2 | Aucune valeur n'est inventée : altitude, diamètre, rugosité, consigne et niveaux sont à saisir. La longueur d'une conduite est proposée d'après le plan quand son échelle est connue, et la fiche le dit. Une demande et des pertes singulières nulles sont proposées. |
| M3 | **Supprimer.** Avant de confirmer, la fiche liste tout ce qui partira avec l'objet : ouvrages reliés, demandes, commandes, règles entières. Elle nomme les points qui ne seront plus reliés à rien. |
| M4 | Un profil ou une courbe encore utilisé ne se supprime pas : la fiche dit par quoi. |
| M5 | **Renommer.** Le nouveau nom est repris partout où l'objet est cité, commandes et règles comprises. Un nom déjà pris est refusé. La liste des changements ne montre qu'une ligne. |
| M6 | **Déplacer.** Un point change de place d'un clic sur le plan. La longueur des conduites ne change pas, et la fiche le dit. |
| M7 | **Relier autrement.** Les deux extrémités d'une conduite, d'une pompe ou d'une vanne se changent, ainsi que le type d'une vanne ; sa consigne est alors à saisir de nouveau. |
| M8 | Un modèle incomplet se garde le temps de le finir, mais ne s'enregistre pas. La liste « À corriger » dit ce qu'EPANET refuserait. |
| M9 | Les données du projet qui citent l'objet, mesures et gros consommateurs par exemple, suivent son nouveau nom. Avant une suppression, elles figurent dans la liste de M3. |
| M10 | Chaque opération s'annule en une fois, avec tout ce qu'elle a entraîné. |

## 4. Le respect d'EPANET

| N° | Exigence |
|---|---|
| E1 | Seule la valeur changée est réécrite. Toutes les autres lignes restent identiques, y compris les commentaires et les parties que la fenêtre ne modifie pas (énergie, qualité, étiquettes). |
| E2 | EPANET ouvre le modèle modifié avant tout enregistrement. S'il le refuse, rien n'est enregistré et les lignes en cause sont montrées ([ADR 0024](../adr/0024-un-modele-refuse-par-epanet-n-est-pas-calcule.md)). |
| E3 | L'état modifiable d'un ouvrage est son **état au départ**. La fenêtre ne promet jamais qu'il durera toute la journée si une commande, une règle ou un profil le change. |
| E4 | Aucune formule hydraulique dans le module : tout résultat vient d'EPANET. |

Comportements d'EPANET, vérifiés sur le moteur, que la fenêtre doit appliquer ou signaler :

| Cas | Ce que fait EPANET | Ce que fait la fenêtre |
|---|---|---|
| Conduite dont l'état est écrit à deux endroits | `[STATUS]` l'emporte sur `[PIPES]` ; la dernière ligne compte | Elle lit et écrit l'état qui compte |
| Clapet anti-retour | Il refuse un état pour un clapet dans `[STATUS]` | Elle ne propose pas de changer l'état |
| Pompe à l'arrêt au départ, avec un profil de vitesse | Le profil la remet en marche | Elle le dit |
| Pompe réglée à 0,9, puis démarrée par une commande « ouvrir » | Elle repart à la vitesse 1, pas 0,9 | Elle le signale et propose d'écrire la vitesse dans la commande |
| Vanne de régulation | Trois états : elle régule, grande ouverte, fermée | Elle propose les trois et dit que « grande ouverte » ne régule plus |
| Point dont la demande figure dans `[DEMANDS]` | La demande de sa fiche est ignorée | Elle modifie la demande qui compte |
| Point relié à aucun ouvrage | Il refuse de calculer | Elle le met dans « À corriger » |
| Commande, règle ou demande qui cite un objet absent | Il refuse le fichier | Elle retire ces lignes avec l'objet |
| Nom d'objet | 31 caractères au plus ; un seul objet par nom parmi les points, sources et réservoirs, et de même parmi les ouvrages | Elle refuse le nom en disant pourquoi |
| Vanne de régulation au contact d'un réservoir | Il refuse le fichier | Elle demande d'intercaler un point |
| Ni source ni réservoir | Il refuse de calculer | Elle le met dans « À corriger » |

## 5. L'effet, l'enregistrement et les versions

| N° | Exigence |
|---|---|
| V1 | « Voir l'effet » compare le projet actuel et le modèle modifié sur une journée, avec les mêmes réglages : points sous la pression requise du projet, pression la plus basse, eau donnée par chaque source, heures où l'eau passe dans les ouvrages changés. |
| V2 | Un changement sans effet est dit sans effet, avec sa raison si elle est connue (ouvrage piloté par une commande). |
| V3 | « Enregistrer dans le projet » crée une version avec sa date, son auteur et la liste de ses changements. L'effet est montré avant la confirmation. |
| V4 | Aucune version n'est effacée. Revenir à l'une d'elles rend un fichier identique à l'octet près et crée une nouvelle ligne dans l'historique. |
| V5 | Après un enregistrement, les résultats du projet sont signalés comme antérieurs au modèle et la simulation normale est à refaire. |
| V6 | Si un collègue a enregistré entre-temps, ou si un calcul est en cours sur le projet, l'enregistrement est refusé avec l'explication. Rien n'est écrasé. |
| V7 | Une correction d'unités faite dans « Qualité du modèle » apparaît dans le même historique. |
| V8 | Les réseaux de démonstration se consultent mais ne se modifient pas. L'observateur consulte sans modifier. |

## 6. L'option commerciale

Aujourd'hui, les droits dépendent de la seule formule du client. L'option est donc une notion nouvelle dans la base. Elle doit servir
telle quelle aux prochains modules.

| N° | Exigence |
|---|---|
| O1 | Une option est attachée à une organisation, avec une date de début, une échéance et le bon de commande d'origine. |
| O2 | Elle ne fonctionne que si la formule du client est elle-même valable. |
| O3 | L'administrateur de la plateforme l'active, la prolonge ou l'arrête depuis son espace. Chaque action est inscrite au journal. |
| O4 | Elle figure sur le devis et le bon de commande, sur une ligne à part. |
| O5 | Sans l'option, le module est invisible dans les projets, et ses adresses répondent « introuvable » (404). Elle n'est présentée que sur la page « Licence et facturation » des formules qui peuvent la prendre. |
| O6 | Elle est ouverte pendant l'essai de 14 jours et n'est pas proposée à la formule Académique. |
| O7 | À l'échéance, la modification et l'historique ne sont plus accessibles. Le modèle en place reste ; il se simule et se télécharge. Les versions sont conservées et reviennent au renouvellement. |
| O8 | Le prix est écrit à un seul endroit. Tant qu'il n'est pas fixé, la page indique « sur demande ». |

## 7. L'autonomie du module

| N° | Exigence |
|---|---|
| A1 | Pages, routes, styles, scripts et tests du module sont dans un dossier qui lui est propre, `modele_reseau/`, et sa documentation dans `docs/modele_reseau/`. |
| A2 | Le module utilise la base ; aucun fichier de la base n'utilise le module, hors du seul endroit qui le branche au démarrage. |
| A3 | Un test retire le module et vérifie que le site démarre et que les autres pages fonctionnent. |
| A4 | Restent dans la base, car elle s'en sert sans le module : la gestion des options, la conservation des versions (déjà en place pour les unités) et le téléchargement du modèle. |

Le téléchargement du modèle n'existe pas encore : aucun bouton du site ne le propose. Il est à ajouter, sans quoi l'engagement pris
à la fin de l'option ne serait pas tenu.

## 8. Qualité, sécurité et recette

| N° | Exigence |
|---|---|
| Q1 | Chaque requête est limitée à l'organisation de l'utilisateur ; le projet d'une autre organisation répond 404 ([ADR 0002](../adr/0002-tenancy-postgresql-org-id.md)). Sans organisation active, le module est refusé. |
| Q2 | Le serveur traite le fichier reçu du navigateur comme un import : même taille maximale (16 Mo par défaut), même contrôle par EPANET. Il établit lui-même la liste des changements inscrite à l'historique. |
| Q3 | Golden Master inchangé : le module ne modifie aucun calcul existant. |
| Q4 | Sur les 36 réseaux d'essai, ouvrir puis enregistrer sans rien changer rend un fichier identique. |
| Q5 | Sur ces mêmes réseaux, les valeurs affichées sont celles qu'EPANET lit dans le fichier. |
| Q6 | Pour chaque type de changement, ajouts et suppressions compris, EPANET relit la nouvelle valeur, et l'effet affiché est celui d'un calcul fait directement dans EPANET. |
| Q7 | Objectifs de rapidité, à mesurer : fenêtre prête en moins de 3 s et effet affiché en moins de 5 s pour 1 500 points ; moins de 10 s et 15 s pour le plus grand réseau d'essai, 12 527 points. |
| Q8 | Essai dans un navigateur sans erreur, sur ordinateur et sur téléphone, puis essai du propriétaire avec son propre compte. |

Repère pour Q7, mesuré le 26/12/2026 sur le poste du propriétaire : EPANET ouvre le réseau de 12 527 points en 1,7 s et calcule sa
journée en 0,2 s. L'essentiel du temps viendra donc de l'affichage et des échanges avec le serveur.

## 9. Décisions du propriétaire

| Sujet | Décision | Date |
|---|---|---|
| Nom de l'option | « Modèle du réseau » | 26/12/2026 |
| Observateur | Il consulte la fenêtre sans pouvoir modifier | 26/12/2026 |
| Mise à jour des objets | Dans la première version | 26/12/2026 |
| Prix | À fixer avant la mise en vente (étape 7 de la feuille de route) | – |
