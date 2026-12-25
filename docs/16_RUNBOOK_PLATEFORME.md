# 16 — Guide d'incident de la plateforme (runbook)

Pour la personne qui exploite le service en ligne : que vérifier, dans quel ordre, et comment revenir à
un état sain. Ce document décrit le système tel qu'il est au 24/12/2026 ; ce qui n'existe pas encore est
signalé comme tel. Les adresses citées sont détaillées dans [09_ENDPOINTS_DOCUMENTATION.md](09_ENDPOINTS_DOCUMENTATION.md).

## 1. Premier diagnostic (toujours)

| Vérification | Réponse saine | Si ce n'est pas le cas |
| --- | --- | --- |
| `GET /health` | `200` : le processus web répond | Le serveur est arrêté ou figé : voir § 2 |
| `GET /ready` | `200`, `database: connected`, `storage: LocalStore` ou `S3Store` | `503` : la base ou le stockage manque, voir § 3 ; le détail est dans le journal, jamais dans la réponse |
| `GET /admin/metrics` (super-administrateur) | Comptes des simulations par état, espace disque, taille de la base | Beaucoup de `failed` récents : voir § 2 ; disque presque plein : voir § 3 |
| Journal du serveur | Lignes JSON (`LOG_FORMAT`), chacune avec le numéro de requête et, pour un calcul, son numéro de travail | Chercher le numéro de travail de la simulation en cause |

## 2. Incident de simulation

**Fonctionnement.** Chaque simulation EPANET tourne dans son propre processus (`core.processus_epanet`),
lancé et suivi par le serveur web. L'état de chaque projet est dans `projects/<projet>/simulation_status.json`
et dans la table `jobs`. Un calcul vivant réécrit son état toutes les 20 s.

| Symptôme | Cause probable | Action |
| --- | --- | --- |
| Une page reste sur « Simulation en cours » | Calcul long ou en attente d'une place | Lire le message de l'état : « en attente » signifie que les places (`SIMULATIONS_PROCESSUS_MAX`, 1 par processus serveur par défaut) sont occupées. Arrêter si besoin : bouton « Arrêter » ou `POST /stop_simulation/<projet>` |
| « Calcul interrompu… relancez la simulation » | Serveur ou worker redémarré pendant le calcul | Normal : le travail est clos `failed`, jamais relancé tout seul. L'utilisateur relance |
| « Le calcul a dépassé la durée maximale autorisée » | Modèle très lourd | Augmenter `DELAI_SIMULATION_S` (3 600 s par défaut) ou réduire la durée simulée |
| « Le calcul s'est arrêté de façon inattendue » | Processus EPANET tué (mémoire, plantage) | Journal : chercher le numéro de travail ; vérifier la mémoire libre ; relancer |
| Serveur lent pendant les calculs | Trop de processus EPANET pour la machine | Baisser `EPANET_PROCESSUS_MAX` (2 par processus serveur par défaut) |

Avant de redémarrer un serveur, vérifier qu'aucun calcul ne tourne (aucun processus `core.processus_epanet`,
aucun état `running` récent) : un redémarrage coupe les calculs en cours, que l'utilisateur devra relancer.

Mesures de référence : 5 simulations simultanées de 5 organisations rendent chacune exactement leur résultat
seul (`scripts/essai_simulations_simultanees.py`) ; une simulation de 7 jours sur 12 523 nœuds ne dégrade pas
le temps de réponse du site (`scripts/essai_temps_reponse.py`).

**Qui calcule ?** Par défaut, le serveur web : un redémarrage coupe le calcul, clos « interrompu ». Avec
`CALCULS_PAR_WORKER=true` (Docker), il dépose simulations, comparaisons de scénarios et calculs détaillés dans une file que
le service `worker` traite : ils se terminent même si le site redémarre. Ce réglage exige un `worker` en marche qui partage
la base **et** le dossier `projects/`. La formule la plus élevée passe d'abord ; après 15 minutes d'attente, un calcul passe
devant tous les autres. Deux calculs à la fois : `docker compose up -d --scale worker=2`. Un calcul qui reste « En attente
d'un calculateur libre » : `docker compose ps worker`, puis `docker compose logs worker`.

```yaml
- alert: CalculsEnAttente
  expr: hydropilot_attente_calcul_max_secondes > 1800
```

**Projets et mise à jour de l'image.** Le volume `projets` garde les modèles et les résultats. **Site déployé avant le
25/12/2026** : ce volume n'existait pas ; copier les projets hors du conteneur avant de le recréer
(`docker cp hydropilot-web:/app/projects ./projets_a_garder`), puis les remettre dans le volume. Les démonstrations livrées
avec une nouvelle image ne remplacent pas celles du volume.

## 3. Incident de base de données ou de stockage

**Base.** PostgreSQL est la seule base en production : sans elle, chaque demande qui touche la base échoue
et la connexion est retentée à la demande suivante ; `/ready` répond `503` avec `database: unavailable`.
Dans toute autre configuration (`staging` comprise), le serveur se replie en silence sur le fichier
`hydropilot_local.db` : un site d'essai partagé doit donc tourner en configuration `production`.

