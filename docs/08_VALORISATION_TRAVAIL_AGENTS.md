# Valorisation du Travail des Agents - HydroPilot

## Contexte

**HydroPilot** est une plateforme numérique d'aide à la décision pour l'exploitation des réseaux d'Alimentation en Eau Potable (AEP). L'étude HydroPilot est basée sur le **travail multi-agents** qui analysent le réseau hydraulique et proposent des actions décisionnelles. Ces agents doivent être **valorisés** dans l'interface utilisateur pour transparence et traçabilité.

### Cibles

- Entreprises délégataires de gestion de l'eau
- Régies communales et intercommunales
- Collectivités territoriales responsables du service AEP
- Bureaux d'études en hydraulique urbaine

---

## Agents Disponibles

### **1. Agent Pression**
- Analyse les non-conformités de pression
- Identifie les nœuds critiques
- Propose des actions correctives

### **2. Agent Technique**
- Recommandations techniques (vannes, pompes, etc.)
- Actions d'infrastructure

### **3. Agent Exploitation**
- Actions opérationnelles quotidiennes
- Optimisation de l'exploitation

### **4. Agent Coordinateur**
- Synthèse des recommandations
- Priorisation des actions par horizon

---

## 📊 Données Agents dans results.json

### **Structure des Actions Traçables**

```json
{
  "traceable_actions": [
    {
      "agent_source": "Agent Pression",
      "action": "Réduire la pression en amont",
      "expected_impact": "Réduction de 15% des non-conformités",
      "horizon": "immediat_0_24h",
      "trigger_threshold": "Pression > 70m",
      "evidence": ["Nœud wNode_123: 75m", "Récurrence: 45%"]
    }
  ],
  "actions_by_horizon": {
    "immediat_0_24h": [...],
    "court_terme_1_7j": [...],
    "moyen_terme_1_3m": [...]
  },
  "agent_conference": {
    "consensus": "ALERTE",
    "agents_votes": {
      "Agent Pression": "CRITIQUE",
      "Agent Technique": "ALERTE",
      "Agent Exploitation": "OK"
    }
  },
  "agent_actions_technique": [...],
  "agent_actions_exploitation": [...]
}
```

---

## 🔌 Endpoints pour Valoriser le Travail des Agents

### **1. Affichage des Actions Agents**

**Endpoint:** `GET /get_project_results/<project_id>`

**Données à afficher:**
- `traceable_actions` - Actions avec source agent
- `actions_by_horizon` - Actions par horizon temporel
- `agent_conference` - Consensus des agents

**Intégration suggérée:**
```javascript
// Dans l'onglet Résultats > KPI/Indicateurs
fetch(`/get_project_results/${projectId}`)
  .then(res => res.json())
  .then(data => {
    const actions = data.decision_intelligence?.traceable_actions || [];
    displayAgentActions(actions);
  });
```

---

### **2. Feedback Terrain des Opérateurs**

**Endpoint:** `POST /project/<project_id>/feedback`

**Objectif:** Enregistrer les retours terrain pour améliorer les recommandations

**Payload:**
```json
{
  "action": "Fermeture vanne V123",
  "observed_result": "Pression stabilisée à 65m",
  "effectiveness": "efficace",
  "operator": "Jean Dupont",
  "notes": "Action appliquée à 14h30"
}
```

**Valeurs effectiveness:**
- `efficace` - Action a fonctionné comme prévu
- `partiellement_efficace` - Résultats mitigés
- `inefficace` - Action n'a pas eu l'effet escompté
- `non_renseigne` - Pas encore évalué

**Fichier généré:** `reports/rapports/field_feedback_log.jsonl`

---

### **3. Export Journal d'Audit Décisionnel**

**Endpoint:** `GET /project/<project_id>/decision_audit_export`

**Objectif:** Télécharger le journal d'audit TXT avec actions par horizon

**Format du fichier:**
```
=== JOURNAL D'AUDIT DÉCISIONNEL ===
Projet: AKID_LOTFI13-Base
Date: 2026-03-11 22:30:00

HORIZON: Immédiat (0-24h)
- [1] (Agent Pression) Réduire pression en amont
  - Expected impact: Réduction 15% NC
  - Trigger threshold: Pression > 70m

HORIZON: Court terme (1-7j)
- [2] (Agent Technique) Vérifier vanne V123
  - Expected impact: Amélioration débit
  - Trigger threshold: Vitesse < 0.3 m/s
```

---

## 🎨 Propositions d'Intégration UI

### **Option 1: Onglet "Actions Agents" dans Résultats**

Créer un 4ème sous-onglet après KPI/Indicateurs/Figures/Rapports:

