/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 6/7 — réglages du calcul, comparaison des scénarios, calcul détaillé et avis des agents.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
function getSimulationConfig() {
    return {
        demand_profile: document.getElementById('demandProfile').value,
        scenario: document.getElementById('scenario').value,
        duration: parseInt(document.getElementById('simDuration').value),
        pumpMode: document.getElementById('pumpMode').value,
        pressureMin: parseFloat(document.getElementById('pressureMin').value),
        pressureMax: parseFloat(document.getElementById('pressureMax').value),
        pressionNominale: document.getElementById('pressionNominale').value || null,
        velocityMin: parseFloat(document.getElementById('velocityMin').value),
        velocityMax: parseFloat(document.getElementById('velocityMax').value),
        seuilRecurrencePression: parseFloat(document.getElementById('thresholdPressure').value),
        seuilRecurrenceEnergie: parseFloat(document.getElementById('thresholdEnergy').value),
        seuilRecurrenceVitesse: parseFloat(document.getElementById('thresholdVelocity').value),
        seuilListingNonConformites: parseFloat(document.getElementById('thresholdNonConformity').value),
        consigneStart: parseFloat(document.getElementById('startSetpoint').value),
        maxRounds: parseInt(document.getElementById('maxIterations').value),
        timeStep: parseFloat(document.getElementById('timeStep').value),
        etatStart: document.getElementById('initialState').value === 'Marche' ? 1 : 0,
        comparatifScope: document.getElementById('comparativeScope').value,
        skipCourbes: document.getElementById('ignoreCurves').checked,
        sources_seules: document.getElementById('sourcesSeules').checked,
        skipAuditHydraulique: document.getElementById('ignoreHydraulicAudit').checked,
        consoleCompact: document.getElementById('compactConsole').checked,
        genererGraphiquesHauteResolution: document.getElementById('generateHighRes').checked || false,
        skipPdfReports: document.getElementById('skipPdfReports').checked || false,
        skipPressureProfiles: document.getElementById('skipPressureProfiles').checked || false,
        modification_debit: window.HPDebit ? window.HPDebit.lire() : null
    };
}

// Workflow Automatique Multi-Scénarios
let screeningData = null;

async function runAutoWorkflow() {
    if (window.hpAtelier && !(await window.hpAtelier.autoriserLancement('comparaison'))) return;
    const config = getSimulationConfig();
    config.project_id = projectId;

    // Désactiver le bouton
    document.getElementById('autoWorkflowBtn').disabled = true;
    document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i> Comparaison en cours…';

    // Verrouiller les onglets et basculer vers Simulation
    if (window.setSimulationLocked) window.setSimulationLocked(true);
    if (window.showMainTab) window.showMainTab('simulation');
    else document.querySelector('#simulation-tab').click();

    // Masquer simIdleBlock et afficher simRunningBlock avec progression
    document.getElementById('simIdleBlock').style.display = 'none';
    document.getElementById('simRunningBlock').style.display = 'block';
    simulationStartTime = Date.now();
    if (simulationTimerInterval) { clearInterval(simulationTimerInterval); }
    simulationTimerInterval = setInterval(updateSimulationTimer, 1000);
    updateSimulationTimer();
    if (window.hpAtelier.progression) { window.hpAtelier.progression(0, 'Lancement de la comparaison des 4 scénarios (normal, jour, nuit, pointe)…'); }

    try {
        const response = await fetch('/run_auto_workflow', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(config)
        });

        const data = await response.json();

        if (data.success) {
            // Le screening s'exécute en arrière-plan, on doit attendre les résultats
            await pollScreeningResults();
        } else {
            if (simulationTimerInterval) { clearInterval(simulationTimerInterval); simulationTimerInterval = null; }
            if (window.setSimulationLocked) window.setSimulationLocked(false);
            window.hpAtelier.erreurLancement(data, response.status);
            document.getElementById('simRunningBlock').style.display = 'none';
            document.getElementById('simIdleBlock').style.display = 'block';
            document.getElementById('autoWorkflowBtn').disabled = false;
            document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-layer-group me-1"></i> Comparer les 4 scénarios';
        }
    } catch (error) {
        console.error('Erreur workflow auto:', error);
        if (simulationTimerInterval) { clearInterval(simulationTimerInterval); simulationTimerInterval = null; }
        if (window.setSimulationLocked) window.setSimulationLocked(false);
        alert('Erreur lors du screening automatique');
        document.getElementById('simRunningBlock').style.display = 'none';
        document.getElementById('simIdleBlock').style.display = 'block';
        document.getElementById('autoWorkflowBtn').disabled = false;
        document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-layer-group me-1"></i> Comparer les 4 scénarios';
    }
}

