
        const projectId = "SC2026-Base";
        let simulationPolling = null;
        let simulationStartTime = null;
        let simulationTimerInterval = null;
        let cachedNetworkData = null;
        let cachedSortedNetworkNodes = null;
        let cachedDailyInputBounds = null;
        let cachedDailyInputUnits = null;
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

        document.getElementById('launchSimBtn').addEventListener('click', launchSimulation);

        const readinessLabelByKey = {
            inp_model: 'Modèle INP du réseau',
            pressure_timeseries_min_3_points: 'Série temporelle de pression avec au moins 3 points',
            inlet_flow_timeseries: 'Série temporelle de débit entrant',
            hourly_demand_pattern: 'Profil horaire de demande'
        };

        function formatReadinessInputLabel(inputKey) {
            return readinessLabelByKey[inputKey] || inputKey || 'Non renseigné';
        }

        function compareNodeIds(a, b) {
            return String(a || '').localeCompare(String(b || ''), 'fr', { numeric: true, sensitivity: 'base' });
        }

        async function getSortedNetworkNodes() {
            if (cachedSortedNetworkNodes) return cachedSortedNetworkNodes;
            try {
                const networkData = await getNetworkDataCached();
                const nodes = Array.isArray(networkData.nodes) ? networkData.nodes : [];
                cachedSortedNetworkNodes = nodes
                    .map(node => ({
                        id: String(node.id || '').trim(),
                        type: String(node.type || '').trim()
                    }))
                    .filter(node => node.id)
                    .sort((a, b) => compareNodeIds(a.id, b.id));
            } catch (error) {
                console.error('Erreur chargement liste des nœuds:', error);
                cachedSortedNetworkNodes = [];
            }
            return cachedSortedNetworkNodes;
        }

        function buildPointOptionsHtml(nodes, selectedValue) {
            const currentValue = String(selectedValue || '').trim();
            const options = ['<option value="">Sélectionner un nœud</option>'];
            nodes.forEach(node => {
                const nodeId = String(node.id || '');
                const selected = nodeId === currentValue ? ' selected' : '';
                const typeLabel = node.type ? ` (${escapeHtml(node.type)})` : '';
                options.push(`<option value="${escapeHtml(nodeId)}"${selected}>${escapeHtml(nodeId)}${typeLabel}</option>`);
            });
            if (currentValue && !nodes.some(node => node.id === currentValue)) {
                options.push(`<option value="${escapeHtml(currentValue)}" selected>${escapeHtml(currentValue)}</option>`);
            }
            return options.join('');
        }

        function getDefaultDailyInputBounds() {
            return {
                pressure_m: { min: 0.1, max: 70.0 },
                inlet_flow_ls: { min: 5.56, max: 111.11 }
            };
        }

        async function getDailyInputBounds() {
            if (cachedDailyInputBounds) return cachedDailyInputBounds;
            try {
                const response = await fetch(`/get_daily_inputs/${projectId}`);
                const data = await response.json();
                if (data.success && data.bounds) {
                    cachedDailyInputBounds = data.bounds;
                    cachedDailyInputUnits = data.units || null;
                    return cachedDailyInputBounds;
                }
            } catch (error) {
                console.error('Erreur chargement bornes des données journalières:', error);
            }
            cachedDailyInputBounds = getDefaultDailyInputBounds();
            return cachedDailyInputBounds;
        }

        function getValueBoundsForTable(tableId, bounds) {
            if (tableId === 'pressureDailyTable') {
                return bounds.pressure_m || getDefaultDailyInputBounds().pressure_m;
            }
            return bounds.inlet_flow_ls || getDefaultDailyInputBounds().inlet_flow_ls;
        }

        function getUnitLabelForTable(tableId) {
            return tableId === 'pressureDailyTable' ?
                 (cachedDailyInputUnits.pressure_ui || 'm')
                : (cachedDailyInputUnits.flow_ui || 'l/s');
        }

        function renderProjectUnitsReference() {
            const box = document.getElementById('projectUnitsReference');
            const pressureUnit = cachedDailyInputUnits.pressure_ui || 'm';
            const flowUnit = cachedDailyInputUnits.flow_ui || 'l/s';
            const flowEpanet = cachedDailyInputUnits.flow_epanet || 'CMH';
            const pressureEpanet = cachedDailyInputUnits.pressure_epanet || 'METERS';
            const source = cachedDailyInputUnits.reference_inp ?
                 String(cachedDailyInputUnits.reference_inp).split(/[\\\\/]/).pop()
                : 'premier fichier INP du projet';

            const pressureTitle = document.getElementById('pressureDailyTitle');
            const pressureHeader = document.getElementById('pressureDailyValueHeader');
            const inletTitle = document.getElementById('inletDailyTitle');
            const inletHeader = document.getElementById('inletDailyValueHeader');

            if (pressureTitle) {
                pressureTitle.innerHTML = `<i class="fas fa-tachometer-alt me-2"></i>Pression (${escapeHtml(pressureUnit)})`;
            }
            if (pressureHeader) {
                pressureHeader.textContent = `Pression (${pressureUnit})`;
            }
            if (inletTitle) {
                inletTitle.innerHTML = `<i class="fas fa-water me-2"></i>Débit entrant (${escapeHtml(flowUnit)})`;
            }
            if (inletHeader) {
                inletHeader.textContent = `Débit entrant (${flowUnit})`;
            }
            if (box) {
                box.innerHTML = `
                    <i class="fas fa-ruler-combined me-2"></i>
                    <strong>Référentiel d’unités du projet</strong><br>
                    Source de référence : <code>${escapeHtml(source)}</code><br>
                    EPANET : débit <strong>${escapeHtml(flowEpanet)}</strong>, pression <strong>${escapeHtml(pressureEpanet)}</strong><br>
                    Saisie HydroPilot : débit <strong>${escapeHtml(flowUnit)}</strong>, pression <strong>${escapeHtml(pressureUnit)}</strong>
                `;
            }
        }

        async function initializeProjectUnitsReference() {
            try {
                await getDailyInputBounds();
            } catch (error) {
                console.warn('Initialisation du référentiel d’unités:', error);
            }
            renderProjectUnitsReference();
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

            messages.push('Les saisies journalières manuelles ne font passer en mode décisionnel que si elles sont valides et dans les bornes attendues.');

            return `
                <div class="alert alert-warning mt-3 mb-0">
                    <strong>Pourquoi le mode reste indicatif </strong>
                    <div class="mt-2">${messages.join('<br>')}</div>
                </div>
            `;
        }

        async function launchSimulation(extraConfig = {}) {
            const config = {
                demand_profile: document.getElementById('demandProfile').value,
                scenario: document.getElementById('scenario').value,
                duration: parseInt(document.getElementById('simDuration').value),
                pumpMode: document.getElementById('pumpMode').value,
                pressureMin: parseFloat(document.getElementById('pressureMin').value),
                pressureMax: parseFloat(document.getElementById('pressureMax').value),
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
                skipAuditHydraulique: document.getElementById('ignoreHydraulicAudit').checked,
                consoleCompact: document.getElementById('compactConsole').checked,
                useDocumentDailyInputs: document.getElementById('useDailyInputs').checked || false,
                genererGraphiquesHauteResolution: document.getElementById('generateHighRes').checked || false,
                skipPdfReports: document.getElementById('skipPdfReports').checked || false,
                skipPressureProfiles: document.getElementById('skipPressureProfiles').checked || false
            };
            Object.assign(config, extraConfig || {});

            try {
                const response = await fetch(`/run_simulation`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ project_id: projectId, config_overrides: config })
                });

                if (response.ok) {
                    const data = await response.json();
                    document.querySelector('#simulation-tab').click();
                    document.getElementById('simIdleBlock').style.display = 'none';
                    document.getElementById('simRunningBlock').style.display = 'block';
                    
                    simulationStartTime = Date.now();
                    simulationTimerInterval = setInterval(updateSimulationTimer, 1000);
                    
                    startPolling();
                } else {
                    alert('Erreur lors du lancement de la simulation');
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
                        if (simulationTimerInterval) {
                            clearInterval(simulationTimerInterval);
                            simulationTimerInterval = null;
                        }
                        document.getElementById('simRunningBlock').style.display = 'none';
                        
                        // Afficher l'onglet Résultats et son contenu
                        document.querySelectorAll('#mainTabs .nav-link').forEach(tab => tab.classList.remove('active'));
                        document.getElementById('results-tab').classList.add('active');
                        document.getElementById('configPane').style.display = 'none';
                        document.getElementById('simulationPane').style.display = 'none';
                        document.getElementById('resultsPane').style.display = 'block';
                        
                        // Afficher le message de chargement
                        document.getElementById('noResultsBlock').style.display = 'none';
                        document.getElementById('resultsContent').style.display = 'none';
                        document.getElementById('loadingResultsBlock').style.display = 'block';
                        
                        // Charger les résultats après un court délai
                        setTimeout(() => {
                            resultsLoadAttempts = 0;
                            loadResults({ retry: true });
                        }, 500);
                    } else if (data.status === 'error') {
                        clearInterval(simulationPolling);
                        if (simulationTimerInterval) {
                            clearInterval(simulationTimerInterval);
                            simulationTimerInterval = null;
                        }
                        document.getElementById('simStatusText').textContent = 'Erreur: ' + (data.error || 'Erreur inconnue');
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
                                 <div class="mt-2"><strong>Profil:</strong> ${profileName} | <strong>Scénario:</strong> ${scenarioName}</div>`;
                            
                            if (data.missing_data && data.missing_data.length > 0) {
                                document.getElementById('simulationModeIndicator').innerHTML += 
                                    `<div class="mt-2 text-warning">Données minimales manquantes: ${data.missing_data.map(formatReadinessInputLabel).join(', ')}</div>`;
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
                
                const response = await fetch(`/get_project_results/${projectId}`);
                if (!response.ok) {
                    if (response.status === 404) {
                        document.getElementById('loadingResultsBlock').style.display = 'none';
                        document.getElementById('noResultsBlock').style.display = 'block';
                        if (retry && resultsLoadAttempts < MAX_RESULTS_LOAD_ATTEMPTS) {
                            resultsLoadAttempts += 1;
                            setTimeout(() => loadResults({ retry: true }), 800 * resultsLoadAttempts);
                        }
                        return;
                    }
                    throw new Error('Erreur HTTP: ' + response.status);
                }
                const results = await response.json();

                if (results.error) {
                    console.error('Erreur chargement résultats:', results.error);
                    document.getElementById('loadingResultsBlock').style.display = 'none';
                    document.getElementById('noResultsBlock').style.display = 'block';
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
                        alert(errorMsg);
                    }
                    return;
                }
                resultsLoadAttempts = 0;

                document.getElementById('loadingResultsBlock').style.display = 'none';
                document.getElementById('noResultsBlock').style.display = 'none';
                document.getElementById('resultsContent').style.display = 'block';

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
                // Prioriser dropdown (valeur actuelle) puis params_used (valeur sauvegardée)
                const profileName = document.getElementById('demandProfile').selectedOptions[0]?.text || paramsUsed.profile || config.demand_profile || 'Non spécifié';
                const scenarioName = document.getElementById('scenario').selectedOptions[0]?.text || paramsUsed.scenario_name || config.scenario || 'Non spécifié';
                
                document.getElementById('simulationModeDisplay').innerHTML = 
                    `<span class="mode-badge ${modeClass}">Mode: ${mode}</span>
                     <div class="mt-2"><strong>Profil:</strong> ${profileName} | <strong>Scénario:</strong> ${scenarioName}</div>`;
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
                    `<span class="verdict-badge ${verdictClass}">${verdictGlobal}</span>`;
                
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
                alert('Erreur lors du chargement des résultats. Vérifiez la console.');
            }
        }

        function loadKPIDetails(results) {
            const summary = results.summary || {};
            const workflow = results.workflow || {};
            const readinessGate = workflow.readiness_gate || {};
            
            const kpiDetailsDiv = document.getElementById('kpiDetailsContent');
            
            let html = '<div class="row">';
            
            // Colonne 1: Statut Global
            html += '<div class="col-md-6 mb-4">';
            html += '<div class="card"><div class="card-body">';
            html += '<h6 class="card-title"><i class="fas fa-info-circle me-2"></i>Statut Global</h6>';
            html += '<table class="table table-sm">';
            html += `<tr><td><strong>Verdict Global</strong></td><td><span class="badge bg-danger">${summary.overall_status || '-'}</span></td></tr>`;
            html += `<tr><td><strong>Statut Pression</strong></td><td><span class="badge bg-danger">${summary.pressure_status || '-'}</span></td></tr>`;
            html += `<tr><td><strong>Statut Vitesse</strong></td><td><span class="badge bg-danger">${summary.velocity_status || '-'}</span></td></tr>`;
            html += `<tr><td><strong>Issues Critiques</strong></td><td>${summary.critical_issues || 0}</td></tr>`;
            html += `<tr><td><strong>Avertissements</strong></td><td>${summary.warnings || 0}</td></tr>`;
            html += '</table>';
            html += '</div></div>';
            html += '</div>';
            
            // Colonne 2: Analyse Réseau
            html += '<div class="col-md-6 mb-4">';
            html += '<div class="card"><div class="card-body">';
            html += '<h6 class="card-title"><i class="fas fa-network-wired me-2"></i>Analyse Réseau</h6>';
            html += '<table class="table table-sm">';
            html += `<tr><td><strong>Nœuds Total</strong></td><td>${summary.nodes_total || 0}</td></tr>`;
            html += `<tr><td><strong>Nœuds Non-Conformes</strong></td><td>${summary.nodes_non_conform || 0}</td></tr>`;
            html += `<tr><td><strong>Nœuds Sous-Pression</strong></td><td>${summary.nodes_pressure_non_conform_total || 0}</td></tr>`;
            html += `<tr><td><strong>Nœuds Sur-Pression</strong></td><td>${summary.nodes_over_pressure || 0}</td></tr>`;
            html += `<tr><td><strong>Tronçons NC Vitesse</strong></td><td>${summary.links_non_conform || 0}</td></tr>`;
            html += '</table>';
            html += '</div></div>';
            html += '</div>';
            
            html += '</div><div class="row">';
            
            // Colonne 3: Pressions
            html += '<div class="col-md-6 mb-4">';
            html += '<div class="card"><div class="card-body">';
            html += '<h6 class="card-title"><i class="fas fa-tachometer-alt me-2"></i>Pressions</h6>';
            html += '<table class="table table-sm">';
            html += `<tr><td><strong>Pression Min</strong></td><td>${summary.pressure_min ? summary.pressure_min.toFixed(2) : '-'} m</td></tr>`;
            html += `<tr><td><strong>Pression Max</strong></td><td>${summary.pressure_max ? summary.pressure_max.toFixed(2) : '-'} m</td></tr>`;
            html += `<tr><td><strong>Nœud Critique</strong></td><td>${summary.worst_node || '-'}</td></tr>`;
            html += `<tr><td><strong>Pression Critique</strong></td><td>${summary.worst_pressure ? summary.worst_pressure.toFixed(2) : '-'} m</td></tr>`;
            html += `<tr><td><strong>% Sous Seuil</strong></td><td>${summary.worst_pressure_under_pct ? summary.worst_pressure_under_pct.toFixed(1) : '-'}%</td></tr>`;
            html += '</table>';
            html += '</div></div>';
            html += '</div>';
            
            // Colonne 4: Qualification Données
            html += '<div class="col-md-6 mb-4">';
            html += '<div class="card"><div class="card-body">';
            html += '<h6 class="card-title"><i class="fas fa-check-circle me-2"></i>Qualification Données</h6>';
            html += '<table class="table table-sm">';
            html += `<tr><td><strong>Statut</strong></td><td><span class="badge bg-warning">${readinessGate.status || 'indicatif_uniquement'}</span></td></tr>`;
            html += `<tr><td><strong>Mode Pompage</strong></td><td>${summary.pumping_mode || 'gravitaire'}</td></tr>`;
            
            if (readinessGate.missing_inputs && readinessGate.missing_inputs.length > 0) {
                html += `<tr><td><strong>Données Manquantes</strong></td><td><ul class="mb-0">`;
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

        function formatMetricValue(value, decimals = 2) {
            if (value === null || value === undefined || value === '') return '-';
            const num = Number(value);
            if (!Number.isFinite(num)) return escapeHtml(value);
            return num.toFixed(decimals);
        }

        function formatBool(value) {
            if (value === null || value === undefined) return '-';
            return value ? 'Oui' : 'Non';
        }

        function renderKpiDashboard(results) {
            const kpiSource = results.kpi || results.kpis || (results.desktop_result || {}).kpis || {};
            const desktopResult = results.desktop_result || {};
            const kpiSourceDesktop = desktopResult.kpis || {};
            const service = kpiSource.service || kpiSourceDesktop.service || {};
            const hydraulique = kpiSource.hydraulique || kpiSourceDesktop.hydraulique || {};
            const vitesse = kpiSource.vitesse_risque || kpiSourceDesktop.vitesse_risque || kpiSource.vitesse || kpiSourceDesktop.vitesse || {};
            const comparatif = kpiSource.comparatif_futur || kpiSourceDesktop.comparatif_futur || {};
            const finalAnalysis = desktopResult.final_analysis || {};
            const comparatifPressure = comparatif.pressure || {};
            const comparatifVelocity = comparatif.velocity || {};
            const summary = results.summary || {};
            const projectInfo = results.project_info || {};
            const params = results.params_used || results.config || {};

            const metaEl = document.getElementById('kpiDashboardMeta');
            if (metaEl) {
                const verdict = service.verdict_global || summary.overall_status || '-';
                const config = results.config || {};
                const paramsUsed = results.params_used || {};
                const scenario = projectInfo.scenario || config.scenario || paramsUsed.scenario_name || '-';
                const profile = config.demand_profile || paramsUsed.profile || '-';
                const timestamp = projectInfo.timestamp ?
                     new Date(projectInfo.timestamp).toLocaleString('fr-FR')
                    : '-';
                metaEl.innerHTML = `
                    <span class="kpi-chip">Verdict: ${escapeHtml(verdict)}</span>
                    <span class="kpi-chip">Scénario: ${escapeHtml(scenario)}</span>
                    <span class="kpi-chip">Profil: ${escapeHtml(profile)}</span>
                    <span class="kpi-chip">Horodatage: ${escapeHtml(timestamp)}</span>
                `;
            }

            const sections = [
                {
                    title: 'KPIs Service',
                    items: [
                        { label: 'Pas total', value: service.steps_total, unit: '' },
                        { label: 'Pas convergés', value: service.steps_valid, unit: '' },
                        { label: 'Pas non OK', value: service.steps_non_ok, unit: '' },
                        { label: 'Conformité pression', value: service.pressure_conformity_pct, unit: '%' },
                        { label: 'Verdict global', value: service.verdict_global, unit: '' },
                        { label: 'Heure critique', value: service.critical_hour_h, unit: 'h' },
                    ],
                },
                {
                    title: 'KPIs Hydraulique',
                    items: [
                        { label: 'Sous-pression (pas critique)', value: hydraulique.node_under_count_critical_step, unit: '' },
                        { label: 'Surpression (pas critique)', value: hydraulique.node_over_count_critical_step, unit: '' },
                        { label: 'Pire nœud', value: hydraulique.worst_pressure_node, unit: '' },
                        { label: 'Pire pression', value: hydraulique.worst_pressure_m, unit: 'm' },
                        { label: 'Récurrence (%)', value: hydraulique.pressure_recurrence_ratio_pct, unit: '%' },
                        { label: 'Sous-pression persistante', value: hydraulique.persistent_under_nodes_count, unit: '' },
                        { label: 'Surpression persistante', value: hydraulique.persistent_over_nodes_count, unit: '' },
                    ],
                },
                {
                    title: 'KPIs Vitesse / Risque',
                    items: [
                        { label: 'Nœuds vitesse non conforme', value: vitesse.velocity_non_ok_nodes_count, unit: '' },
                        { label: 'Pas non OK vitesse', value: vitesse.velocity_steps_non_ok, unit: '' },
                        { label: 'Vitesse faible persistante', value: vitesse.persistent_low_velocity_nodes_count, unit: '' },
                        { label: 'Vitesse élevée persistante', value: vitesse.persistent_high_velocity_nodes_count, unit: '' },
                        { label: 'Procédure déclenchée', value: formatBool(vitesse.procedure_declenchee), unit: '' },
                    ],
                },
                {
                    title: 'KPIs Comparatif Futur',
                    items: [
                        { label: 'Gain max pression', value: comparatifPressure.gain_max_pct ?? comparatif.pressure_gain_max_pct, unit: '%' },
                        { label: 'Gain min pression', value: comparatifPressure.gain_min_pct ?? comparatif.pressure_gain_min_pct, unit: '%' },
                        { label: 'Gain moyen pression', value: comparatifPressure.gain_mean_pct ?? comparatif.pressure_gain_mean_pct, unit: '%' },
                        { label: 'Gain max vitesse', value: comparatifVelocity.gain_max_pct ?? comparatif.velocity_gain_max_pct, unit: '%' },
                        { label: 'Gain min vitesse', value: comparatifVelocity.gain_min_pct ?? comparatif.velocity_gain_min_pct, unit: '%' },
                        { label: 'Gain moyen vitesse', value: comparatifVelocity.gain_mean_pct ?? comparatif.velocity_gain_mean_pct, unit: '%' },
                        { label: 'Gain significatif', value: formatBool(comparatif.has_gain ?? comparatif.comparatif_futur_has_gain), unit: '' },
                    ],
                },
            ];

            const gridEl = document.getElementById('kpiDashboardGrid');
            if (gridEl) {
                gridEl.innerHTML = sections.map(section => {
                    const items = section.items.map(item => {
                        const value = typeof item.value === 'string' ?
                             escapeHtml(item.value)
                            : formatMetricValue(item.value, item.unit === '%' ? 1 : 2);
                        const unit = item.unit ? `<span class="unit">${escapeHtml(item.unit)}</span>` : '';
                        return `
                            <div class="kpi-metric">
                                <span class="label">${escapeHtml(item.label)}</span>
                                <span class="value">${value}${unit}</span>
                            </div>
                        `;
                    }).join('');
                    return `
                        <div class="kpi-section">
                            <h6>${escapeHtml(section.title)}</h6>
                            ${items}
                        </div>
                    `;
                }).join('');
            }

            const pressureNodes = ((results.analysis || {}).performance || {}).nodes || [];
            const velocityNodes = (results.analysis || {}).velocity || [];
            const variants = (results.variants || {}).variants || [];

            const pressureTableBody = document.querySelector('#kpiPressureTable tbody');
            if (pressureTableBody) {
                const pressureRows = [...pressureNodes]
                    .sort((a, b) => (Math.max(b.pressure_under_pct || 0, b.pressure_over_pct || 0)) - (Math.max(a.pressure_under_pct || 0, a.pressure_over_pct || 0)))
                    .slice(0, 10);
                pressureTableBody.innerHTML = pressureRows.length ?
                     pressureRows.map(row => `
                        <tr>
                            <td>${escapeHtml(row.node || '-') }</td>
                            <td>${formatMetricValue(row.pressure_under_pct, 1)}</td>
                            <td>${formatMetricValue(row.pressure_over_pct, 1)}</td>
                            <td>${formatMetricValue(row.pressure_min, 2)}</td>
                            <td>${formatMetricValue(row.pressure_max, 2)}</td>
                        </tr>
                    `).join('')
                    : '<tr><td colspan="5" class="text-muted">Aucune non-conformité pression détectée.</td></tr>';
            }

            const velocityTableBody = document.querySelector('#kpiVelocityTable tbody');
            if (velocityTableBody) {
                const velocityRows = [...velocityNodes]
                    .sort((a, b) => (Math.max(b.low_pct || 0, b.high_pct || 0)) - (Math.max(a.low_pct || 0, a.high_pct || 0)))
                    .slice(0, 10);
                velocityTableBody.innerHTML = velocityRows.length ?
                     velocityRows.map(row => `
                        <tr>
                            <td>${escapeHtml(row.node || '-') }</td>
                            <td>${formatMetricValue(row.low_pct, 1)}%</td>
                            <td>${formatMetricValue(row.high_pct, 1)}%</td>
                            <td>${formatMetricValue(row.avg_velocity, 3)}</td>
                            <td>${formatMetricValue(row.velocity_steps, 0)}</td>
                        </tr>
                    `).join('')
                    : '<tr><td colspan="5" class="text-muted">Aucune non-conformité vitesse détectée.</td></tr>';
            }

            const variantsTableBody = document.querySelector('#kpiVariantsTable tbody');
            if (variantsTableBody) {
                variantsTableBody.innerHTML = variants.length ?
                     variants.map(variant => {
                        const pressureKpi = variant.pressure_kpi || {};
                        const velocityKpi = variant.velocity_kpi || {};
                        return `
                            <tr>
                                <td>${escapeHtml(variant.label || variant.key || '-')}</td>
                                <td>${formatMetricValue(variant.score, 2)}</td>
                                <td>${formatMetricValue(pressureKpi.max_rate, 1)}</td>
                                <td>${formatMetricValue(pressureKpi.mean_rate, 1)}</td>
                                <td>${formatMetricValue(velocityKpi.max_rate, 1)}</td>
                                <td>${formatMetricValue(velocityKpi.mean_rate, 1)}</td>
                            </tr>
                        `;
                    }).join('')
                    : '<tr><td colspan="6" class="text-muted">Aucune variante disponible.</td></tr>';
            }

            const charts = window.kpiDashboardCharts || (window.kpiDashboardCharts = {});
            const gaugeCtx = document.getElementById('kpiGaugeChart');
            if (gaugeCtx) {
                if (charts.gauge) charts.gauge.destroy();
                let pct = Number(service.pressure_conformity_pct || 0);
                let stepsNonOk, stepsValid;
                if (pct === 0 && finalAnalysis.steps_valid) {
                    stepsNonOk = finalAnalysis.steps_non_ok || 0;
                    stepsValid = finalAnalysis.steps_valid || 0;
                    pct = stepsValid > 0 ? Math.max(0, Math.min(100, 100 * (1 - stepsNonOk / stepsValid))) : 0;
                }
                if (pct === 0 && summary.nodes_total) {
                    const nodesTotal = summary.nodes_total || 0;
                    const nodesNC = summary.nodes_pressure_non_conform_total || summary.nodes_non_conform || 0;
                    pct = nodesTotal > 0 ? Math.max(0, Math.min(100, 100 * (1 - nodesNC / nodesTotal))) : 0;
                }
                pct = Math.max(0, Math.min(100, pct));
                charts.gauge = new Chart(gaugeCtx, {
                    type: 'doughnut',
                    data: {
                        labels: ['Conforme', 'Non Conforme'],
                        datasets: [{
                            data: [pct, 100 - pct],
                            backgroundColor: ['#0ea5e9', '#e2e8f0'],
                            borderWidth: 0
                        }]
                    },
                    options: {
                        cutout: '70%',
                        plugins: { 
                            legend: { display: false }, 
                            tooltip: { 
                                enabled: true,
                                bodyFont: { size: 12 },
                                padding: 12,
                                callbacks: {
                                    label: function(context) {
                                        const seuilMin = params.seuil || 20;
                                        const stepsOk = (stepsValid || 0) - (stepsNonOk || 0);
                                        if (stepsValid !== undefined) {
                                            return `Temporelle: ${pct.toFixed(1)}% conformes (${stepsOk}/${stepsValid} étapes OK, seuil: ${seuilMin}m)`;
                                        }
                                        return `Temporelle: ${pct.toFixed(1)}% conformes - Calculé depuis les nœuds`;
                                    }
                                }
                            } 
                        }
                    },
                    plugins: [{
                        id: 'centerLabel',
                        afterDraw(chart) {
                            const { ctx } = chart;
                            ctx.save();
                            ctx.font = '700 18px Segoe UI';
                            ctx.fillStyle = '#1b2a41';
                            ctx.textAlign = 'center';
                            ctx.textBaseline = 'middle';
                            ctx.fillText(`${pct.toFixed(1)}%`, chart.width / 2, chart.height / 2);
                        }
                    }]
                });
            }

            const gaugeSpatialCtx = document.getElementById('kpiGaugeSpatialChart');
            if (gaugeSpatialCtx) {
                if (charts.gaugeSpatial) charts.gaugeSpatial.destroy();
                const summary = results.summary || {};
                const nodesTotal = summary.nodes_total || 0;
                const nodesNC = summary.nodes_pressure_non_conform_total || summary.nodes_non_conform || 0;
                const spatialPct = nodesTotal > 0 ? Math.round(((nodesTotal - nodesNC) / nodesTotal) * 100) : 0;
                charts.gaugeSpatial = new Chart(gaugeSpatialCtx, {
                    type: 'doughnut',
                    data: {
                        labels: ['Conforme', 'Non Conforme'],
                        datasets: [{
                            data: [spatialPct, 100 - spatialPct],
                            backgroundColor: ['#10b981', '#e2e8f0'],
                            borderWidth: 0
                        }]
                    },
                    options: {
                        cutout: '70%',
                        plugins: { 
                            legend: { display: false }, 
                            tooltip: { 
                                enabled: true,
                                bodyFont: { size: 12 },
                                padding: 12,
                                callbacks: {
                                    label: function(context) {
                                        const nodesNC = summary.nodes_pressure_non_conform_total || summary.nodes_non_conform || 0;
                                        return `Spatiale: ${spatialPct.toFixed(1)}% des ${nodesTotal} nœuds sont conformes - ${nodesNC} nœuds hors seuil (<${params.seuil || 20}m ou >${params.seuil_max || 60}m)`;
                                    }
                                }
                            } 
                        }
                    },
                    plugins: [{
                        id: 'centerLabelSpatial',
                        afterDraw(chart) {
                            const { ctx } = chart;
                            ctx.save();
                            ctx.font = '700 18px Segoe UI';
                            ctx.fillStyle = '#1b2a41';
                            ctx.textAlign = 'center';
                            ctx.textBaseline = 'middle';
                            ctx.fillText(`${spatialPct.toFixed(1)}%`, chart.width / 2, chart.height / 2);
                        }
                    }]
                });
            }

            const barCtx = document.getElementById('kpiBarChart');
            if (barCtx) {
                if (charts.bar) charts.bar.destroy();
                const summary = results.summary || {};
                charts.bar = new Chart(barCtx, {
                    type: 'bar',
                    data: {
                        labels: ['Sous-pression', 'Surpression', 'Vitesse NC'],
                        datasets: [{
                            label: 'Comptes',
                            data: [
                                summary.nodes_pressure_non_conform_total || 0,
                                summary.nodes_over_pressure || 0,
                                summary.links_non_conform || 0
                            ],
                            backgroundColor: ['#2563eb', '#f59e0b', '#ef4444'],
                            borderRadius: 8
                        }]
                    },
                    options: {
                        plugins: { legend: { display: false } },
                        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
                    }
                });
            }

            const sparkCtx = document.getElementById('kpiSparkChart');
            if (sparkCtx) {
                if (charts.spark) charts.spark.destroy();
                const pressures = ((results.simulation || {}).pressures || []).slice(0, 50);
                const velocities = ((results.simulation || {}).velocities || []).slice(0, 50);
                charts.spark = new Chart(sparkCtx, {
                    type: 'line',
                    data: {
                        labels: pressures.map((_, i) => i + 1),
                        datasets: [
                            {
                                label: 'Pression',
                                data: pressures,
                                borderColor: '#2563eb',
                                backgroundColor: 'rgba(37,99,235,0.12)',
                                tension: 0.4,
                                fill: true,
                                pointRadius: 0,
                                yAxisID: 'y'
                            },
                            {
                                label: 'Vitesse',
                                data: velocities,
                                borderColor: '#10b981',
                                backgroundColor: 'rgba(16,185,129,0.12)',
                                tension: 0.4,
                                fill: true,
                                pointRadius: 0,
                                yAxisID: 'y1'
                            }
                        ]
                    },
                    options: {
                        plugins: { legend: { position: 'bottom' } },
                        scales: { 
                            x: { display: false }, 
                            y: { 
                                display: true,
                                position: 'left',
                                title: { display: true, text: 'Pression (m)' }
                            },
                            y1: {
                                display: true,
                                position: 'right',
                                title: { display: true, text: 'Vitesse (m/s)' },
                                grid: { drawOnChartArea: false }
                            }
                        }
                    }
                });
            }
        }

        function loadParamsUsed(results) {
            const paramsDivs = [
                document.getElementById('paramsUsedSummary'),
                document.getElementById('paramsUsedContent'),
            ].filter(Boolean);
            const params = results.params_used || (results.desktop_result || {}).params_used || {};
            if (paramsDivs.length === 0) return;
            if (!params || Object.keys(params).length === 0) {
                paramsDivs.forEach(div => {
                    div.innerHTML = '<div class="alert alert-secondary mb-0">Paramètres non disponibles.</div>';
                });
                return;
            }

            const timeStepS = parseFloat(params.time_step_s || 0);
            const timeStepLabel = timeStepS > 0 ?
                 `${timeStepS.toFixed(0)} s (${(timeStepS / 3600).toFixed(2)} h)`
                : 'INP (pas de temps du modèle)';

            // Prioriser dropdown (valeur actuelle) puis params (valeur sauvegardée)
            const profileFromDropdown = document.getElementById('demandProfile')?.selectedOptions[0]?.text || '';
            const scenarioFromDropdown = document.getElementById('scenario')?.selectedOptions[0]?.text || '';

            const lines = [
                ['Profil', profileFromDropdown || params.profile || 'N/A'],
                ['Scénario', scenarioFromDropdown || params.scenario_name || 'N/A'],
                ['Mode pompe', params.mode_pompe ?? 'N/A'],
                ['Pression min/max', `${params.seuil ?? 'N/A'} / ${params.seuil_max ?? 'N/A'} m`],
                ['Vitesse min/max', `${params.seuil_vitesse_min ?? 'N/A'} / ${params.seuil_vitesse_max ?? 'N/A'} m/s`],
                ['Pas de temps', timeStepLabel],
                ['Max tours', params.max_rounds ?? 'N/A'],
                ['Seuils récurrence P/E/V', `${params.seuil_recurrence_pression ?? 'N/A'} / ${params.seuil_recurrence_energie ?? 'N/A'} / ${params.seuil_recurrence_vitesse ?? 'N/A'}`],
                ['Comparatif', params.comparatif_scope ?? 'N/A'],
                ['Courbes', params.skip_courbes ? 'ignorées' : 'générées'],
                ['Audit hydraulique', params.skip_audit_hydraulique ? 'ignoré' : 'effectué'],
            ];

            let html = '<div class="table-responsive"><table class="table table-sm mb-0" style="font-size: 0.88rem;">';
            lines.forEach(([label, value]) => {
                html += `<tr><td style="width: 45%;"><strong>${label}</strong></td><td>${value}</td></tr>`;
            });
            html += '</table></div>';
            paramsDivs.forEach(div => {
                div.innerHTML = html;
            });
        }

        async function loadFigures() {
            try {
                const grid = document.getElementById('figuresGrid');
                grid.innerHTML = '';
                
                // First, add the critical paths map (at the top)
                try {
                    console.log('Loading critical paths map...');
                    // Use cached network data if available, otherwise fetch
                    let networkData = null;
                    if (typeof cachedNetworkData !== 'undefined' && cachedNetworkData !== null) {
                        networkData = cachedNetworkData;
                    } else {
                        const networkResp = await fetch(`/network_data/${projectId}`);
                        networkData = await networkResp.json();
                        // Cache for future use
                        cachedNetworkData = networkData;
                    }
                    // Check if we have valid network data
                    if (!networkData || !networkData.success || !networkData.nodes || networkData.nodes.length === 0) {
                        throw new Error('Invalid network data received');
                    }
                    // Extract raw coordinates
                    const rawNodes = networkData.nodes.map(n => ({
                        id: n.id,
                        x: parseFloat(n.x),
                        y: parseFloat(n.y)
                    }));
                    // Compute bounding box
                    const xs = rawNodes.map(n => n.x);
                    const ys = rawNodes.map(n => n.y);
                    const minX = Math.min(...xs);
                    const maxX = Math.max(...xs);
                    const minY = Math.min(...ys);
                    const maxY = Math.max(...ys);
                    const rangeX = maxX - minX;
                    const rangeY = maxY - minY;
                    // Canvas dimensions - utiliser une taille cohérente avec les autres graphiques
                    const width = 800;
                    const height = 400;
                    const padding = 40;
                    let scaleX = 1, scaleY = 1;
                    if (rangeX > 0) scaleX = (width - 2 * padding) / rangeX;
                    if (rangeY > 0) scaleY = (height - 2 * padding) / rangeY;
                    const scale = Math.min(scaleX, scaleY);
                    // Compute display coordinates
                    const nodesById = {};
                    rawNodes.forEach(n => {
                        const dispX = padding + (n.x - minX) * scale;
                        const dispY = padding + (n.y - minY) * scale;
                        nodesById[n.id] = {x: dispX, y: dispY};
                    });
                    // Fetch critical paths data
                    const pathsResp = await fetch(`/get_critical_paths_data/${projectId}`);
                    const pathsData = await pathsResp.json();
                    if (!pathsData.success) {
                        throw new Error('Failed to fetch critical paths data: ' + (pathsData.error || ''));
                    }
                    const paths = pathsData.paths || [];

                    console.log('Critical paths found:', paths.length);

                    // Create scatter plot: Pressure vs Velocity for all nodes
                    const pressureMin = parseFloat(document.getElementById('pressureMin')?.value) || 20;
                    const pressureMax = parseFloat(document.getElementById('pressureMax')?.value) || 70;
                    const velocityMin = parseFloat(document.getElementById('velocityMin')?.value) || 0.3;
                    const velocityMax = parseFloat(document.getElementById('velocityMax')?.value) || 2;

                    // Fetch all nodes with pressure/velocity data
                    const nodesResp = await fetch(`/network_data/${projectId}`);
                    const nodesData = await nodesResp.json();
                    
                    // Fetch simulation results for pressure/velocity
                    const resultsResp = await fetch(`/simulation_results/${projectId}`);
                    let simData = null;
                    if (resultsResp.ok) {
                        simData = await resultsResp.json();
                    }

                    // Note: Scatter plot and critical paths map are now generated as PNGs by the backend
                    // and displayed in the figures gallery below - no need for duplicate SVG versions
                    
                    // Skip the SVG scatter section - use PNG from figures instead
                    // if (nodesData.nodes && nodesData.nodes.length > 0) {
                    // ... (SVG scatter code removed - use PNG instead)
                    // }

                    // Skip the SVG critical paths map - use PNG from figures instead  
                    // if (paths.length > 0) {
                    // ... (SVG map code removed - use PNG instead)
                    // }

                    // Now load the original figures
                    {
                        const innerWidth = chartWidth - margin.left - margin.right;
                        const innerHeight = chartHeight - margin.top - margin.bottom;
                        
                        scatterSvg.setAttribute('width', chartWidth.toString());
                        scatterSvg.setAttribute('height', chartHeight.toString());
                        scatterSvg.setAttribute('style', 'display: block; background: white;');
                        
                        const chartGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
                        chartGroup.setAttribute('transform', `translate(${margin.left},${margin.top})`);
                        
                        // Get pressure/velocity data from simulation results
                        const nodePressureStats = simData?.simulation?.node_pressure_stats || {};
                        const nodeVelocityStats = simData?.simulation?.node_velocity_stats || {};
                    
                        
                        const nodeDataPoints = [];
                        let pMin = Infinity, pMax = -Infinity, vMin = Infinity, vMax = -Infinity;
                        
                        nodesData.nodes.forEach(node => {
                            const nodeId = String(node.id);
                            const pStats = nodePressureStats[nodeId];
                            const vStats = nodeVelocityStats[nodeId];
                            
                            const pressure = pStats?.avg || 0;
                            const velocity = vStats?.avg || 0;
                            
                            nodeDataPoints.push({id: nodeId, pressure, velocity});
                            if (pressure > 0) { pMin = Math.min(pMin, pressure); pMax = Math.max(pMax, pressure); }
                            if (velocity > 0) { vMin = Math.min(vMin, velocity); vMax = Math.max(vMax, velocity); }
                        });

                        // Use thresholds or data range
                        const xMin = Math.min(pMin, pressureMin * 0.5);
                        const xMax = Math.max(pMax, pressureMax * 1.2);
                        const yMin = Math.min(vMin, velocityMin * 0.5);
                        const yMax = Math.max(vMax, velocityMax * 1.5);

                        const xScale = (val) => margin.left + ((val - xMin) / (xMax - xMin)) * innerWidth;
                        const yScale = (val) => margin.top + innerHeight - ((val - yMin) / (yMax - yMin)) * innerHeight;

                        // Draw threshold lines
                        const thresholdsGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
                        
                        // Pressure threshold lines
                        const pMinLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                        pMinLine.setAttribute('x1', xScale(pressureMin)); pMinLine.setAttribute('y1', margin.top);
                        pMinLine.setAttribute('x2', xScale(pressureMin)); pMinLine.setAttribute('y2', margin.top + innerHeight);
                        pMinLine.setAttribute('stroke', '#dc2626'); pMinLine.setAttribute('stroke-width', '2'); pMinLine.setAttribute('stroke-dasharray', '5,5');
                        thresholdsGroup.appendChild(pMinLine);
                        
                        const pMaxLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                        pMaxLine.setAttribute('x1', xScale(pressureMax)); pMaxLine.setAttribute('y1', margin.top);
                        pMaxLine.setAttribute('x2', xScale(pressureMax)); pMaxLine.setAttribute('y2', margin.top + innerHeight);
                        pMaxLine.setAttribute('stroke', '#dc2626'); pMaxLine.setAttribute('stroke-width', '2'); pMaxLine.setAttribute('stroke-dasharray', '5,5');
                        thresholdsGroup.appendChild(pMaxLine);
                        
                        // Velocity threshold lines
                        const vMinLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                        vMinLine.setAttribute('x1', margin.left); vMinLine.setAttribute('y1', yScale(velocityMin));
                        vMinLine.setAttribute('x2', margin.left + innerWidth); vMinLine.setAttribute('y2', yScale(velocityMin));
                        vMinLine.setAttribute('stroke', '#f59e0b'); vMinLine.setAttribute('stroke-width', '2'); vMinLine.setAttribute('stroke-dasharray', '5,5');
                        thresholdsGroup.appendChild(vMinLine);
                        
                        const vMaxLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                        vMaxLine.setAttribute('x1', margin.left); vMaxLine.setAttribute('y1', yScale(velocityMax));
                        vMaxLine.setAttribute('x2', margin.left + innerWidth); vMaxLine.setAttribute('y2', yScale(velocityMax));
                        vMaxLine.setAttribute('stroke', '#f59e0b'); vMaxLine.setAttribute('stroke-width', '2'); vMaxLine.setAttribute('stroke-dasharray', '5,5');
                        thresholdsGroup.appendChild(vMaxLine);
                        
                        chartGroup.appendChild(thresholdsGroup);

                        // Draw axis
                        const xAxis = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                        xAxis.setAttribute('x1', margin.left); xAxis.setAttribute('y1', margin.top + innerHeight);
                        xAxis.setAttribute('x2', margin.left + innerWidth); xAxis.setAttribute('y2', margin.top + innerHeight);
                        xAxis.setAttribute('stroke', '#333'); xAxis.setAttribute('stroke-width', '1');
                        chartGroup.appendChild(xAxis);
                        
                        const yAxis = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                        yAxis.setAttribute('x1', margin.left); yAxis.setAttribute('y1', margin.top);
                        yAxis.setAttribute('x2', margin.left); yAxis.setAttribute('y2', margin.top + innerHeight);
                        yAxis.setAttribute('stroke', '#333'); yAxis.setAttribute('stroke-width', '1');
                        chartGroup.appendChild(yAxis);

                        // Draw all nodes as scatter points
                        let compliant = 0, pressureIssue = 0, velocityIssue = 0;
                        
                        nodeDataPoints.forEach(pt => {
                            if (pt.pressure <= 0 || pt.velocity <= 0) return;
                            
                            const cx = xScale(pt.pressure);
                            const cy = yScale(pt.velocity);
                            
                            let color = '#1d4ed8';
                            if (pt.pressure < pressureMin || pt.pressure > pressureMax) {
                                color = '#dc2626';
                                pressureIssue++;
                            } else if (pt.velocity < velocityMin || pt.velocity > velocityMax) {
                                color = '#f59e0b';
                                velocityIssue++;
                            } else {
                                compliant++;
                            }
                            
                            const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
                            circle.setAttribute('cx', cx.toString());
                            circle.setAttribute('cy', cy.toString());
                            circle.setAttribute('r', '4');
                            circle.setAttribute('fill', color);
                            circle.setAttribute('opacity', '0.7');
                            circle.setAttribute('stroke', 'white');
                            circle.setAttribute('stroke-width', '0.5');
                            
                            const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
                            title.textContent = `${pt.id}: P=${pt.pressure.toFixed(1)}m, V=${pt.velocity.toFixed(2)}m/s`;
                            circle.appendChild(title);
                            
                            chartGroup.appendChild(circle);
                        });

                        // Add axis labels
                        const xLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                        xLabel.setAttribute('x', margin.left + innerWidth / 2);
                        xLabel.setAttribute('y', chartHeight - 10);
                        xLabel.setAttribute('text-anchor', 'middle');
                        xLabel.setAttribute('font-size', '12');
                        xLabel.setAttribute('font-weight', 'bold');
                        xLabel.textContent = 'Pression (m)';
                        scatterSvg.appendChild(xLabel);

                        const yLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
                        yLabel.setAttribute('x', 15);
                        yLabel.setAttribute('y', margin.top + innerHeight / 2);
                        yLabel.setAttribute('text-anchor', 'middle');
                        yLabel.setAttribute('font-size', '12');
                        yLabel.setAttribute('font-weight', 'bold');
                        yLabel.setAttribute('transform', `rotate(-90, 15, ${margin.top + innerHeight / 2})`);
                        yLabel.textContent = 'Vitesse (m/s)';
                        scatterSvg.appendChild(yLabel);

                        scatterSvg.appendChild(chartGroup);
                        chartContainer.appendChild(scatterSvg);

                        // Add legend
                        const legend = document.createElement('div');
                        legend.innerHTML = `
                            <div style="position: absolute; top: 10px; right: 20px; background: rgba(255,255,255,0.95); padding: 10px; border-radius: 5px; font-size: 12px; border: 1px solid #ccc;">
                                <div style="font-weight: bold; margin-bottom: 5px;">Legend:</div>
                                <div><span style="display:inline-block;width:10px;height:10px;background:#1d4ed8;border-radius:50%;margin-right:5px;"></span> Compliant (${compliant})</div>
                                <div><span style="display:inline-block;width:10px;height:10px;background:#dc2626;border-radius:50%;margin-right:5px;"></span> Pressure issue (${pressureIssue})</div>
                                <div><span style="display:inline-block;width:10px;height:10px;background:#f59e0b;border-radius:50%;margin-right:5px;"></span> Velocity issue (${velocityIssue})</div>
                                <div style="margin-top:5px; border-top:1px solid #ddd; padding-top:5px;"><span style="display:inline-block;width:20px;height:2px;background:#dc2626;margin-right:5px;vertical-align:middle;"></span> P Thresholds</div>
                                <div><span style="display:inline-block;width:20px;height:2px;background:#f59e0b;margin-right:5px;vertical-align:middle;"></span> V Thresholds</div>
                            </div>
                        `;
                        chartContainer.appendChild(legend);
                        section.appendChild(chartContainer);
                        section.style.display = 'none'; // Hide SVG version, use PNG from gallery instead
                        grid.appendChild(section);
                        console.log('Pressure-Velocity scatter added');
                    }

                    // Move scatter and map into the figures gallery as figure-items
                    // Instead of adding them as separate sections, we add them to the figures array
                    
                    // Skip the SVG critical paths map - use PNG from figures instead
                    // if (paths.length > 0) {
                    // ... (SVG map code removed - use PNG instead)
                    // }

                    // Now load the original figures
                                    if (networkData.links && networkData.links.length > 0) {
                    networkData.links.forEach(link => {
                        const fromNode = nodesById[link.from];
                        const toNode = nodesById[link.to];
                        if (fromNode && toNode) {
                            const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
                            line.setAttribute('x1', fromNode.x);
                            line.setAttribute('y1', fromNode.y);
                            line.setAttribute('x2', toNode.x);
                            line.setAttribute('y2', toNode.y);
                            line.setAttribute('stroke', '#e2e8f0');
                            line.setAttribute('stroke-width', '1');
                            svg.appendChild(line);
                        }
                    });
                                    }
                    
                                    // Draw each critical path with color based on source count
                                    paths.forEach(p => {
                    // Build polyline points from nodes
                    let points = '';
                    p.nodes.forEach((node, idx) => {
                                const coord = nodesById[node.id];
                                if (coord) {
                                    points += `${coord.x},${coord.y} `;
                                }
                            });
                            if (points.trim() === '') return;

                            const polyline = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
                            polyline.setAttribute('points', points.trim());
                            polyline.setAttribute('fill', 'none');
                            // Color mapping: 1 source -> red, 2 -> orange, 3+ -> green
                            let color = '#ff0000'; // red
                            if (p.source_count === 2) {
                                color = '#ffa500'; // orange
                            } else if (p.source_count >= 3) {
                                color = '#008000'; // green
                            }
                            polyline.setAttribute('stroke', color);
                            polyline.setAttribute('stroke-width', '4');  // Thicker lines
                            polyline.setAttribute('stroke-linecap', 'round');
                            polyline.setAttribute('stroke-linejoin', 'round');
                            // Add tooltip
                            const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
                            title.textContent = `Chemin de ${p.nodes[0]} vers ${p.nodes[p.nodes.length-1]} (sources: ${p.source_count})`;
                            polyline.appendChild(title);
                            svg.appendChild(polyline);
                        });

                        // Add legend
                        const legend = document.createElement('div');
                        legend.innerHTML = `
                            <div style="position: absolute; bottom: 20px; left: 20px; background: rgba(255,255,255,0.95); padding: 10px; border-radius: 5px; font-size: 14px; border: 1px solid #ccc; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                                <div style="font-weight: bold; margin-bottom: 5px;">Légende:</div>
                                <div><span style="display:inline-block;width:12px;height:12px;background:#ff0000;margin-right:5px; border-radius: 2px;"></span> 1 source (vulnérable)</div>
                                <div><span style="display:inline-block;width:12px;height:12px;background:#ffa500;margin-right:5px; border-radius: 2px;"></span> 2 sources</div>
                                <div><span style="display:inline-block;width:12px;height:12px;background:#008000;margin-right:5px; border-radius: 2px;"></span> 3+ sources (résilient)</div>
                            </div>
                        `;
                        mapContainer.appendChild(legend);
                        section.appendChild(mapContainer);
                        grid.appendChild(section);
                        console.log('Critical paths map added to grid');
                    }
                } catch (mapError) {
                    console.error('Erreur chargement carte des chemins critiques:', mapError);
                    // Silently fail, just don't add the map
                }
                
                // Now load the original figures
                const response = await fetch(`/get_outputs_list/${projectId}`);
                const data = await response.json();
                
                console.log('get_outputs_list response:', data);
                
                // Support both old format (data.figures) and new format (data.cartes, data.courbes)
                let figures = [];
                if (data.figures && Array.isArray(data.figures)) {
                    figures = data.figures;
                } else if (data.cartes || data.courbes) {
                    // New format: combine cartes and courbes
                    figures = [...(data.cartes || []), ...(data.courbes || [])];
                }
                
                console.log('Figures found:', figures.length, figures.map(f => f.name));

                if (figures.length === 0) {
                    grid.innerHTML = '<div class="alert alert-warning">Aucune figure disponible</div>';
                    return;
                }

                const categories = {
                    '1. Vue d\'ensemble du Réseau': [],
                    '2. Analyse Pression-Vitesse': [],
                    '3. Chemins Critiques': [],
                    '4. Profils Temporels': [],
                    '5. Statistiques': []
                };

                figures.forEach(fig => {
                    const name = fig.name.toLowerCase();
                    // Skip branches_critiques files - already shown as SVG map
                    if (name.includes('branches_critiques')) {
                        return;
                    }
                    if (name.includes('schema') || name.includes('non_conformites') || name.includes('recommandations')) {
                        categories['1. Vue d\'ensemble du Réseau'].push(fig);
                    } else if (name.includes('croisement') || name.includes('temporal')) {
                        categories['2. Analyse Pression-Vitesse'].push(fig);
                    } else if (name.includes('branches') || name.includes('critical')) {
                        categories['3. Chemins Critiques'].push(fig);
                    } else if (name.includes('time') || name.includes('serie') || name.includes('profil') || name.includes('chute')) {
                        categories['4. Profils Temporels'].push(fig);
                    } else {
                        categories['5. Statistiques'].push(fig);
                    }
                });

                const categoryOrder = [
                    '1. Vue d\'ensemble du Réseau',
                    '2. Analyse Pression-Vitesse', 
                    '3. Chemins Critiques',
                    '4. Profils Temporels',
                    '5. Statistiques'
                ];

                const icons = {
                    '1. Vue d\'ensemble du Réseau': 'fa-network-wired',
                    '2. Analyse Pression-Vitesse': 'fa-chart-scatter',
                    '3. Chemins Critiques': 'fa-route',
                    '4. Profils Temporels': 'fa-wave-square',
                    '5. Statistiques': 'fa-chart-bar'
                };

                let figureCounter = 0;
                
                categoryOrder.forEach(category => {
                        const items = categories[category];
                        if (!items || items.length === 0) return;
                        
                        const section = document.createElement('div');
                        section.className = 'category-section';
                        
                        const categoryHeader = document.createElement('h5');
                        categoryHeader.className = 'mt-4 mb-3';
                        categoryHeader.style.color = '#1e40af';
                        categoryHeader.style.fontWeight = '700';
                        categoryHeader.innerHTML = `<i class="fas ${icons[category] || 'fa-folder'} me-2"></i>${category}`;
                        section.appendChild(categoryHeader);
                        
                        const categoryGrid = document.createElement('div');
                        categoryGrid.className = 'figure-grid';
                        
                        items.forEach(fig => {
                            figureCounter++;
                            const item = document.createElement('div');
                            item.className = 'figure-item';
                            item.style.cursor = 'pointer';
                            item.innerHTML = `
                                <div class="figure-canvas">
                                    <img class="figure-img" src="/outputs/${projectId}/${fig.path}" alt="${fig.name}" loading="lazy">
                                </div>
                                <div class="figure-title">Graphe #${figureCounter} - ${fig.name}</div>
                                <div class="figure-footer">HydroPilot · Dr Kellouche Abdelhakim</div>
                            `;
                        const img = item.querySelector('.figure-img');
                        if (img) {
                            img.addEventListener('load', () => autoCropImageElement(img));
                            if (img.complete) {
                                autoCropImageElement(img);
                            }
                        }
                        item.addEventListener('click', () => {
                            openFigureModal(fig);
                        });
                        categoryGrid.appendChild(item);
                        });
                    
                    section.appendChild(categoryGrid);
                    grid.appendChild(section);
                });
            } catch (error) {
                console.error('Erreur chargement figures:', error);
                const grid = document.getElementById('figuresGrid');
                grid.innerHTML = `<div class="alert alert-danger">Erreur lors du chargement des figures: ${error.message}</div>`;
            }
        }

        // Fallback function (kept for compatibility)
        async function loadFiguresOriginal() {
            // This is now just a wrapper that calls loadFigures (which already includes original figures)
            await loadFigures();
        }

        function autoCropImageElement(img) {
            if (!img || !img.naturalWidth || !img.naturalHeight) return;
            if (img.dataset && img.dataset.cropped === '1') return;
            try {
                const pixelCount = img.naturalWidth * img.naturalHeight;
                // Eviter le crop sur des images très grandes (risque mémoire / blanc).
                if (pixelCount > 12000000) { // ~12 MP
                    img.dataset.cropped = '1';
                    return;
                }
                const canvas = document.createElement('canvas');
                const w = img.naturalWidth;
                const h = img.naturalHeight;
                canvas.width = w;
                canvas.height = h;
                const ctx = canvas.getContext('2d', { willReadFrequently: true });
                ctx.drawImage(img, 0, 0);
                const imageData = ctx.getImageData(0, 0, w, h);
                const data = imageData.data;
                const whiteThreshold = 245;
                let minX = w, minY = h, maxX = 0, maxY = 0;
                let found = false;
                const step = 2;
                for (let y = 0; y < h; y += step) {
                    for (let x = 0; x < w; x += step) {
                        const idx = (y * w + x) * 4;
                        const a = data[idx + 3];
                        if (a < 12) continue;
                        const r = data[idx];
                        const g = data[idx + 1];
                        const b = data[idx + 2];
                        if (r < whiteThreshold || g < whiteThreshold || b < whiteThreshold) {
                            found = true;
                            if (x < minX) minX = x;
                            if (y < minY) minY = y;
                            if (x > maxX) maxX = x;
                            if (y > maxY) maxY = y;
                        }
                    }
                }
                if (!found) return;
                const pad = 8;
                minX = Math.max(0, minX - pad);
                minY = Math.max(0, minY - pad);
                maxX = Math.min(w - 1, maxX + pad);
                maxY = Math.min(h - 1, maxY + pad);
                const cropW = Math.max(1, maxX - minX + 1);
                const cropH = Math.max(1, maxY - minY + 1);
                const out = document.createElement('canvas');
                out.width = cropW;
                out.height = cropH;
                const outCtx = out.getContext('2d');
                outCtx.drawImage(canvas, minX, minY, cropW, cropH, 0, 0, cropW, cropH);
                img.src = out.toDataURL('image/png');
                img.dataset.cropped = '1';
            } catch (error) {
                console.warn('Auto-crop figure failed:', error);
            }
        }

        async function loadReports() {
            try {
                const response = await fetch(`/report_files/${projectId}`);
                const reports = await response.json();

                const list = document.getElementById('reportsList');
                list.innerHTML = '';

                reports.forEach(report => {
                    const item = document.createElement('div');
                    item.className = 'report-item';
                    item.innerHTML = `
                        <div>
                            <div class="report-name">${report.name}</div>
                            <div class="report-meta">${report.mtime}</div>
                        </div>
                        <span class="report-badge ${report.kind}">${report.kind.toUpperCase()}</span>
                    `;
                    list.appendChild(item);
                });
            } catch (error) {
                console.error('Erreur chargement rapports:', error);
            }
        }

        async function loadCriticalPaths(results) {
            const decisionIntel = results.decision_intelligence || {};
            const criticalPathsAnalysis = decisionIntel.critical_paths_analysis;
            const contentDiv = document.getElementById('criticalPathsContent');
            
            if (!criticalPathsAnalysis || Object.keys(criticalPathsAnalysis).length === 0) {
                contentDiv.innerHTML = `
                    <div class="alert alert-warning">
                        <i class="fas fa-exclamation-triangle me-2"></i>
                        <strong>Aucune analyse disponible</strong><br>
                        L'analyse des chemins critiques n'a pas été générée pour cette simulation.
                        Cela peut être dû à l'absence de nœuds critiques avec sous-pression persistante.
                    </div>`;
                const block = document.getElementById('criticalPathMapBlock');
                if (block) block.style.display = 'none';
                return;
            }
            
            // Fetch prioritized list from new endpoint
            let prioritizedList = [];
            try {
                const listResp = await fetch(`/get_critical_paths_list/${projectId}`);
                const listData = await listResp.json();
                if (listData.success && listData.items) {
                    prioritizedList = listData.items;
                }
            } catch (e) {
                console.error('Erreur chargement liste prioritaires:', e);
                // Fallback: use all keys from criticalPathsAnalysis
                prioritizedList = Object.entries(criticalPathsAnalysis).map(([leaf, data]) => ({
                    id: leaf,
                    leaf: leaf,
                    source: data.source,
                    label: `${data.source || 'Inconnu'} → ${leaf}`,
                    path: { source: data.source, leaf: leaf, nodes: [], source_count: 1 }
                }));
            }
            
            // Sort by source_count ascending (more vulnerable first), then by path length ascending
            prioritizedList.sort((a, b) => {
                if (a.path.source_count !== b.path.source_count) return a.path.source_count - b.path.source_count;
                return (a.path.nodes ? a.path.nodes.length : 0) - (b.path.nodes ? b.path.nodes.length : 0);
            });
            
            // Create a map from leaf to analysis data for quick lookup
            const analysisMap = criticalPathsAnalysis;
            
            let html = '<div class="row">';
            let pathIndex = 1;
            
            // Iterate over prioritized list, not over all analysis entries
            for (const item of prioritizedList) {
                const leaf = item.leaf;
                const pathData = analysisMap[leaf];
                if (!pathData) {
                    // This path is in the prioritized list but not in the analysis? Skip.
                    continue;
                }
                const source = pathData.source || 'Inconnu';
                const pathLengthKm = ((pathData.path_length_m || 0) / 1000).toFixed(2);
                const totalHeadLoss = (pathData.total_head_loss_m || 0).toFixed(2);
                const bottleneckPipe = pathData.bottleneck_pipe || 'Non identifié';
                const bottleneckReason = pathData.bottleneck_reason || 'Raison non spécifiée';
                const recommendedActions = pathData.recommended_actions || [];
                const segments = pathData.segments || [];
                
                html += '<div class="col-md-6 mb-4">';
                html += '<div class="card border-danger">';
                html += `<div class="card-header bg-danger text-white">
                            <h6 class="mb-0">
                                <i class="fas fa-route me-2"></i>Chemin Critique #${pathIndex}: ${source} → ${leaf}
                            </h6>
                         </div>`;
                html += '<div class="card-body">';
                
                html += '<div class="mb-3">';
                html += `<p class="mb-1"><strong><i class="fas fa-ruler me-2"></i>Longueur totale:</strong> ${pathLengthKm} km</p>`;
                html += `<p class="mb-1"><strong><i class="fas fa-arrow-down me-2"></i>Perte de charge totale:</strong> ${totalHeadLoss} m</p>`;
                html += '</div>';
                
                html += '<div class="alert alert-danger mb-3">';
                html += `<h6 class="alert-heading"><i class="fas fa-exclamation-circle me-2"></i>Conduite Limitante</h6>`;
                html += `<p class="mb-1"><strong>ID:</strong> <code>${bottleneckPipe}</code></p>`;
                html += `<p class="mb-0"><strong>Raison:</strong> ${bottleneckReason}</p>`;
                html += '</div>';
                
                if (recommendedActions.length > 0) {
                    html += '<div class="mb-3">';
                    html += '<h6><i class="fas fa-tools me-2"></i>Recommandations d\'Actions</h6>';
                    html += '<ul class="list-group list-group-flush">';
                    recommendedActions.forEach(action => {
                        html += `<li class="list-group-item"><i class="fas fa-check-circle text-success me-2"></i>${action}</li>`;
                    });
                    html += '</ul>';
                    html += '</div>';
                }
                
                if (segments.length > 0) {
                    html += `<div class="accordion accordion-flush" id="segments${pathIndex}">`;
                    html += `<div class="accordion-item">`;
                    html += `<h2 class="accordion-header" id="heading${pathIndex}">`;
                    html += `<button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#collapse${pathIndex}">`;
                    html += `<i class="fas fa-list me-2"></i>Détails des Segments (${segments.length})`;
                    html += `</button></h2>`;
                    html += `<div id="collapse${pathIndex}" class="accordion-collapse collapse" data-bs-parent="#segments${pathIndex}">`;
                    html += `<div class="accordion-body p-0">`;
                    html += '<table class="table table-sm table-hover mb-0">';
                    html += '<thead><tr><th>Conduite</th><th>DN (mm)</th><th>L (m)</th><th>Î”H (m)</th><th>m/km</th><th>Score</th></tr></thead><tbody>';
                    
                    segments.forEach(seg => {
                        const pipeId = seg.pipe_id || '-';
                        const diameterMm = Math.round(seg.diameter_mm || 0);
                        const lengthM = Math.round(seg.length_m || 0);
                        const headLoss = (seg.head_loss_m || 0).toFixed(2);
                        const headLossPerKm = (seg.head_loss_per_km || 0).toFixed(1);
                        const score = (seg.bottleneck_score || 0).toFixed(1);
                        
                        let rowClass = '';
                        if (score > 15) rowClass = 'table-danger';
                        else if (score > 10) rowClass = 'table-warning';
                        
                        html += `<tr class="${rowClass}">`;
                        html += `<td><code>${pipeId}</code></td>`;
                        html += `<td>${diameterMm}</td>`;
                        html += `<td>${lengthM}</td>`;
                        html += `<td>${headLoss}</td>`;
                        html += `<td>${headLossPerKm}</td>`;
                        html += `<td><span class="badge bg-secondary">${score}</span></td>`;
                        html += '</tr>';
                    });
                    
                    html += '</tbody></table>';
                    html += '</div></div></div></div>';
                }
                
                html += '</div></div>';
                html += '</div>';
                
                pathIndex++;
            }
            
            html += '</div>';
            
            html += '<div class="alert alert-info mt-3">';
            html += '<h6><i class="fas fa-info-circle me-2"></i>Interprétation du Score de Goulot d\'Étranglement</h6>';
            html += '<ul class="mb-0">';
            html += '<li><strong>Score > 15</strong> : Conduite très limitante (priorité haute)</li>';
            html += '<li><strong>Score 10-15</strong> : Conduite limitante (priorité moyenne)</li>';
            html += '<li><strong>Score < 10</strong> : Conduite peu limitante</li>';
            html += '</ul>';
            html += '<p class="mb-0 mt-2"><small>Le score est calculé selon: Perte charge (40%) + Diamètre (30%) + Longueur (20%) + Rugosité (10%)</small></p>';
            html += '</div>';
            
            contentDiv.innerHTML = html;
            initCriticalPathMap(criticalPathsAnalysis);
        }

        async function checkReadiness() {
            try {
                const response = await fetch(`/get_project_results/${projectId}`);
                if (!response.ok) return;
                
                const results = await response.json();
                if (results.error || !results.workflow) return;
                
                const workflow = results.workflow || {};
                const readinessGate = workflow.readiness_gate || {};

                if (readinessGate.status === 'indicatif_uniquement' && readinessGate.missing_inputs && readinessGate.missing_inputs.length > 0) {
                    const alert = document.getElementById('readinessAlert');
                    const list = document.getElementById('missingDataList');
                    list.innerHTML = '';
                    
                    readinessGate.missing_inputs.forEach(item => {
                        const li = document.createElement('li');
                        li.innerHTML = `<span>${escapeHtml(formatReadinessInputLabel(item))}</span>`;
                        list.appendChild(li);
                    });
                    
                    alert.style.display = 'block';
                }
                
                if (workflow.status === 'completed') {
                    // Afficher le loader pendant le chargement des résultats
                    document.getElementById('noResultsBlock').style.display = 'none';
                    document.getElementById('resultsContent').style.display = 'none';
                    document.getElementById('loadingResultsBlock').style.display = 'block';
                    loadResults();
                }
            } catch (error) {
                console.error('Erreur vérification readiness:', error);
            }
        }

        // Variables pour la modale de figure
        let currentZoom = 1;
        let currentFigure = null;
        let figureModal = null;
        let isDragging = false;
        let startX, startY, scrollLeft, scrollTop;
        let exportStylesLoaded = false;
        let currentStylesConfig = null;

        async function loadExportStyles() {
            if (exportStylesLoaded) return;
            const select = document.getElementById('exportStyleSelect');
            if (!select) return;
            try {
                const resp = await fetch('/get_export_styles');
                const data = await resp.json();
                if (data.success && data.styles.length > 0) {
                    select.innerHTML = '';
                    data.styles.forEach(s => {
                        const opt = document.createElement('option');
                        opt.value = s.id;
                        opt.textContent = s.label + (s.dpi ? ` (${s.dpi} DPI)` : '');
                        select.appendChild(opt);
                    });
                    exportStylesLoaded = true;
                    loadFullStylesConfig();
                } else {
                    select.innerHTML = '<option value="publication">Publication (300 DPI)</option>';
                    exportStylesLoaded = true;
                }
            } catch (e) {
                console.error('Erreur chargement styles:', e);
                select.innerHTML = '<option value="publication">Publication (300 DPI)</option>';
                exportStylesLoaded = true;
            }
        }

        async function loadFullStylesConfig() {
            try {
                const resp = await fetch('/get_export_styles?full=1');
                const data = await resp.json();
                if (data.success && data.full_config) {
                    currentStylesConfig = data.full_config;
                    const styleSelect = document.getElementById('exportStyleSelect');
                    if (styleSelect && currentStylesConfig[styleSelect.value]) {
                        applyStyleToCustomizer(currentStylesConfig[styleSelect.value]);
                    }
                }
            } catch (e) {
                console.error('Erreur chargement config styles:', e);
            }
        }

        function openFigureModal(fig) {
            currentFigure = fig;
            currentZoom = 1;

            const imgElement = document.getElementById('figureImage');
            const titleElement = document.getElementById('figureModalLabel');
            const modalEl = document.getElementById('figureModal');
            
            imgElement.src = `/outputs/${projectId}/${fig.path}`;
            imgElement.style.transform = '';
            imgElement.style.width = 'auto';
            imgElement.style.height = 'auto';
            titleElement.textContent = fig.name;
            imgElement.dataset.cropped = '0';
            imgElement.onload = () => {
                autoCropImageElement(imgElement);
                // Center only when modal is actually laid out
                requestAnimationFrame(() => centerFigure());
            };
            imgElement.onerror = () => {
                // Fallback: assurer une visibilité minimale même si l'image ne charge pas correctement.
                imgElement.style.width = '100%';
                imgElement.style.height = 'auto';
            };
            if (imgElement.complete) {
                autoCropImageElement(imgElement);
                requestAnimationFrame(() => centerFigure());
            }
            
            if (!figureModal) {
                figureModal = new bootstrap.Modal(modalEl);
            }
            if (modalEl) {
                modalEl.addEventListener(
                    'shown.bs.modal',
                    () => {
                        centerFigure();
                    },
                    { once: true }
                );
            }
            loadExportStyles();
            figureModal.show();
            
            setupPanAndZoom();
        }

        function setupPanAndZoom() {
            const container = document.getElementById('figureContainer');
            const img = document.getElementById('figureImage');
            
            container.onmousedown = (e) => {
                isDragging = true;
                container.style.cursor = 'grabbing';
                startX = e.pageX - container.offsetLeft;
                startY = e.pageY - container.offsetTop;
                scrollLeft = container.scrollLeft;
                scrollTop = container.scrollTop;
            };
            
            container.onmouseleave = () => {
                isDragging = false;
                container.style.cursor = 'grab';
            };
            
            container.onmouseup = () => {
                isDragging = false;
                container.style.cursor = 'grab';
            };
            
            container.onmousemove = (e) => {
                if (!isDragging) return;
                e.preventDefault();
                const x = e.pageX - container.offsetLeft;
                const y = e.pageY - container.offsetTop;
                const walkX = (x - startX) * 2;
                const walkY = (y - startY) * 2;
                container.scrollLeft = scrollLeft - walkX;
                container.scrollTop = scrollTop - walkY;
            };
            
            img.onwheel = (e) => {
                e.preventDefault();
                if (e.deltaY < 0) {
                    zoomIn();
                } else {
                    zoomOut();
                }
            };
        }

        function zoomIn() {
            currentZoom = Math.min(currentZoom + 0.2, 5);
            applyZoom();
        }

        function zoomOut() {
            currentZoom = Math.max(currentZoom - 0.2, 0.5);
            applyZoom();
        }

        function centerFigure() {
            const container = document.getElementById('figureContainer');
            const img = document.getElementById('figureImage');
            if (!container || !img || !img.naturalWidth || !img.naturalHeight) {
                img.style.width = '100%';
                img.style.height = 'auto';
                return;
            }
            if (container.clientWidth === 0 || container.clientHeight === 0) {
                setTimeout(centerFigure, 50);
                return;
            }
            const fitScaleX = container.clientWidth / img.naturalWidth;
            const fitScaleY = container.clientHeight / img.naturalHeight;
            // "Contain" avec upscale autorisé: l'image remplit l'espace sans déborder.
            currentZoom = Math.min(fitScaleX, fitScaleY);
            applyZoom();
            const scaledW = img.naturalWidth * currentZoom;
            const scaledH = img.naturalHeight * currentZoom;
            const targetScrollLeft = Math.max(0, (scaledW - container.clientWidth) / 2);
            const targetScrollTop = Math.max(0, (scaledH - container.clientHeight) / 2);
            container.scrollLeft = targetScrollLeft;
            container.scrollTop = targetScrollTop;
        }

        function applyZoom() {
            const img = document.getElementById('figureImage');
            if (!img || !img.naturalWidth || !img.naturalHeight) return;
            img.style.width = `${img.naturalWidth * currentZoom}px`;
            img.style.height = `${img.naturalHeight * currentZoom}px`;
        }

        function printFigure() {
            const img = document.getElementById('figureImage');
            const printWindow = window.open('', '_blank');
            printWindow.document.write(`
                <html>
                <head>
                    <title>Impression - ${currentFigure.name}</title>
                    <style>
                        body { margin: 0; display: flex; justify-content: center; align-items: center; }
                        img { max-width: 100%; height: auto; }
                    </style>
                </head>
                <body>
                    <img src="${img.src}" alt="${currentFigure.name}" onload="window.print(); window.close();">
                </body>
                </html>
            `);
            printWindow.document.close();
        }

        async function copyToClipboard() {
            try {
                const img = document.getElementById('figureImage');
                const response = await fetch(img.src);
                const blob = await response.blob();
                
                await navigator.clipboard.write([
                    new ClipboardItem({
                        [blob.type]: blob
                    })
                ]);
                
                alert('Image copiée dans le presse-papier !');
            } catch (error) {
                console.error('Erreur copie:', error);
                alert('Erreur lors de la copie dans le presse-papier.');
            }
        }

        function toggleStyleCustomizer() {
            const panel = document.getElementById('styleCustomizer');
            const willShow = panel.classList.contains('d-none');
            panel.classList.toggle('d-none');
            if (willShow) {
                const styleSelect = document.getElementById('exportStyleSelect');
                const selectedStyle = styleSelect ? styleSelect.value : null;
                if (selectedStyle && currentStylesConfig && currentStylesConfig[selectedStyle]) {
                    applyStyleToCustomizer(currentStylesConfig[selectedStyle]);
                }
            }
        }

        function onStyleSelectChange(styleName) {
            const panel = document.getElementById('styleCustomizer');
            if (!panel.classList.contains('d-none') && currentStylesConfig && currentStylesConfig[styleName]) {
                applyStyleToCustomizer(currentStylesConfig[styleName]);
            }
        }

        function resetStyleOverrides() {
            const styleSelect = document.getElementById('exportStyleSelect');
            const selectedStyle = styleSelect ? styleSelect.value : null;
            if (selectedStyle && currentStylesConfig && currentStylesConfig[selectedStyle]) {
                applyStyleToCustomizer(currentStylesConfig[selectedStyle]);
            }
        }

        function applyStyleToCustomizer(styleConfig) {
            const layout = styleConfig.layout || {};
            const quality = styleConfig.image_quality || {};
            const fonts = styleConfig.fonts || {};
            const lang = styleConfig.language || {};

            // Forcer le décochage par défaut pour correspondre au besoin de recadrage strict (sans titre/footer)
            document.getElementById('overrideShowTitle').checked = false;
            document.getElementById('overrideShowHeader').checked = false;
            document.getElementById('overrideShowFooter').checked = false;
            document.getElementById('overrideShowBranding').checked = false;
            document.getElementById('overrideDpi').value = quality.dpi || 300;
            document.getElementById('overrideLocale').value = lang.locale || 'fr';
            document.getElementById('overrideFontFamily').value = fonts.family || 'DejaVu Sans';
            document.getElementById('overrideTitleSize').value = fonts.title_size || 12;
            document.getElementById('overrideBgColor').value = quality.facecolor || '#ffffff';
        }

        function getStyleOverrides() {
            return {
                layout: {
                    show_title: document.getElementById('overrideShowTitle').checked,
                    show_header: document.getElementById('overrideShowHeader').checked,
                    show_footer: document.getElementById('overrideShowFooter').checked,
                    show_branding: document.getElementById('overrideShowBranding').checked
                },
                image_quality: {
                    dpi: parseInt(document.getElementById('overrideDpi').value, 10),
                    facecolor: document.getElementById('overrideBgColor').value
                },
                language: {
                    locale: document.getElementById('overrideLocale').value
                },
                fonts: {
                    family: document.getElementById('overrideFontFamily').value,
                    title_size: parseInt(document.getElementById('overrideTitleSize').value, 10)
                }
            };
        }

        async function exportForPublication() {
            if (!currentFigure || !currentFigure.path) {
                alert('Aucune figure sélectionnée');
                return;
            }

            const styleSelect = document.getElementById('exportStyleSelect');
            const selectedStyle = styleSelect ? styleSelect.value : 'publication';
            if (!selectedStyle) {
                alert('Veuillez sélectionner un style d\'export');
                return;
            }

            const styleOverrides = getStyleOverrides();

            const btn = event.target.closest('button') || event.target;
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Génération...';

            try {
                const response = await fetch(`/generate_high_res/${projectId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ file_path: currentFigure.path, style: selectedStyle, style_overrides: styleOverrides })
                });

                const data = await response.json();

                if (data.success) {
                    window.open(data.download_url, '_blank');
                    btn.innerHTML = '<i class="fas fa-check"></i> Généré';
                    setTimeout(() => {
                        btn.disabled = false;
                        btn.innerHTML = '<i class="fas fa-print"></i> Exporter';
                    }, 3000);
                } else {
                    alert('Erreur: ' + (data.error || 'Échec de la génération'));
                    btn.disabled = false;
                    btn.innerHTML = '<i class="fas fa-print"></i> Exporter';
                }
            } catch (error) {
                console.error('Erreur export:', error);
                alert('Erreur lors de la génération haute résolution');
                btn.disabled = false;
                btn.innerHTML = '<i class="fas fa-print"></i> Exporter';
            }
        }

        // Fonctions d'extraction de données
        let extractionData = null;

        async function addDailyRow(tableId, rowData = null) {
            const table = document.getElementById(tableId);
            if (!table) return;
            const tbody = table.querySelector('tbody');
            const row = document.createElement('tr');
            const dateValue = rowData.date_heure ? rowData.date_heure.replace(' ', 'T').slice(0, 16) : '';
            const pointValue = rowData.point_id || '';
            const valueKey = tableId === 'pressureDailyTable' ? 'pression_bar' : 'debit_ls';
            const value = rowData[valueKey] || '';
            const nodes = await getSortedNetworkNodes();
            const bounds = await getDailyInputBounds();
            const valueBounds = getValueBoundsForTable(tableId, bounds);
            const unitLabel = getUnitLabelForTable(tableId);

            row.innerHTML = `
                <td><input type="datetime-local" class="form-control form-control-sm" value="${dateValue}"></td>
                <td>
                    <select class="form-select form-select-sm daily-point-select" aria-label="Point de mesure">
                        ${buildPointOptionsHtml(nodes, pointValue)}
                    </select>
                </td>
                <td><input type="number" step="0.01" min="${valueBounds.min}" max="${valueBounds.max}" class="form-control form-control-sm daily-value-input" value="${value}" placeholder="Valeur (${unitLabel})" aria-label="Valeur ${unitLabel}"></td>
                <td><button class="btn btn-sm btn-outline-danger" onclick="this.closest('tr').remove()"><i class="fas fa-times"></i></button></td>
            `;
            tbody.appendChild(row);
        }

        function validateDailyRows(rows, tableId) {
            const bounds = getValueBoundsForTable(tableId, cachedDailyInputBounds || getDefaultDailyInputBounds());
            const unitLabel = getUnitLabelForTable(tableId);
            const invalidRows = [];

            rows.forEach((row, index) => {
                const rawValue = tableId === 'pressureDailyTable' ? row.pression_bar : row.debit_ls;
                const numericValue = Number.parseFloat(String(rawValue ?? '').replace(',', '.'));
                if (!row.date_heure || !row.point_id || !Number.isFinite(numericValue) || numericValue < bounds.min || numericValue > bounds.max) {
                    invalidRows.push(index + 1);
                }
            });

            if (invalidRows.length > 0) {
                throw new Error(`Lignes invalides (${tableId === 'pressureDailyTable' ? 'pression' : 'débit entrant'}) : ${invalidRows.join(', ')}. Valeurs attendues en ${unitLabel} entre ${bounds.min} et ${bounds.max}, avec date/heure et point renseignés.`);
            }
        }

        async function seedDailyRows() {
            const now = new Date();
            const dateStr = now.toISOString().slice(0, 10);
            const times = ['00:00', '06:00', '18:00'];
            ['pressureDailyTable', 'inletDailyTable'].forEach(tableId => {
                const tbody = document.getElementById(tableId).querySelector('tbody');
                if (!tbody) return;
                tbody.innerHTML = '';
            });
            for (const tableId of ['pressureDailyTable', 'inletDailyTable']) {
                for (const t of times) {
                    await addDailyRow(tableId, { date_heure: `${dateStr} ${t}:00` });
                }
            }
        }

        async function loadDailyInputs() {
            const status = document.getElementById('manualDailyStatus');
            if (status) {
                status.style.display = 'block';
                status.className = 'alert alert-info mt-3';
                status.textContent = 'Chargement des données daily...';
            }
            try {
                const response = await fetch(`/get_daily_inputs/${projectId}`);
                const data = await response.json();
                if (!data.success) throw new Error(data.error || 'Erreur chargement');
                cachedDailyInputBounds = data.bounds || getDefaultDailyInputBounds();
                cachedDailyInputUnits = data.units || null;

                const pressureBody = document.getElementById('pressureDailyTable').querySelector('tbody');
                const inletBody = document.getElementById('inletDailyTable').querySelector('tbody');
                if (pressureBody) pressureBody.innerHTML = '';
                if (inletBody) inletBody.innerHTML = '';

                for (const row of (data.pressure_rows || [])) {
                    await addDailyRow('pressureDailyTable', row);
                }
                for (const row of (data.inlet_rows || [])) {
                    await addDailyRow('inletDailyTable', row);
                }

                if ((data.pressure_rows || []).length === 0 && (data.inlet_rows || []).length === 0) {
                    await seedDailyRows();
                }

                if (data.hourly_demand_pattern && data.hourly_demand_pattern.length > 0) {
                    document.getElementById('hourlyDemandPattern').value = data.hourly_demand_pattern.join(',');
                }

                if (status) {
                    status.className = 'alert alert-success mt-3';
                    status.textContent = 'Données daily chargées.';
                }
            } catch (error) {
                console.error('Erreur chargement daily:', error);
                if (status) {
                    status.className = 'alert alert-danger mt-3';
                    status.textContent = 'Erreur lors du chargement des données daily.';
                }
            }
        }

        async function saveDailyInputs() {
            const status = document.getElementById('manualDailyStatus');
            if (status) {
                status.style.display = 'block';
                status.className = 'alert alert-info mt-3';
                status.textContent = 'Enregistrement des données daily...';
            }
            cachedDailyInputBounds = await getDailyInputBounds();
            const pressureRows = Array.from(document.querySelectorAll('#pressureDailyTable tbody tr')).map(tr => {
                const inputs = tr.querySelectorAll('input');
                const pointSelect = tr.querySelector('select.daily-point-select');
                return {
                    date_heure: inputs[0].value || '',
                    point_id: pointSelect.value || '',
                    pression_bar: inputs[1].value || ''
                };
            });
            const inletRows = Array.from(document.querySelectorAll('#inletDailyTable tbody tr')).map(tr => {
                const inputs = tr.querySelectorAll('input');
                const pointSelect = tr.querySelector('select.daily-point-select');
                return {
                    date_heure: inputs[0].value || '',
                    point_id: pointSelect.value || '',
                    debit_ls: inputs[1].value || ''
                };
            });
            const hourlyText = document.getElementById('hourlyDemandPattern').value || '';
            const hourlyValues = hourlyText.split(',').map(v => v.trim()).filter(v => v.length > 0);

            try {
                validateDailyRows(pressureRows, 'pressureDailyTable');
                validateDailyRows(inletRows, 'inletDailyTable');
                const response = await fetch(`/save_daily_inputs/${projectId}`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        pressure_rows: pressureRows,
                        inlet_rows: inletRows,
                        hourly_demand_pattern: hourlyValues
                    })
                });
                const data = await response.json();
                if (!data.success) throw new Error(data.error || 'Erreur sauvegarde');

                if (status) {
                    status.className = 'alert alert-success mt-3';
                    status.textContent = 'Données journalières enregistrées comme valeurs valides. Relance de la simulation...';
                }
                document.getElementById('useDailyInputs').checked = true;
                setTimeout(async () => {
                    const simTab = new bootstrap.Tab(document.getElementById('simulation-tab'));
                    simTab.show();
                    await launchSimulation({ useDocumentDailyInputs: true });
                }, 600);
            } catch (error) {
                console.warn('Validation/sauvegarde données journalières:', error);
                if (status) {
                    status.className = 'alert alert-danger mt-3';
                    status.textContent = error.message || 'Erreur lors de la sauvegarde des données journalières.';
                }
            }
        }

        async function extractDocument() {
            const fileInput = document.getElementById('documentFile');
            if (!fileInput.files || !fileInput.files[0]) {
                alert('Veuillez sélectionner un fichier');
                return;
            }

            const formData = new FormData();
            formData.append('project_id', projectId);
            formData.append('document', fileInput.files[0]);

            document.getElementById('extractionProgress').style.display = 'block';
            document.getElementById('progressMessage').textContent = 'Extraction en cours...';
            document.getElementById('extractBtn').disabled = true;

            try {
                const response = await fetch('/extract_simulation_document', {
                    method: 'POST',
                    body: formData
                });

                const data = await response.json();
                
                if (data.success) {
                    extractionData = data;
                    displayExtractionResults(data);
                    document.getElementById('applyExtractBtn').disabled = false;
                    document.getElementById('progressMessage').textContent = 'Extraction réussie !';
                } else {
                    alert('Erreur: ' + data.error);
                    document.getElementById('extractionProgress').style.display = 'none';
                }
            } catch (error) {
                console.error('Erreur extraction:', error);
                alert('Erreur lors de l\'extraction');
                document.getElementById('extractionProgress').style.display = 'none';
            } finally {
                document.getElementById('extractBtn').disabled = false;
            }
        }

        function displayExtractionResults(data) {
            const insights = data.insights || {};
            
            const pressures = insights.pressure_values_detected || [];
            document.getElementById('pressureValues').innerHTML = 
                pressures.length > 0 ? pressures.slice(0, 10).join(', ') + ' bar' : 'Aucune valeur détectée';
            
            const flows = insights.flow_values_detected || [];
            document.getElementById('flowValues').innerHTML = 
                flows.length > 0 ? flows.slice(0, 10).join(', ') + ' m³/h' : 'Aucune valeur détectée';
            
            const thresholds = insights.recommended_thresholds || {};
            const thresholdHtml = Object.keys(thresholds).length > 0 ? 
                 Object.entries(thresholds).map(([k, v]) => `<strong>${k}:</strong> ${v}`).join('<br>')
                : 'Aucun seuil détecté';
            document.getElementById('thresholds').innerHTML = thresholdHtml;

            const quality = insights.data_quality || data.document_quality || {};
            const qualityStatus = quality.status || 'non_qualifié';
            const decisionSupport = quality.decision_support || 'indicatif';
            const supportLabel = decisionSupport === 'renforce_decisionnel' ?
                 'Peut renforcer le passage vers le décisionnel'
                : 'Usage indicatif uniquement';
            document.getElementById('documentQuality').innerHTML = `
                <strong>Statut:</strong> ${qualityStatus}<br>
                <strong>Score:</strong> ${quality.score ?? '-'} / 100<br>
                <strong>Impact simulation:</strong> ${supportLabel}<br>
                <strong>Pressions fiables:</strong> ${quality.reliable_pressure_count ?? 0} |
                <strong>Débits fiables:</strong> ${quality.reliable_flow_count ?? 0} |
                <strong>Seuils fiables:</strong> ${quality.reliable_threshold_count ?? 0} |
                <strong>Valeurs ambiguës:</strong> ${quality.ambiguous_value_count ?? 0}
            `;

            const entities = insights.entities_detected || {};
            const sectors = entities.sectors || [];
            const pumping = entities.pumping_systems || [];
            document.getElementById('documentEntities').innerHTML = `
                <strong>Secteurs:</strong> ${sectors.length ? sectors.map(s => `${s.name} (p.${s.page})`).join(', ') : 'Non détectés'}<br>
                <strong>Systèmes de pompage:</strong> ${pumping.length ? pumping.map(p => `${p.name} (p.${p.page})`).join(', ') : 'Non détectés'}
            `;

            const pressureEvidence = (insights.pressure_evidence || []).slice(0, 4);
            const flowEvidence = (insights.flow_evidence || []).slice(0, 4);
            const thresholdEvidence = (insights.threshold_evidence || []).slice(0, 4);
            const evidenceRows = [...pressureEvidence, ...flowEvidence, ...thresholdEvidence]
                .map(ev => `<li><strong>${ev.kind || 'preuve'}</strong> — valeur ${ev.value} ${ev.unit || ''} (p.${ev.page || '-'})<br><small>${ev.context || ''}</small></li>`);
            document.getElementById('documentEvidence').innerHTML = evidenceRows.length ?
                 `<ul class="mb-0">${evidenceRows.join('')}</ul>`
                : 'Aucune preuve structurée disponible';
            
            document.getElementById('extractionResults').style.display = 'block';
        }

        async function getNetworkDataCached() {
            if (cachedNetworkData) return cachedNetworkData;
            const response = await fetch(`/network_data/${projectId}`);
            cachedNetworkData = await response.json();
            return cachedNetworkData;
        }

        function escapeHtml(text) {
            return String(text ?? '')
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#039;');
        }

        function updateCriticalPathMapTransform() {
            const transformGroup = document.getElementById('criticalPathMapTransform');
            if (!transformGroup) return;
            transformGroup.setAttribute(
                'transform',
                `translate(${criticalPathMapState.translateX} ${criticalPathMapState.translateY}) scale(${criticalPathMapState.scale})`
            );
        }

        function fitCriticalPathMapToViewport() {
            const svg = document.getElementById('criticalPathSvg');
            const viewport = document.getElementById('criticalPathViewport');
            if (!svg || !viewport) return;

            const viewportWidth = Math.max(viewport.clientWidth || 1200, 200);
            const viewportHeight = Math.max(viewport.clientHeight || 420, 200);
            const padding = 24;
            const boundsWidth = Math.max(criticalPathMapState.width || 1, 1);
            const boundsHeight = Math.max(criticalPathMapState.height || 1, 1);
            const scaleX = (viewportWidth - 2 * padding) / boundsWidth;
            const scaleY = (viewportHeight - 2 * padding) / boundsHeight;
            criticalPathMapState.scale = Math.max(0.2, Math.min(scaleX, scaleY, 3));
            criticalPathMapState.translateX = ((viewportWidth - boundsWidth * criticalPathMapState.scale) / 2) - (criticalPathMapState.minX * criticalPathMapState.scale);
            criticalPathMapState.translateY = ((viewportHeight - boundsHeight * criticalPathMapState.scale) / 2) - (criticalPathMapState.minY * criticalPathMapState.scale);
            updateCriticalPathMapTransform();
        }

        function zoomCriticalPathMap(factor) {
            const viewport = document.getElementById('criticalPathViewport');
            if (!viewport) return;
            const rect = viewport.getBoundingClientRect();
            const centerX = rect.width / 2;
            const centerY = rect.height / 2;
            const prevScale = criticalPathMapState.scale;
            const nextScale = Math.max(0.2, Math.min(prevScale * factor, 12));
            const worldX = (centerX - criticalPathMapState.translateX) / prevScale;
            const worldY = (centerY - criticalPathMapState.translateY) / prevScale;
            criticalPathMapState.scale = nextScale;
            criticalPathMapState.translateX = centerX - worldX * nextScale;
            criticalPathMapState.translateY = centerY - worldY * nextScale;
            updateCriticalPathMapTransform();
        }

        function resetCriticalPathMapView() {
            fitCriticalPathMapToViewport();
        }

        function setupCriticalPathMapInteractions() {
            const viewport = document.getElementById('criticalPathViewport');
            if (!viewport || viewport.dataset.bound === 'true') return;

            viewport.addEventListener('wheel', (event) => {
                event.preventDefault();
                const rect = viewport.getBoundingClientRect();
                const pointerX = event.clientX - rect.left;
                const pointerY = event.clientY - rect.top;
                const prevScale = criticalPathMapState.scale;
                const factor = event.deltaY < 0 ? 1.12 : (1 / 1.12);
                const nextScale = Math.max(0.2, Math.min(prevScale * factor, 12));
                const worldX = (pointerX - criticalPathMapState.translateX) / prevScale;
                const worldY = (pointerY - criticalPathMapState.translateY) / prevScale;
                criticalPathMapState.scale = nextScale;
                criticalPathMapState.translateX = pointerX - worldX * nextScale;
                criticalPathMapState.translateY = pointerY - worldY * nextScale;
                updateCriticalPathMapTransform();
            }, { passive: false });

            viewport.addEventListener('pointerdown', (event) => {
                criticalPathMapState.isDragging = true;
                criticalPathMapState.dragStartX = event.clientX;
                criticalPathMapState.dragStartY = event.clientY;
                criticalPathMapState.dragOriginX = criticalPathMapState.translateX;
                criticalPathMapState.dragOriginY = criticalPathMapState.translateY;
                viewport.style.cursor = 'grabbing';
                viewport.setPointerCapture(event.pointerId);
            });

            viewport.addEventListener('pointermove', (event) => {
                if (!criticalPathMapState.isDragging) return;
                criticalPathMapState.translateX = criticalPathMapState.dragOriginX + (event.clientX - criticalPathMapState.dragStartX);
                criticalPathMapState.translateY = criticalPathMapState.dragOriginY + (event.clientY - criticalPathMapState.dragStartY);
                updateCriticalPathMapTransform();
            });

            const stopDrag = (event) => {
                if (criticalPathMapState.isDragging && event.pointerId !== undefined && viewport.hasPointerCapture(event.pointerId)) {
                    viewport.releasePointerCapture(event.pointerId);
                }
                criticalPathMapState.isDragging = false;
                viewport.style.cursor = 'grab';
            };

            viewport.addEventListener('pointerup', stopDrag);
            viewport.addEventListener('pointerleave', stopDrag);
            viewport.dataset.bound = 'true';
        }

        function printCriticalPathMap() {
            const svg = document.getElementById('criticalPathSvg');
            if (!svg) return;
            const popup = window.open('', '_blank', 'width=1200,height=800');
            if (!popup) return;
            popup.document.write(`
                <html>
                    <head>
                        <title>Carte du chemin critique</title>
                    </head>
                    <body style="margin:0;padding:20px;font-family:Arial,sans-serif;background:#fff;">
                        <h3 style="margin-bottom:16px;">Carte du chemin critique</h3>
                        ${svg.outerHTML}
                    </body>
                </html>
            `);
            popup.document.close();
            popup.focus();
            setTimeout(() => popup.print(), 300);
        }

        function downloadCriticalPathMapPng() {
            const svg = document.getElementById('criticalPathSvg');
            if (!svg) return;
            const serializer = new XMLSerializer();
            const svgString = serializer.serializeToString(svg);
            const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const img = new Image();
            img.onload = () => {
                const canvas = document.createElement('canvas');
                canvas.width = 1200;
                canvas.height = 420;
                const ctx = canvas.getContext('2d');
                ctx.fillStyle = '#f8fafc';
                ctx.fillRect(0, 0, canvas.width, canvas.height);
                ctx.drawImage(img, 0, 0);
                URL.revokeObjectURL(url);
                const link = document.createElement('a');
                link.href = canvas.toDataURL('image/png');
                link.download = `critical-path-${document.getElementById('criticalPathSelector').value || 'map'}.png`;
                link.click();
            };
            img.src = url;
        }

        function renderCriticalPathMap(pathKey, pathData) {
            const svg = document.getElementById('criticalPathSvg');
            const summary = document.getElementById('criticalPathMapSummary');
            const transformGroup = document.getElementById('criticalPathMapTransform');
            if (!svg || !transformGroup || !cachedNetworkData || !pathData) return;

            const nodes = cachedNetworkData.nodes || [];
            const links = cachedNetworkData.links || [];
            const nodeMap = new Map(nodes.map(n => [String(n.id), n]));
            const segments = pathData.segments || [];
            const pathNodeIds = [];
            segments.forEach((seg, idx) => {
                if (idx === 0 && seg.node_from) pathNodeIds.push(String(seg.node_from));
                if (seg.node_to) pathNodeIds.push(String(seg.node_to));
            });

            const pathLinkIds = new Set(segments.map(seg => String(seg.pipe_id || '')));
            const bottleneckId = String(pathData.bottleneck_pipe || '');

            let markup = '';
            const renderedNodes = [];
            links.forEach(link => {
                const fromNode = nodeMap.get(String(link.from));
                const toNode = nodeMap.get(String(link.to));
                if (!fromNode || !toNode) return;
                const isOnPath = pathLinkIds.has(String(link.id));
                const isBottleneck = bottleneckId && String(link.id) === bottleneckId;
                const stroke = isBottleneck ? '#ffc107' : (isOnPath ? '#dc3545' : '#cbd5e1');
                const width = isBottleneck ? 8 : (isOnPath ? 5 : 2);
                const opacity = isOnPath || isBottleneck ? 0.95 : 0.7;
                markup += `<line x1="${fromNode.x}" y1="${fromNode.y}" x2="${toNode.x}" y2="${toNode.y}" stroke="${stroke}" stroke-width="${width}" stroke-linecap="round" opacity="${opacity}"></line>`;
                renderedNodes.push(fromNode, toNode);
            });

            nodes.forEach(node => {
                const nodeId = String(node.id);
                const isOnPath = pathNodeIds.includes(nodeId);
                const isSource = nodeId === String(pathData.source || '');
                const isTarget = nodeId === String(pathData.target || pathKey || '');
                const fill = isSource ? '#0d6efd' : (isTarget ? '#dc3545' : (isOnPath ? '#f97316' : '#64748b'));
                const radius = isSource || isTarget ? 8 : (isOnPath ? 6 : 3.5);
                markup += `<circle cx="${node.x}" cy="${node.y}" r="${radius}" fill="${fill}" stroke="#ffffff" stroke-width="1.5"></circle>`;
                if (isOnPath || isSource || isTarget) {
                    markup += `<text x="${node.x + 8}" y="${node.y - 8}" font-size="12" fill="#0f172a">${escapeHtml(nodeId)}</text>`;
                }
            });

            transformGroup.innerHTML = markup || '<text x="20" y="40" font-size="16">Carte indisponible</text>';
            const xs = renderedNodes.map(node => Number(node.x)).filter(Number.isFinite);
            const ys = renderedNodes.map(node => Number(node.y)).filter(Number.isFinite);
            if (xs.length && ys.length) {
                criticalPathMapState.minX = Math.min(...xs);
                criticalPathMapState.minY = Math.min(...ys);
                criticalPathMapState.width = Math.max(...xs) - criticalPathMapState.minX || 1;
                criticalPathMapState.height = Math.max(...ys) - criticalPathMapState.minY || 1;
            } else {
                criticalPathMapState.minX = 0;
                criticalPathMapState.minY = 0;
                criticalPathMapState.width = 1200;
                criticalPathMapState.height = 420;
            }
            fitCriticalPathMapToViewport();
            summary.innerHTML = `
                <strong>${escapeHtml(pathData.source || 'Inconnu')} → ${escapeHtml(pathData.target || pathKey || 'Inconnu')}</strong>
                | <strong>Longueur totale:</strong> ${(((pathData.path_length_m || 0) / 1000).toFixed(2))} km
                | <strong>Perte de charge totale:</strong> ${(pathData.total_head_loss_m || 0).toFixed(2)} m
                | <strong>Conduite limitante:</strong> <code>${escapeHtml(pathData.bottleneck_pipe || 'Non identifiée')}</code>
            `;
        }

        async function initCriticalPathMap(criticalPathsAnalysis) {
            const block = document.getElementById('criticalPathMapBlock');
            const selector = document.getElementById('criticalPathSelector');
            if (!block || !selector || !criticalPathsAnalysis || Object.keys(criticalPathsAnalysis).length === 0) {
                if (block) block.style.display = 'none';
                return;
            }

            try {
                await getNetworkDataCached();
            } catch (error) {
                console.error('Erreur chargement réseau pour chemin critique:', error);
                block.style.display = 'none';
                return;
            }

            setupCriticalPathMapInteractions();
            cachedCriticalPaths = criticalPathsAnalysis;
            selector.innerHTML = '';
            
            // Fetch prioritized list from new endpoint
            let prioritizedList = [];
            try {
                const listResp = await fetch(`/get_critical_paths_list/${projectId}`);
                const listData = await listResp.json();
                if (listData.success && listData.items) {
                    prioritizedList = listData.items;
                }
            } catch (e) {
                console.error('Erreur chargement liste prioritaires:', e);
                // Fallback to using analysis keys
                prioritizedList = Object.entries(criticalPathsAnalysis).map(([leaf, data]) => ({
                    id: leaf,
                    label: `${data.source || 'Inconnu'} → ${leaf} | ${((data.total_head_loss_m || 0)).toFixed(2)} m`,
                    path: { source: data.source, leaf, nodes: [] }
                }));
            }
            
            // Sort by source_count ascending (more vulnerable first), then by path length ascending
            prioritizedList.sort((a, b) => {
                if (a.path.source_count !== b.path.source_count) return a.path.source_count - b.path.source_count;
                return (a.path.nodes ? a.path.nodes.length : 0) - (b.path.nodes ? b.path.nodes.length : 0);
            });
            
            // Populate selector with prioritized list
            prioritizedList.forEach((item, index) => {
                const option = document.createElement('option');
                option.value = item.id; // leaf node
                option.textContent = item.label;
                if (index === 0) option.selected = true;
                selector.appendChild(option);
            });

            selector.onchange = () => {
                const selected = selector.value;
                if (cachedCriticalPaths[selected]) {
                    renderCriticalPathMap(selected, cachedCriticalPaths[selected]);
                }
            };

            const firstKey = selector.value || Object.keys(criticalPathsAnalysis)[0];
            if (cachedCriticalPaths[firstKey]) {
                renderCriticalPathMap(firstKey, cachedCriticalPaths[firstKey]);
            }
            block.style.display = 'block';
        }

        async function applyExtraction() {
            if (!extractionData) {
                alert('Aucune extraction disponible');
                return;
            }

            document.getElementById('progressMessage').textContent = 'Application des données extraites...';
            document.getElementById('applyExtractBtn').disabled = true;

            try {
                const applyResponse = await fetch('/apply_extraction_to_daily_inputs', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        project_id: projectId,
                        extraction_json: extractionData.extraction_json
                    })
                });

                const applyData = await applyResponse.json();
                
                if (applyData.success) {
                    document.getElementById('progressMessage').textContent = 'Données appliquées ! Relance de la simulation...';
                    
                    document.getElementById('extractionProgress').style.display = 'none';
                    document.getElementById('applyExtractBtn').disabled = false;
                    document.getElementById('useDailyInputs').checked = true;
                    
                    // Simulate tab switch and simulation launch without async in setTimeout
                    setTimeout(() => {
                        const simTab = new bootstrap.Tab(document.getElementById('simulation-tab'));
                        if (simTab) simTab.show();
                        launchSimulation({ useDocumentDailyInputs: true });
                    }, 1000);
                } else {
                    alert('Erreur application: ' + applyData.error);
                    document.getElementById('applyExtractBtn').disabled = false;
                }
            } catch (error) {
                console.error('Erreur application:', error);
                alert('Erreur lors de l\'application des données');
                document.getElementById('applyExtractBtn').disabled = false;
            }
        }

        // Fonctions de téléchargement groupé
        function downloadAllCurves() {
            window.location.href = `/download_curves/${projectId}`;
        }

        function downloadAllMaps() {
            window.location.href = `/download_maps/${projectId}`;
        }

        // Fonction pour récupérer la configuration de simulation
        function getSimulationConfig() {
            return {
                demand_profile: document.getElementById('demandProfile').value,
                scenario: document.getElementById('scenario').value,
                duration: parseInt(document.getElementById('simDuration').value),
                pumpMode: document.getElementById('pumpMode').value,
                pressureMin: parseFloat(document.getElementById('pressureMin').value),
                pressureMax: parseFloat(document.getElementById('pressureMax').value),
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
                skipAuditHydraulique: document.getElementById('ignoreHydraulicAudit').checked,
                consoleCompact: document.getElementById('compactConsole').checked,
                useDocumentDailyInputs: document.getElementById('useDailyInputs').checked || false,
                genererGraphiquesHauteResolution: document.getElementById('generateHighRes').checked || false,
                skipPdfReports: document.getElementById('skipPdfReports').checked || false,
                skipPressureProfiles: document.getElementById('skipPressureProfiles').checked || false
            };
        }

        // Workflow Automatique Multi-Scénarios
        let screeningData = null;

        async function runAutoWorkflow() {
            const config = getSimulationConfig();
            config.project_id = projectId;

            // Désactiver le bouton
            document.getElementById('autoWorkflowBtn').disabled = true;
            document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i>Screening en cours...';

            // Basculer vers l'onglet Simulation
            document.querySelector('#simulation-tab').click();
            
            // Masquer simIdleBlock et afficher simRunningBlock avec progression
            document.getElementById('simIdleBlock').style.display = 'none';
            document.getElementById('simRunningBlock').style.display = 'block';
            document.getElementById('simStatusText').textContent = 'Lancement du screening automatique (4 scénarios: Normal, Jour, Nuit, Pointe)...';
            document.getElementById('simProgressBar').style.width = '10%';
            document.getElementById('simProgressBar').textContent = '10%';

            try {
                const response = await fetch('/run_auto_workflow', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(config)
                });

                const data = await response.json();

                if (data.success) {
                    document.getElementById('simStatusText').textContent = 'Screening en cours: analyse des 4 scénarios...';
                    document.getElementById('simProgressBar').style.width = '25%';
                    document.getElementById('simProgressBar').textContent = '25%';
                    
                    // Le screening s'exécute en arrière-plan, on doit attendre les résultats
                    await pollScreeningResults();
                } else {
                    alert('Erreur screening: ' + data.error);
                    document.getElementById('simRunningBlock').style.display = 'none';
                    document.getElementById('simIdleBlock').style.display = 'block';
                    document.getElementById('autoWorkflowBtn').disabled = false;
                    document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-rocket me-2"></i>Lancer le Screening Automatique';
                }
            } catch (error) {
                console.error('Erreur workflow auto:', error);
                alert('Erreur lors du screening automatique');
                document.getElementById('simRunningBlock').style.display = 'none';
                document.getElementById('simIdleBlock').style.display = 'block';
                document.getElementById('autoWorkflowBtn').disabled = false;
                document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-rocket me-2"></i>Lancer le Screening Automatique';
            }
        }

        async function pollScreeningResults() {
            const maxAttempts = 60; // 2 minutes max
            let attempts = 0;
            const scenarios = ['Normal', 'Jour', 'Nuit', 'Pointe'];

            const pollInterval = setInterval(async () => {
                attempts++;
                
                // Mise à jour progression visuelle
                const progress = Math.min(25 + (attempts * 1.2), 95);
                document.getElementById('simProgressBar').style.width = progress + '%';
                document.getElementById('simProgressBar').textContent = Math.round(progress) + '%';
                
                const currentScenario = scenarios[Math.min(Math.floor(attempts / 5), 3)];
                document.getElementById('simStatusText').textContent = `Analyse en cours: scénario ${currentScenario}... (${attempts * 2}s)`;
                
                try {
                    const response = await fetch(`/get_project_results/${projectId}`);
                    const results = await response.json();
                    
                    const workflowAuto = results.workflow_auto || {};
                    
                    // Vérifier si le screening est terminé
                    if (workflowAuto.phase === 'screening_completed' && workflowAuto.screening_summary) {
                        clearInterval(pollInterval);
                        
                        // Compléter la barre de progression
                        document.getElementById('simProgressBar').style.width = '100%';
                        document.getElementById('simProgressBar').textContent = '100%';
                        document.getElementById('simStatusText').textContent = 'Screening terminé ! Affichage des résultats...';
                        
                        // Attendre 1 seconde puis afficher les résultats
                        setTimeout(() => {
                            document.getElementById('simRunningBlock').style.display = 'none';
                            document.getElementById('simIdleBlock').style.display = 'block';
                            
                            screeningData = results;
                            displayScreeningResults(results);
                            document.getElementById('screeningResultsCard').style.display = 'block';
                            document.getElementById('autoWorkflowBtn').disabled = false;
                            document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-rocket me-2"></i>Lancer le Screening Automatique';
                        }, 1000);
                    } else if (attempts >= maxAttempts) {
                        clearInterval(pollInterval);
                        alert('Timeout: le screening prend trop de temps');
                        document.getElementById('simRunningBlock').style.display = 'none';
                        document.getElementById('simIdleBlock').style.display = 'block';
                        document.getElementById('autoWorkflowBtn').disabled = false;
                        document.getElementById('autoWorkflowBtn').innerHTML = '<i class="fas fa-rocket me-2"></i>Lancer le Screening Automatique';
                    }
                } catch (error) {
                    console.error('Erreur polling screening:', error);
                }
            }, 2000); // Poll toutes les 2 secondes
        }

        function displayScreeningResults(data) {
            const workflow = data.workflow_auto || {};
            const summary = workflow.screening_summary || [];
            
            let html = '<h6>Classement des Scénarios (du plus défavorable au plus favorable):</h6>';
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
                                <strong>${item.scenario}</strong>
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
                <strong>Recommandation:</strong> Scénario le plus défavorable = <strong>${workflow.worst_scenario}</strong>
                ${workflow.is_ex_aequo ? ' (ex-aequo avec ' + workflow.worst_scenarios_ex_aequo.join(', ') + ')' : ''}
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
            const scenarioNames = scenarios.map(s => s.scenario).join(', ');
            
            const selected = prompt(`Scénarios disponibles: ${scenarioNames}\n\nEntrez le nom du scénario à utiliser:`);
            
            if (selected && scenarios.find(s => s.scenario.toUpperCase() === selected.toUpperCase())) {
                await launchDetailedSimulation(selected.toUpperCase());
            } else if (selected) {
                alert('Scénario non trouvé');
            }
        }

        async function launchDetailedSimulation(scenario) {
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
                    
                    // Basculer vers l'onglet Simulation
                    const simulationTab = new bootstrap.Tab(document.getElementById('simulation-tab'));
                    simulationTab.show();
                    
                    // Afficher la progression dans l'onglet Simulation
                    document.getElementById('simIdleBlock').style.display = 'none';
                    document.getElementById('simRunningBlock').style.display = 'block';
                    document.getElementById('simStatusText').textContent = 'Lancement de la simulation détaillée du scénario ' + scenario + '...';
                    document.getElementById('simProgressBar').style.width = '10%';
                    document.getElementById('simProgressBar').textContent = '10%';
                    
                    // Démarrer le polling de la simulation
                    startPolling();
                } else {
                    alert('Erreur: ' + data.error);
                    document.getElementById('continueWithBestBtn').disabled = false;
                    document.getElementById('continueWithBestBtn').innerHTML = '<i class="fas fa-play me-2"></i>Continuer avec le Scénario Critique';
                }
            } catch (error) {
                console.error('Erreur lancement détaillé:', error);
                alert('Erreur lors du lancement de la simulation détaillée');
                document.getElementById('continueWithBestBtn').disabled = false;
                document.getElementById('continueWithBestBtn').innerHTML = '<i class="fas fa-play me-2"></i>Continuer avec le Scénario Critique';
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
                            <p class="mb-0 mt-2">${text}</p>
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
                                ${constat ? `<p><strong><i class="fas fa-eye me-2"></i>Constat:</strong> ${constat}</p>` : ''}
                                ${preuves.length > 0 ? `
                                    <p><strong><i class="fas fa-search me-2"></i>Preuves:</strong></p>
                                    <ul class="mb-2">
                                        ${preuves.map(p => `<li>${p}</li>`).join('')}
                                    </ul>
                                ` : ''}
                                ${proposition ? `<p><strong><i class="fas fa-lightbulb me-2"></i>Proposition:</strong> ${proposition}</p>` : ''}
                                ${impact ? `<p><strong><i class="fas fa-chart-line me-2"></i>Impact attendu:</strong> ${impact}</p>` : ''}
                                ${priorite ? `<p class="mb-0"><strong><i class="fas fa-flag me-2"></i>Priorité:</strong> <span class="badge bg-warning">${priorite}</span></p>` : ''}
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
                    const actionId = `action_${horizon}_${idx}`;
                    
                    html += `
                        <div class="list-group-item">
                            <div class="d-flex justify-content-between align-items-start">
                                <div class="flex-grow-1">
                                    ${agentBadge}
                                    <strong>${action.action || 'Action non spécifiée'}</strong>
                                </div>
                                <button class="btn btn-sm btn-outline-primary" onclick="recordFeedback('${actionId}', '${(action.action || '').replace(/'/g, "\\'")}')">
                                    <i class="fas fa-comment-dots me-1"></i>Feedback
                                </button>
                            </div>
                            <div class="mt-2">
                                <small class="text-muted">
                                    <i class="fas fa-bullseye me-1"></i><strong>Impact:</strong> ${action.expected_impact || 'N/A'}<br>
                                    <i class="fas fa-sliders-h me-1"></i><strong>Seuil:</strong> ${action.trigger_threshold || 'N/A'}
                                </small>
                            </div>
                            ${action.evidence && action.evidence.length > 0 ? `
                                <div class="mt-2">
                                    <small class="text-muted">
                                        <i class="fas fa-search me-1"></i><strong>Preuves:</strong> ${action.evidence.join(', ')}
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

        function getAgentBadge(agentName) {
            const badges = {
                'Agent Pression': '<span class="badge bg-danger me-2"><i class="fas fa-tint"></i> Pression</span>',
                'Agent Hydraulique': '<span class="badge bg-primary me-2"><i class="fas fa-water"></i> Hydraulique</span>',
                'Agent Technique': '<span class="badge bg-info me-2"><i class="fas fa-wrench"></i> Technique</span>',
                'Agent Exploitation': '<span class="badge bg-success me-2"><i class="fas fa-cogs"></i> Exploitation</span>',
                'Coordinateur': '<span class="badge bg-warning text-dark me-2"><i class="fas fa-users"></i> Coordinateur</span>'
            };
            return badges[agentName] || `<span class="badge bg-secondary me-2">${agentName}</span>`;
        }

        function getStatusBadge(status) {
            const badges = {
                'CRITIQUE': '<span class="badge bg-danger">CRITIQUE</span>',
                'ALERTE': '<span class="badge bg-warning text-dark">ALERTE</span>',
                'OK': '<span class="badge bg-success">OK</span>'
            };
            return badges[status] || `<span class="badge bg-secondary">${status}</span>`;
        }

        async function recordFeedback(actionId, actionText) {
            const observedResult = prompt(`Résultat observé pour l'action:\n"${actionText}"\n\nEntrez votre observation:`);
            if (!observedResult) return;
            
            const effectiveness = prompt('Efficacité (efficace/partiellement_efficace/inefficace):') || 'non_renseigne';
            const operator = prompt('Nom de l\'opérateur:') || 'terrain';
            const notes = prompt('Notes additionnelles (optionnel):') || '';
            
            try {
                const response = await fetch(`/project/${projectId}/feedback`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        action: actionText,
                        observed_result: observedResult,
                        effectiveness: effectiveness,
                        operator: operator,
                        notes: notes
                    })
                });
                
                const data = await response.json();
                if (data.success) {
                    alert('Feedback enregistré avec succès !');
                } else {
                    alert('Erreur: ' + data.error);
                }
            } catch (error) {
                console.error('Erreur feedback:', error);
                alert('Erreur lors de l\'enregistrement du feedback');
            }
        }

        // Fonctions de gestion des scénarios
        async function saveScenario() {
            const scenarioName = prompt('Nom du scénario à sauvegarder:');
            if (!scenarioName) return;

            try {
                const config = {
                    name: scenarioName,
                    description: prompt('Description (optionnelle):') || '',
                    demand_profile: document.getElementById('demandProfile').value,
                    scenario: document.getElementById('scenario').value,
                    duration: parseInt(document.getElementById('simDuration').value),
                    pressure_min: parseFloat(document.getElementById('pressureMin').value),
                    pressure_max: parseFloat(document.getElementById('pressureMax').value),
                    velocity_min: parseFloat(document.getElementById('velocityMin').value),
                    velocity_max: parseFloat(document.getElementById('velocityMax').value),
                    start_setpoint: parseFloat(document.getElementById('startSetpoint').value),
                    max_iterations: parseInt(document.getElementById('maxIterations').value),
                    time_step: parseFloat(document.getElementById('timeStep').value),
                    initial_state: document.getElementById('initialState').value,
                    pump_mode: document.getElementById('pumpMode').value,
                    threshold_pressure: parseFloat(document.getElementById('thresholdPressure').value),
                    threshold_energy: parseFloat(document.getElementById('thresholdEnergy').value),
                    threshold_velocity: parseFloat(document.getElementById('thresholdVelocity').value),
                    threshold_non_conformity: parseFloat(document.getElementById('thresholdNonConformity').value),
                    comparative_scope: document.getElementById('comparativeScope').value,
                    ignore_curves: document.getElementById('ignoreCurves').checked,
                    ignore_hydraulic_audit: document.getElementById('ignoreHydraulicAudit').checked,
                    compact_console: document.getElementById('compactConsole').checked,
                    skip_pdf_reports: document.getElementById('skipPdfReports').checked || false,
                    skip_pressure_profiles: document.getElementById('skipPressureProfiles').checked || false,
                    generer_graphiques_haute_resolution: document.getElementById('generateHighRes').checked || false
                };

                const response = await fetch(`/save_scenario/${projectId}`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(config)
                });

                const result = await response.json();
                if (result.success) {
                    alert(`Scénario "${scenarioName}" sauvegardé avec succès !`);
                } else {
                    alert('Erreur: ' + result.error);
                }
            } catch (error) {
                console.error('Erreur sauvegarde scénario:', error);
                alert('Erreur lors de la sauvegarde du scénario');
            }
        }

        async function loadScenario() {
            try {
                const response = await fetch(`/list_scenarios/${projectId}`);
                const scenarios = await response.json();

                if (scenarios.length === 0) {
                    alert('Aucun scénario sauvegardé trouvé');
                    return;
                }

                const scenarioList = scenarios.map((s, i) => `${i + 1}. ${s.name} - ${s.description || 'Sans description'}`).join('\n');
                const selected = prompt('Scénarios disponibles:\n\n' + scenarioList + '\n\nEntrez le nom du scénario à charger:');

                if (!selected) return;

                const scenario = scenarios.find(s => s.name === selected);
                if (!scenario) {
                    alert('Scénario non trouvé');
                    return;
                }

                const config = scenario.config;
                if (config.demand_profile) document.getElementById('demandProfile').value = config.demand_profile;
                if (config.scenario) document.getElementById('scenario').value = config.scenario;
                if (config.duration) document.getElementById('simDuration').value = config.duration;
                if (config.pressure_min) document.getElementById('pressureMin').value = config.pressure_min;
                if (config.pressure_max) document.getElementById('pressureMax').value = config.pressure_max;
                if (config.velocity_min) document.getElementById('velocityMin').value = config.velocity_min;
                if (config.velocity_max) document.getElementById('velocityMax').value = config.velocity_max;
                if (config.start_setpoint) document.getElementById('startSetpoint').value = config.start_setpoint;
                if (config.max_iterations) document.getElementById('maxIterations').value = config.max_iterations;
                if (config.time_step) document.getElementById('timeStep').value = config.time_step;
                if (config.initial_state) document.getElementById('initialState').value = config.initial_state;
                if (config.pump_mode) document.getElementById('pumpMode').value = config.pump_mode;
                if (config.threshold_pressure) document.getElementById('thresholdPressure').value = config.threshold_pressure;
                if (config.threshold_energy) document.getElementById('thresholdEnergy').value = config.threshold_energy;
                if (config.threshold_velocity) document.getElementById('thresholdVelocity').value = config.threshold_velocity;
                if (config.threshold_non_conformity) document.getElementById('thresholdNonConformity').value = config.threshold_non_conformity;
                if (config.comparative_scope) document.getElementById('comparativeScope').value = config.comparative_scope;
                if (config.ignore_curves !== undefined) document.getElementById('ignoreCurves').checked = config.ignore_curves;
                if (config.ignore_hydraulic_audit !== undefined) document.getElementById('ignoreHydraulicAudit').checked = config.ignore_hydraulic_audit;
                if (config.compact_console !== undefined) document.getElementById('compactConsole').checked = config.compact_console;
                if (config.generer_graphiques_haute_resolution !== undefined) document.getElementById('generateHighRes').checked = config.generer_graphiques_haute_resolution;
                if (config.genererGraphiquesHauteResolution !== undefined) document.getElementById('generateHighRes').checked = config.genererGraphiquesHauteResolution;
                if (config.skip_pdf_reports !== undefined) document.getElementById('skipPdfReports').checked = config.skip_pdf_reports;
                if (config.skipPdfReports !== undefined) document.getElementById('skipPdfReports').checked = config.skipPdfReports;
                if (config.skip_pressure_profiles !== undefined) document.getElementById('skipPressureProfiles').checked = config.skip_pressure_profiles;
                if (config.skipPressureProfiles !== undefined) document.getElementById('skipPressureProfiles').checked = config.skipPressureProfiles;

                alert(`Scénario "${selected}" chargé avec succès !`);
            } catch (error) {
                console.error('Erreur chargement scénario:', error);
                alert('Erreur lors du chargement du scénario');
            }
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
                        'general': [],
                        'extrait': []
                    };
                    
                    for (const [id, profile] of Object.entries(profilesData.profiles)) {
                        // Regrouper domestique, industriel, tertiaire, reference dans 'general'
                        if (['domestique', 'industriel', 'tertiaire', 'reference'].includes(profile.category)) {
                            categories['general'].push({id, ...profile});
                        } else if (profile.category === 'extrait') {
                            categories['extrait'].push({id, ...profile});
                        } else {
                            categories['general'].push({id, ...profile});
                        }
                    }
                    
                    // Ajouter les options par catégorie
                    const categoryLabels = {
                        'general': '📊 Général',
                        'extrait': '📄 Fichier INP'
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
                    
                    // Sélectionner DOMESTIQUE par défaut, sinon premier profil
                    if (profileSelect.options.length > 0) {
                        // Chercher d'abord le profil DOMESTIQUE
                        let defaultSelected = false;
                        for (let i = 0; i < profileSelect.options.length; i++) {
                            const opt = profileSelect.options[i];
                            if (opt.value && opt.value.toLowerCase().includes('domestique')) {
                                profileSelect.selectedIndex = i;
                                defaultSelected = true;
                                break;
                            }
                        }
                        // Si pas trouvé, sélectionner le premier
                        if (!defaultSelected) {
                            profileSelect.selectedIndex = 0;
                        }
                        updateProfileDescription();
                    }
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
                            <option value="DOMESTIQUE" selected>Domestique</option>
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
                            <option value="INCENDIE">Incendie</option>
                            <option value="ETE">Ete</option>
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
checkReadiness();
        initializeProjectUnitsReference();
        seedDailyRows();
    