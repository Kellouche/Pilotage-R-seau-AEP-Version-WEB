/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 7/7 — lecture du modèle, arrêt d'un calcul, état à l'ouverture de la page.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
function getAgentBadge(agentName) {
    const badges = {
        'Agent Pression': '<span class="badge bg-danger me-2"><i class="fas fa-tint"></i> Pression</span>',
        'Agent Hydraulique': '<span class="badge bg-primary me-2"><i class="fas fa-water"></i> Hydraulique</span>',
        'Agent Technique': '<span class="badge bg-info me-2"><i class="fas fa-wrench"></i> Technique</span>',
        'Agent Exploitation': '<span class="badge bg-success me-2"><i class="fas fa-cogs"></i> Exploitation</span>',
        'Coordinateur': '<span class="badge bg-warning text-dark me-2"><i class="fas fa-users"></i> Coordinateur</span>'
    };
    return badges[agentName] || `<span class="badge bg-secondary me-2">${escapeHtml(agentName)}</span>`;
}

function getStatusBadge(status) {
    const badges = {
        'CRITIQUE': '<span class="badge bg-danger">CRITIQUE</span>',
        'ALERTE': '<span class="badge bg-warning text-dark">ALERTE</span>',
        'OK': '<span class="badge bg-success">OK</span>'
    };
    return badges[status] || `<span class="badge bg-secondary">${escapeHtml(status)}</span>`;
}

// Retour terrain : un seul écran de saisie, « Données terrain » de l'atelier (hp-terrain.js).
function recordFeedback() {
    const volet = document.getElementById('voletDonnees');
    if (volet) { bootstrap.Offcanvas.getOrCreateInstance(volet).show(); }
}

// Ce que dit le fichier EPANET : demande heure par heure, profils enregistrés, durée, pression requise.
async function chargerModele() {
    try {
        const reponse = await fetch(`/get_simulation_profiles?project_id=${encodeURIComponent(projectId)}`);
        const donnees = await reponse.json();
        if (!donnees || !donnees.success) { return; }
        document.dispatchEvent(new CustomEvent('hp:modele', { detail: donnees }));
        reglerDureeModele(donnees.duree_modele_h, donnees.duree_proposee);
    } catch (erreur) {
        console.error('Lecture du modèle impossible :', erreur);
    }
}

// La durée affichée est celle qui sera calculée : on part de celle du modèle.
// Fichier à un seul instant alors que le réseau évolue : 24 h proposées, l'instant reste possible.
function reglerDureeModele(heures, proposee) {
    const select = document.getElementById('simDuration');
    if (!select || heures === null || heures === undefined) return;
    const standard = Array.from(select.options).find(o => Number(o.value) === Number(heures));
    if (standard) {
        select.value = standard.value;
    } else {
        const option = new Option(heures > 0 ? `Modèle (${String(heures).replace('.', ',')} h)` : 'Instant (régime permanent)', 'modele');
        select.insertBefore(option, select.firstChild);
        select.value = proposee ? String(proposee.heures) : 'modele';
    }
    const raison = document.getElementById('dureeRaison');
    if (raison) {
        raison.textContent = proposee ? proposee.raison : '';
        raison.hidden = !proposee;
    }
    select.dispatchEvent(new Event('change', { bubbles: true }));
}
// Modèle à un seul instant dont la demande se met à varier (profil choisi) : 24 h proposées ; l'instant revient avec elle.
let dureeProposeeParDemande = false;
document.addEventListener('hp:demande', (e) => {
    const select = document.getElementById('simDuration'), raison = document.getElementById('dureeRaison');
    const instant = select && Array.from(select.options).find(o => o.value === 'modele' && o.text.startsWith('Instant'));
    if (!instant) { return; }
    if (e.detail.varie && select.value === 'modele') {
        select.value = '24';
        dureeProposeeParDemande = true;
    } else if (!e.detail.varie && dureeProposeeParDemande && select.value === '24') {
        select.value = 'modele';
        dureeProposeeParDemande = false;
    } else { return; }
    raison.textContent = dureeProposeeParDemande ? 'Le fichier ne prévoit qu\'un seul instant, mais la demande choisie varie dans la journée : 24 h sont proposées.' : '';
    raison.hidden = !dureeProposeeParDemande;
    select.dispatchEvent(new Event('change', { bubbles: true }));
});
document.getElementById('simDuration')?.addEventListener('change', (e) => {
    const affichage = document.getElementById('durationDisplay');
    const heures = parseInt(e.target.value);
    if (affichage) affichage.textContent = heures ? `${heures} heures` : e.target.selectedOptions[0]?.text || '';
    const raison = document.getElementById('dureeRaison'), seulInstant = e.target.selectedOptions[0]?.text.startsWith('Instant');
    if (seulInstant && window.HPDemande?.varie()) {
        raison.textContent = 'À un seul instant, seule la demande de 0 h est calculée : l\'heure de pointe est ignorée.';
        raison.hidden = false;
    } else if (raison.textContent.startsWith('À un seul instant') || (seulInstant && dureeProposeeParDemande)) {
        raison.hidden = true;
        raison.textContent = '';
    }
    if (seulInstant) { dureeProposeeParDemande = false; }
});

