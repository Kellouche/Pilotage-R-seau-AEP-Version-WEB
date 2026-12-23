# ADR 0012 — Tout réseau est ouvert en unités métriques, et la puissance des pompes est rétablie

- **Décision feuille de route :** unités américaines (roadmap, session de vérification des calculs)
- **Statut :** Acceptée
- **Date :** 2026-12-23

## Contexte

L'application compare des pressions en mètres, des vitesses en m/s et des diamètres en millimètres. Un modèle en unités
américaines était lu sans conversion : une conduite de 6 pouces devenait « DN6 », des psi étaient comparés à un seuil en mètres.

La bibliothèque EPANET 2.3 livrée avec EPyT 2.3.5 sait convertir un réseau ouvert, avec un défaut mesuré le 23/12/2026 :
elle garde la puissance d'une pompe (`POWER`) en chevaux, puis la relit comme des kW dès que le modèle est métrique.
Une pompe déclarée à 10 kW en fournit 13,42 à l'eau (P = ρ·g·Q·H), et chaque réenregistrement ajoute 34 %.
Les modèles **déjà métriques** ayant une pompe à puissance constante étaient donc faux eux aussi.

## Décision

1. **Un seul endroit** : `charger_reseau` (`core/epanet_interface.py`) rend toujours un réseau en m, mm, m/s et kW.
   Un modèle américain passe en m³/h par la fonction d'EPANET ; un modèle métrique garde son unité de débit.
2. **Puissance des pompes** à puissance constante : valeur lue × 0,7457, pour tous les modèles. Les pompes définies par
   une courbe ne sont pas touchées.
3. **Le fichier du client n'est jamais modifié** : la conversion se fait en mémoire, sur la copie privée du modèle.
4. **Conversion annoncée** dans les résultats et la note. Un calcul antérieur, non converti, est signalé comme à relancer.
5. `parse_inp_file`, qui lit le texte du modèle sans EPANET, rend aussi des mètres et des millimètres. Sans unité écrite,
   le modèle est en GPM, comme dans EPANET.

## Conséquences

- L'hydraulique d'un modèle américain est inchangée : seules les unités de lecture changent.
- **Les résultats changent pour un modèle métrique dont une pompe est définie par sa puissance** : la pression au
  refoulement baisse, car la pompe ne fournit plus que la puissance déclarée. Ces projets sont à recalculer.
- Ne jamais ouvrir un `.inp` avec `epyt.epanet` directement.
- `tests/test_unites_metriques.py` échouera si une future version d'EPANET corrige le défaut : retirer alors le point 2.
