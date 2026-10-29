# Grille Tarifaire & Définition Métier des Plans — HydroPilot SaaS

> **Version** : 2.0 (Refonte métier AEP & segmentation par la valeur d'exploitation)  
> **Date** : Octobre 2026  
> **Cible de mise en œuvre** : Phase 3 (Monétisation, Feature Gating & Quotas)  
> **Zone monétaire principale** : Dinars Algériens (DZD) pour le marché national

---

## 1. Principes Directeurs de la Segmentation

HydroPilot n'adopte pas une tarification purement informatique basée sur des volumes de calcul, mais une **segmentation rigoureuse par finalité métier** :

1. **L'Étudiant ou le Chercheur** recherche la validation des lois physiques (Hazen-Williams, Darcy-Weisbach) et l'extraction de séries temporelles brutes pour ses travaux de recherche ou travaux pratiques. Il n'a aucun réseau physique sous pression ni livrable contractuel.
2. **Le Bureau d'Études (BET)** vend une prestation d'ingénierie intellectuelle : dimensionnement de réseaux neufs, réhabilitation, calcul du diamètre économique, scénario de défense incendie et remise d'un rapport officiel certifié pour la DRE ou le maître d'ouvrage. Il n'a pas de facture d'électricité de pompage à payer ni d'équipes d'astreinte de nuit.
3. **L'Exploitant de Réseau ou la Régie (Entreprises de gestion des eaux et régies communales)** gère l'outil industriel 24h/24 : il subit la facture énergétique des stations de refoulement, doit moduler le pompage pendant les 4 heures de pointe tarifaire, gérer les fuites de sectorisation (DMA) et alerter en direct ses équipes d'astreinte en cas de casse.

---

## 2. Version Démo (Essai 14 jours) & Matrice Comparative des Niveaux de Service

### 2.0 Version Démo (Accès d'Évaluation Neutre)
Pour permettre à tout nouvel utilisateur de découvrir la puissance du moteur sans friction d'auto-classification prématurée, une **Version Démo** est activée par défaut :
* **Durée** : **14 jours** à compter de l'inscription (prolongeable par l'administrateur de plateforme).
* **Taille de réseau** : **1 500 nœuds** maximum (calibré pour tester de véritables réseaux sectorisés DMA réels).
* **Fonctionnalités incluses** : Moteur EPANET 2.2 complet, cartographie interactive, diagnostic de pression (plage 20 à 70 mCE), calcul des chemins critiques.
* **Issue de l'essai** : À l'issue des 14 jours ou pour les besoins de production avancés, l'utilisateur est invité à choisir sa formule définitive parmi les 3 profils ci-dessous :

### 2.1 Matrice des Formules Définitives

| Critères & Droits | **1. Académique & Recherche** | **2. Bureau d'Études (BET)** | **3. Régies & Exploitants** |
|---|---|---|---|
| **Cible professionnelle** | Universités, labos de recherche, étudiants AEP | Cabinets d'ingénierie, BET hydraulique, consultants | Entreprises de gestion des eaux et régies communales |
| **Tarif d'accès** | **0 DZD / mois** (Usage non commercial) | **35 000 DZD / mois** (ou 350 000 DZD / an) | **Sur consultation / Convention annuelle** |
| **Mode de commande** | Email académique obligatoire (gating anti-abus sans webmail) | Souscription sur Bon de Commande / Devis proforma | Bon de commande public, marché ou convention annuelle |
| **Comptes utilisateurs** | 1 compte chercheur | 5 comptes ingénieurs d'études | Multi-comptes illimité par agence/direction |
| **Projets actifs** | 3 projets simultanés max (rotation/suppression) | 25 projets actifs simultanés | Projets illimités |
| **Plafond nœuds par réseau** | 150 nœuds | 1 500 nœuds | Illimité (plusieurs dizaines de milliers de nœuds) |
| **Simulations simultanées** | 1 calcul à la fois | 3 calculs simultanés | Illimité avec file prioritaire dédiée |
| **Moteur EPANET de base** | Inclus | Inclus | Inclus |
| **Export séries brutes (CSV/XLS)**| Inclus | Inclus | Inclus |
| **Filigrane des rapports** | *"Usage Pédagogique — Non contractuel"* | Aucun (Logo du Bureau d'Études) | Aucun (Logo officiel de l'exploitant/régie) |
| **Analyse des chemins critiques** | ❌ Non inclus | Inclus (Identification des goulots) | Inclus (Identification des goulots) |
| **Prescriptions de redimensionnement (DN)** | ❌ Non inclus | Inclus (Diamètres normalisés) | Inclus (Diamètres normalisés) |
| **Rapports d'ingénierie certifiés** | ❌ Non inclus | Inclus (PDF Haute Résolution sans filigrane) | Inclus (PDF Haute Résolution sans filigrane) |
| **Optimisation énergétique du pompage**| ❌ Exclu (Non pertinent) | ❌ Exclu (Non pertinent) | **Inclus en exclusivité** (Pointe/Pleine/Creuse) |
| **Simulation de variantes futures** | ❌ Exclu | ❌ Exclu | **Inclus en exclusivité** (Scénarios de renforcement) |
| **Intelligence décisionnelle multi-agents** | ❌ Exclu | Diagnostic standard | **Inclus en exclusivité** (Consensus pression / énergie) |
| **Audits et journaux d'exploitation** | ❌ Exclu | Synthèse technique | **Inclus en exclusivité** (Dossiers décideurs) |
| **Support & Accompagnement** | Communauté / Documentation | Support technique par email (< 48h) | Accompagnement sur site, formation et calage |

