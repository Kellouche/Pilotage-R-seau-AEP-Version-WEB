/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Console d'administration : devis, factures proforma, rejet d'une commande, changement de formule.
 */
const adresses = document.currentScript.dataset;
// Gestion du cockpit commercial et modale devis / proforma
let previewDebounceTimer = null;

function handleDocTypeChange() {
    const isDevis = document.getElementById('modal_doc_type_devis').checked;
    const docType = isDevis ? 'devis' : 'proforma';
    document.getElementById('form_doc_type').value = docType;

    // Mise à jour de l'apparence des boutons radio
    const labelDevis = document.getElementById('label_doc_type_devis');
    const labelProforma = document.getElementById('label_doc_type_proforma');
    if (isDevis) {
        labelDevis.classList.add('bg-primary', 'text-white');
        labelDevis.classList.remove('text-dark');
        labelProforma.classList.remove('bg-primary', 'text-white');
        labelProforma.classList.add('text-dark');
    } else {
        labelProforma.classList.add('bg-primary', 'text-white');
        labelProforma.classList.remove('text-dark');
        labelDevis.classList.remove('bg-primary', 'text-white');
        labelDevis.classList.add('text-dark');
    }

    updateEmailDraft();
    updateDocPreview();
}

function handleOrgSelection() {
    const select = document.getElementById('modal_org_id');
    const customDiv = document.getElementById('div_custom_org');
    const selectedOption = select.options[select.selectedIndex];

    if (select.value) {
        customDiv.style.display = 'none';
        document.getElementById('modal_org_name').value = selectedOption.getAttribute('data-name') || '';
        const email = selectedOption.getAttribute('data-email');
        if (email) {
            document.getElementById('modal_to_email').value = email;
        }
    } else {
        customDiv.style.display = 'block';
        document.getElementById('modal_org_name').value = '';
    }

    updateEmailDraft();
    updateDocPreview();
}

function updateEmailDraft() {
    const isDevis = document.getElementById('modal_doc_type_devis').checked;
    const docTypeLabel = isDevis ? "Devis Estimatif" : "Facture Proforma";
    const orgName = document.getElementById('modal_org_name').value || "votre organisme";
    const contact = document.getElementById('modal_contact_name').value || "Madame, Monsieur";
    const plan = document.getElementById('modal_target_plan').value === "bet" ? "Bureau d'Études (BET)" : "Entreprise de gestion des eaux et régies communales";
    const duration = document.getElementById('modal_duration_months').value;

    // Subject
    document.getElementById('modal_email_subject').value = `HydroPilot Solutions — ${docTypeLabel} Officiel (${orgName})`;

    // Body
    const bodyText = `Bonjour ${contact},

Veuillez trouver ci-joint votre ${docTypeLabel} officiel pour ${orgName}.

Détails de la proposition d'abonnement :
- Formule retenue : ${plan}
- Durée d'engagement : ${duration} mois
- Validité commerciale : 60 jours

Pour finaliser votre souscription et déverrouiller l'accès complet :
1. Renvoyer le document joint revêtu de votre signature et cachet administratif.
2. Ou déposer votre Bon de Commande correspondant sur votre portail HydroPilot.

Nous restons à votre entière disposition pour tout renseignement technique ou financier complémentaire.

Bien cordialement,
Dr Abdelhakim KELLOUCHE
HydroPilot Solutions — Direction Commerciale
contact@hydropilot.local`;

    document.getElementById('modal_email_body').value = bodyText;
}

// Le nom de l'organisme, le contact et son courriel partent dans le corps d'un formulaire (POST),
// jamais dans l'adresse : elle finirait dans les journaux du serveur et l'historique du navigateur.
function champsDevis() {
    const isDevis = document.getElementById('modal_doc_type_devis').checked;
    return {
        doc_type: isDevis ? 'devis' : 'proforma',
        org_id: document.getElementById('modal_org_id').value,
        custom_org_name: document.getElementById('modal_org_name').value || '',
        contact_name: document.getElementById('modal_contact_name').value || '',
        contact_email: document.getElementById('modal_to_email').value || '',
        target_plan: document.getElementById('modal_target_plan').value,
        duration_months: document.getElementById('modal_duration_months').value,
    };
}

function envoyerDevis(action, cible) {
    const formulaire = document.createElement('form');
    formulaire.method = 'POST';
    formulaire.action = action;
    formulaire.target = cible;
    formulaire.hidden = true;
    Object.entries(champsDevis()).forEach(([nom, valeur]) => {
        const champ = document.createElement('input');
        champ.type = 'hidden';
        champ.name = nom;
        champ.value = valeur;
        formulaire.appendChild(champ);
    });
    document.body.appendChild(formulaire);
    formulaire.submit();
    formulaire.remove();
}

function updateDocPreview() {
    clearTimeout(previewDebounceTimer);
    previewDebounceTimer = setTimeout(() => {
        const frame = document.getElementById('docPreviewFrame');
        const loader = document.getElementById('previewLoader');
        if (loader) loader.classList.remove('d-none');
        frame.onload = function() {
            if (loader) loader.classList.add('d-none');
        };
        envoyerDevis(adresses.apercu, 'docPreviewFrame');
    }, 300);
}

function downloadPdfDirectly() {
    envoyerDevis(adresses.telechargement, '_blank');
}

function openCommercialModal(orgId, orgName, email, initialType) {
    const modal = new bootstrap.Modal(document.getElementById('commercialDocModal'));
    const orgSelect = document.getElementById('modal_org_id');

    if (initialType === 'proforma') {
        document.getElementById('modal_doc_type_proforma').checked = true;
    } else {
        document.getElementById('modal_doc_type_devis').checked = true;
    }

    if (orgId) {
        orgSelect.value = orgId;
        document.getElementById('div_custom_org').style.display = 'none';
        document.getElementById('modal_org_name').value = orgName || '';
        document.getElementById('modal_to_email').value = email || '';
    } else {
        orgSelect.value = '';
        document.getElementById('div_custom_org').style.display = 'block';
        document.getElementById('modal_org_name').value = orgName || '';
        document.getElementById('modal_to_email').value = email || '';
    }

    handleDocTypeChange();
    modal.show();
}

function openRejectModal(orderId, orderRef, entityName) {
    const form = document.getElementById('rejectOrderForm');
    form.action = `/admin/licenses/${orderId}/reject`;
    document.getElementById('rejectModalIntro').innerText = `Rejet du bon de commande ${orderRef} émis pour « ${entityName} ».`;
    const modal = new bootstrap.Modal(document.getElementById('rejectOrderModal'));
    modal.show();
}

function openChangePlanModal(orgId, orgName, currentPlan) {
    const form = document.getElementById('changePlanForm');
    form.action = `/admin/subscribers/${orgId}/change-plan`;
    document.getElementById('changePlanOrgName').value = orgName;
    document.getElementById('changePlanSelect').value = (currentPlan === 'exploitation' || currentPlan === 'bet') ? currentPlan : 'trial';
    const modal = new bootstrap.Modal(document.getElementById('changePlanModal'));
    modal.show();
}

// L'aperçu PDF est coûteux : openCommercialModal() le demande à l'ouverture de la fenêtre, jamais la page seule.

function actualiserDocumentEtCourriel() {
    updateDocPreview();
    updateEmailDraft();
}

HPActions.declarer({
    openCommercialModal, openRejectModal, openChangePlanModal, handleDocTypeChange, handleOrgSelection,
    updateDocPreview, downloadPdfDirectly, actualiserDocumentEtCourriel,
});
