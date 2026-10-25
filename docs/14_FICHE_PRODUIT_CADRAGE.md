# Fiche Produit & Cadrage Stratégique — HydroPilot SaaS

> **Version** : 1.0 (Phase 0.5)  
> **Date** : Octobre 2026  
> **Statut** : Document de référence validé  

---

## 1. Vision et Proposition de Valeur

### 1.1 Constat Métier
L'exploitation et le pilotage des réseaux d'Alimentation en Eau Potable (AEP) reposent historiquement sur des outils desktop mono-utilisateurs (EPANET, extensions SIG complexes), souvent isolés sur les postes de travail d'experts. Cette situation crée :
- Des ruptures de collaboration entre le bureau d'études et les équipes de terrain.
- Une absence de centralisation des scénarios et des historiques de simulation.
- Une difficulté à concilier en temps réel contraintes de pression minimale de service et optimisation de la facture énergétique des stations de pompage.

### 1.2 Notre Mission
**HydroPilot** transforme le pilotage hydraulique en une plateforme SaaS collaborative et intuitive :
> *"Permettre à chaque exploitant et ingénieur de réseau AEP de diagnostiquer, simuler et optimiser ses réseaux en quelques clics dans son navigateur, avec la rigueur d'un moteur certifié et l'éclairage explicable d'une intelligence multi-agents."*

---

## 2. Personas Cibles

| Persona | Profil & Contexte | Pain Points principaux | Ce que HydroPilot lui apporte |
|---|---|---|---|
| **1. Ingénieur Exploitation AEP** | Régie publique municipale, opérateur délégataire (Suez, Saur, Veolia, ADE). | Gestion des plaintes de pression, coupures, difficultés à anticiper l'impact d'une manœuvre. | Cartographie interactive instantanée, détection visuelle des branches critiques, scénarios rapides. |
| **2. Chef de Projet Bureau d'Études** | Société d'ingénierie conseil, schéma directeur AEP. | Traitement manuel de volumineux exports EPANET, génération laborieuse de rapports d'audit. | Pipeline d'analyse automatique, graphiques haute résolution (300 DPI), audit d'aide à la décision prêt à l'emploi. |
| **3. Responsable Énergie & Climat** | Direction technique, gestionnaire de patrimoine infrastructures. | Coût élevé de l'électricité de pompage, surpressions nocturnes créant des fuites. | Agent Énergie dédié, scoring de non-conformité combinée pression/vitesse, aide au dimensionnement des régulateurs. |

---

## 3. Parcours Utilisateurs Clés (Core User Journeys)

```mermaid
graph TD
    A[1. Connexion / Workspace Org] --> B[2. Téléversement Fichier .INP]
    B --> C[3. Inspection Topologie & Réseau]
    C --> D[4. Lancement Simulation Multi-Agents]
    D --> E[5. Analyse Chemins Critiques & Goulots]
    E --> F[6. Comparaison de Variantes]
    F --> G[7. Export Rapports & Données CSV]
```

### Parcours 1 : Diagnostic Express d'un Réseau
1. L'ingénieur se connecte à son espace d'organisation.
2. Il glisse-dépose un fichier `.inp` existant (ex. modèle du secteur Ouest).
3. La topologie est validée et affichée sur la carte web interactive avec son inventaire (nœuds, réservoirs, conduites).
4. En 1 clic, il lance la simulation en régime permanent ou étendu.
5. L'application identifie immédiatement les points critiques en sous-pression (< 20 mCE) et surpression (> 70 mCE).

### Parcours 2 : Recherche de Variantes et Optimisation Énergétique
1. À partir des résultats de base, l'utilisateur active l'analyse multi-agents (Hydraulicien + Pression + Énergie).
2. Le système isole les 5 chemins critiques prépondérants par réservoir source.
3. Le coordinateur de variantes propose des scénarios correctifs (calibre de conduite, réajustement de consigne de pompage).
4. L'utilisateur compare côte à côte la référence et la variante retenue.

### Parcours 3 : Exportation pour Comité Technique
1. L'utilisateur configure les filtres et les unités de son projet.
2. Il télécharge le rapport d'audit exécutif au format texte/JSON auditable.
3. Il exporte les planches graphiques 300 DPI pour intégration dans un rapport officiel de schéma directeur.
4. Il exporte les séries temporelles complètes en CSV horodaté.

---

## 4. Différenciateurs Stratégiques

1. **Garantie Métier Intégrale (Non-régression scientifique)** :
   Le cœur de calcul repose sur EPANET 2.x standard via un pipeline non altéré. Aucun compromis ni approximation sur les équations physiques d'équilibre de charge (Darcy-Weisbach, Hazen-Williams).
2. **Architecture Multi-Agents Explicable** :
   Pas de « boîte noire » : les agents formulent des propositions argumentées avec des métriques de confiance et une détection automatique des contradictions.
3. **Collaboration B2B Native** :
   Cloisonnement strict par organisation (`tenant_id`), partage de projets entre collègues avec gestion des droits (Admin, Analyste, Observateur).
4. **Souveraineté et Portabilité** :
   Stockage des données découplé (S3 compatible : MinIO, Scaleway, AWS), base PostgreSQL standard, hébergement en France/Europe.
