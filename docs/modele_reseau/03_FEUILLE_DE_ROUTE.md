# Module « Modèle du réseau » — feuille de route

- **Statut :** proposition, à relire par le propriétaire
- **Date :** 2026-12-26
- **Source :** [cahier des charges](02_CAHIER_DES_CHARGES.md) ; les numéros entre parenthèses y renvoient.

L'avancement du module se suit ici et nulle part ailleurs. La [feuille de route générale](../13_ROADMAP_SAAS.md) n'a qu'un renvoi vers
cette page.

**Règle de passage :** une étape est close quand son jalon est vérifié, que tous les tests sont verts et que le propriétaire l'a essayée.
Jusqu'à l'étape 7, l'option n'est activée que pour l'organisation d'essai : les clients ne voient rien.

## Étape 0 — Cadrage

- [x] Forme de la fenêtre acceptée sur maquette (26/12/2026)
- [x] Cadre du sous-projet accepté : module à part, option en plus de la formule (26/12/2026)
- [ ] Fiche, cahier des charges et feuille de route relus par le propriétaire
- [x] Nom de l'option et droits de l'observateur décidés (26/12/2026)
- [x] Mise à jour des objets ajoutée à la première version, au cahier et à la maquette (26/12/2026)
- [ ] Décision d'architecture écrite : une option s'ajoute à la formule, un module se retire sans casser le site

**Jalon :** le propriétaire donne son accord pour commencer l'étape 1.

## Étape 1 — L'option et le socle, dans la base

- [ ] Options d'une organisation : dates, échéance, bon de commande (O1, O2)
- [ ] Contrôle du droit, essai de 14 jours et formule Académique compris (O5, O6)
- [ ] Activation, prolongation et arrêt depuis l'espace d'administration, avec journal (O3)
- [ ] Dossier `modele_reseau/`, branché en un seul endroit, et test du site sans le module (A1, A2, A3)
- [ ] Bouton pour télécharger le modèle du projet, ouvert à tous (A4)

**Jalon :** activer puis arrêter l'option d'un client d'essai fait apparaître puis disparaître une page encore vide ; retirer le module
laisse le site intact.

## Étape 2 — Consulter le modèle

- [ ] Lecture du fichier, liste des données et recherche (F1)
- [ ] Plan de tous les objets (F2)
- [ ] Fiche de l'objet, équivalents métriques, ce qui change pendant le calcul (F3, F4, E3)
- [ ] Profils, courbes, commandes, règles, durées et options en lecture (F5)
- [ ] Texte du fichier (F6)
- [ ] Accès de l'observateur et des réseaux de démonstration (V8)

**Jalon :** sur les 36 réseaux d'essai, la fenêtre affiche les valeurs qu'EPANET lit (Q5), et le temps d'ouverture est mesuré (Q7).

## Étape 3 — Modifier

- [ ] Changer une propriété, en ne réécrivant que cette valeur (E1, F8)
- [ ] Changer l'état au départ, selon les règles d'EPANET du chapitre 4 (E3)
- [ ] Modifier profils, courbes, commandes, règles, durées et options (F5)
- [ ] Liste des changements, annulation, avertissement avant de quitter (F7, F9)

**Jalon :** pour chaque type de changement, EPANET relit la nouvelle valeur et les autres lignes sont identiques (Q4, Q6).

## Étape 4 — Mettre à jour les objets

- [ ] Ajouter chaque sorte d'objet, sur le plan ou par les noms (M1, M2)
- [ ] Supprimer, avec la liste de ce qui part et le refus d'un profil ou d'une courbe utilisés (M3, M4)
- [ ] Renommer partout, données du projet comprises (M5, M9)
- [ ] Déplacer un point ; relier un ouvrage autrement ; changer le type d'une vanne (M6, M7)
- [ ] Liste « À corriger » et annulation d'une opération entière (M8, M10)

**Jalon :** sur les réseaux d'essai, ajouter, supprimer puis renommer chaque sorte d'objet donne un fichier qu'EPANET ouvre et calcule ;
tout annuler rend un fichier identique (Q4, Q6).

## Étape 5 — Voir l'effet

- [ ] Contrôle du modèle modifié par EPANET, avec les lignes refusées (E2, Q2)
- [ ] Comparaison d'une journée, avant et après (V1, E4)
- [ ] Changement sans effet, dit et expliqué (V2)

**Jalon :** les chiffres affichés sont ceux d'un calcul fait directement dans EPANET, sur un réseau sans pompe et un réseau avec pompes
et commandes (Q6) ; le temps de réponse est mesuré (Q7).

## Étape 6 — Enregistrer et revenir en arrière

- [ ] Enregistrement d'une version avec date, auteur et changements (V3)
- [ ] Historique et retour à n'importe quelle version, corrections d'unités comprises (V4, V7)
- [ ] Résultats signalés comme antérieurs, simulation normale à refaire (V5)
- [ ] Refus si le modèle a changé entre-temps ou si un calcul est en cours (V6)
- [ ] Fin de l'option : modification fermée, modèle et versions conservés (O7)

**Jalon :** modifier, enregistrer, simuler, puis revenir à l'original rend un fichier identique et les mêmes résultats qu'au départ.

## Étape 7 — Recette et mise en vente

- [ ] Essai complet sur ordinateur et sur téléphone (F10, Q8)
- [ ] Golden Master inchangé (Q3)
- [ ] Cloisonnement entre organisations vérifié sur chaque adresse du module (Q1)
- [ ] Essai du propriétaire avec son propre compte (Q8)
- [ ] Prix fixé par le propriétaire, puis écrit à un seul endroit (O8)
- [ ] Ligne sur le devis et le bon de commande, présentation sur « Licence et facturation » (O4, O5)
- [ ] Guide d'utilisation du module ; grille des formules mise à jour

**Jalon :** un client d'essai demande l'option, reçoit son devis, voit l'option activée et modifie son premier modèle sans aide.

## Après la mise en vente

À ouvrir seulement si les clients le demandent, par un complément au cahier des charges.

- [ ] Modifier plusieurs objets à la fois
- [ ] Couper une conduite en deux ; tracer ses coudes sur le plan

## Risques suivis

| Risque | Réponse prévue |
|---|---|
| Un fichier écrit d'une façon inhabituelle est mal réécrit | Seule la valeur changée est touchée ; contrôle sur les 36 réseaux ; relecture par EPANET avant d'enregistrer |
| Une suppression emporte plus que prévu | Tout est listé avant de confirmer ; l'opération s'annule en une fois ; les versions restent |
| L'utilisateur change un état qui n'a aucun effet | Ce qui pilote l'ouvrage est affiché ; l'effet est montré avant l'enregistrement |
| Un grand réseau rend la fenêtre lente | Mesure dès l'étape 2 sur le réseau de 12 527 points |
| Le module et la base se mélangent avec le temps | Le test du site sans le module tourne avec tous les autres |