---

## 3. Matrice Technique des Droits (Feature Gating)

Dans le moteur SaaS HydroPilot (`core/quotas.py`), chaque organisation est rattachée à un code de plan métier :
- `education` (ou `academique`)
- `bet` (ou `pro`)
- `exploitation` (ou `entreprise`)

Les fonctionnalités sont soumises aux drapeaux booléens suivants :

```python
PLAN_FEATURES = {
    'education': {
        'display_name': 'Académique & Recherche',
        'can_use_critical_paths': False,
        'can_use_energy_sonelgaz': False,
        'can_use_whatsapp_alerts': False,
        'official_reports': False,  # filigrane automatique
        'max_nodes': 150,
        'max_projects': 3,
        'concurrent_simulations': 1,
    },
    'bet': {
        'display_name': "Bureau d'Études (BET)",
        'can_use_critical_paths': True,
        'can_use_energy_sonelgaz': False,
        'can_use_whatsapp_alerts': False,
        'official_reports': True,
        'max_nodes': 1500,
        'max_projects': 25,
        'concurrent_simulations': 3,
    },
    'exploitation': {
        'display_name': 'Régies & Exploitants AEP',
        'can_use_critical_paths': True,
        'can_use_energy_sonelgaz': True,
        'can_use_whatsapp_alerts': True,
        'official_reports': True,
        'max_nodes': None,
        'max_projects': None,
        'concurrent_simulations': None,
    },
}
```

---

## 4. Modalités de Règlement et Cadre Local Algérien

1. **Plan Académique** : Validation stricte sur email institutionnel universitaire (`@univ-*.dz`, `@usthb.dz`, `@esi.dz`, `@*.edu`, etc.) avec interdiction des webmails grand public (`gmail`, `yahoo`, etc.) et filigrane légal dissuasif sur les rapports.
2. **Plan Bureau d'Études** : Règlement sur Bon de Commande / Devis proforma avec transmission de clé d'activation et virement bancaire interbancaire (BNA).
3. **Plan Régies & Exploitants** : Établissement de conventions annuelles de service public, bons de commande administratifs ou contrats de maintenance selon les procédures de passation de marchés en vigueur.

---

## 5. Cycle de Vie des Licences B2B & Règle d'Activation

Pour éliminer toute ambiguïté commerciale et respecter les plannings de déploiement des clients :
1. **Émission & Transmission (`🟡 Clé transmise`)** : Dès validation du bon de commande par la Direction Commerciale (SuperAdmin), la clé officielle (`HP-LIC-{PLAN}-{ANNEE}-{TOKEN}`) est générée et notifiée au client par courriel. Le statut indique clairement que la clé est transmise mais non encore activée.
2. **Activation Effective par le Client (`🟢 Licence active`)** : Le client dispose d'un bouton d'activation 1-clic dans son espace *Licence & Facturation*. C'est **ce clic qui déclenche formellement le compteur des 365 jours d'abonnement**, horodatant la date exacte de mise en service.
3. **Délai de grâce d'activation (30 jours)** : Pour éviter qu'une licence reste dormante indéfiniment, la clé doit être activée sous 30 jours maximum. Passé ce délai, le décompte annuel s'enclenche automatiquement au 31ᵉ jour.
