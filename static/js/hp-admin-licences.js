/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Console d'administration, licences : ouvre la facture proforma quand l'adresse le demande (?open=proforma).
 */
document.addEventListener("DOMContentLoaded", function() {
    var urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('open') === 'proforma') {
        var modalEl = document.getElementById('adminProformaModal');
        if (modalEl) {
            var modal = new bootstrap.Modal(modalEl);
            modal.show();
        }
    }
});
