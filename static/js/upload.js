// HydroPilot Upload JavaScript

let selectedFile = null;
let pendingProjectId = null;
let pendingProjectName = null;

// Initialize
document.addEventListener('DOMContentLoaded', function() {
    setupUploadArea();
    setupFileInput();
    setupBrowseButton();
});

function setupUploadArea() {
    const uploadArea = document.getElementById('upload-area');
    if (!uploadArea) return;
    
    // Cliquer sur la zone ouvre le sélecteur de fichier
    uploadArea.addEventListener('click', function(e) {
        // Éviter le double déclenchement sur les contrôles interactifs (bouton/input/liens)
        if (e.target.closest('button, input, a, label')) return;
        const fileInput = document.getElementById('file-input');
        if (fileInput) fileInput.click();
    });
    
    // Drag and drop
    uploadArea.addEventListener('dragover', function(e) {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });
    
    uploadArea.addEventListener('dragleave', function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
    });
    
    uploadArea.addEventListener('drop', function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFileSelect(files[0]);
        }
    });
}

function setupBrowseButton() {
    const browseBtn = document.getElementById('browse-btn');
    const fileInput = document.getElementById('file-input');
    if (!browseBtn || !fileInput) return;

    browseBtn.addEventListener('click', function(e) {
        // Empêche la propagation vers #upload-area qui déclenche aussi un click input
        e.preventDefault();
        e.stopPropagation();
        fileInput.click();
    });
}

function setupFileInput() {
    const fileInput = document.getElementById('file-input');
    fileInput.addEventListener('click', function(e) {
        // Éviter le double clic
        e.stopPropagation();
    });
    
    fileInput.addEventListener('change', function(e) {
        if (e.target.files.length > 0) {
            handleFileSelect(e.target.files[0]);
        }
    });
}

function handleFileSelect(file) {
    // Valider le type de fichier
    if (!file.name.endsWith('.inp')) {
        showAlert('Veuillez sélectionner un fichier .inp valide', 'danger');
        return;
    }
    
    // Valider la taille du fichier (max 16MB)
    if (file.size > 16 * 1024 * 1024) {
        showAlert('Le fichier est trop volumineux (max 16MB)', 'danger');
        return;
    }
    
    selectedFile = file;
    updateFileInfo();
    enableAnalyzeButton();
}