chargerModele();

const resultsTabEl = document.getElementById('results-tab');
if (resultsTabEl) {
    resultsTabEl.addEventListener('shown.bs.tab', () => {
        // Afficher le loader quand on clique manuellement sur l'onglet
        document.getElementById('noResultsBlock').style.display = 'none';
        document.getElementById('resultsContent').style.display = 'none';
        document.getElementById('loadingResultsBlock').style.display = 'block';
        loadResults({ retry: false });
    });
}

async function stopSimulation() {
    if (!(await window.hpAtelier.confirmerArret())) {
        return;
    }
    const stopBtn = document.getElementById('stopSimBtn');
    const barre = document.getElementById('simProgressBar');
    const dernierMessage = (document.getElementById('simStatusText') || {}).textContent || '';
    const dernierPct = barre ? Math.round(parseFloat(barre.style.width) || 0) : 0;
    if (stopBtn) {
        stopBtn.disabled = true;
        stopBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span>Arrêt en cours...';
    }
    try {
        const response = await fetch(`/stop_simulation/${projectId}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ reason: "Simulation arrêtée par l'utilisateur" })
        });
        const data = await response.json();
        if (data.success) {
            if (simulationPolling) {
                clearInterval(simulationPolling);
                simulationPolling = null;
            }
            if (simulationTimerInterval) {
                clearInterval(simulationTimerInterval);
                simulationTimerInterval = null;
            }
            if (barre) { barre.classList.remove('progress-bar-striped', 'progress-bar-animated'); }
            if (window.setSimulationLocked) window.setSimulationLocked(false);
            document.getElementById('simRunningBlock').style.display = 'none';
            document.getElementById('simIdleBlock').style.display = 'block';
            const autoBtn = document.getElementById('autoWorkflowBtn');
            if (autoBtn) {
                autoBtn.disabled = false;
                autoBtn.innerHTML = LIBELLE_COMPARER;
            }
            const cancelledAlert = document.getElementById('simCancelledAlert');
            if (cancelledAlert) {
                const cancelledText = document.getElementById('simCancelledText');
                if (cancelledText) {
                    cancelledText.textContent = 'Arrêté à ' + dernierPct + ' %'
                        + (dernierMessage ? ' · ' + dernierMessage : '')
                        + '. ' + (data.message || "Calcul arrêté par l'utilisateur.");
                }
                cancelledAlert.style.display = 'block';
            }
        } else {
            alert(data.error || "Impossible d'arrêter la simulation");
            if (stopBtn) {
                stopBtn.disabled = false;
                stopBtn.innerHTML = '<i class="fas fa-stop-circle me-2"></i>Arrêter la simulation';
            }
        }
    } catch (err) {
        console.error('Erreur arrêt simulation:', err);
        if (window.setSimulationLocked) window.setSimulationLocked(false);
        document.getElementById('simRunningBlock').style.display = 'none';
        document.getElementById('simIdleBlock').style.display = 'block';
        const alerte = document.getElementById('simCancelledAlert');
        if (alerte) {
            document.getElementById('simCancelledText').textContent = 'Arrêt non confirmé par le serveur. Dernier état connu : '
                + dernierPct + ' %' + (dernierMessage ? ' · ' + dernierMessage : '') + '.';
            alerte.style.display = 'block';
        }
    }
}

window.addEventListener('beforeunload', function(e) {
    if (window.isSimulationRunning && !document.getElementById('avisFin').checked) {   // email demandé : on peut fermer la page
        e.preventDefault();
        e.returnValue = 'Une simulation est actuellement en cours de calcul.';
        return e.returnValue;
    }
});

async function checkInitialSimulationStatus() {
    try {
        const response = await fetch(`/simulation_status/${projectId}`);
        if (!response.ok) return;
        const data = await response.json();
        const info = document.getElementById('simRepriseInfo');
        const texte = document.getElementById('simRepriseTexte');
        const suivre = document.getElementById('suivreSimBtn');
        if (!info || !texte || !suivre) return;
        if (data.status === 'running') {
            // Jamais de verrouillage automatique : l'utilisateur décide de suivre le calcul.
            texte.textContent = data.message
                ? 'Une simulation est déjà en cours : ' + data.message
                : 'Une simulation est déjà en cours pour ce projet.';
            suivre.hidden = false;
            suivre.onclick = function () {
                info.hidden = true;
                if (window.setSimulationLocked) window.setSimulationLocked(true);
                if (window.showMainTab) window.showMainTab('simulation');
                document.getElementById('simIdleBlock').style.display = 'none';
                document.getElementById('simRunningBlock').style.display = 'block';
                const progress = data.progress || 0;
                document.getElementById('simProgressBar').style.width = progress + '%';
                document.getElementById('simProgressBar').textContent = Math.round(progress) + '%';
                document.getElementById('simStatusText').textContent = data.message || 'Simulation en cours...';
                simulationStartTime = Date.now();
                simulationTimerInterval = setInterval(updateSimulationTimer, 1000);
                startPolling();
            };
            info.hidden = false;
        } else if (data.status === 'interrupted') {
            texte.textContent = data.message || 'Le calcul précédent a été interrompu. Relancez la simulation.';
            suivre.hidden = true;
            info.hidden = false;
        } else if (data.status === 'awaiting_confirmation') {
            // Comparaison terminée : réafficher le classement déjà calculé après un rechargement.
            try {
                const r = await fetch('/get_project_results/' + projectId);
                const results = await r.json();
                if ((results.workflow_auto || {}).screening_summary) {
                    screeningData = results;
                    displayScreeningResults(results);
                    document.getElementById('screeningResultsCard').style.display = 'block';
                }
            } catch (ignore) { /* classement indisponible : l'utilisateur peut relancer */ }
        }
    } catch (e) {
        console.error('Erreur check initial status:', e);
    }
}

checkReadiness();
checkInitialSimulationStatus();

// Boutons de la page (data-action), avant tout affichage de résultats.
HPActions.declarer({
    centerFigure, continueWithBestScenario, copyToClipboard, downloadAllCurves, downloadAllMaps,
    downloadCriticalPathMapPng, exportForPublication, printCriticalPathMap, printFigure, recordFeedback,
    resetCriticalPathMapView, resetStyleOverrides, selectCustomScenario, stopSimulation, toggleStyleCustomizer,
    zoomCriticalPathMap, zoomIn, zoomOut,
    onStyleSelectChange() { onStyleSelectChange(this.value); },
    'HPReglages.charger': () => HPReglages.charger(),
    'HPReglages.enregistrer': () => HPReglages.enregistrer(),
});