async function pollScreeningResults() {
    const maxAttempts = 300; // 10 minutes max
    let attempts = 0;
    const scenarios = ['Normal', 'Jour', 'Nuit', 'Pointe'];

    if (simulationPolling) { clearInterval(simulationPolling); }
    simulationPolling = setInterval(async () => {
        attempts++;
        try {
            // Avancement réel publié par le serveur ; la limite de suivi ne court que sans nouvelles de lui.
            const etatResp = await fetch(`/simulation_status/${projectId}`);
            const etat = etatResp.ok ? await etatResp.json() : {};
            if (etat.status === 'running') { attempts = 0; }
            if (etat.status === 'running' && isFinite(Number(etat.progress))) {
                if (window.hpAtelier.progression) {
                    window.hpAtelier.progression(
                        Number(etat.progress),
                        etat.message || ('Comparaison des 4 scénarios (' + scenarios.join(', ').toLowerCase() + ') en cours…')
                    );
                }
            }

            // Les résultats ne sont lus qu'une fois la fin annoncée : avant, ils n'existent pas encore
            // ou contiennent le classement d'une comparaison précédente.
            const termineServeur = etat.status === 'awaiting_confirmation' || etat.status === 'completed';
            const results = termineServeur ? await (await fetch(`/get_project_results/${projectId}`)).json() : {};
            const workflowAuto = results.workflow_auto || {};
            const termineAvecClassement = workflowAuto.phase === 'screening_completed' && workflowAuto.screening_summary;

            if (termineServeur) {
                clearInterval(simulationPolling);
                simulationPolling = null;
                if (simulationTimerInterval) { clearInterval(simulationTimerInterval); simulationTimerInterval = null; }
                if (window.hpAtelier.progression) { window.hpAtelier.progression(100, 'Comparaison terminée.'); }
                setTimeout(() => {
                    if (window.setSimulationLocked) window.setSimulationLocked(false);
                    document.getElementById('simRunningBlock').style.display = 'none';
                    document.getElementById('simIdleBlock').style.display = 'block';
                    if (termineAvecClassement) {
                        screeningData = results;
                        displayScreeningResults(results);
                        document.getElementById('screeningResultsCard').style.display = 'block';
                    } else if (window.hpAtelier.afficherMessage) {
                        window.hpAtelier.afficherMessage('Le serveur a terminé la comparaison, mais le classement n\'a pas pu être relu. Rechargez la page, puis ouvrez les résultats du projet.', { titre: 'Comparaison terminée' });
                    }
                    document.getElementById('autoWorkflowBtn').disabled = false;
                    document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-layer-group me-1"></i> Comparer les 4 scénarios';
                }, 1000);
            } else if (etat.status === 'cancelled' || etat.status === 'interrupted' || etat.status === 'error' || etat.status === 'failed') {
                clearInterval(simulationPolling);
                simulationPolling = null;
                if (simulationTimerInterval) { clearInterval(simulationTimerInterval); simulationTimerInterval = null; }
                if (window.setSimulationLocked) window.setSimulationLocked(false);
                document.getElementById('simRunningBlock').style.display = 'none';
                document.getElementById('simIdleBlock').style.display = 'block';
                const alerte = document.getElementById('simCancelledAlert');
                if (alerte) {
                    document.getElementById('simCancelledText').textContent = etat.message || (etat.status === 'cancelled'
                        ? 'Comparaison arrêtée.'
                        : 'La comparaison a échoué : ' + (etat.error || etat.message || 'cause inconnue'));
                    alerte.style.display = 'block';
                }
                document.getElementById('autoWorkflowBtn').disabled = false;
                document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-layer-group me-1"></i> Comparer les 4 scénarios';
            } else if (attempts >= maxAttempts) {
                clearInterval(simulationPolling);
                simulationPolling = null;
                if (simulationTimerInterval) { clearInterval(simulationTimerInterval); simulationTimerInterval = null; }
                if (window.setSimulationLocked) window.setSimulationLocked(false);
                const minutesMax = Math.round(maxAttempts * 2 / 60);
                if (window.hpAtelier.afficherMessage) { window.hpAtelier.afficherMessage('Le suivi de la comparaison s\'est arrêté après ' + minutesMax + ' minutes. Le calcul peut continuer côté serveur : ouvrez la page Résultats du projet pour vérifier son état.', { titre: 'Suivi arrêté' }); }
                document.getElementById('simRunningBlock').style.display = 'none';
                document.getElementById('simIdleBlock').style.display = 'block';
                document.getElementById('autoWorkflowBtn').disabled = false;
                document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-layer-group me-1"></i> Comparer les 4 scénarios';
            }
        } catch (error) {
            console.error('Erreur polling screening:', error);
        }
    }, 2000);
}