function updateFileInfo() {
    const fileInfo = document.getElementById('file-info');
    const fileName = document.getElementById('file-name');
    
    fileName.textContent = `${selectedFile.name} (${formatFileSize(selectedFile.size)})`;
    fileInfo.classList.remove('d-none');
    
    // Update project name if empty
    const projectName = document.getElementById('project-name');
    if (!projectName.value) {
        projectName.value = selectedFile.name.replace('.inp', '');
    }
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function enableAnalyzeButton() {
    const analyzeBtn = document.getElementById('analyze-btn');
    analyzeBtn.disabled = false;
    analyzeBtn.classList.remove('btn-secondary');
    analyzeBtn.classList.add('btn-success');
}

function clearFile() {
    selectedFile = null;
    document.getElementById('file-input').value = '';
    document.getElementById('file-info').classList.add('d-none');
    document.getElementById('analyze-btn').disabled = true;
    document.getElementById('analyze-btn').classList.remove('btn-success');
    document.getElementById('analyze-btn').classList.add('btn-secondary');
    resetResults();
}

function startAnalysis() {
    if (!selectedFile) {
        showAlert('Veuillez sélectionner un fichier', 'warning');
        return;
    }
    
    const formData = new FormData();
    formData.append('file', selectedFile);
    formData.append('project_name', document.getElementById('project-name').value);
    
    // Show progress
    showProgress();
    
    // Upload and create project
    fetch('/upload', {
        method: 'POST',
        body: formData
    })
    .then(response => {
        console.log('Response status:', response.status);
        return response.json();
    })
    .then(data => {
        console.log('Response data:', data);
        
        if (data.project_id) {
            showAlert(`Projet "${data.project_name}" créé avec succès !`, 'success');
            pendingProjectId = data.project_id;
            pendingProjectName = data.project_name;
            loadAndShowUnitsDialog(data.project_id);
        } else {
            console.error('Upload error:', data.error);
            showAlert(data.error || 'Erreur lors de la création du projet', 'danger');
            hideProgress();
        }
    })
    .catch(error => {
        console.error('Error:', error);
        showAlert('Erreur de connexion au serveur', 'danger');
        hideProgress();
    });
}

function showProgress() {
    document.getElementById('progress-area').classList.remove('d-none');
    document.getElementById('analyze-btn').disabled = true;
    simulateProgress();
}

function simulateProgress() {
    let progress = 0;
    const progressBar = document.getElementById('progress-bar');
    const progressText = document.getElementById('progress-text');
    const progressStatus = document.getElementById('progress-status');
    
    const statuses = [
        'Chargement du fichier...',
        'Création du projet...',
        'Préparation de la carte réseau...',
        'Génération des métadonnées...',
        'Sauvegarde des fichiers...',
        'Finalisation...'
    ];
    
    const interval = setInterval(() => {
        progress += Math.random() * 15;
        if (progress > 90) progress = 90;
        
        progressBar.style.width = progress + '%';
        progressText.textContent = Math.round(progress) + '%';
        
        const statusIndex = Math.floor((progress / 100) * statuses.length);
        progressStatus.textContent = statuses[Math.min(statusIndex, statuses.length - 1)];
        
        if (progress >= 90) {
            clearInterval(interval);
        }
    }, 500);
}

function hideProgress() {
    document.getElementById('progress-area').classList.add('d-none');
    document.getElementById('analyze-btn').disabled = false;
}

function showResults(filename, analysis) {
    // Complete progress
    const progressBar = document.getElementById('progress-bar');
    const progressText = document.getElementById('progress-text');
    progressBar.style.width = '100%';
    progressText.textContent = '100%';
    
    // Show results
    setTimeout(() => {
        hideProgress();
        document.getElementById('results-area').classList.remove('d-none');
        
        // Utiliser le nom du projet depuis l'analyse (sans timestamp)
        const projectId = analysis.project_info.name;
        console.log('Project ID:', projectId); // DEBUG
        console.log('Analysis:', analysis); // DEBUG
        
        // Mettre à jour les liens avec le bon ID
        const dashboardLink = `/dashboard/${projectId}`;
        const reportLink = `/report/${projectId}`;
        
        console.log('Dashboard link:', dashboardLink); // DEBUG
        console.log('Report link:', reportLink); // DEBUG
        
        document.getElementById('dashboard-link').href = dashboardLink;
        document.getElementById('report-link').href = reportLink;
        
        // Vérifier les liens
        console.log('Dashboard href:', document.getElementById('dashboard-link').href);
        console.log('Report href:', document.getElementById('report-link').href);
        
        // Scroll to results
        document.getElementById('results-area').scrollIntoView({ behavior: 'smooth' });
    }, 1000);
}

function resetResults() {
    document.getElementById('results-area').classList.add('d-none');
    document.getElementById('progress-area').classList.add('d-none');
}

/* Le message peut reprendre un nom de fichier ou d'élément du modèle : il s'affiche toujours comme du texte. */
function texteSur(message) {
    const d = document.createElement('div');
    d.textContent = String(message ?? '');
    return d.innerHTML;
}

function showAlert(message, type) {
    const isQuotaOrError = type === 'danger' || (typeof message === 'string' && message.toLowerCase().includes('quota'));
    
    // Supprimer les anciennes alertes flottantes s'il y en a
    document.querySelectorAll('.app-floating-alert').forEach(el => el.remove());

    if (isQuotaOrError) {
        // 1. Affichage au PREMIER PLAN absolu (z-index 2050 > tout modal Bootstrap)
        const alertOverlay = document.createElement('div');
        alertOverlay.className = 'app-floating-alert alert alert-danger alert-dismissible fade show shadow-lg border-2 border-danger';
        alertOverlay.style.cssText = `
            position: fixed;
            top: 24px;
            left: 50%;
            transform: translateX(-50%);
            z-index: 2050;
            width: 92%;
            max-width: 620px;
            background-color: #ffffff;
            color: #1e293b;
            border-radius: 14px;
            box-shadow: 0 20px 45px rgba(15, 23, 42, 0.35);
            padding: 20px 24px;
        `;

        alertOverlay.innerHTML = `
            <div class="d-flex align-items-start">
                <div class="me-3 mt-1">
                    <i class="fas fa-exclamation-triangle fs-3 text-danger"></i>
                </div>
                <div class="flex-grow-1">
                    <h6 class="alert-heading fw-bold text-danger mb-1 fs-6">
                        ${message.toLowerCase().includes('quota') ? 'Quota Limite Atteint' : 'Erreur d\'Import / Validation'}
                    </h6>
                    <p class="mb-3 small text-secondary" style="line-height: 1.5;">${texteSur(message)}</p>
                    <div class="d-flex gap-2 justify-content-end align-items-center pt-2 border-top border-light">
                        <a href="/#tarifs" class="btn btn-sm btn-outline-danger fw-semibold px-3">
                            <i class="fas fa-tags me-1"></i>Consulter les offres & tarifs
                        </a>
                        <button type="button" class="btn btn-sm btn-dark fw-bold px-3" onclick="this.closest('.app-floating-alert').remove()">
                            <i class="fas fa-times me-1"></i>Fermer
                        </button>
                    </div>
                </div>
                <button type="button" class="btn-close ms-2" onclick="this.closest('.app-floating-alert').remove()" aria-label="Fermer"></button>
            </div>
        `;
        document.body.appendChild(alertOverlay);

        // 2. Également injecter l'alerte à l'intérieur du modal d'upload s'il est présent
        const modalBody = document.querySelector('#uploadModal .modal-body');
        if (modalBody) {
            const existingModalAlert = modalBody.querySelector('.modal-quota-alert');
            if (existingModalAlert) existingModalAlert.remove();

            const modalAlert = document.createElement('div');
            modalAlert.className = 'modal-quota-alert alert alert-danger alert-dismissible fade show mb-3';
            modalAlert.innerHTML = `
                <div class="d-flex align-items-center">
                    <i class="fas fa-exclamation-circle fs-4 me-2"></i>
                    <div class="small fw-semibold flex-grow-1">${texteSur(message)}</div>
                    <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                </div>
            `;
            modalBody.insertBefore(modalAlert, modalBody.firstChild);
        }

        // IMPORTANT : NE JAMAIS auto-supprimer l'alerte de quota/danger !
        // L'utilisateur doit pouvoir la lire attentivement et la fermer manuellement.
        return;
    }

    // Alertes classiques (succès / info)
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type} alert-dismissible fade show`;
    alertDiv.innerHTML = `
        ${texteSur(message)}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    const container = document.querySelector('.container-fluid') || document.querySelector('.container') || document.body;
    if (container.firstChild) {
        container.insertBefore(alertDiv, container.firstChild);
    } else {
        container.appendChild(alertDiv);
    }
    
    // Auto remove après 5s pour les alertes de succès uniquement
    setTimeout(() => {
        if (alertDiv && alertDiv.parentNode) {
            alertDiv.parentNode.removeChild(alertDiv);
        }
    }, 5000);
}

