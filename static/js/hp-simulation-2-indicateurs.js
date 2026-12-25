/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 2/7 — indicateurs, statuts et paramètres du dernier calcul.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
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
         window.HPAnalyse?.pasCalcul(params, results.simulation_metadata || {}, 0) || `${timeStepS.toFixed(0)} s`
        : 'INP (pas de temps du modèle)';

    const metaCalcul = results.simulation_metadata || {};
    const lines = [
        ['Profil', metaCalcul.pattern?.label || params.profile || 'N/A'],
        ['Scénario', params.scenario_name || 'N/A'],
        ['Durée simulée', metaCalcul.time_variation?.label || 'N/A'],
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
        html += `<tr><td style="width: 45%;"><strong>${label}</strong></td><td>${escapeHtml(value)}</td></tr>`;
    });
    html += '</table></div>';
    paramsDivs.forEach(div => {
        div.innerHTML = html;
    });
}