function displayScreeningResults(data) {
    const workflow = data.workflow_auto || {};
    const summary = workflow.screening_summary || [];

    let html = '<h6>Classement des scénarios (du plus défavorable au plus favorable) :</h6>';
    html += '<div class="list-group">';

    summary.forEach((item, idx) => {
        const badgeClass = idx === 0 ? 'bg-danger' : idx === summary.length - 1 ? 'bg-success' : 'bg-warning';
        const statusIcon = item.overall_status === 'CRITIQUE' ? 'fa-exclamation-circle' : 
                           item.overall_status === 'ALERTE' ? 'fa-exclamation-triangle' : 'fa-check-circle';

        html += `
            <div class="list-group-item">
                <div class="d-flex justify-content-between align-items-center">
                    <div>
                        <span class="badge ${badgeClass} me-2">#${idx + 1}</span>
                        <strong>${escapeHtml(item.scenario)}</strong>
                        <i class="fas ${statusIcon} ms-2 text-${item.overall_status === 'CRITIQUE' ? 'danger' : item.overall_status === 'ALERTE' ? 'warning' : 'success'}"></i>
                    </div>
                    <small class="text-muted">Score: ${item.score.toFixed(2)}</small>
                </div>
                <div class="mt-2">
                    <small>
                        <span class="badge bg-secondary me-1">Critiques: ${item.critical_issues}</span>
                        <span class="badge bg-warning text-dark me-1">Alertes: ${item.warnings}</span>
                        <span class="badge bg-danger me-1">NC Pression: ${item.pressure_non_conformity_pct.toFixed(1)}%</span>
                        <span class="badge bg-info me-1">NC Vitesse: ${item.velocity_non_conformity_pct.toFixed(1)}%</span>
                    </small>
                </div>
            </div>
        `;
    });

    html += '</div>';
    html += `<div class="alert alert-info mt-3">
        <i class="fas fa-lightbulb me-2"></i>
        <strong>Recommandation:</strong> Scénario le plus défavorable = <strong>${escapeHtml(workflow.worst_scenario)}</strong>
        ${workflow.is_ex_aequo ? ' (ex-aequo avec ' + escapeHtml(workflow.worst_scenarios_ex_aequo.join(', ')) + ')' : ''}
    </div>`;

    document.getElementById('scenarioRanking').innerHTML = html;
}

async function continueWithBestScenario() {
    if (!screeningData) {
        alert('Aucune donnée de screening disponible');
        return;
    }

    const workflow = screeningData.workflow_auto || {};
    const worstScenario = workflow.worst_scenario;

    await launchDetailedSimulation(worstScenario);
}

async function selectCustomScenario() {
    if (!screeningData) {
        alert('Aucune donnée de screening disponible');
        return;
    }

    const workflow = screeningData.workflow_auto || {};
    const scenarios = workflow.screening_summary || [];
    const selected = await window.hpAtelier.choisir({
        titre: 'Choisir le scénario à simuler',
        valider: 'Simuler ce scénario',
        options: scenarios.map((s, i) => ({
            valeur: s.scenario,
            libelle: `${i + 1}. ${s.scenario}`,
            detail: `Critiques : ${s.critical_issues} · Alertes : ${s.warnings}`
        }))
    });
    if (selected) {
        await launchDetailedSimulation(String(selected).toUpperCase());
    }
}

