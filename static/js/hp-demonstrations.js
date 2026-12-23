/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-22
 * Date de modification : 2026-12-22
 * Objet : Copie d'un réseau de démonstration dans l'organisation courante
 *         (POST /projets/<id>/copier), avec désactivation du bouton pendant
 *         l'envoi et affichage des erreurs dans #annonces en textContent uniquement.
 */
(function () {
    'use strict';

    function annoncerErreur(message) {
        var zone = document.getElementById('annonces');
        // Atelier : window.alert ouvre sa boîte de message ; ailleurs, message du navigateur.
        if (!zone) { window.alert(message); return; }
        var alerte = document.createElement('div');
        alerte.className = 'alert alert-danger alert-dismissible fade show';
        alerte.setAttribute('role', 'alert');
        alerte.textContent = message;
        var fermer = document.createElement('button');
        fermer.type = 'button';
        fermer.className = 'btn-close';
        fermer.setAttribute('data-bs-dismiss', 'alert');
        fermer.setAttribute('aria-label', 'Fermer');
        alerte.appendChild(fermer);
        zone.appendChild(alerte);
    }

    document.addEventListener('click', function (e) {
        var bouton = e.target.closest('[data-copier]');
        if (!bouton || bouton.disabled) { return; }
        var id = bouton.dataset.copier;
        if (!id) { return; }

        bouton.disabled = true;
        fetch('/projets/' + encodeURIComponent(id) + '/copier', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        })
            .then(function (reponse) {
                return reponse.json().catch(function () { return {}; }).then(function (donnees) {
                    return { ok: reponse.ok, status: reponse.status, donnees: donnees };
                });
            })
            .then(function (resultat) {
                if (!resultat.ok || !resultat.donnees.success || !resultat.donnees.project_id) {
                    throw new Error(resultat.donnees.error || 'Copie impossible.');
                }
                window.location.assign('/simulation/' + encodeURIComponent(resultat.donnees.project_id));
            })
            .catch(function (err) {
                annoncerErreur(err.message || 'Copie impossible.');
                bouton.disabled = false;
            });
    });
}());
