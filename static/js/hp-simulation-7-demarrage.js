/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 7/7 — profils et scénarios, valeurs par défaut, arrêt d'un calcul, état à l'ouverture de la page.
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

// Charger les profils de demande et scénarios au démarrage
async function loadProfilesAndScenarios() {
    try {
        // Charger les profils de demande
        const profilesResponse = await fetch(`/get_simulation_profiles?project_id=${projectId}`);
        const profilesData = await profilesResponse.json();

        if (profilesData && profilesData.profiles) {
            const profileSelect = document.getElementById('demandProfile');
            profileSelect.innerHTML = '';

            // Grouper par catégorie - Général (domestique, industriel, tertiaire) + Fichier INP (extrait)
            const categories = {
                'modele': [],
                'general': []
            };

            for (const [id, profile] of Object.entries(profilesData.profiles)) {
                // Regrouper domestique, industriel, tertiaire, reference dans 'general'
                if (['domestique', 'industriel', 'tertiaire', 'reference'].includes(profile.category)) {
                    categories['general'].push({id, ...profile});
                } else if (profile.category === 'modele') {
                    categories['modele'].push({id, ...profile});
                } else {
                    categories['general'].push({id, ...profile});
                }
            }

            // Ajouter les options par catégorie
            const categoryLabels = {
                'modele': 'Projet',
                'general': 'Profils types'
            };

            for (const [cat, profiles] of Object.entries(categories)) {
                if (profiles.length > 0) {
                    const optgroup = document.createElement('optgroup');
                    optgroup.label = categoryLabels[cat];

                    profiles.forEach(profile => {
                        const option = document.createElement('option');
                        option.value = profile.id;
                        option.textContent = profile.label;
                        option.dataset.description = profile.description;
                        option.dataset.category = profile.category;
                        optgroup.appendChild(option);
                    });

                    profileSelect.appendChild(optgroup);
                }
            }

            // Par défaut, le profil du modèle : c'est ce que calcule EPANET sans autre indication.
            profileSelect.value = 'MODELE';
            updateProfileDescription();
            document.dispatchEvent(new CustomEvent('hp:modele', { detail: profilesData }));
            reglerDureeModele(profilesData.duree_modele_h, profilesData.duree_proposee);
        }

        // Charger les scénarios
        const scenariosResponse = await fetch('/get_simulation_scenarios');
        const scenariosData = await scenariosResponse.json();

        if (scenariosData && scenariosData.scenarios) {
            const scenarioSelect = document.getElementById('scenario');
            scenarioSelect.innerHTML = '';

            // Grouper par catégorie
            const categories = {
                'reference': [],
                'routine': [],
                'extreme': [],
                'urgence': [],
                'saisonnier': [],
                'planification': [],
                'inconnu': []
            };

            for (const [id, scenario] of Object.entries(scenariosData.scenarios)) {
                categories[scenario.category].push({id, ...scenario});
            }

            // Ajouter les options par catégorie
            const categoryLabels = {
                'reference': '📊 Référence',
                'routine': '🔄 Routine',
                'extreme': '⚡ Extrême',
                'urgence': '🚨 Urgence',
                'saisonnier': '🌦️ Saisonnier',
                'planification': '📝 Planification',
                'inconnu': '❓ Autres'
            };

            for (const [cat, scenarios] of Object.entries(categories)) {
                if (scenarios.length > 0) {
                    const optgroup = document.createElement('optgroup');
                    optgroup.label = categoryLabels[cat];

                    scenarios.forEach(scenario => {
                        const option = document.createElement('option');
                        option.value = scenario.id;
                        option.textContent = scenario.label;
                        option.dataset.description = scenario.description;
                        option.dataset.factor = scenario.demand_factor;
                        option.dataset.category = scenario.category;
                        optgroup.appendChild(option);
                    });

                    scenarioSelect.appendChild(optgroup);
                }
            }

            // Sélectionner NORMAL par défaut
            const normalOption = Array.from(scenarioSelect.options).find(opt => opt.value === 'NORMAL');
            if (normalOption) {
                scenarioSelect.value = 'NORMAL';
            } else if (scenarioSelect.options.length > 0) {
                scenarioSelect.selectedIndex = 0;
            }
            updateScenarioDescription();
        }

    } catch (error) {
        console.error('Erreur chargement profils/scénarios:', error);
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
document.getElementById('simDuration')?.addEventListener('change', (e) => {
    const affichage = document.getElementById('durationDisplay');
    const heures = parseInt(e.target.value);
    if (affichage) affichage.textContent = heures ? `${heures} heures` : e.target.selectedOptions[0]?.text || '';
});

// Mettre à jour la description du profil
function updateProfileDescription() {
    const select = document.getElementById('demandProfile');
    const descDiv = document.getElementById('profileDescription');
    const selectedOption = select.options[select.selectedIndex];

    if (selectedOption && selectedOption.dataset.description) {
        descDiv.textContent = selectedOption.dataset.description;
    } else {
        descDiv.textContent = 'Sélectionnez un profil de demande';
    }
}

// Mettre à jour la description du scénario
function updateScenarioDescription() {
    const select = document.getElementById('scenario');
    const descDiv = document.getElementById('scenarioDescription');
    const selectedOption = select.options[select.selectedIndex];

    if (selectedOption && selectedOption.dataset.description) {
        const factor = selectedOption.dataset.factor || '1.0';
        descDiv.textContent = `${selectedOption.dataset.description} (Facteur: ${factor}x)`;
    } else {
        descDiv.textContent = 'Sélectionnez un scénario';
    }
}

// Fallback function pour charger les profils si loadProfilesAndScenarios échoue
function loadDefaults() {
    try {
        const profileSelect = document.getElementById('demandProfile');
        const scenarioSelect = document.getElementById('scenario');
        if (profileSelect) {
            profileSelect.innerHTML = `
                <optgroup label="General">
                    <option value="MODELE" selected>Celui du modèle</option>
                    <option value="DOMESTIQUE">Domestique</option>
                    <option value="INDUSTRIEL">Industriel</option>
                    <option value="COMMERCIAL">Commercial</option>
                </optgroup>`;
        }
        if (scenarioSelect) {
            scenarioSelect.innerHTML = `
                <optgroup label="Scenarios">
                    <option value="NORMAL" selected>Normal</option>
                    <option value="JOUR">Jour</option>
                    <option value="NUIT">Nuit</option>
                    <option value="POINTE">Pointe</option>
                    <option value="ETE">Été</option>
                    <option value="HIVER">Hiver</option>
                </optgroup>`;
        }
    } catch(e) { console.error('Fallback load error:', e); }
}

// Add event listeners with protection
try {
    const profileEl = document.getElementById('demandProfile');
    const scenarioEl = document.getElementById('scenario');
    if (profileEl) profileEl.addEventListener('change', updateProfileDescription || function(){});
    if (scenarioEl) scenarioEl.addEventListener('change', updateScenarioDescription || function(){});
} catch(e) { console.error('Event listener error:', e); }

// Charger au demarrage avec fallback
if (typeof loadProfilesAndScenarios === 'function') {
    try { loadProfilesAndScenarios(); } catch(e) { 
        console.error('Load error:', e); 
        loadDefaults(); 
    }
} else {
    loadDefaults();
}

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
                autoBtn.innerHTML = '<i class="fas fa-layer-group me-1"></i> Comparer les 4 scénarios';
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
