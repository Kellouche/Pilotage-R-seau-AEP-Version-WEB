/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 1/7 — lancement d'une simulation, suivi de son avancement et chargement des résultats.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
const projectId = document.currentScript.dataset.projet;
let simulationPolling = null;
let simulationStartTime = null;
let simulationTimerInterval = null;
let cachedNetworkData = null;
let cachedCriticalPaths = null;
let criticalPathMapState = {
    scale: 1,
    translateX: 0,
    translateY: 0,
    minX: 0,
    minY: 0,
    width: 1200,
    height: 420,
    isDragging: false,
    dragStartX: 0,
    dragStartY: 0,
    dragOriginX: 0,
    dragOriginY: 0
};

// Boutons de lancement liés par static/js/hp-atelier.js (contrôles avant lancement)

const readinessLabelByKey = {
    inp_model: 'Modèle INP du réseau',
    pressure_timeseries_min_3_points: 'Série temporelle de pression avec au moins 3 points',
    inlet_flow_timeseries: 'Série temporelle de débit entrant',
    hourly_demand_pattern: 'Profil horaire de demande',
    releves_concordants: 'Accord entre relevés et calcul'
};

function formatReadinessInputLabel(inputKey) {
    return readinessLabelByKey[inputKey] || inputKey || 'Non renseigné';
}

function buildReadinessExplanationHtml(readinessGate) {
    const checks = readinessGate.checks || {};
    const pressureCheck = checks.pressure_timeseries_min_3_points || {};
    const inletCheck = checks.inlet_flow_timeseries || {};
    const demandCheck = checks.hourly_demand_pattern || {};
    const messages = [];

    if (!pressureCheck.ok) {
        messages.push(`Pression: ${escapeHtml(pressureCheck.detail || 'données insuffisantes')}.`);
    }
    if (!inletCheck.ok) {
        messages.push(`Débit entrant: ${escapeHtml(inletCheck.detail || 'données insuffisantes')}.`);
    }
    if (!demandCheck.ok) {
        messages.push(`Profil horaire: ${escapeHtml(demandCheck.detail || 'profil manquant')}.`);
    }

    const accordCheck = checks.releves_concordants;
    if (accordCheck && !accordCheck.ok) {
        messages.push(`Accord entre relevés et calcul : ${escapeHtml(accordCheck.detail || 'non établi')}.`);
    }

    messages.push('Les saisies journalières manuelles ne font passer en mode décisionnel que si elles sont valides et dans les bornes attendues.');

    return `
        <div class="alert alert-warning mt-3 mb-0">
            <strong>Pourquoi le mode reste indicatif </strong>
            <div class="mt-2">${messages.join('<br>')}</div>
        </div>
    `;
}

async function launchSimulation(extraConfig = {}) {
    if (window.hpAtelier && !(await window.hpAtelier.autoriserLancement('simulation'))) return;
    const config = getSimulationConfig();
    Object.assign(config, extraConfig || {});

    try {
        const response = await fetch(`/run_simulation`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ project_id: projectId, config_overrides: config })
        });

        if (response.ok) {
            const data = await response.json();
            if (window.setSimulationLocked) window.setSimulationLocked(true);
            if (window.showMainTab) window.showMainTab('simulation');

            document.getElementById('simIdleBlock').style.display = 'none';
            const cancelledAlert = document.getElementById('simCancelledAlert');
            if (cancelledAlert) cancelledAlert.style.display = 'none';
            document.getElementById('simRunningBlock').style.display = 'block';

            const stopBtn = document.getElementById('stopSimBtn');
            if (stopBtn) {
                stopBtn.disabled = false;
                stopBtn.innerHTML = '<i class="fas fa-stop-circle me-2"></i>Arrêter la simulation';
            }

            simulationStartTime = Date.now();
            simulationTimerInterval = setInterval(updateSimulationTimer, 1000);

            startPolling();
        } else {
            const errData = await response.json().catch(() => ({}));
            window.hpAtelier.erreurLancement(errData, response.status);
        }
    } catch (error) {
        console.error('Erreur:', error);
        alert('Erreur de communication avec le serveur');
    }
}

