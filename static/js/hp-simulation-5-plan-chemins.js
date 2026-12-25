/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 5/7 — plan des chemins critiques : zoom, impression, image.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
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

function downloadAllCurves() {
    window.location.href = `/download_curves/${projectId}`;
}

function downloadAllMaps() {
    window.location.href = `/download_maps/${projectId}`;
}

// Fonction pour récupérer la configuration de simulation
