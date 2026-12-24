/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-23
 * Date de modification : 2026-12-24
 * Objet : Réglage « Modifier le débit » de l'atelier (window.HPDebit, ADR 0011) : portée, choix du nœud
 *         sur le plan, débit ajouté ou retiré, effet calculé par EPANET côté serveur. Le blocage du
 *         lancement passe par hp-atelier.js, l'envoi par getSimulationConfig() (_scripts.html).
 */
(function () {
    'use strict';

    var $ = function (id) { return document.getElementById(id); };
    var bloc = $('blocDebit');
    if (!bloc) { return; }
    var plan = $('planReseau'), jonctions = null;
    var minuterie = null, requete = null, refus = '', dernier = '';

    var portee = function () { return $('debitPortee').value; };
    var noeud = function () { return $('debitNoeud').value.trim(); };
    var debit = function () { return parseFloat($('debitValeur').value); };

    /* Modification à envoyer avec les réglages ; null sans modification. */
    function lire() {
        if (portee() === 'aucun') { return null; }
        return { noeud: portee() === 'noeud' ? noeud() : null, debit_ls: debit() * Number($('debitSens').value) };
    }

    /* Repose une modification enregistrée ({ noeud ou null, debit_ls }) ; null remet « Non ». */
    function poser(modification) {
        var valeur = modification ? Number(modification.debit_ls) : 0;
        $('debitPortee').value = !valeur ? 'aucun' : modification.noeud ? 'noeud' : 'reseau';
        $('debitNoeud').value = (valeur && modification.noeud) || '';
        $('debitSens').value = valeur < 0 ? '-1' : '1';
        $('debitValeur').value = valeur ? Math.abs(valeur) : '';
        [$('debitPortee'), $('debitSens')].forEach(function (champ) { champ.dispatchEvent(new Event('change', { bubbles: true })); });
    }

    /* Première erreur, au format des règles de hp-atelier.js ; null si le réglage est utilisable. */
    function erreur() {
        if (portee() === 'aucun') { return null; }
        if (portee() === 'noeud') {
            if (!noeud()) { return { id: 'debitNoeud', repli: 'blocDebit', message: 'Choisissez un nœud.' }; }
            if (jonctions && !jonctions[noeud()]) { return { id: 'debitNoeud', repli: 'blocDebit', message: '« ' + noeud() + ' » n\'est pas un nœud de consommation du modèle.' }; }
        }
        if (!(debit() > 0)) { return { id: 'debitValeur', repli: 'blocDebit', message: 'Saisissez un débit supérieur à 0.' }; }
        return refus ? { id: 'debitValeur', repli: 'blocDebit', message: refus } : null;
    }

    function afficherErreurs() {
        var e = erreur();
        ['debitNoeud', 'debitValeur'].forEach(function (id) {
            var ici = Boolean(e && e.id === id);
            $(id).classList.toggle('is-invalid', ici);
            $(id).setAttribute('aria-invalid', ici ? 'true' : 'false');
            $(id + 'Erreur').textContent = ici ? e.message : '';
        });
        return e;
    }

    function viser() {
        if (plan) { window.HPCarte.cibler(plan, portee() === 'noeud' ? noeud() : null); }
    }

    function message(texte) {
        $('debitEffet').replaceChildren();
        if (texte) {
            var p = document.createElement('p');
            p.textContent = texte;
            $('debitEffet').append(p);
        }
    }

    // ---------- Effet, calculé par EPANET ----------
    async function calculer(corps) {
        requete = new AbortController();
        var mienne = requete;
        message('Calcul EPANET de l\'effet…');
        try {
            var reponse = await fetch(bloc.dataset.url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: corps, signal: mienne.signal });
            var recu = await reponse.json().catch(function () { return {}; });
            if (mienne !== requete) { return; }
            if (reponse.ok && recu.success) {
                $('debitEffet').replaceChildren(window.HPDebitBilan.tableau(recu));
                return;
            }
            // Refus : modification impossible (retrait supérieur à la consommation), à corriger avant de lancer.
            refus = recu.refus || (reponse.status === 400 ? recu.error : '') || '';
            message(refus ? '' : (recu.error || 'Effet indisponible pour le moment. Le lancement reste possible.'));
        } catch (e) {
            if (mienne !== requete || e.name === 'AbortError') { return; }
            message('Effet indisponible pour le moment. Le lancement reste possible.');
        }
        afficherErreurs();
        window.hpAtelier.rafraichir();
    }

    function actualiser() {
        var actif = portee() !== 'aucun';
        $('debitSaisie').hidden = !actif;
        $('debitChampNoeud').hidden = portee() !== 'noeud';
        if (plan) { plan.classList.toggle('is-choix', portee() === 'noeud'); }
        viser();
        var corps = actif && !window.isSimulationRunning ? JSON.stringify(window.getSimulationConfig()) : '';
        if (corps !== dernier) {
            dernier = corps;
            refus = '';
            window.clearTimeout(minuterie);
            if (requete) { requete.abort(); requete = null; }
            message('');
            if (corps && !erreur()) { minuterie = window.setTimeout(function () { calculer(corps); }, 700); }
        }
        afficherErreurs();
        window.hpAtelier.rafraichir();
    }

    $('configPane').addEventListener('input', actualiser);
    $('configPane').addEventListener('change', actualiser);
    window.addEventListener('pageshow', actualiser);

    // ---------- Choix du nœud sur le plan : la jonction la plus proche du clic ----------
    if (plan) {
        plan.addEventListener('click', function (e) {
            var matrice = plan.getScreenCTM();
            if (portee() !== 'noeud' || !jonctions || !matrice) { return; }
            var p = new DOMPoint(e.clientX, e.clientY).matrixTransform(matrice.inverse());
            var proche = null, distance = Infinity;
            plan.querySelectorAll('circle[data-id]').forEach(function (c) {
                var d = Math.hypot(c.getAttribute('cx') - p.x, c.getAttribute('cy') - p.y);
                if (d < distance && jonctions[c.dataset.id]) { distance = d; proche = c.dataset.id; }
            });
            if (proche && distance * matrice.a <= 40) {
                $('debitNoeud').value = proche;
                actualiser();
            }
        });
    }
    document.addEventListener('hp:plan', viser);
    document.addEventListener('hp:reseau', function (e) {
        var liste = document.createDocumentFragment(), lus = {};
        ((e.detail || {}).nodes || []).forEach(function (n) {
            if (n.type !== 'junction') { return; }
            lus[String(n.id)] = true;
            var o = document.createElement('option');
            o.value = n.id;
            liste.append(o);
        });
        if (Object.keys(lus).length) { jonctions = lus; }
        $('debitNoeuds').replaceChildren(liste);
        actualiser();
    });

    window.HPDebit = { lire: lire, poser: poser, erreur: erreur };
}());
