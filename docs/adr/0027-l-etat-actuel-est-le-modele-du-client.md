# ADR 0027 — L'état actuel est le modèle du client

- **Décision feuille de route :** essai du calcul complet sur des réseaux de référence, avec les réglages par défaut du site
- **Statut :** Acceptée
- **Date :** 2026-12-25

## Contexte

Relevé le 25/12/2026. Avant de juger le réseau, le calcul imposait à la première pompe une « consigne de départ » : vitesse 0,75 en
mode variable (réglage par défaut du site), marche en mode marche / arrêt. Les agents essayaient ensuite d'autres consignes et la
meilleure servait à établir le verdict et les chiffres dits « actuels », alors que les cartes et les courbes venaient, elles, du
modèle non modifié. Sur douze réseaux à pompe :

- chiffres « actuels » différents de ceux d'EPANET sur sept ; Anytown jugé « OK » au lieu de « ALERTE » ;
- Micropolis impossible à calculer, alors que son modèle se calcule normalement ;
- une variante pouvait contenir une vitesse de 0,75 sans que ses actions le disent.

## Décision

1. L'état actuel est calculé une seule fois, sur le modèle du client, sans toucher à ses pompes.
2. Les essais de consigne n'ont lieu que dans les variantes. Ils partent du réglage du modèle.
3. La consigne retenue est écrite dans le fichier de la variante et dite dans ses actions ; la variante est ensuite jugée sur ce
   fichier, recalculé depuis zéro. Si EPANET ne le résout pas, la variante garde sa consigne de départ.
4. Une variante ne dépasse pas la vitesse nominale (1,00), ou celle du modèle si elle est déjà plus haute.
5. Une pompe fermée dans le modèle reste fermée.
6. Un réglage de pompe n'est dit figé que si aucun profil, commande ou règle du modèle ne la fait varier.
7. « Consigne de départ » et « État initial » quittent l'atelier : le modèle les donne déjà. « Mode pompe » et « Nombre maximal de
   tours » restent, pour les variantes.

## Conséquences

- Les réseaux sans pompe et le Golden Master sont inchangés.
- Sur un réseau à pompe, le verdict, les chiffres « actuels » et les variantes peuvent changer au prochain calcul.
- Des réglages enregistrés avec les deux anciens champs restent lisibles ; ces valeurs n'ont plus d'effet.
- Contrôle : EPANET seul, sur le fichier de la variante, retrouve l'effet annoncé sur Net1, Anytown, ky3, ky4, ky7 et Micropolis.
