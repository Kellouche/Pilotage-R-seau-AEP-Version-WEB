/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 3/7 — figures, rapports, chemins critiques et données disponibles.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
async function loadFigures() {
    try {
        const grid = document.getElementById('figuresGrid');
        grid.innerHTML = '';

        // First, add the critical paths map (at the top)
        // Skip SVG version - use PNG from figures gallery instead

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
            } else if (name.includes('croisement') || name.includes('temporal') || name.includes('equilibre') || name.includes('scatter')) {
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

                const categoryHeader = document.createElement('h6');
                categoryHeader.className = 'mt-3 mb-2';
                categoryHeader.innerHTML = `<i class="fas ${icons[category] || 'fa-folder'} me-2"></i>${escapeHtml(category)}`;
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
                            <img class="figure-img" src="/outputs/${projectId}/${escapeHtml(fig.path)}" alt="${escapeHtml(fig.name)}" loading="lazy">
                        </div>
                        <div class="figure-title">${escapeHtml(fig.name)}</div>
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
        grid.innerHTML = `<div class="alert alert-danger">Erreur lors du chargement des figures: ${escapeHtml(error.message)}</div>`;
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
                    <div class="report-name">${escapeHtml(report.name)}</div>
                    <div class="report-meta">${escapeHtml(report.mtime)}</div>
                </div>
                <span class="report-badge ${escapeHtml(report.kind)}">${escapeHtml(report.kind.toUpperCase())}</span>
            `;
            list.appendChild(item);
        });
    } catch (error) {
        console.error('Erreur chargement rapports:', error);
    }
}

async function loadCriticalPaths(results) {
    const criticalPathsAnalysis = (results.desktop_result || {}).critical_paths_analysis || (results.decision_intelligence || {}).critical_paths_analysis;
    const contentDiv = document.getElementById('criticalPathsContent');
    if (!contentDiv) return;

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
                        <i class="fas fa-route me-2"></i>Chemin Critique #${pathIndex}: ${escapeHtml(source)} → ${escapeHtml(leaf)}
                    </h6>
                 </div>`;
        html += '<div class="card-body">';

        html += '<div class="mb-3">';
        html += `<p class="mb-1"><strong><i class="fas fa-ruler me-2"></i>Longueur totale:</strong> ${pathLengthKm} km</p>`;
        html += `<p class="mb-1"><strong><i class="fas fa-arrow-down me-2"></i>Perte de charge totale:</strong> ${totalHeadLoss} m</p>`;
        html += '</div>';

        html += '<div class="alert alert-danger mb-3">';
        html += `<h6 class="alert-heading"><i class="fas fa-exclamation-circle me-2"></i>Conduite limitante</h6>`;
        html += `<p class="mb-1"><strong>ID:</strong> <code>${escapeHtml(bottleneckPipe)}</code></p>`;
        html += `<p class="mb-0"><strong>Raison:</strong> ${escapeHtml(bottleneckReason)}</p>`;
        html += '</div>';

        if (recommendedActions.length > 0) {
            html += '<div class="mb-3">';
            html += '<h6><i class="fas fa-tools me-2"></i>Recommandations d\'actions</h6>';
            html += '<ul class="list-group list-group-flush">';
            recommendedActions.forEach(action => {
                const isSubItem = action.startsWith('  •') || action.startsWith('•');
                if (isSubItem) {
                    html += `<li class="list-group-item ps-4 text-muted small py-1"><i class="fas fa-exclamation-triangle text-warning me-2"></i>${escapeHtml(action.replace(/^[\s•]+/, ''))}</li>`;
                } else {
                    html += `<li class="list-group-item"><i class="fas fa-check-circle text-success me-2"></i>${escapeHtml(action)}</li>`;
                }
            });
            html += '</ul>';
            html += '</div>';
        }

        if (segments.length > 0) {
            html += `<div class="accordion accordion-flush" id="segments${pathIndex}">`;
            html += `<div class="accordion-item">`;
            html += `<h2 class="accordion-header" id="heading${pathIndex}">`;
            html += `<button class="accordion-button collapsed" type="button" data-bs-toggle="collapse" data-bs-target="#collapse${pathIndex}">`;
            html += `<i class="fas fa-list me-2"></i>Détails des segments (${segments.length})`;
            html += `</button></h2>`;
            html += `<div id="collapse${pathIndex}" class="accordion-collapse collapse" data-bs-parent="#segments${pathIndex}">`;
            html += `<div class="accordion-body p-0">`;
            html += '<table class="table table-sm table-hover mb-0">';
            html += '<thead><tr><th>Conduite</th><th>DN (mm)</th><th>L (m)</th><th>ΔH (m)</th><th>m/km</th><th>Score</th></tr></thead><tbody>';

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
                html += `<td><code>${escapeHtml(pipeId)}</code></td>`;
                html += `<td>${escapeHtml(diameterMm)}</td>`;
                html += `<td>${escapeHtml(lengthM)}</td>`;
                html += `<td>${escapeHtml(headLoss)}</td>`;
                html += `<td>${escapeHtml(headLossPerKm)}</td>`;
                html += `<td><span class="badge bg-secondary">${escapeHtml(score)}</span></td>`;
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
    html += '<h6><i class="fas fa-info-circle me-2"></i>Interprétation du score de goulot d\'étranglement</h6>';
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

// Page de résultats (hp-resultats.js) : remplace l'attente par un message exact.
function signalerSansResultats(raison, etat) {
    document.dispatchEvent(new CustomEvent('hp:sans-resultats', { detail: { raison: raison, etat: etat || {} } }));
}

async function checkReadiness() {
    try {
        // Seule l'absence réelle de résultats évite la demande (404 inutile) : l'état du
        // dernier calcul (échec, arrêt, fichier d'état absent) ne masque pas des résultats valides.
        const etat = await fetch(`/simulation_status/${projectId}`).then(r => r.ok ? r.json() : {}).catch(() => ({}));
        if (etat.resultats_disponibles === false) { signalerSansResultats('absent', etat); return; }
        const response = await fetch(`/get_project_results/${projectId}`);
        if (!response.ok) { signalerSansResultats(response.status === 404 ? 'absent' : 'erreur', etat); return; }

        const results = await response.json();
        if (results.error) { signalerSansResultats('erreur', etat); return; }
        document.dispatchEvent(new CustomEvent('hp:etat-calcul', { detail: etat }));
        const workflow = results.workflow || {};
        const readinessGate = workflow.readiness_gate || {};
        document.dispatchEvent(new CustomEvent('hp:preparation', { detail: readinessGate }));

        // Des résultats déjà écrits s'affichent même si un nouveau calcul est en cours :
        // l'avis de calcul en cours reste affiché à part.
        if (workflow.status === 'completed' || results.summary || (results.workflow_auto || {}).phase === 'screening_completed') {
            // Afficher le loader pendant le chargement des résultats
            document.getElementById('noResultsBlock').style.display = 'none';
            document.getElementById('resultsContent').style.display = 'none';
            document.getElementById('loadingResultsBlock').style.display = 'block';
            // Déjà téléchargés : seul un autre scénario demandé dans l'adresse impose une seconde lecture.
            loadResults(new URLSearchParams(window.location.search).get('scenario') ? {} : { resultats: results });
        } else {
            signalerSansResultats('absent', etat);
        }
    } catch (error) {
        signalerSansResultats('erreur');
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
