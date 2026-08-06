# PROGRAMME DE FORMATION INTENSIF
## Maîtrise de la Power Platform : De l'Écosystème à l'Automatisation Hybride

### De la Découverte à l'Autonomie (3 Jours - 18 Heures)

**Intervenant :** [Nom du Formateur]
**Version :** 1.1
**Date :** [Date de la session]
**Référence :** PA-ECOSYS-3D

*Ce document constitue le guide officiel du stagiaire pour la durée complète de la formation.*

---

# Sommaire

1. Fiche Technique de la Formation
2. **JOUR 1 : L'Écosystème Power Platform & Fondamentaux**
   - 1.1 Introduction et Création des comptes
   - 1.2 Cartographie de la Power Platform (Schémas)
   - 1.3 Deep Dive : Power Apps, Power Automate, Power BI, Copilot Studio
   - 1.4 L'IA dans la Power Platform (AI Builder & Copilot)
   - 1.5 Cadre de travail et Exemples concrets métiers
3. **JOUR 2 : Ateliers Pratiques Guidés**
   - 2.1 Atelier 1 : Automatisation Cloud (Génération de bilan)
   - 2.2 Atelier 2 : Automatisation Desktop (Traitement de courriers locaux)
   - 2.3 Atelier 3 : Automatisation Hybride (Fichiers locaux et Cloud)