1. Vérifier que PostgreSQL tourne et que `DATABASE_URL` (ou `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`,
   `POSTGRES_USER`, `POSTGRES_PASSWORD`) pointe vers lui. Avec Docker : `docker compose ps postgres`.
2. Après une mise à jour du code : sauvegarder (§ 4), puis redémarrer. Le serveur applique lui-même les migrations
   manquantes au démarrage ; un seul processus le fait à la fois. Pour le faire avant : `alembic upgrade head`.
   Version de la base : `alembic current` ; elle doit être celle de `alembic heads`.
3. Redémarrer le serveur, puis contrôler `/ready`.

**Revenir à la version précédente.**

1. Avant toute mise à jour : `python -m scripts.sauvegarder creer`, et noter la version en service (`git rev-parse HEAD`).
2. Si la nouvelle version pose problème : remettre l'ancienne (`git checkout <version notée>`), reconstruire
   (`docker compose up -d --build`) ou redémarrer, puis contrôler `/ready`. Les calculs confiés au processus de calcul
   attendent dans la base.
3. La base n'est jamais ramenée en arrière. Le journal écrit « plus récente que ce code : laissée telle quelle » et le site
   fonctionne, car une migration ne fait qu'ajouter.
4. Si le démarrage échoue avec `BaseIncompatible`, le message nomme ce qui manque : remettre la version récente, ou
   restaurer la sauvegarde de l'étape 1 (§ 4) ; ce qui a été saisi depuis est alors perdu.

Règle pour les développeurs : une migration ajoute (table, colonne facultative ou avec valeur par défaut). Une suppression
ou un changement de nom attend la version suivante, quand plus aucun code en service n'utilise l'ancien nom.

**Stockage.** `STORAGE_BACKEND` vaut `local` (dossier `STORAGE_LOCAL_ROOT`) ou `s3` (`S3_ENDPOINT_URL`,
`S3_BUCKET_NAME`, `S3_REGION_NAME`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`). `storage: unavailable` dans
`/ready` : compartiment absent, clés invalides ou service injoignable. Avec Docker : `docker compose ps minio`.

**Disque plein.** Les calculs, les journaux et le stockage local s'arrêtent tous quand le disque est plein. Alertes à
poser dans l'outil de supervision qui lit `/admin/metrics` (texte Prometheus) :

```yaml
- alert: DisquePresquePlein
  expr: hydropilot_disque_libre_octets / hydropilot_disque_total_octets < 0.10
  for: 10m
- alert: BaseEnForteCroissance
  expr: delta(hydropilot_base_octets[7d]) > 5e9
```

Les journaux des conteneurs sont limités par `docker-compose.yml` (5 fichiers de 10 Mo chacun). Hors Docker, la
rotation revient à la plateforme d'hébergement, qui lit la sortie standard du serveur.

## 4. Sauvegarde et restauration

`scripts/sauvegarder.py` copie la base et tous les fichiers (modèles, résultats, cartes), puis **relit** ce qu'il vient
d'écrire. Un fichier inchangé n'est rangé qu'une fois. Une sauvegarde interrompue garde le suffixe `.en_cours` : elle
n'est ni comptée ni restaurable, et peut être effacée.

| Besoin | Commande |
|---|---|
| Sauvegarder maintenant | `python -m scripts.sauvegarder creer` |
| Voir les sauvegardes | `python -m scripts.sauvegarder lister` |
| Relire la dernière | `python -m scripts.sauvegarder verifier` |
| Restaurer | `python -m scripts.sauvegarder restaurer <nom> --vers <dossier vide> [--base <adresse>]` |

**Avec Docker**, le service `sauvegarde` le fait chaque nuit à 2 h 30 (`SAUVEGARDE_HEURE`), garde les 14 dernières et la
première de chacun des 6 derniers mois (`SAUVEGARDE_RECENTES`, `SAUVEGARDE_MOIS`). Commandes à la main :
`docker compose exec sauvegarde python -m scripts.sauvegarder creer`. **Sans Docker**, planifier la première commande
(cron, planificateur de tâches) avec les variables d'environnement du serveur.

**Une copie hors de la machine est indispensable.** Le volume `sauvegardes` disparaît avec le disque du serveur. Le
recopier chaque jour ailleurs, sur un support chiffré : la base contient les adresses et les empreintes des mots de passe.
Le fichier `.env` n'est pas sauvegardé : garder les secrets dans un gestionnaire de mots de passe.

**Restaurer.** La commande refuse un dossier ou une base qui contient déjà des données, et une sauvegarde abîmée.

1. Arrêter le serveur et le processus de calcul.
2. PostgreSQL : créer une base vide, puis restaurer avec `--base postgresql://…/<base vide>` ; faire pointer
   `DATABASE_URL` vers elle. SQLite : la base est le fichier `base.sqlite3` du dossier restauré.
3. Fichiers : `stockage/` devient `STORAGE_LOCAL_ROOT`, ou se recopie dans le compartiment (`mc mirror stockage/ …`) ;
   `projets/` devient `projects/` (volume Docker `projets`).
4. Redémarrer, contrôler `/ready`, ouvrir un projet connu et ses résultats.

**Essai de restauration** : une fois par trimestre, dans un dossier et une base jetables. Une sauvegarde jamais restaurée
n'est pas une sauvegarde.

Alerte à poser :

```yaml
- alert: SauvegardeAbsente
  expr: hydropilot_derniere_sauvegarde_age_secondes > 129600   # 36 heures
```

État au 25/12/2026 : restauration après perte totale prouvée par les tests sur SQLite et stockage local. La partie
PostgreSQL et le service Docker sont écrits mais n'ont encore jamais tourné.

## 5. Rotation des secrets

Toujours : changer la valeur dans le gestionnaire de secrets de l'hébergeur, redémarrer le service, puis
contrôler `/ready`. Ne jamais écrire un secret dans le dépôt.

| Secret | Effet de la rotation |
| --- | --- |
| `SECRET_KEY` | Toutes les sessions sont fermées (chacun se reconnecte) et les liens envoyés par courriel (vérification, mot de passe oublié) deviennent invalides. Le serveur refuse les valeurs de développement en production |
| `POSTGRES_PASSWORD` / `DATABASE_URL` | Changer d'abord le mot de passe dans PostgreSQL, puis la variable, puis redémarrer |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Créer la nouvelle clé, la déployer, vérifier `/ready`, puis révoquer l'ancienne |
| `MAIL_PASSWORD` / `SMTP_PASSWORD` | Envoi des courriels (devis, vérifications) ; tester par un envoi |
| `TWILIO_AUTH_TOKEN` | Notifications WhatsApp, si elles sont activées |
| `ADMIN_PASSWORD` | Ne sert qu'à créer le premier super-administrateur quand il n'en existe aucun. Pour un compte existant, changer le mot de passe dans l'application. Tout site mis en ligne avant le 23/12/2026 doit changer le mot de passe administrateur (l'ancien était écrit dans le dépôt) |
| Clés d'API des clients (`hp_live_…`) | Conservées hachées : une clé perdue se révoque et se recrée, elle ne se relit pas |

