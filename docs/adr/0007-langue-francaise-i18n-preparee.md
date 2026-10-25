# ADR 0007 — Français au lancement avec internationalisation préparée

- **Décision feuille de route :** D7
- **Statut :** Acceptée
- **Date :** 2026-10-25

## Contexte

Le marché initial est francophone, mais une extension internationale est possible. Traduire immédiatement toute l'interface retarderait le MVP, tandis que disperser des chaînes non externalisées rendrait une future traduction coûteuse.

## Décision

Le MVP est livré en **français uniquement**. L'internationalisation est préparée en phase 6 avec **Flask-Babel/gettext** : les nouvelles pages et les messages modifiés utilisent des chaînes extractibles, et la locale utilisateur est prévue dans le modèle.

L'anglais et l'arabe ne sont pas activés au lancement. Leur ajout ultérieur devra inclure les templates, messages système, emails et, pour l'arabe, une étude RTL spécifique.

## Alternatives écartées

- **FR + EN dès le MVP :** charge de traduction et de validation prématurée.
- **FR + EN + AR dès le MVP :** périmètre linguistique et RTL trop important.
- **Textes en dur sans préparation i18n :** dette évitée par l'externalisation progressive des chaînes.

## Conséquences

- Une seule langue est contractuellement supportée au lancement.
- Les nouvelles fonctionnalités ne doivent pas ajouter volontairement d'obstacle à la traduction.
- Aucune traduction automatique non relue ne sera présentée comme une langue supportée.
- Les rapports métier conservent leur contenu actuel ; toute traduction future fera l'objet d'une validation métier distincte.