4. **JOUR 3 : Projet de Fin de Formation (TP d'Auto-évaluation)**
   - 3.1 Cahier des charges du TP global
   - 3.2 Critères d'évaluation et Grille de notation
5. **Ressources & Prochaines Étapes (Certification PL-900)**

---

# 1. Fiche Technique de la Formation

| **Élément** | **Détail** |
| :--- | :--- |
| **Titre** | Maîtrise de la Power Platform : De l'Écosystème à l'Automatisation Hybride |
| **Durée totale** | 3 Jours (Soit 18 heures réelles de formation) |
| **Rythme** | 6 heures par jour (Pauses thé/café et déjeuner incluses dans la journée) |
| **Public ciblé** | - Assistants de direction et secrétariat.<br>- Comptables et contrôleurs de gestion.<br>- Chargés de projets et analystes fonctionnels.<br>- Toute personne souhaitant automatiser et déléguer ses tâches répétitives. |
| **Prérequis** | - Maîtrise de l'environnement Windows (gestion des dossiers et fichiers).<br>- Connaissances de base d'Outlook, Excel et SharePoint.<br>- Avoir un compte Microsoft 365 avec une licence Premium valide. |
| **Objectif Pédagogique** | Comprendre l'interaction des outils Microsoft, savoir analyser un processus métier, et concevoir des flux automatisés cloud, locaux, et hybrides de A à Z. |
| **Méthode pédagogique** | 20% Théorie / 30% Démonstrations / 50% Pratique (Mode "Hands-on" / Apprenant aux commandes). |

---

# JOUR 1 : L'Écosystème Power Platform & Fondamentaux (6h)

*Objectif de la journée : Comprendre l'environnement global, configurer son espace de travail, et identifier le bon outil pour chaque problématique métier.*

## 1.1 Introduction et Création des comptes (1h)
* **Qu'est-ce que le "Low-Code / No-Code" ?** Démystification de la programmation visuelle, accessibilité aux "Citizen Developers".
* **L'écosystème Microsoft 365 :** Pourquoi la Power Platform est le chef d'orchestre de la transformation digitale.
* **TP de configuration :**
  * Connexion aux portails `make.powerautomate.com` et `make.powerapps.com`.
  * Téléchargement, installation et configuration de **Power Automate Desktop (PAD)**.
  * Vérification des licences et découverte de l'environnement par défaut et de **Dataverse**.

## 1.2 Cartographie de la Power Platform (1h)

Il est indispensable de visualiser comment les outils communiquent entre eux. La Power Platform repose sur des fondations solides : **Azure** (le moteur cloud), **Dataverse** (la base de données sécurisée), et les **Connecteurs** (les ponts vers les autres applications).

```mermaid
graph TD
    subgraph Core [Fondations de la Plateforme]
        D[Dataverse]
        C[Connecteurs]
    end
    
    PBI[Power BI]
    PA[Power Apps]
    PAUT[Power Automate]
    CS[Copilot Studio]
    PP[Power Pages]
    
    D <--> PBI
    D <--> PA
    D <--> PAUT
    D <--> CS
    D <--> PP
    
    C <--> PBI
    C <--> PA
    C <--> PAUT
    C <--> CS
    C <--> PP
    
    style Core fill:#f9f9f9,stroke:#333,stroke-width:2px
```

**Le Schéma de pensée pour choisir son outil :**

```text
[ PROBLÈME MÉTIER IDENTIFIÉ ]
              |
              v
    [ Besoin d'analyser des données complexes ? ] ---> OUI ---> Power BI
              |
             NON
              |
              v
    [ Besoin d'une interface web/mobile pour la saisie ? ] ---> OUI ---> Power Apps
              |
             NON
              |
              v
    [ Besoin d'automatiser une tâche sans interface ? ] ---> OUI ---> Power Automate
              |
             NON
              |
              v
    [ Besoin d'un agent virtuel (chatbot) intelligent ? ] ---> OUI ---> Copilot Studio
              |
             NON
              |
              v
    [ Besoin d'un site web sécurisé pour des clients externes ? ] ---> OUI ---> Power Pages
```

## 1.3 Deep Dive : Détail de chaque outil et Mécanique (2h)

### A. Power Automate (Cloud Flows)
* **Définition :** Le moteur d'orchestration qui relie des centaines d'applications entre elles via le web (M365, Salesforce, SAP, etc.).
* **Schéma logique :**
  `[DÉCLENCHEUR (Ex: Nouveau Mail)] -> [ACTION 1: Extraire Données] -> [ACTION 2: Condition] -> [ACTION 3: Créer ligne Excel]`
* **Cas d'usage :** Processus réalisables *via des API web*. Ne manipule pas directement le disque dur local.

### B. Power Automate (Desktop Flows - RPA)
* **Définition :** La Robotic Process Automation (RPA). Un robot qui interagit avec votre ordinateur comme un humain (clics, clavier, logiciels legacy, fichiers locaux).
* **Schéma logique :**
  `[ DÉCLENCHEUR ] -> [ VARIABLE D'ENTRÉE ] -> [ ACTION : Ouvrir ERP local ] -> [ VARIABLE DE SORTIE ]`
* **Cas d'usage :** Utilisé quand le logiciel métier n'a pas d'API web (logiciels "vieillissants"), ou pour traiter des fichiers locaux.

### C. Power Apps
* **Définition :** Création d'applications métiers (Canvas ou Model-driven) sur mesure.
* **Cas d'usage :** Remplacer les formulaires papier ou les fichiers Excel partagés par une vraie application sécurisée et responsive.

### D. Power BI
* **Définition :** Outil puissant de Business Intelligence et de Data Visualisation.
* **Cas d'usage :** Analyser et présenter les données consolidées via des tableaux de bord interactifs.

### E. Copilot Studio & Power Pages
* **Copilot Studio :** Création de chatbots IA alimentés par les données de l'entreprise (Support RH, IT).
* **Power Pages :** Création de portails web externes interactifs.

## 1.4 L'IA dans la Power Platform (30 min)
* **AI Builder :** Intégration de modèles d'IA préconçus (extraction de texte depuis des factures, analyse de sentiment, prédiction).
* **Copilot :** L'assistant IA génératif de Microsoft. Comment utiliser le langage naturel pour générer des flux Power Automate ou des applications Power Apps ("Crée-moi un flux qui...").

## 1.5 Exemples concrets d'automatisation par métier (1h30)

*Brainstorming interactif et analyse de cas réels :*

| Contexte Métier | Outil(s) utilisé(s) | Scénario Concret d'Automatisation |
| :--- | :--- | :--- |
| **Secrétariat / Assistanat** | PAD + Cloud | **Courrier :** Réception d'un mail avec facture ; le Cloud appelle le Desktop qui l'imprime automatiquement et la classe dans un dossier réseau spécifique. |
| **Comptabilité / Finance** | Cloud | **Clôture / Bilan :** Chaque vendredi, un flux Cloud compile les nouvelles transactions d'un SharePoint et envoie un rapport récapitulatif par Teams au DAF. |
| **Ressources Humaines** | Power Apps + Cloud | **Onboarding :** Une application (Power Apps) permet de saisir les infos du nouvel arrivant. Un flux Cloud provisionne les comptes IT, envoie les emails et génère le contrat PDF. |
| **Service Commercial** | PAD | **Saisie CRM :** Le robot Desktop lit un tableau Excel local et saisit automatiquement les informations client dans un ancien logiciel de gestion (sans API), en imitant les clics de l'utilisateur. |

---

# JOUR 2 : Ateliers Pratiques Guidés (6h)

*Objectif de la journée : "Mettre les mains dans le cambouis". Réalisation de 3 cas pratiques progressifs avec accompagnement pas-à-pas.*

## 2.1 Atelier 1 : Automatisation Cloud pure (Génération de Rapport) - 1h30

**Contexte :**
Vous gérez une boutique en ligne. Chaque matin, vous recevez un e-mail normé ayant pour objet "Ventes du jour". Vous devez extraire le chiffre d'affaires (CA) du corps de cet e-mail et l'inscrire automatiquement dans un tableau Excel en ligne (OneDrive/SharePoint) pour l'historique.

**Étapes de la solution :**
1. **Déclencheur :** *Lors de l'arrivée d'un nouvel e-mail (V3)* -> Filtrer l'objet sur "Ventes du jour".
2. **Nettoyage :** Utiliser l'action *HTML to Text* sur le "Corps" de l'e-mail.
3. **Extraction :** Utiliser *Correspondance d'expression régulière* (Regex) ou des fonctions de texte (`split()`) pour isoler le montant (ex: extraire "1500" de "Le CA est de 1500€").
4. **Stockage :** *Ajouter une ligne dans un tableau* (Connecteur Excel Online). Sélectionner le fichier, le tableau, et mapper la valeur extraite dans la colonne "Chiffre d'Affaires".

> `[INSÉRER CAPTURE D'ÉCRAN : Le flux cloud avec les 4 étapes décrites]`

## 2.2 Atelier 2 : Automatisation Desktop (Traitement de Fichiers Locaux) - 2h

**Contexte :**
Dans `C:\Formation\Courriers_A_Traiter`, vous avez 5 fichiers texte (.txt) contenant des adresses clients mal formatées. Le robot Desktop doit lire chaque fichier, convertir le contenu en majuscules, et sauvegarder le résultat dans `C:\Formation\Courriers_Traites`.

**Étapes de la solution (sur Power Automate Desktop) :**
1. **Initialisation :** S'assurer que les dossiers existent sur le disque `C:`.
2. **Lecture des fichiers :** *Obtenir les fichiers dans le dossier* -> Chemin : `C:\Formation\Courriers_A_Traiter`.
3. **Itération (Boucle) :** *Pour chaque* fichier trouvé dans la liste `%Files%`.
   * *Actions dans la boucle :*
     * *Lire le texte du fichier* : `%CurrentItem.FullName%`.
     * *Modifier le texte* : Convertir en majuscules (stocké dans `%Texte_Maj%`).
     * *Écrire le texte dans un fichier* : Chemin `C:\Formation\Courriers_Traites\%CurrentItem.Name%`, Contenu `%Texte_Maj%`.
4. **Finalisation :** Action *Afficher un message* -> "Traitement de tous les fichiers terminé avec succès !".

> `[INSÉRER CAPTURE D'ÉCRAN : La boucle "Pour chaque" dans PAD avec ses sous-actions]`

## 2.3 Atelier 3 : Le Cas Hybride (Le "Pont" Cloud ↔ Desktop) - 2h30

**Contexte :**
Lorsqu'un contrat signé (PDF) est reçu par e-mail, il doit être sauvegardé d'abord sur un serveur local sécurisé, puis déposé sur une bibliothèque SharePoint pour l'équipe juridique.

**Étapes de la solution :**
1. **Côté Desktop (Préparation) :**
   * Créer un flux PAD avec une **Variable d'Entrée** (type Texte ou Fichier) pour recevoir le nom du document.
   * Action pour sauvegarder ou déplacer le fichier localement dans `C:\Contrats_Signes`.
   * Créer une **Variable de Sortie** pour confirmer le chemin exact du fichier traité au Cloud.
2. **Côté Cloud (L'orchestrateur) :**
   * Déclencheur Outlook (Filtre objet : "Contrat Signé" + Option "Inclure les pièces jointes").
   * Boucle sur les pièces jointes.
   * Action *Exécuter un flux de bureau* via la passerelle de données (Data Gateway). Transfert des informations de la pièce jointe au robot.
   * Action SharePoint *Créer un fichier* en utilisant le contenu validé pour l'archiver dans le cloud.

> `[INSÉRER CAPTURE D'ÉCRAN : Le flux Cloud montrant l'action d'appel du flux Desktop (Run a flow built with Power Automate for desktop)]`

---

# JOUR 3 : Projet de Fin de Formation (TP d'Auto-évaluation) - 6h

*Objectif de la journée : Mise en situation réelle. L'apprenant conçoit et déploie une solution de A à Z. Le formateur intervient uniquement comme superviseur ou pour le déblocage technique (coaching).*

## 3.1 Cahier des charges : "Gestion Automatisée des Retours Clients"

**Scénario d'entreprise :** Vous êtes analyste fonctionnel au Service Après-Vente. Lorsqu'un client envoie un e-mail avec le mot "RETOUR" et une photo en pièce jointe, le traitement manuel prend trop de temps. Vous devez concevoir un processus automatisé hybride.

**Exigences techniques (User Stories) :**
1. **Écoute Cloud :** Surveillance de la boîte de réception (votre adresse pour le TP).
2. **Traitement Local (RPA obligatoire) :** À la réception, un robot Desktop doit être appelé pour enregistrer physiquement l'image sur le poste dans `C:\SAV_Photos\` en y ajoutant la date du jour au nom de fichier.
3. **Archivage Cloud :** Cette même photo doit être uploadée dans le dossier SharePoint "Preuves_SAV".
4. **Communication :** Le client doit recevoir un e-mail automatique contenant un accusé de réception stylisé (HTML) :
   *"Bonjour, nous avons bien reçu votre signalement. L'analyse est en cours. Votre numéro de dossier est le : [ID de l'e-mail généré]."*
5. **Gestion des erreurs (Bonus) :** Si l'e-mail n'a pas de pièce jointe, envoyer une réponse demandant la photo et stopper le flux.

## 3.2 Critères d'évaluation et Grille de notation

Le TP sera évalué en fin de journée via une démonstration "en direct" (Envoi d'un mail de test).

| Critère d'évaluation | Poids | Description et Attentes | Résultat |
| :--- | :---: | :--- | :---: |
| **Architecture et Logique** | 20% | Bonne compréhension de la séparation Cloud/Desktop. Création des dossiers préalables. | [ ] |
| **Déclencheur & Filtrage** | 15% | Déclencheur e-mail optimisé (filtre objet fonctionnel, gestion des pièces jointes activée). | [ ] |
| **Le Pont Hybride** | 25% | Passage correct des variables (variables d'entrée/sortie) entre le flux Cloud et le Desktop. | [ ] |
| **Action RPA (Desktop)** | 20% | Sauvegarde effective du fichier dans `C:\SAV_Photos\` avec un renommage correct (ex: ajout date). | [ ] |
| **Finalisation Cloud** | 20% | Upload SharePoint réussi et mail HTML de réponse formaté correctement avec variables dynamiques. | [ ] |
| **Autonomie & Débogage** | Bonus | Capacité à lire les logs d'erreurs et à corriger les bugs sans aide majeure. | [ ] |

---

# 5. Ressources & Prochaines Étapes

Pour aller plus loin après cette formation :
1. **Communauté Microsoft :** [Power Automate Community](https://powerusers.microsoft.com/t5/Microsoft-Power-Automate/ct-p/MPACommunity)
2. **Documentation Officielle :** Microsoft Learn pour la Power Platform.
3. **Certification Recommandée :** Se préparer à l'examen **PL-900 (Power Platform Fundamentals)** pour valider officiellement ses acquis.
4. **Gouvernance :** Sensibilisation au Centre d'Excellence (CoE) Starter Kit pour administrer la plateforme.

---

*Fin du document de formation. Félicitations pour votre engagement vers l'automatisation et l'efficience !*
