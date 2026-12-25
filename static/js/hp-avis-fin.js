/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Écran d'attente du calcul : « M'envoyer un email à la fin ». La case n'apparaît que si le site peut envoyer des
 *         emails et qu'un calcul est en cours. Ouverture de l'écran annoncée par hp-atelier.js (« hp:calcul-suivi »).
 */
(function () {
    'use strict';

    var bloc = document.getElementById('voileAvis');
    if (!bloc) { return; }
    var case_ = document.getElementById('avisFin'), etat = document.getElementById('avisFinEtat'), adresse = bloc.dataset.adresse;
    var ESSAIS = 8, PAUSE_MS = 1500, numero = 0;

    function montrer(lu) {
        case_.checked = lu.demande;
        etat.textContent = lu.demande ? 'Il partira à ' + lu.adresse + '. Vous pouvez fermer cette page : le calcul continue.' : '';
        bloc.hidden = false;
    }

    /* L'écran s'ouvre parfois juste avant que le serveur ait lancé le calcul : quelques essais, puis on n'insiste pas. */
    async function proposer(tour, reste) {
        try {
            var reponse = await fetch(adresse), lu = await reponse.json();
            if (tour !== numero || !reponse.ok || !lu.possible) { return; }
            if (lu.en_cours) { montrer(lu); return; }
        } catch (_) { /* coupure passagère : nouvel essai */ }
        if (tour === numero && reste > 1) { window.setTimeout(function () { if (tour === numero) { proposer(tour, reste - 1); } }, PAUSE_MS); }
    }

    document.addEventListener('hp:calcul-suivi', function (e) {
        numero += 1;
        bloc.hidden = true;
        if (e.detail.actif) { proposer(numero, ESSAIS); }
    });

    case_.addEventListener('change', async function () {
        var voulu = case_.checked;
        case_.disabled = true;
        try {
            var reponse = await fetch(adresse, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ voulu: voulu }) });
            var lu = await reponse.json();
            if (!reponse.ok) { throw new Error(lu.error); }
            montrer(lu);
        } catch (erreur) {
            case_.checked = !voulu;
            etat.textContent = erreur.message || 'La demande n\'a pas pu être enregistrée. Réessayez.';
        }
        case_.disabled = false;
        case_.focus();
    });
}());