function updateSimulationTimer() {
    if (!simulationStartTime) return;
    const elapsed = Math.floor((Date.now() - simulationStartTime) / 1000);
    const hours = Math.floor(elapsed / 3600);
    const minutes = Math.floor((elapsed % 3600) / 60);
    const seconds = elapsed % 60;
    const timeStr = hours > 0 
        ? `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`
        : `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    const timerEl = document.getElementById('simTimer');
    if (timerEl) timerEl.textContent = timeStr;
}

function startPolling() {
    if (simulationPolling) clearInterval(simulationPolling);

    simulationPolling = setInterval(async () => {
        try {
            const response = await fetch(`/simulation_status/${projectId}`);
            const data = await response.json();

            if (data.status === 'completed') {
                clearInterval(simulationPolling);
                simulationPolling = null;
                if (simulationTimerInterval) {
                    clearInterval(simulationTimerInterval);
                    simulationTimerInterval = null;
                }
                if (window.setSimulationLocked) window.setSimulationLocked(false);
                document.getElementById('simRunningBlock').style.display = 'none';

                // Afficher l'onglet Résultats et son contenu
                if (window.showMainTab) {
                    window.showMainTab('results');
                } else {
                    document.querySelectorAll('#mainTabs .nav-link').forEach(tab => tab.classList.remove('active'));
                    document.getElementById('results-tab').classList.add('active');
                    document.getElementById('configPane').style.display = 'none';
                    document.getElementById('simulationPane').style.display = 'none';
                    document.getElementById('resultsPane').style.display = 'block';
                }

                // Afficher le message de chargement
                document.getElementById('noResultsBlock').style.display = 'none';
                document.getElementById('resultsContent').style.display = 'none';
                document.getElementById('loadingResultsBlock').style.display = 'block';

                // Charger les résultats après un court délai
                setTimeout(() => {
                    resultsLoadAttempts = 0;
                    loadResults({ retry: true });
                }, 500);
            } else if (data.status === 'cancelled' || data.status === 'interrupted') {
                clearInterval(simulationPolling);
                simulationPolling = null;
                if (simulationTimerInterval) {
                    clearInterval(simulationTimerInterval);
                    simulationTimerInterval = null;
                }
                if (window.setSimulationLocked) window.setSimulationLocked(false);
                document.getElementById('simRunningBlock').style.display = 'none';
                document.getElementById('simIdleBlock').style.display = 'block';
                const cancelledAlert = document.getElementById('simCancelledAlert');
                if (cancelledAlert) {
                    const cancelledText = document.getElementById('simCancelledText');
                    if (cancelledText) {
                        cancelledText.textContent = data.message || (data.status === 'interrupted'
                            ? 'Calcul interrompu. Relancez la simulation.'
                            : "Simulation arrêtée par l'utilisateur.");
                    }
                    cancelledAlert.style.display = 'block';
                }
            } else if (data.status === 'error' || data.status === 'failed') {
                clearInterval(simulationPolling);
                simulationPolling = null;
                if (simulationTimerInterval) {
                    clearInterval(simulationTimerInterval);
                    simulationTimerInterval = null;
                }
                if (window.setSimulationLocked) window.setSimulationLocked(false);
                document.getElementById('simStatusText').textContent = data.error || data.message || 'Le calcul n\'a pas pu aller au bout. Vos réglages sont conservés.';
            } else {
                const progress = data.progress || 0;
                document.getElementById('simProgressBar').style.width = progress + '%';
                document.getElementById('simProgressBar').textContent = Math.round(progress) + '%';
                document.getElementById('simStatusText').textContent = data.message || 'Simulation en cours...';

                if (data.mode) {
                    const modeClass = data.mode === 'INDICATIF' ? 'indicatif' : 'decisionnel';
                    const modeText = data.mode === 'INDICATIF' ? 'INDICATIF (non décisionnel)' : 'DÉCISIONNEL';
                    const profileName = document.getElementById('demandProfile').selectedOptions[0].text || 'Non spécifié';
                    const scenarioName = document.getElementById('scenario').selectedOptions[0].text || 'Non spécifié';

                    document.getElementById('simulationModeIndicator').innerHTML = 
                        `<div class="mode-badge ${modeClass}">Simulation lancée en mode ${modeText}</div>
                         <div class="mt-2"><strong>Profil:</strong> ${escapeHtml(profileName)} | <strong>Scénario:</strong> ${escapeHtml(scenarioName)}</div>`;

                    if (data.missing_data && data.missing_data.length > 0) {
                        document.getElementById('simulationModeIndicator').innerHTML += 
                            `<div class="mt-2 text-warning">Données minimales manquantes: ${escapeHtml(data.missing_data.map(formatReadinessInputLabel).join(', '))}</div>`;
                    }
                }
            }
        } catch (error) {
            console.error('Erreur polling:', error);
        }
    }, 2000);
}

let resultsLoadAttempts = 0;
const MAX_RESULTS_LOAD_ATTEMPTS = 6;

async function loadResults(options = {}) {
    const retry = options.retry !== false;
    try {
        // Afficher le loader pendant le chargement
        document.getElementById('noResultsBlock').style.display = 'none';
        document.getElementById('resultsContent').style.display = 'none';
        document.getElementById('loadingResultsBlock').style.display = 'block';

        const scenarioChoisi = new URLSearchParams(window.location.search).get('scenario');
        const response = options.resultats ? null : await fetch(`/get_project_results/${projectId}` + (scenarioChoisi ? `?scenario=${encodeURIComponent(scenarioChoisi)}` : ''));
        if (response && !response.ok) {
            if (response.status === 404) {
                document.getElementById('loadingResultsBlock').style.display = 'none';
                document.getElementById('noResultsBlock').style.display = 'block';
                if (retry && resultsLoadAttempts < MAX_RESULTS_LOAD_ATTEMPTS) {
                    resultsLoadAttempts += 1;
                    setTimeout(() => loadResults({ retry: true }), 800 * resultsLoadAttempts);
                } else {
                    signalerSansResultats(scenarioChoisi ? 'scenario' : 'absent');
                }
                return;
            }
            throw new Error('Erreur HTTP: ' + response.status);
        }
        const results = options.resultats || await response.json();

        if (results.error) {
            console.error('Erreur chargement résultats:', results.error);
            document.getElementById('loadingResultsBlock').style.display = 'none';
            document.getElementById('noResultsBlock').style.display = 'block';
            signalerSansResultats('erreur');
            alert('Erreur lors du chargement des résultats: ' + results.error);
            return;
        }

        if (!results.summary) {
            console.error('Résultats incomplets:', results);
            // Afficher un message plus informatif
            const errorMsg = 'Résultats incomplets. La simulation a peut-être généré uniquement les analyses de chemins critiques. Détails dans la console.';
            console.log('Contenu des résultats:', JSON.stringify(results, null, 2).substring(0, 2000));
            document.getElementById('loadingResultsBlock').style.display = 'none';
            if (retry && resultsLoadAttempts < MAX_RESULTS_LOAD_ATTEMPTS) {
                resultsLoadAttempts += 1;
                setTimeout(() => loadResults({ retry: true }), 800 * resultsLoadAttempts);
            } else {
                document.getElementById('noResultsBlock').style.display = 'block';
                signalerSansResultats('erreur');
                alert(errorMsg);
            }
            return;
        }
        resultsLoadAttempts = 0;

        document.getElementById('loadingResultsBlock').style.display = 'none';
        document.getElementById('noResultsBlock').style.display = 'none';
        document.getElementById('resultsContent').style.display = 'block';
        // Plan du réseau et synthèse (hp-poste.js) : mêmes résultats, sans second téléchargement
        document.dispatchEvent(new CustomEvent('hp:resultats', { detail: results }));

        const workflow = results.workflow || {};
        const readinessGate = workflow.readiness_gate || {};
        const summary = results.summary || {};
        const projectInfo = results.project_info || {};
        const inpPath = projectInfo.inp_path || '';
        const inpMtime = projectInfo.inp_mtime ? new Date(projectInfo.inp_mtime * 1000) : null;

        // Utiliser directement is_decisional du readiness_gate
        const isDecisional = readinessGate.is_decisional || false;
        const mode = isDecisional ? 'DÉCISIONNEL' : 'INDICATIF';
        const modeClass = isDecisional ? 'decisionnel' : 'indicatif';

        const config = results.config || {};
        const paramsUsed = results.params_used || {};
        // Ce qui a été calculé, jamais les réglages affichés à côté
        const profileName = results.simulation_metadata?.pattern?.label || paramsUsed.profile || config.demand_profile || 'Non spécifié';
        const scenarioName = paramsUsed.scenario_name || config.scenario || 'Non spécifié';

        document.getElementById('simulationModeDisplay').innerHTML = 
            `<span class="mode-badge ${modeClass}">Mode: ${escapeHtml(mode)}</span>
             <div class="mt-2"><strong>Profil:</strong> ${escapeHtml(profileName)} | <strong>Scénario:</strong> ${escapeHtml(scenarioName)}</div>`;
        if (!isDecisional) {
            document.getElementById('simulationModeDisplay').innerHTML += buildReadinessExplanationHtml(readinessGate);
        }

        const inpDisplay = document.getElementById('inpSourceDisplay');
        if (inpDisplay) {
            const inpName = inpPath ? inpPath.split('/').pop().split('\\').pop() : 'N/A';
            const mtimeLabel = inpMtime ? inpMtime.toLocaleString() : 'N/A';
            inpDisplay.innerHTML = `
                <div class="alert alert-light border d-flex flex-column flex-md-row align-items-md-center justify-content-between py-2 px-3 mb-0">
                    <div><strong>INP utilisé:</strong> <code>${escapeHtml(inpName)}</code></div>
                    <div class="text-muted small mt-1 mt-md-0">Modifié le: ${escapeHtml(mtimeLabel)}</div>
                </div>
            `;
        }

        const verdictGlobal = summary.overall_status || '-';
        const verdictClass = verdictGlobal === 'CONFORME' ? 'conforme' : 'non-conforme';
        document.getElementById('kpiVerdict').innerHTML = 
            `<span class="verdict-badge ${verdictClass}">${escapeHtml(verdictGlobal)}</span>`;

        const pressureConformPct = summary.nodes_total > 0 ? 
             Math.round(((summary.nodes_total - summary.nodes_pressure_non_conform_total) / summary.nodes_total) * 100)
            : 0;
        document.getElementById('kpiPressureConformity').innerHTML = 
            `${pressureConformPct}<span class="kpi-unit">%</span>`;

        const kpiData = results.kpi || {};
        const serviceData = kpiData.service || {};
        let criticalHourH = serviceData.critical_hour_h;

        if (criticalHourH === null || criticalHourH === undefined) {
            const desktopResult = results.desktop_result || {};
            const kpisDesktop = desktopResult.kpis || {};
            const serviceDesktop = kpisDesktop.service || {};
            criticalHourH = serviceDesktop.critical_hour_h;
        }

        const criticalHourDisplay = (criticalHourH !== null && criticalHourH !== undefined) ? 
             Math.round(criticalHourH)
            : '-';
        document.getElementById('kpiCriticalHour').innerHTML = 
            `${criticalHourDisplay}<span class="kpi-unit">h</span>`;

        document.getElementById('kpiNodesUnderPressure').textContent = 
            summary.nodes_pressure_non_conform_total || summary.nodes_non_conform || '-';

        const velocityConformPct = summary.nodes_total > 0 && summary.links_non_conform !== undefined ?
             Math.round(((summary.nodes_total - summary.links_non_conform) / summary.nodes_total) * 100)
            : 0;
        document.getElementById('kpiVelocityConformity').innerHTML = 
            `${velocityConformPct}<span class="kpi-unit">%</span>`;

        document.getElementById('kpiNodesVelocityNC').textContent = 
            summary.links_non_conform || '-';

        displayAgentActions(results);
        loadKPIDetails(results);
        renderKpiDashboard(results);
        loadParamsUsed(results);
        loadCriticalPaths(results);
        loadFigures();
        loadReports();

        // Ne pas forcer le basculement automatique vers l'onglet Résultats
        // L'utilisateur peut naviguer manuellement entre les onglets
    } catch (error) {
        console.error('Erreur chargement résultats:', error);
        signalerSansResultats('erreur');
        alert('Erreur lors du chargement des résultats. Vérifiez la console.');
    }
}

function loadKPIDetails(results) {
    const summary = results.summary || {};
    const workflow = results.workflow || {};
    const readinessGate = workflow.readiness_gate || {};

    const kpiDetailsDiv = document.getElementById('kpiDetailsContent');

    let html = '<div class="row">';

    // Colonne 1: Statut global
    html += '<div class="col-md-6 mb-4">';
    html += '<div class="card"><div class="card-body">';
    html += '<h6 class="card-title"><i class="fas fa-info-circle me-2"></i>Statut global</h6>';
    html += '<table class="table table-sm">';
    html += `<tr><td><strong>Verdict global</strong></td><td><span class="badge bg-danger">${escapeHtml(summary.overall_status || '-')}</span></td></tr>`;
    html += `<tr><td><strong>Statut pression</strong></td><td><span class="badge bg-danger">${escapeHtml(summary.pressure_status || '-')}</span></td></tr>`;
    html += `<tr><td><strong>Statut vitesse</strong></td><td><span class="badge bg-danger">${escapeHtml(summary.velocity_status || '-')}</span></td></tr>`;
    html += `<tr><td><strong>Problèmes critiques</strong></td><td>${summary.critical_issues || 0}</td></tr>`;
    html += `<tr><td><strong>Avertissements</strong></td><td>${summary.warnings || 0}</td></tr>`;
    html += '</table>';
    html += '</div></div>';
    html += '</div>';

    // Colonne 2: Analyse du réseau
    html += '<div class="col-md-6 mb-4">';
    html += '<div class="card"><div class="card-body">';
    html += '<h6 class="card-title"><i class="fas fa-network-wired me-2"></i>Analyse du réseau</h6>';
    html += '<table class="table table-sm">';
    html += `<tr><td><strong>Nœuds au total</strong></td><td>${summary.nodes_total || 0}</td></tr>`;
    html += `<tr><td><strong>Nœuds non conformes</strong></td><td>${summary.nodes_non_conform || 0}</td></tr>`;
    html += `<tr><td><strong>Nœuds sous-pression</strong></td><td>${summary.nodes_pressure_non_conform_total || 0}</td></tr>`;
    html += `<tr><td><strong>Nœuds sur-pression</strong></td><td>${summary.nodes_over_pressure || 0}</td></tr>`;
    html += `<tr><td><strong>Tronçons NC vitesse</strong></td><td>${summary.links_non_conform || 0}</td></tr>`;
    html += '</table>';
    html += '</div></div>';
    html += '</div>';

    html += '</div><div class="row">';

    // Colonne 3: Pressions
    html += '<div class="col-md-6 mb-4">';
    html += '<div class="card"><div class="card-body">';
    html += '<h6 class="card-title"><i class="fas fa-tachometer-alt me-2"></i>Pressions</h6>';
    html += '<table class="table table-sm">';
    html += `<tr><td><strong>Pression min</strong></td><td>${summary.pressure_min ? summary.pressure_min.toFixed(2) : '-'} m</td></tr>`;
    html += `<tr><td><strong>Pression max</strong></td><td>${summary.pressure_max ? summary.pressure_max.toFixed(2) : '-'} m</td></tr>`;
    html += `<tr><td><strong>Nœud critique</strong></td><td>${escapeHtml(summary.worst_node || '-')}</td></tr>`;
    html += `<tr><td><strong>Pression critique</strong></td><td>${summary.worst_pressure ? summary.worst_pressure.toFixed(2) : '-'} m</td></tr>`;
    html += `<tr><td><strong>% sous seuil</strong></td><td>${summary.worst_pressure_under_pct ? summary.worst_pressure_under_pct.toFixed(1) : '-'}%</td></tr>`;
    html += '</table>';
    html += '</div></div>';
    html += '</div>';

    // Colonne 4: Qualification des données
    html += '<div class="col-md-6 mb-4">';
    html += '<div class="card"><div class="card-body">';
    html += '<h6 class="card-title"><i class="fas fa-check-circle me-2"></i>Qualification des données</h6>';
    html += '<table class="table table-sm">';
    html += `<tr><td><strong>Statut</strong></td><td><span class="badge bg-warning">${escapeHtml(readinessGate.status || 'indicatif_uniquement')}</span></td></tr>`;
    html += `<tr><td><strong>Mode de pompage</strong></td><td>${escapeHtml(summary.pumping_mode || 'gravitaire')}</td></tr>`;

    if (readinessGate.missing_inputs && readinessGate.missing_inputs.length > 0) {
        html += `<tr><td><strong>Données manquantes</strong></td><td><ul class="mb-0">`;
        readinessGate.missing_inputs.forEach(input => {
            html += `<li><small>${escapeHtml(formatReadinessInputLabel(input))}</small></li>`;
        });
        html += `</ul></td></tr>`;
    }

    html += '</table>';
    html += '</div></div>';
    html += '</div>';

    html += '</div>';

    kpiDetailsDiv.innerHTML = html;
}
