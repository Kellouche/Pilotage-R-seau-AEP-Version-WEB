# 14 — Glossaire et garanties (spécial non-informaticien)

> **À qui s'adresse ce document** : au maître d'ouvrage du projet HydroPilot, ingénieur du
> domaine eau, non informaticien. Il accompagne la [feuille de route SaaS](13_ROADMAP_SAAS.md)
> et répond à deux questions : « comment être sûr de ne pas casser les calculs qui marchent ? »
> et « que veulent dire tous ces mots techniques ? ».
> **Version** : 1.0 — 2026-10-25.

---

## 1. La promesse : on déménage l'usine, on ne touche pas aux machines

Le logiciel actuel fonctionne et donne de bons résultats. La transformation SaaS s'apparente à
un déménagement de l'usine dans un bâtiment plus grand, plus sûr et accessible à distance : on
**déplace** les machines (le moteur de calcul EPANET, vos formules, vos agents d'analyse), on ne
les **modifie** pas. Ce qui change, c'est le bâtiment : où sont rangées les données, qui a le
droit d'entrer, où le logiciel tourne.

| Ce qui va changer (le bâtiment) | Ce qui ne changera jamais (les machines) |
|---|---|
| Où sont rangées les données : dossiers sur le disque → base de données + entrepôt d'archives | Le moteur de calcul EPANET (via la bibliothèque `epyt`) |
| Qui peut accéder à quoi : tout le monde → chaque client voit uniquement ses projets | Le pipeline de simulation : profils de demande, scénarios, variantes (`core/simulation_pipeline.py`) |
| Où le logiciel tourne : votre PC → des serveurs accessibles par navigateur | Le calcul des KPIs (pression, vitesse, conformité) |
| Comment on l'installe : à la main → installation automatisée et reproductible | L'analyse des chemins critiques (`core/critical_paths.py`) |
| Comment on le paie : rien → abonnement en ligne | Les agents d'analyse (pression, énergie, hydraulicien) et leurs recommandations |
| Combien de personnes peuvent l'utiliser en même temps | Le contenu des rapports PDF et des cartes du réseau |

De plus, on **fige les versions** de tous les outils de calcul (épinglage des dépendances,
tâche 0.3 de la feuille de route) : rien ne changera « sous nos pieds » pendant la
transformation. Le moteur restera exactement le même, octet pour octet.

---

## 2. Le filet de sécurité : 5 couches

### Couche 1 — La photo de référence (« golden master »)

Avant toute modification, on rejoue le projet existant (au minimum `SC2026-Base`) et on **gèle
tous ses résultats** comme référence officielle : KPIs, pressions, vitesses, débits, chemins
critiques, rapports.

Ensuite, **après chaque modification du logiciel**, un script automatique rejoue la même
simulation et compare les résultats point par point avec cette référence. Si un écart dépasse
les tolérances que **vous** fixerez (par exemple : pression ±1 cm de colonne d'eau, débit
±0,1 %), la validation est **bloquée** et on cherche pourquoi — avant toute autre chose.

> Analogie : des compteurs posés en amont et en aval d'un chantier. Tant que les deux mesurent
> la même chose, le chantier continue. S'ils divergent, le chantier s'arrête.

C'est la différence entre une promesse et un mécanisme : cette couche est automatique, et
personne ne peut « passer outre » sans le voir.

### Couche 2 — Petits pas, jamais de grand saut

Chaque modification est petite et le logiciel doit rester fonctionnel à chaque étape. Comme sur
un réseau en service : on remplace une vanne à la fois, jamais tout le réseau d'un coup.

### Couche 3 — Vous validez à chaque jalon

À la fin de chaque phase de la feuille de route, on fait une démonstration comparative :
l'ancienne version et la nouvelle côte à côte — mêmes projets, mêmes simulations, mêmes
rapports. **Rien ne passe à l'étape suivante sans votre accord.** Vous êtes maître d'ouvrage,
je suis maître d'œuvre.

### Couche 4 — Le retour en arrière est toujours possible

Le projet est archivé dans un carnet de chantier (l'outil **Git**) qui photographie chaque état
du logiciel. Si un problème apparaît, on restaure l'état précédent en quelques minutes. Rien
n'est jamais détruit : la version actuelle, qui donne de bons résultats, reste accessible tant
que la nouvelle n'est pas prouvée.

### Couche 5 — Deux réseaux séparés : essai et réel

Toute nouvelle version est d'abord installée sur un environnement d'**essai** (« staging »),
une copie du vrai système où l'on teste avec des données réelles sans aucun risque. Vous
validez là-bas ; seulement ensuite la version part en **production**. Comme tester un procédé
sur un pilote avant de le mettre sur le réseau réel.

---

## 3. « Et les corrections de sécurité, alors ? »

L'audit a trouvé des failles — par exemple : n'importe qui pouvait demander la suppression d'un
projet, et le logiciel obéissait sans vérifier qui demandait. Les corriger consiste à **poser
des verrous sur les portes du local technique** : vérifier qui demande, refuser les demandes
anormales, limiter le débit des requêtes.

Ces corrections ne touchent **aucune formule de calcul**, et c'est précisément ce que la photo
de référence (Couche 1) démontrera à chaque étape : mêmes entrées, mêmes sorties.

---

## 4. Qui décide quoi ?

| Vous (maître d'ouvrage) | Moi (maître d'œuvre) | La machine (vérifications automatiques) |
|---|---|---|
| Fixer les tolérances de comparaison des résultats (Couche 1) | Proposer les choix techniques et les expliquer en clair | À chaque modification : rejouer les tests et comparer les résultats à la référence |
| Valider (ou refuser) chaque jalon de phase | Rédiger le code, corriger, documenter | Bloquer toute modification qui casse un test ou modifie un résultat |
| Trancher les orientations (décisions D1 à D8 de la feuille de route) | Préparer les documents d'aide à la décision (ADR) | Signaler toute vulnérabilité détectée dans les composants utilisés |
| Prioriser le produit : cibles, tarifs, plans | Réaliser la démonstration comparative à chaque jalon | |

---

## 5. Petit lexique des mots de la feuille de route

| Terme | En clair | Analogie du monde de l'eau |
|---|---|---|
| **SaaS** | Logiciel utilisé depuis le navigateur, contre abonnement, installé chez un hébergeur — rien à installer chez vous. | Passer d'une pompe que chacun achète et installe chez lui à un service d'eau en réseau géré par un opérateur. |
| **Multi-tenant / cloisonnement** | Plusieurs clients dans le même logiciel, chacun verrouillé dans son espace, sans possibilité de voir celui des autres. | Un immeuble d'appartements plutôt que des maisons individuelles. |
| **Authentification / session** | Le login et le « badge » qui maintient la connexion ouverte tant que vous n'avez pas quitté l'application. | La carte d'accès au poste de commande. |
| **Rôle (owner, admin, ingénieur, lecteur)** | Les habilitations : chaque profil a droit à certaines actions, pas à d'autres. | Chef de service / exploitant / visiteur. |
| **Base de données (PostgreSQL)** | Le casier central et structuré qui remplace les dossiers éparpillés sur le disque ; on sait toujours qui possède quoi, et l'historique est traçable. | Un GDO/SIG centralisé plutôt que des classeurs Excel dispersés. |
| **SQL / SQLAlchemy** | Le langage d'interrogation du casier / l'interprète qui permet au code Python de le parler. | Le langage des télégrammes de télérelève / le traducteur qui le manipule. |
| **Alembic** | Le carnet de travaux qui trace chaque modification de la structure de la base, appliqué dans l'ordre, réversible. | Le dossier des ouvrages (DOE), versionné. |
| **Stockage objet (S3 / MinIO)** | L'entrepôt d'archives pour les gros fichiers (rapports PDF, gros résultats), chaque document portant une étiquette unique. | Un entrepôt d'archives coté, où chaque boîte a une cote unique. |
| **API / endpoint** | La liste officielle des questions auxquelles le logiciel répond, et le format des réponses. | Le guichet et ses formulaires normalisés. |
| **App factory / Blueprint** | La façon d'assembler le code en modules préfabriqués plutôt qu'en un bloc unique. | La préfabrication modulaire d'une station, plutôt que le béton coulé sur place. |
| **Simulation asynchrone / file de jobs / worker / Celery / Redis** | Les simulations partent dans une salle des machines séparée du guichet : une boîte d'ordres de travail (Redis) stocke les demandes, des ouvriers (workers) les exécutent un par un ; si la demande déborde, on ajoute des ouvriers. Le guichet reste toujours disponible. | La salle de contrôle distincte du poste d'accueil : les calculs lourds ne bloquent plus la saisie. |
| **Flask / Gunicorn** | Le cadre dans lequel le site est construit / le serveur professionnel qui le fait tourner en continu et sans interruption (remplace le mode « essai » actuel). | Le réseau en exploitation, plutôt qu'un banc d'essai de laboratoire. |
| **Docker / conteneur / docker-compose** | Emballer le logiciel avec tous ses outils pour qu'il s'installe à l'identique partout, en une commande. | Une station préfabriquée et testée en usine, livrée complète sur site. |
| **CI/CD / GitHub Actions** | À chaque modification, un banc d'essai automatique vérifie que tout fonctionne ; la mise en service est ensuite automatisée. | Le contrôle qualité automatique à la sortie d'usine, puis la chaîne de mise en service. |
| **Test / pytest / test de non-régression** | Un programme qui vérifie automatiquement que le logiciel fait ce qu'il doit faire. « Non-régression » = vérifier qu'on n'a rien cassé de ce qui marchait avant. | Le banc d'essai réglementaire d'un équipement. |
| **Golden master** | La photo de référence des résultats d'aujourd'hui, contre laquelle on comparera toujours. | Le compteur de référence étalonné avant intervention. |
| **Git / branche / commit / pull request** | Le carnet de chantier horodaté ; une « branche » est une variante d'étude ; une « pull request » est la demande de validation d'une variante avant incorporation. | Une variante d'étude validée avant les travaux d'exécution. |
| **Staging / production** | L'environnement d'essai (copie protégée) / l'environnement réel utilisé par les clients. | Le pilote d'essai / le réseau réel. |
| **Reverse proxy (Nginx, Caddy) / HTTPS** | La loge d'accueil qui filtre et distribue les visiteurs, avec une liaison chiffrée entre votre navigateur et le serveur. | Le poste de garde et le canal sécurisé. |
| **Cookie / CSRF / rate limiting** | Trois protections : le badge de session, la protection contre les faux ordres déguisés, et le réducteur de débit contre les abus. | L'identification, l'anti-fraude, et le réducteur de pression anti-coup de bélier. |
| **Path traversal / faille de sécurité** | Une technique de cambriolage informatique (demander au guichet un fichier situé hors de son périmètre) et le trou qu'on lui bouche. | Demander un plan d'un autre lotissement au guichet : désormais, le guichet refuse. |
| **Quota / plan / abonnement** | Les limites du forfait choisi : nombre de simulations, taille de réseau, rétention. | Un abonnement d'eau à tranches. |
| **Stripe / webhook** | Le guichet de paiement en ligne / l'appel automatique que ce guichet nous passe pour dire « paiement reçu » ou « paiement refusé ». | La télérelève qui remonte automatiquement les index. |
| **Logs / Sentry / métriques / monitoring** | Les enregistreurs, les téléalertes d'erreur et les indicateurs du logiciel : on est averti d'une panne dès (ou avant) qu'elle arrive. | La télérelève, les alarmes et les capteurs du réseau. |
| **Sauvegarde / restauration / RTO / RPO** | La copie de sûreté, sa remise en service, et les engagements sur le délai et la perte maximale de données en cas d'incident. | La bâche de secours et le réservoir tampon, avec des délais contractualisés. |
| **Cache** | Une mémoire à court terme qui évite de refaire un calcul déjà fait. | Une bâche de régulation qui évite de redémarrer la pompe pour chaque goutte. |
| **JSON / CSV** | Deux formats de fichiers : le JSON est un classeur structuré et hiérarchique, le CSV un tableau simple. | La fiche technique structurée / le tableau de relevé brut. |
| **i18n (FR/EN)** | La traduction de l'interface en plusieurs langues. | Le mode d'emploi bilingue de l'équipement. |
| **ADR** | Le procès-verbal écrit d'une décision technique : le choix, les raisons, les conséquences. Consultable à tout moment. | Le PV de réunion d'ouvrage. |
| **Cloud / hébergeur** | L'usine d'ordinateurs où le logiciel tourne 24 h/24, sous votre contrôle et celui de l'exploitant choisi. | La centrale qui alimente le réseau — vous choisissez laquelle et où. |

---

## 6. Carnet des preuves

Chaque vérification notable est inscrite ici — c'est l'historique opposable de la garantie métier.

| Date | Preuve | Résultat |
|---|---|---|
| 2026-10-25 | Gel de la photo de référence sur `SC2026-Base` (4 232 points contrôlés, empreintes des réseaux `.inp`) | Référence créée (`tests/golden_master/SC2026-Base/reference.json`) |
| 2026-10-25 | Preuve complète : re-simulation intégrale sur copie du projet, comparaison automatique | **PASS 4 232 / 4 232 points, 0 écart** |
| 2026-10-25 | Contrôle branché dans la suite de tests automatiques (`tests/test_golden_master.py`) | PASS en moins d'une seconde |
| 2026-12-25 | Seuil de récurrence lu en pourcentage ([ADR 0022](adr/0022-seuil-de-recurrence-en-pourcentage.md)) : quatre points de décision mis à jour, simulation rejouée | 4 228 points identiques, dont toutes les pressions et vitesses |

**Découverte du jour, à retenir** : le moteur EPANET (composant en langage C) refuse d'ouvrir
les fichiers dont le chemin **absolu** contient des caractères accentués (ex.
`D:\Pilotage-Réseau…`) : il échoue silencieusement et poursuit avec un réseau vide. Les
simulations doivent donc toujours être lancées avec des **chemins relatifs** à la racine du
dépôt — c'est déjà le cas de l'application web et du script de référence. Ce point sera repris
dans les phases SaaS (conteneurs, stockage distant).

---

## 7. Comment poser vos questions

Aucun terme n'est tabou. À chaque jalon, je m'engage à :

1. expliquer ce qui a été fait, en phrases simples, jargon traduit ;
2. montrer la **preuve** que les résultats hydrauliques sont identiques (comparaison automatique
   avec la photo de référence) ;
3. vous laisser tester vous-même la nouvelle version sur l'environnement d'essai.

Si un mot vous échappe en route, demandez : la réponse viendra enrichir ce lexique — c'est sa
vocation.

---

## 8. Règles de collaboration (décidées avec le maître d'ouvrage)

> Adoptées le 2026-10-25. Elles s'appliquent à toutes les missions à venir.

**Règle 1 — Commit automatique après succès.** Chaque fois qu'une modification a passé avec
succès les vérifications automatiques (tests, photo de référence), elle est commitée
immédiatement sur la branche de travail. Chaque commit est donc un état **vérifié et
reproductible** du logiciel — c'est ce qui rend le retour en arrière (Couche 4) toujours
possible. Le commit est local ; le push reste à la discrétion du maître d'ouvrage.

**Règle 2 — Vérification en parallèle par le maître d'ouvrage.** À chaque modification, une fois
que mes vérifications automatiques sont au vert, je fournis au maître d'ouvrage une petite
checklist « à voir de vos propres yeux » : quoi lancer, quoi regarder, quel résultat attendre.
La validation humaine (Couche 3) se fait ainsi en parallèle de la validation automatique —
l'une ne remplace pas l'autre.

---

*Prochaine action proposée : geler la photo de référence (golden master) sur `SC2026-Base`
**avant** toute autre modification du code, afin que les garanties commencent par une preuve
et non par une promesse.*
