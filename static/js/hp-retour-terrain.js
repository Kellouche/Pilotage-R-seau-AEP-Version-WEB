/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Formulaire de retour terrain d'une action (dialogue #retourTerrain de
 *         simulation_v2/_resultats.html) : résultat observé (obligatoire), efficacité, opérateur,
 *         notes. Envoi à POST /project/<projet>/feedback (journal field_feedback_log.jsonl).
 *         Remplace les prompt() successifs de recordFeedback (simulation_v2/_scripts.html).
 *         API : window.HPRetourTerrain.ouvrir({ code, horizon, texte }, apresEnregistrement).
 */
(function () {
    'use strict';

    var dialogue = document.getElementById('retourTerrain');
    var poste = document.querySelector('.hp-poste');
    if (!dialogue || !poste) { return; }
    var $ = function (id) { return document.getElementById(id); };
    var formulaire = $('retourForm');
    var courant = null, rappel = null, envoi = false;

    function erreur(message) {
        $('retourErreur').textContent = message || '';
        $('retourErreur').hidden = !message;
    }

    function fermer() { if (dialogue.open) { dialogue.close(); } }

    function ouvrir(action, apresEnregistrement) {
        courant = action || {};
        rappel = apresEnregistrement || null;
        formulaire.reset();
        erreur('');
        var code = $('retourCode');
        code.textContent = courant.code || '';
        code.dataset.horizon = courant.horizon || '';
        code.hidden = !courant.code;
        $('retourAction').textContent = courant.texte || '';
        dialogue.showModal();
        $('retourObserve').focus();
    }

    dialogue.querySelectorAll('[data-retour-fermer]').forEach(function (b) { b.addEventListener('click', fermer); });

    formulaire.addEventListener('submit', function (e) {
        e.preventDefault();
        if (envoi || !courant) { return; }
        var observe = $('retourObserve').value.trim();
        if (!observe) {
            erreur('Décrivez le résultat observé avant d\'enregistrer.');
            $('retourObserve').focus();
            return;
        }
        var donnees = {
            action: courant.texte || '',
            observed_result: observe,
            effectiveness: (new FormData(formulaire)).get('efficacite') || 'non_renseigne',
            operator: $('retourOperateur').value.trim() || 'terrain',
            notes: $('retourNotes').value.trim()
        };
        envoi = true;
        $('retourEnregistrer').disabled = true;
        fetch('/project/' + encodeURIComponent(poste.dataset.projet) + '/feedback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(donnees)
        })
            .then(function (rep) { return rep.json().catch(function () { return {}; }).then(function (corps) { return { ok: rep.ok, corps: corps }; }); })
            .then(function (r) {
                if (!r.ok || !r.corps.success) {
                    erreur('Le retour n\'a pas été enregistré' + (r.corps.error ? ' : ' + r.corps.error : '.'));
                    return;
                }
                fermer();
                if (rappel) { rappel(donnees); }
            })
            .catch(function () { erreur('Le serveur ne répond pas : le retour n\'a pas été enregistré.'); })
            .then(function () { envoi = false; $('retourEnregistrer').disabled = false; });
    });

    window.HPRetourTerrain = { ouvrir: ouvrir };
}());
