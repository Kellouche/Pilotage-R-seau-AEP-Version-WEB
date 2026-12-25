/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Réglages enregistrés de l'atelier : enregistrer tous les paramètres du calcul sous un nom, puis les
 *         recharger tels quels. Une seule table décrit les champs, pour l'écriture comme pour la lecture ;
 *         le serveur accepte exactement ces clés (CLES_REGLAGES, web_core/web_routes_projects.py).
 */
(function () {
    'use strict';

    var $ = function (id) { return document.getElementById(id); };
    // [clé enregistrée, champ de l'écran, nature]. La demande et la modification de débit, faites de plusieurs champs, sont lues par leurs propres modules.
    var CHAMPS = [
        ['duration', 'simDuration', 'liste'],
        ['pressure_min', 'pressureMin', 'nombre'], ['pressure_max', 'pressureMax', 'nombre'], ['pn_bar', 'pressionNominale', 'facultatif'],
        ['velocity_min', 'velocityMin', 'nombre'], ['velocity_max', 'velocityMax', 'nombre'],
        ['max_iterations', 'maxIterations', 'nombre'], ['time_step', 'timeStep', 'liste'],
        ['pump_mode', 'pumpMode', 'liste'],
        ['threshold_pressure', 'thresholdPressure', 'nombre'], ['threshold_energy', 'thresholdEnergy', 'nombre'],
        ['threshold_velocity', 'thresholdVelocity', 'nombre'], ['threshold_non_conformity', 'thresholdNonConformity', 'nombre'],
        ['comparative_scope', 'comparativeScope', 'liste'], ['ignore_curves', 'ignoreCurves', 'case'], ['sources_seules', 'sourcesSeules', 'case'],
        ['ignore_hydraulic_audit', 'ignoreHydraulicAudit', 'case'], ['compact_console', 'compactConsole', 'case'],
        ['skip_pdf_reports', 'skipPdfReports', 'case'], ['skip_pressure_profiles', 'skipPressureProfiles', 'case'],
        ['generer_graphiques_haute_resolution', 'generateHighRes', 'case']
    ];

    function lire() {
        var config = {};
        CHAMPS.forEach(function (c) {
            var champ = $(c[1]);
            if (!champ) { return; }
            if (c[2] === 'case') { config[c[0]] = champ.checked; }
            else if (c[2] === 'nombre') { var n = parseFloat(champ.value); if (isFinite(n)) { config[c[0]] = n; } }
            else { config[c[0]] = champ.value; }
        });
        config.demande = window.HPDemande.lire();   // null : celle du modèle
        if (window.HPDebit) { config.modification_debit = window.HPDebit.lire(); }   // null : aucune modification
        return config;
    }

    /* Pose les valeurs enregistrées ; un réglage absent garde la valeur de l'écran. Retourne les choix qui n'existent plus. */
    function poser(config) {
        var refuses = [];
        CHAMPS.forEach(function (c) {
            var champ = $(c[1]), valeur = config[c[0]];
            if (!champ || valeur === undefined || (valeur === null && c[2] !== 'facultatif')) { return; }
            if (c[2] === 'case') { champ.checked = valeur === true; return; }
            valeur = valeur === null ? '' : String(valeur);
            if (champ.tagName === 'SELECT' && !Array.prototype.some.call(champ.options, function (o) { return o.value === valeur; })) {
                if (valeur) { refuses.push(valeur); }
                return;
            }
            champ.value = valeur;
            if (c[2] === 'liste') { champ.dispatchEvent(new Event('change', { bubbles: true })); }
        });
        if (config.demande !== undefined) { window.HPDemande.poser(config.demande); }
        if (window.HPDebit && config.modification_debit !== undefined) { window.HPDebit.poser(config.modification_debit); }
        document.dispatchEvent(new CustomEvent('hp:reglages'));
        return refuses;
    }

    function appeler(url, options) {
        return fetch(url, options).then(function (r) { return r.json(); }).then(function (retour) {
            if (retour && retour.success === false) { throw new Error(retour.error || 'réponse refusée'); }
            return retour;
        });
    }

    async function enregistrer() {
        var faute = window.HPDebit && window.HPDebit.erreur();
        if (faute) { alert('Réglages non enregistrés. Modification de débit à corriger : ' + faute.message); return; }
        faute = window.HPDemande.erreur();
        if (faute) { alert('Réglages non enregistrés. Profil de demande à corriger : ' + faute.message); return; }
        var saisie = await window.hpAtelier.demanderReglages();
        if (!saisie) { return; }
        try {
            await appeler('/save_scenario/' + encodeURIComponent(projet()), {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(Object.assign({ name: saisie.nom, description: saisie.description || '' }, lire()))
            });
            alert('Réglages « ' + saisie.nom + ' » enregistrés.');
        } catch (erreur) {
            alert('Réglages non enregistrés : ' + erreur.message);
        }
    }

    async function charger() {
        try {
            var liste = await appeler('/list_scenarios/' + encodeURIComponent(projet()));
            if (!liste.length) { alert('Aucun réglage enregistré pour ce projet.'); return; }
            var nom = await window.hpAtelier.choisir({
                titre: 'Charger des réglages',
                aide: 'Les réglages actuels de l\'étape Paramètres seront remplacés.',
                valider: 'Charger',
                options: liste.map(function (x) { return { valeur: x.name, libelle: x.name, detail: x.description || 'Sans description' }; })
            });
            var choisi = nom && liste.filter(function (x) { return x.name === nom; })[0];
            if (!choisi) { return; }
            var config = choisi.config || {}, refuses = poser(config), debit = window.HPDebit;
            window.hpAtelier.rafraichir();
            var suite = debit && debit.erreur() ? ' Modification de débit à corriger : ' + debit.erreur().message
                : debit && config.modification_debit === undefined && debit.lire() ? ' Ils ne disent rien du débit : la modification affichée est conservée.' : '';
            alert((config.pressure_min === undefined
                ? 'Réglages « ' + nom + ' » incomplets : ils datent d\'une version qui n\'enregistrait pas tous les paramètres. Vérifiez-les, puis enregistrez-les de nouveau.'
                : 'Réglages « ' + nom + ' » chargés.' + (refuses.length ? ' Choix qui n\'existent plus, laissés inchangés : ' + refuses.join(', ') + '.' : '')) + suite);
        } catch (erreur) {
            alert('Réglages non chargés : ' + erreur.message);
        }
    }
    function projet() { return document.querySelector('.hp-atelier').dataset.projet; }

    window.HPReglages = { lire: lire, poser: poser, enregistrer: enregistrer, charger: charger };
}());
