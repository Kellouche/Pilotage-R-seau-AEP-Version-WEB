/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Atelier et résultats, 4/7 — agrandissement d'une figure, réglages de style et export pour publication.
 *         Sorti tel quel de templates/simulation_v2/_scripts.html ; les sept fichiers partagent leurs noms et se
 *         chargent dans l'ordre fixé par ce gabarit.
 */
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
            <title>Impression - ${escapeHtml(currentFigure.name)}</title>
            <style>
                body { margin: 0; display: flex; justify-content: center; align-items: center; }
                img { max-width: 100%; height: auto; }
            </style>
        </head>
        <body>
            <img src="${escapeHtml(img.src)}" alt="${escapeHtml(currentFigure.name)}">
        </body>
        </html>
    `);
    printWindow.document.close();
    const image = printWindow.document.querySelector('img'), imprimer = () => { printWindow.print(); printWindow.close(); };
    if (image.complete) { imprimer(); } else { image.addEventListener('load', imprimer); }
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

document.addEventListener('visibilitychange', function () { if (!document.hidden) { updateSimulationTimer(); } });

async function getNetworkDataCached() {
    if (cachedNetworkData) return cachedNetworkData;
    const response = await fetch(`/network_data/${projectId}`);
    cachedNetworkData = await response.json();
    return cachedNetworkData;
}