```html
<li class="nav-item" role="presentation">
    <button class="nav-link" id="agents-subtab" data-bs-toggle="tab" 
            data-bs-target="#agentsSubPane" type="button" role="tab">
        <i class="fas fa-users-cog me-1"></i>Actions Agents
    </button>
</li>
```

**Contenu:**
- Timeline des actions par horizon
- Badge avec nom de l'agent source
- Impact attendu et seuils déclencheurs
- Bouton "Enregistrer Feedback Terrain"

---

### **Option 2: Section "Recommandations Agents" dans KPI/Indicateurs**

Ajouter une section dédiée dans le sous-onglet KPI/Indicateurs existant:

```html
<div class="card mt-4">
    <div class="card-header bg-info text-white">
        <h5><i class="fas fa-robot me-2"></i>Recommandations Multi-Agents</h5>
    </div>
    <div class="card-body">
        <div id="agentActionsTimeline"></div>
    </div>
</div>
```

---

### **Option 3: Carte "Consensus Agents" dans les KPI Principaux**

Remplacer la carte "Agent Hydraulique Actif" (supprimée) par une carte "Consensus Agents":

```html
<div class="col-md-4">
    <div class="kpi-card">
        <div class="kpi-label">Consensus Agents</div>
        <div class="kpi-value" id="kpiAgentConsensus">
            <i class="fas fa-users-cog"></i> ALERTE
        </div>
        <small class="text-muted">3 agents actifs</small>
    </div>
</div>
```

**Affichage:**
- Verdict consensus (OK/ALERTE/CRITIQUE)
- Nombre d'agents actifs
- Clic → Modal avec détails des votes

---

## 📝 Exemple d'Affichage des Actions

```javascript
function displayAgentActions(actions) {
    const container = document.getElementById('agentActionsTimeline');
    
    const byHorizon = {
        'immediat_0_24h': [],
        'court_terme_1_7j': [],
        'moyen_terme_1_3m': []
    };
    
    actions.forEach(action => {
        const horizon = action.horizon || 'court_terme_1_7j';
        byHorizon[horizon].push(action);
    });
    
    let html = '';
    Object.entries(byHorizon).forEach(([horizon, items]) => {
        if (items.length === 0) return;
        
        const horizonLabel = {
            'immediat_0_24h': 'Immédiat (0-24h)',
            'court_terme_1_7j': 'Court terme (1-7j)',
            'moyen_terme_1_3m': 'Moyen terme (1-3m)'
        }[horizon];
        
        html += `<h6 class="mt-3"><i class="fas fa-clock me-2"></i>${horizonLabel}</h6>`;
        html += '<div class="list-group">';
        
        items.forEach((action, idx) => {
            const agentBadge = getAgentBadge(action.agent_source);
            html += `
                <div class="list-group-item">
                    <div class="d-flex justify-content-between align-items-start">
                        <div>
                            ${agentBadge}
                            <strong>${action.action}</strong>
                        </div>
                        <button class="btn btn-sm btn-outline-primary" 
                                onclick="recordFeedback('${action.action}')">
                            <i class="fas fa-comment-dots"></i> Feedback
                        </button>
                    </div>
                    <small class="text-muted">
                        Impact: ${action.expected_impact}<br>
                        Seuil: ${action.trigger_threshold}
                    </small>
                </div>
            `;
        });
        
        html += '</div>';
    });
    
    container.innerHTML = html;
}

function getAgentBadge(agentName) {
    const badges = {
        'Agent Pression': '<span class="badge bg-danger me-2">🔴 Pression</span>',
        'Agent Technique': '<span class="badge bg-primary me-2">🔧 Technique</span>',
        'Agent Exploitation': '<span class="badge bg-success me-2">⚙️ Exploitation</span>',
        'Coordinateur': '<span class="badge bg-info me-2">🎯 Coordinateur</span>'
    };
    return badges[agentName] || `<span class="badge bg-secondary me-2">${agentName}</span>`;
}
```

---

## ✅ Recommandations Finales

### **Priorité Haute:**
1. **Ajouter sous-onglet "Actions Agents"** dans Résultats
2. **Afficher timeline des actions par horizon** avec badges agents
3. **Bouton "Feedback Terrain"** pour chaque action

### **Priorité Moyenne:**
4. **Carte "Consensus Agents"** dans les KPI principaux
5. **Modal détails** avec votes de chaque agent
6. **Export journal d'audit** accessible depuis Résultats

### **Priorité Basse:**
7. **Statistiques feedback** (taux d'efficacité des actions)
8. **Historique feedback** par opérateur

---

## 🎯 Impact Attendu

✅ **Valorisation du travail multi-agents**  
✅ **Traçabilité des recommandations**  
✅ **Amélioration continue via feedback terrain**  
✅ **Transparence sur les décisions**  
✅ **Responsabilisation des opérateurs**