function loadAndShowUnitsDialog(projectId) {
    fetch(`/get_units/${projectId}`)
        .then(response => response.json())
        .then(data => {
            if (!data.success) {
                showAlert('Impossible de charger les unités, redirection en cours...', 'warning');
                setTimeout(() => {
                    window.location.href = `/simulation/${projectId}`;
                }, 1500);
                return;
            }
            populateUnitsForm(data.units);
            showUnitsModal();
        })
        .catch(err => {
            console.error('Erreur chargement unités:', err);
            showAlert('Erreur lors du chargement des unités, redirection...', 'warning');
            setTimeout(() => {
                window.location.href = `/simulation/${projectId}`;
            }, 1500);
        });
}

function populateUnitsForm(units) {
    const epanet = units.epanet || {};
    const working = units.working || {};

    const flowEpanet = document.getElementById('unit-flow-epanet');
    const flowUi = document.getElementById('unit-flow-ui');
    const pressureEpanet = document.getElementById('unit-pressure-epanet');
    const pressureUi = document.getElementById('unit-pressure-ui');

    if (flowEpanet) flowEpanet.value = (epanet.flow || 'CMH').toUpperCase();
    if (flowUi) flowUi.value = (working.flow_input || 'l/s').toLowerCase();
    if (pressureEpanet) pressureEpanet.value = (epanet.pressure || 'METERS').toUpperCase();
    if (pressureUi) pressureUi.value = (working.pressure_input || 'm').toLowerCase();
}

function showUnitsModal() {
    const modalEl = document.getElementById('unitsModal');
    if (!modalEl) return;
    const modal = new bootstrap.Modal(modalEl, { backdrop: 'static', keyboard: false });
    modal.show();

    const confirmBtn = document.getElementById('units-confirm-btn');
    const cancelBtn = document.getElementById('units-cancel-btn');

    const handleConfirm = function () {
        confirmBtn.removeEventListener('click', handleConfirm);
        cancelBtn.removeEventListener('click', handleCancel);
        saveUnitsAndRedirect();
    };

    const handleCancel = function () {
        confirmBtn.removeEventListener('click', handleConfirm);
        cancelBtn.removeEventListener('click', handleCancel);
        window.location.href = `/simulation/${pendingProjectId}`;
    };

    confirmBtn.addEventListener('click', handleConfirm);
    cancelBtn.addEventListener('click', handleCancel);
}

function saveUnitsAndRedirect() {
    const flowEpanetVal = document.getElementById('unit-flow-epanet').value;
    const flowUiVal = document.getElementById('unit-flow-ui').value;
    const pressureEpanetVal = document.getElementById('unit-pressure-epanet').value;
    const pressureUiVal = document.getElementById('unit-pressure-ui').value;

    var flowInternalMap = { 'l/s': 'm3/h', 'm3/h': 'm3/h', 'gpm': 'gpm', 'mld': 'mld' };

    var payload = {
        epanet: {
            flow: flowEpanetVal,
            pressure: pressureEpanetVal
        },
        working: {
            flow_input: flowUiVal,
            flow_internal: flowInternalMap[flowUiVal] || flowUiVal,
            pressure_input: pressureUiVal,
            pressure_internal: pressureUiVal
        }
    };

    fetch(`/save_units/${pendingProjectId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                showAlert('Unités sauvegardées avec succès !', 'success');
            } else {
                showAlert('Erreur sauvegarde unités: ' + (data.error || 'inconnue'), 'warning');
            }
            setTimeout(() => {
                window.location.href = `/simulation/${pendingProjectId}`;
            }, 1000);
        })
        .catch(err => {
            console.error('Erreur sauvegarde unités:', err);
            showAlert('Erreur lors de la sauvegarde des unités', 'danger');
            setTimeout(() => {
                window.location.href = `/simulation/${pendingProjectId}`;
            }, 1500);
        });
}
