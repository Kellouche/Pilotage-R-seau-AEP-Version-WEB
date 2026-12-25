# Audit de sécurité

> **Projet** : HydroPilot SaaS (AEP) · **Auteur** : Dr Abdelhakim KELLOUCHE
> **Date de création** : 2026-12-25 · **Date de modification** : 2026-12-25
> **Objet** : relecture de l'application selon les chapitres de l'OWASP ASVS 4.0, niveau 2. Ce document dit ce qui a été
> vérifié, ce qui a été corrigé et ce qui reste. Il ne remplace pas un test d'intrusion par un tiers.

**Méthode** : lecture du code, tests automatisés, essais dans le navigateur avec un modèle piégé. L'audit porte sur le code :
aucun serveur en ligne, aucune base PostgreSQL et aucun conteneur Docker réel n'ont été examinés.

## 1. Défauts trouvés et corrigés le 25/12/2026

| Gravité | Défaut | Correction | Preuve |
|---|---|---|---|
| Haute | Un fichier `.inp` dont un nœud porte une balise pour nom exécutait du code dans le navigateur de la personne qui ouvrait l'atelier ou les résultats | Toute valeur du modèle s'affiche comme du texte (script des panneaux, légende des plans, alertes d'import) | `tests/test_identifiants_pieges.py` ; essai du modèle piégé sur l'atelier, les résultats, la galerie, la note et la qualité du modèle |
| Haute | Composition Docker : mots de passe écrits dans le dépôt, ports de la base, du cache et du stockage ouverts | Secrets obligatoires dans `.env`, ports limités à la machine ; valeurs publiées refusées en production | `tests/test_app_config.py` ; procédure : [runbook § 5](16_RUNBOOK_PLATEFORME.md) |
| Haute | Sans serveur de courriel, le lien d'activation s'affichait à l'écran, même en production | Le lien ne s'affiche plus qu'en développement | `tests/test_protections.py` |
| Moyenne | Nombre d'essais de connexion illimité | 10 essais par quart d'heure depuis un poste, 50 par compte | `tests/test_protections.py` |
| Moyenne | Un compte désactivé, ou dont le mot de passe venait de changer, gardait ses sessions ouvertes | La session est liée à l'état du compte et au mot de passe | `tests/test_protections.py` |
| Moyenne | Adresse et mot de passe modifiables sans le mot de passe actuel | Mot de passe actuel exigé | `tests/test_protections.py` |
| Moyenne | Nouvelle adresse de connexion prise en compte sans vérification : une faute de frappe fermait le compte à son titulaire | Lien de confirmation envoyé à la nouvelle adresse ; l'ancienne est prévenue du changement | `tests/test_changement_adresse.py` |
| Moyenne | Écritures possibles depuis un autre site avec la session ouverte | Cookies `SameSite=Lax` ; écriture refusée si le navigateur la déclare venue d'un autre site | `tests/test_protections.py` |
| Moyenne | Réponses d'erreur contenant chemins du serveur ou texte SQL, parfois renvoyées comme une page | Référence à l'écran, détail dans le journal | `tests/test_erreurs_publiques.py` |
| Faible | Justificatif d'un bon de commande : tout fichier accepté ; durée négative ou illisible | PDF, PNG ou JPG reconnus au contenu, 10 Mo ; durée de 1 à 60 mois | `tests/test_erreurs_publiques.py` |
| Haute | Console d'administration : le nom d'une organisation, choisi par le client, était écrit dans un `onclick` ; un nom piégé exécutait du code dans la session de l'administrateur, une simple apostrophe cassait le bouton | Arguments en `data-args`, plus aucun script dans les pages, `script-src 'self'` | `tests/test_console_noms_pieges.py` |
| Haute | Réglages d'un calcul : un utilisateur connecté pouvait, en appelant directement `/run_web_simulation` (route supprimée le 25/12/2026), faire lire le modèle d'une autre organisation et faire écrire hors de son projet ; un nom de scénario contenant « ../ » écrivait aussi ailleurs | Chemins fixés par le serveur seul, scénario limité au catalogue, noms de fichiers bornés au dossier | `tests/test_reglages_sans_chemin.py` |
| Haute | Mot de passe oublié : le lien envoyé au client reprenait l'en-tête `Host` de la demande. Quelqu'un connaissant l'adresse d'un client pouvait lui faire envoyer un vrai courriel menant, jeton compris, à son propre site ; un clic lui donnait le compte | Lien bâti sur le réglage `ADRESSE_SITE` ; sans lui, aucun lien ne part en production | `tests/test_adresse_site.py` |
| Haute | Devis, proforma et bon de commande en PDF : une balise image dans le nom d'une organisation faisait ouvrir au serveur le fichier ou l'adresse cités ; un simple « < » empêchait le document de se créer | Textes du client écrits tels quels | `tests/test_pdf_textes_clients.py` |
| Moyenne | Licence : une clé achetée par une organisation en activait n'importe quelle autre, autant de fois que voulu ; une licence créée par l'administrateur repartait pour toute sa durée quand le client saisissait sa clé | Clé liée à son organisation, durée comptée une seule fois | `tests/test_licence_une_organisation.py` |
| Moyenne | Utilisateur membre de deux organisations : celle où partaient ses imports dépendait de l'ordre rendu par la base | Toujours la première rejointe | `tests/test_licence_une_organisation.py` |
| Moyenne | Connexion : un lien piégé (`?next=///site`) faisait quitter HydroPilot juste après une vraie connexion | Seul un chemin de ce site est suivi | `tests/test_adresse_site.py` |
| Faible | Mot de passe oublié : la réponse attendait le serveur de courriel pour les seuls comptes existants, ce qui les révélait au chronomètre | Courriel envoyé en arrière-plan | `tests/test_adresse_site.py` |
| Faible | Export d'une figure : une taille de texte démesurée produisait une image de 300 millions de pixels | 4 à 40 points | `tests/test_figures_demande.py` |
| Faible | Données brutes CSV : un identifiant du modèle commençant par « = » devenait une formule à l'ouverture dans un tableur | Apostrophe ajoutée, nombres inchangés | `tests/test_csv_formules.py` |
| Faible | Adresses de courriel des clients en clair dans le journal de production | Masquées (`p…@domaine`) | `tests/test_journalisation.py` |
| Faible | En-têtes de sécurité absents | `nosniff`, `SAMEORIGIN`, politique de contenu, HSTS en production sous HTTPS | `tests/test_protections.py` |

## 2. État par chapitre

« Conforme » : relu et couvert par un test ou un essai. « Partiel » : la réserve est dans la colonne de droite.

| Chapitre ASVS | État | Constat et réserve |
|---|---|---|
| V1 Architecture | Partiel | Décisions tracées dans `docs/adr/` ; pas d'analyse de menaces formelle |
| V2 Authentification | Partiel | Argon2, essais limités, liens signés à durée limitée. Longueur minimale de 8 caractères, inférieure aux 12 du niveau 2 ; pas de second facteur ; pas de contrôle des mots de passe déjà divulgués |
| V3 Sessions | Partiel | Cookies protégés, fermeture au changement de mot de passe. Pas de liste des sessions ouvertes ; déconnexion possible par simple lien |
| V4 Contrôle d'accès | Conforme | Garde commune sur projets et travaux, filtre par organisation, 404 pour toute ressource d'un tiers (ADR 0002) |
| V5 Entrées et sorties | Partiel | Requêtes paramétrées, pas d'exécution de texte, sorties échappées, scripts écrits dans les pages refusés par le navigateur |
| V6 Chiffrement | Partiel | Mots de passe hachés, jetons signés. Chiffrement des disques et des sauvegardes : à la charge de l'hébergement |
| V7 Erreurs et journaux | Partiel | Détail au journal seulement ; actions sensibles tracées. Pas d'envoi d'alerte |
| V8 Données personnelles | Partiel | Export et effacement du compte. Registre et contrat type à rédiger |
| V9 Communications | Non vérifié | HTTPS assuré par le mandataire, à contrôler sur le serveur réel |
| V10 Code malveillant | Partiel | Dépendances figées et contrôlées en CI ; `flask-cors`, inutilisé, retiré |
| V11 Logique métier | Partiel | Quotas par offre, durée et montant bornés ; calculs, exports et imports limités par compte (`tests/test_limite_actions.py`). Pas de limite sur les simples lectures |
| V12 Fichiers | Conforme | Nom nettoyé, taille limitée à 16 Mo, contenu contrôlé, chemins bornés à la racine du stockage |
| V13 API | Non concerné | Pas encore de clés d'API |
| V14 Configuration | Partiel | Production refusée avec un secret absent ou publié. Aucune page servie ne charge de script, de style ou de police chez un tiers, et le navigateur le refuse. Des gabarits abandonnés (`index.html`, `epanet_report_modal.html`, `config_prototype.html`) le font encore, sans être servis |

## 3. Ce qui reste

**À décider par le propriétaire**

- Longueur minimale du mot de passe portée à 12 caractères ; second facteur pour les administrateurs.
- Inscription : la page dit qu'une adresse a déjà un compte. Répondre toujours la même chose protège les adresses,
  mais aide moins la personne qui a oublié son inscription.
- Annulation d'une inscription non activée : possible pour qui connaît l'adresse. Elle n'efface qu'un compte jamais utilisé.
- Référence d'un bon de commande : unique pour tout le site, le message de refus révèle donc qu'elle existe ailleurs.
- Test d'intrusion par un tiers avant le lancement commercial.

**À faire sans décision**

- Les compteurs (essais de connexion, calculs, fichiers) sont propres à chaque processus : les partager par Redis si le site tourne sur plusieurs processus.

## 4. À régler sur le serveur

`MAIL_SERVER` (sans lui, aucun compte ne peut s'activer), `ADRESSE_SITE` (sans elle, aucun lien ne part), `COOKIES_HTTPS`, `NB_PROXYS` : voir le
[runbook § 6](16_RUNBOOK_PLATEFORME.md).