async function launchDetailedSimulation(scenario) {
    if (window.hpAtelier && !(await window.hpAtelier.autoriserLancement('simulation'))) return;
    document.getElementById('continueWithBestBtn').disabled = true;
    document.getElementById('continueWithBestBtn').innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i>Lancement...';

    try {
        const response = await fetch('/run_auto_workflow_continue', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                project_id: projectId,
                selected_scenario: scenario
            })
        });

        const data = await response.json();

        if (data.success) {
            // Masquer la carte de résultats screening
            document.getElementById('screeningResultsCard').style.display = 'none';

            // Verrouiller l'atelier et afficher la progression dans le voile
            if (window.setSimulationLocked) window.setSimulationLocked(true);
            document.getElementById('simIdleBlock').style.display = 'none';
            document.getElementById('simRunningBlock').style.display = 'block';
            window.hpAtelier.progressionIndeterminee('Lancement de la simulation détaillée du scénario ' + scenario + '…');
            simulationStartTime = Date.now();
            if (simulationTimerInterval) clearInterval(simulationTimerInterval);
            simulationTimerInterval = setInterval(updateSimulationTimer, 1000);

            // Démarrer le polling de la simulation
            startPolling();
        } else {
            window.hpAtelier.erreurLancement(data, response.status);
            document.getElementById('continueWithBestBtn').disabled = false;
            document.getElementById('continueWithBestBtn').innerHTML = '<i class="fas fa-play me-1"></i> Simuler le scénario le plus défavorable';
        }
    } catch (error) {
        console.error('Erreur lancement détaillé:', error);
        alert('Erreur lors du lancement de la simulation détaillée');
        document.getElementById('continueWithBestBtn').disabled = false;
        document.getElementById('continueWithBestBtn').innerHTML = '<i class="fas fa-play me-1"></i> Simuler le scénario le plus défavorable';
    }
}

