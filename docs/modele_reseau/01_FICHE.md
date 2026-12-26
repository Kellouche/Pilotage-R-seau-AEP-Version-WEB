# Module « Modèle du réseau » — fiche du sous-projet

- **Statut :** proposition, à relire par le propriétaire
- **Date :** 2026-12-26
- **Suite :** [cahier des charges](02_CAHIER_DES_CHARGES.md), puis [feuille de route](03_FEUILLE_DE_ROUTE.md)

## Le besoin

Un modèle de réseau vit : une conduite fermée est remise en service, une pompe change d'horaire, un diamètre est corrigé.
Aujourd'hui, il faut modifier le fichier `.inp` dans EPANET, puis l'importer de nouveau. Cet import crée un autre projet : les
réglages et les données terrain du premier ne suivent pas.

Le module apporte dans HydroPilot une fenêtre qui présente le fichier comme EPANET et permet de le modifier. L'utilisateur
ne change plus d'application.

## Pour qui

| Formule | Accès au module |
|---|---|
| Bureau d'études | En option |
| Régies et exploitants | En option |
| Essai de 14 jours | Ouvert, pour le faire connaître |
| Académique | Non proposé |

Dans une organisation qui a l'option, l'ingénieur et l'administrateur modifient ; l'observateur consulte.

## Ce qui est dans la base et ce qui est dans l'option

| Dans la base, pour tous | Dans l'option |
|---|---|
| Importer un modèle et le simuler | Consulter et modifier le contenu du modèle |
| Hypothèses pour un seul calcul : arrêt d'ouvrage, sécheresse, incendie, variantes | Ajouter, supprimer, renommer et déplacer des objets |
| Correction des unités | Voir l'effet d'un changement avant de l'enregistrer |
| Télécharger le modèle du projet (à ajouter) | Enregistrer le changement, garder les versions et revenir à l'une d'elles |

La règle tient en une phrase : **une hypothèse vaut pour un calcul et reste dans la base ; une modification change le modèle du
projet et relève de l'option.**

## Les cinq engagements

1. **Même site, même compte, mêmes projets.** Le module n'est pas une seconde application.
2. **Le site fonctionne sans le module.** Le module utilise le site, jamais l'inverse.
3. **L'option s'ajoute à la formule**, avec sa propre échéance.
4. **À la fin de l'option, le client garde tout.** Son modèle modifié reste dans le projet, se simule et se télécharge.
5. **EPANET fait autorité.** Il relit chaque modèle avant l'enregistrement et calcule chaque effet affiché.

## Où en est-on

- Forme de la fenêtre et cadre ci-dessus : acceptés par le propriétaire le 26/12/2026.
- Nom de l'option, « Modèle du réseau », et consultation sans modification pour l'observateur : décidés le même jour.
- Mise à jour complète des objets dès la première version : demandée par le propriétaire le même jour.
- Maquette essayée sur deux réseaux, SC2026-Base et Net3. Ses effets sont calculés d'avance pour quelques changements.
- Aucun code n'est écrit dans le site.
- Prix : non fixé. Il sera décidé avec l'étude tarifaire d'ensemble.