### Site déployé avec `docker-compose.yml` avant le 25/12/2026

Ce fichier contenait la clé de session et les mots de passe de la base et de MinIO, et ouvrait leurs ports à
l'extérieur. Ces valeurs sont publiques : les remplacer toutes. Le serveur refuse désormais de démarrer avec elles.

1. Générer les trois valeurs (`openssl rand -hex 32`) et les écrire dans `.env` : `DOCKER_SECRET_KEY`,
   `DOCKER_POSTGRES_PASSWORD`, `DOCKER_MINIO_PASSWORD`.
2. Changer le mot de passe dans la base **avant** de redémarrer : PostgreSQL ne lit la variable qu'à la création
   du volume. `docker exec -it hydropilot-postgres psql -U hydropilot -c '\password hydropilot'`, puis saisir la
   valeur de `DOCKER_POSTGRES_PASSWORD`.
3. `docker compose up -d` recrée les conteneurs : MinIO prend son nouveau mot de passe, les ports se ferment, les
   sessions ouvertes aussi.
4. Contrôler `/ready`, puis, depuis une autre machine, que les ports 5432, 6379, 9000, 9001, 8025 et 1025 ne répondent plus.
5. Les données ont pu être lues pendant cette période : consulter les journaux et l'activité des comptes.

## 6. Réglages de sécurité à poser en production

| Variable | Valeur | Si elle manque |
|---|---|---|
| `MAIL_SERVER` (et `MAIL_USERNAME`, `MAIL_PASSWORD`) | serveur d'envoi | Aucun courriel : ni activation de compte, ni mot de passe oublié, ni avis de fin de calcul (la case n'apparaît pas). Le lien d'activation ne s'affiche plus à l'écran. |
| `ADRESSE_SITE` | adresse publique, `https://…` | Aucun lien ne part par courriel (activation, mot de passe oublié, changement d'adresse) ; le journal le dit. Avec Docker, la valeur par défaut `http://localhost:5000` ne vaut que sur la machine du serveur. Render la fournit lui-même. |
| `COOKIES_HTTPS` | `true` (défaut) | À mettre à `false` seulement pour un site servi en HTTP simple : sinon la connexion échoue. |
| `NB_PROXYS` | nombre de mandataires devant l'application, souvent `1` | À 0, tous les visiteurs ont l'adresse du mandataire et partagent le même compteur d'essais. Trop grand, un visiteur peut falsifier son adresse. |

Un utilisateur bloqué par « Trop de tentatives » attend un quart d'heure ; redémarrer l'application remet les compteurs à zéro.
Une erreur affichée avec une référence se retrouve dans le journal : `docker compose logs web | grep <référence>`.

## 7. Ce qui manque encore

Suivi des erreurs (Sentry), outil de supervision qui envoie les alertes des § 3 et 4, copie des sauvegardes hors de la
machine, mandataire inverse devant `/health` et `/ready` : voir la phase 4 de
[13_ROADMAP_SAAS.md](13_ROADMAP_SAAS.md).