// Fonctions d'affichage des actions agents
function displayAgentActions(results) {
    const decisionIntel = results.decision_intelligence || {};
    const traceableActions = decisionIntel.traceable_actions || [];
    const agentConference = decisionIntel.agent_conference || {};
    const conference = results.conference || {};

    // Afficher Conférence des Agents (dialogue)
    const agentDialogue = conference.agent_dialogue || [];
    if (agentDialogue.length > 0) {
        document.getElementById('agentConferenceCard').style.display = 'block';
        let dialogueHtml = '<div class="list-group">';
        agentDialogue.forEach(turn => {
            const speaker = turn.speaker || 'Agent';
            const text = turn.text || '';
            const badge = getAgentBadge(speaker);
            dialogueHtml += `
                <div class="list-group-item">
                    ${badge}
                    <p class="mb-0 mt-2">${escapeHtml(text)}</p>
                </div>
            `;
        });
        dialogueHtml += '</div>';
        document.getElementById('agentDialogueContent').innerHTML = dialogueHtml;
    }

    // Afficher Thèse des Agents
    const agentTheses = conference.agent_theses || [];
    if (agentTheses.length > 0) {
        document.getElementById('agentThesesCard').style.display = 'block';
        let thesesHtml = '';
        agentTheses.forEach((thesis, idx) => {
            const agent = thesis.agent || 'Agent';
            const badge = getAgentBadge(agent);
            const constat = thesis.constat || '';
            const proposition = thesis.proposition || '';
            const impact = thesis.impact_attendu || '';
            const priorite = thesis.priorite || '';
            const preuves = thesis.preuves || [];

            thesesHtml += `
                <div class="card mb-3">
                    <div class="card-header">
                        ${badge}
                    </div>
                    <div class="card-body">
                        ${constat ? `<p><strong><i class="fas fa-eye me-2"></i>Constat:</strong> ${escapeHtml(constat)}</p>` : ''}
                        ${preuves.length > 0 ? `
                            <p><strong><i class="fas fa-search me-2"></i>Preuves:</strong></p>
                            <ul class="mb-2">
                                ${preuves.map(p => `<li>${escapeHtml(p)}</li>`).join('')}
                            </ul>
                        ` : ''}
                        ${proposition ? `<p><strong><i class="fas fa-lightbulb me-2"></i>Proposition:</strong> ${escapeHtml(proposition)}</p>` : ''}
                        ${impact ? `<p><strong><i class="fas fa-chart-line me-2"></i>Impact attendu:</strong> ${escapeHtml(impact)}</p>` : ''}
                        ${priorite ? `<p class="mb-0"><strong><i class="fas fa-flag me-2"></i>Priorité:</strong> <span class="badge bg-warning">${escapeHtml(priorite)}</span></p>` : ''}
                    </div>
                </div>
            `;
        });
        document.getElementById('agentThesesContent').innerHTML = thesesHtml;
    }

    if (traceableActions.length === 0 && agentDialogue.length === 0 && agentTheses.length === 0) {
        document.getElementById('noAgentActions').style.display = 'block';
        document.getElementById('agentActionsTimeline').style.display = 'none';
        document.getElementById('agentConsensusCard').style.display = 'none';
        return;
    }

    document.getElementById('noAgentActions').style.display = 'none';

    // Afficher le consensus
    if (agentConference.consensus) {
        document.getElementById('agentConsensusCard').style.display = 'block';
        document.getElementById('agentConsensusVerdict').innerHTML = getStatusBadge(agentConference.consensus);

        const votes = agentConference.agents_votes || {};
        let votesHtml = '<div class="list-group">';
        Object.entries(votes).forEach(([agent, vote]) => {
            const badge = getAgentBadge(agent);
            const statusBadge = getStatusBadge(vote);
            votesHtml += `<div class="list-group-item py-2">${badge} ${statusBadge}</div>`;
        });
        votesHtml += '</div>';
        document.getElementById('agentVotesList').innerHTML = votesHtml;
    }

    // Grouper par horizon
    const byHorizon = {
        'immediat_0_24h': [],
        'court_terme_1_7j': [],
        'moyen_terme_1_3m': []
    };

    traceableActions.forEach(action => {
        const horizon = action.horizon || 'court_terme_1_7j';
        if (byHorizon[horizon]) {
            byHorizon[horizon].push(action);
        }
    });

    let html = '';
    Object.entries(byHorizon).forEach(([horizon, items]) => {
        if (items.length === 0) return;

        const horizonLabel = {
            'immediat_0_24h': 'Immédiat (0-24h)',
            'court_terme_1_7j': 'Court terme (1-7j)',
            'moyen_terme_1_3m': 'Moyen terme (1-3m)'
        }[horizon];

        const horizonIcon = {
            'immediat_0_24h': 'fa-exclamation-circle text-danger',
            'court_terme_1_7j': 'fa-clock text-warning',
            'moyen_terme_1_3m': 'fa-calendar text-info'
        }[horizon];

        html += `<h6 class="mt-4"><i class="fas ${horizonIcon} me-2"></i>${horizonLabel}</h6>`;
        html += '<div class="list-group">';

        items.forEach((action, idx) => {
            const agentBadge = getAgentBadge(action.agent_source);

            html += `
                <div class="list-group-item">
                    <div class="d-flex justify-content-between align-items-start">
                        <div class="flex-grow-1">
                            ${agentBadge}
                            <strong>${escapeHtml(action.action || 'Action non spécifiée')}</strong>
                        </div>
                        <button class="btn btn-sm btn-outline-primary" data-action="recordFeedback">
                            <i class="fas fa-comment-dots me-1"></i>Feedback
                        </button>
                    </div>
                    <div class="mt-2">
                        <small class="text-muted">
                            <i class="fas fa-bullseye me-1"></i><strong>Impact:</strong> ${escapeHtml(action.expected_impact || 'N/A')}<br>
                            <i class="fas fa-sliders-h me-1"></i><strong>Seuil:</strong> ${escapeHtml(action.trigger_threshold || 'N/A')}
                        </small>
                    </div>
                    ${action.evidence && action.evidence.length > 0 ? `
                        <div class="mt-2">
                            <small class="text-muted">
                                <i class="fas fa-search me-1"></i><strong>Preuves:</strong> ${escapeHtml(action.evidence.join(', '))}
                            </small>
                        </div>
                    ` : ''}
                </div>
            `;
        });

        html += '</div>';
    });

    document.getElementById('agentActionsTimeline').innerHTML = html;
    document.getElementById('agentActionsTimeline').style.display = 'block';
}
