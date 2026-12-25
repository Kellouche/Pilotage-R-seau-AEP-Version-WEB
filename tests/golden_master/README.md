# Photo de référence (golden master) — mode d'emploi

## À quoi ça sert ?

C'est le **filet de sécurité n°1** de la garantie métier (voir `docs/14_GLOSSAIRE_ET_GARANTIES.md`) :
les résultats hydrauliques du projet `SC2026-Base` ont été **gelés** comme référence officielle.
Après chaque modification du logiciel, on vérifie automatiquement que les résultats sont
**identiques** à cette référence. Si quelque chose bouge, la validation est bloquée.

## Les trois commandes

**1. Vérifier (après chaque modification du logiciel) — non destructif :**

```bash
python tests/compare_golden_master.py --project SC2026-Base
```

Compare les résultats actuels du projet avec la photo gelée. Ne relance rien, ne modifie rien.
`RÉSULTAT : PASS` = les calculs sont inchangés.

**2. Prouver (avant chaque jalon de phase) :**

```bash
python tests/compare_golden_master.py --project SC2026-Base --mode resimulate
```

Copie le projet, **rejoue la simulation complète** sur la copie (l'original n'est jamais touché),
puis compare les nouveaux résultats à la photo. C'est la preuve de bout en bout.
Ajouter `--keep` pour conserver la copie de travail.

**3. Regeler (uniquement si le changement métier est volontaire) :**

```bash
python tests/compare_golden_master.py --project SC2026-Base --mode refreeze
```

Remplace la photo par les résultats actuels. Le script affiche combien de points ont changé
par rapport à la photo précédente — c'est le procès-verbal du changement.

Cette preuve est aussi un test de la suite (`tests/test_golden_master.py`, environ 10 s) : la commande 1 relit des
résultats enregistrés et ne voit donc pas une modification du calcul.

La photo date du 25/10/2026. Son profil est noté `DOMESTIQUE`, mais le calcul suivait alors celui du fichier `.inp`
(`pattern_id` = `BASE`). Le rejeu demande donc le profil du fichier ; seuls ces deux noms sont repris de la photo, toutes
les valeurs sont comparées.

### Évolutions décidées

Un changement volontaire et limité s'inscrit dans `meta.evolutions` de la photo : date, ADR, motif, et pour chaque point la
valeur avant et après. Le rejeu exige les nouvelles valeurs. Seuls des résultats enregistrés avant la date de la décision
sont comparés aux anciennes, sur ces points uniquement.

| Date | ADR | Points | Objet |
|---|---|---|---|
| 25/12/2026 | [0022](../../docs/adr/0022-seuil-de-recurrence-en-pourcentage.md) | 4 sur 4 232 | Seuil de récurrence lu en pourcentage ; aucune valeur hydraulique changée |

## Règles de comparaison

- **Pressions** : marge de ±0,01 m de colonne d'eau (1 cm).
- **Vitesses et autres valeurs numériques** : marge relative de 0,1 %.
- **Tout le reste** (statuts, identifiants de nœuds, comptages entiers, verdicts) : doit être
  **strictement identique**.
- Les **réseaux d'entrée** (`.inp`) sont figés par empreinte numérique (sha256) : si le réseau
  change, la comparaison s'arrête avec un message clair — la photo ne correspond plus.
- Les horodatages, chemins disque et durées d'exécution sont exclus : ils ne sont pas
  déterministes et n'ont pas de valeur métier.

Ces marges sont modifiables dans [tolerances.json](tolerances.json).

## Contenu de la photo (reference.json)

- **Résumé** : les 23 KPIs de synthèse (statuts, nœuds non conformes, pire pression, etc.)
- **Nœuds de pression** : min/max/moyenne et pourcentages hors seuil pour chaque nœud non conforme
- **Nœuds de vitesse** : statistiques de vitesse pour chaque nœud concerné
- **Agents** : statuts pression / énergie / hydraulique
- **Variantes futures, croisements temporel-spatial, score de confiance décisionnelle**
- **Paramètres de la simulation d'origine** (profil, scénario, seuils) : c'est la recette exacte
  pour rejouer la simulation à l'identique
- **Empreintes des réseaux `.inp`** et versions des bibliothèques de calcul gelées

## Quand ajouter d'autres projets à la photo ?

Au fur et à mesure : un seul projet suffit pour détecter une régression, mais geler un deuxième
réseau (plus petit, ou avec des pompes) augmente la couverture. Il suffit de lancer :

```bash
python tests/compare_golden_master.py --project <autre_projet> --mode refreeze
```
