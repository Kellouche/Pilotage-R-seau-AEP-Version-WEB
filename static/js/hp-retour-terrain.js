/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-20
 * Objet : Compte rendu d'intervention du retour terrain (dialogue #retourTerrain de
 *         simulation_v2/_resultats.html). Il ne demande pas des champs au hasard : il confronte
 *         l'action à ce que le calcul prévoit (pression min/max par élément, seuils du projet),
 *         fait trier chaque élément (normal, anomalie, non accessible) avec une valeur facultative,
 *         propose une conclusion d'après ce tri, et compose une note d'intervention modifiable.
 *         Les mesures et les organes s'adaptent à la famille de l'action (pression, purge,
 *         recherche de fuite, pompe, niveau) ; le reste est replié dans les détails.
 *         Envoi à POST /project/<projet>/feedback (journal field_feedback_log.jsonl) ; le
 *         contenu envoyé garde le même schéma.
 *         Remplace les prompt() successifs de recordFeedback (simulation_v2/_scripts.html).
 *         API : window.HPRetourTerrain.ouvrir({ code, horizon, texte, elements, previsions,
 *         seuil, seuilMax }, apresEnregistrement).
 */
(function () {
    'use strict';

    var dialogue = document.getElementById('retourTerrain');
    var poste = document.querySelector('.hp-poste');
    if (!dialogue || !poste) { return; }
    var $ = function (id) { return document.getElementById(id); };
    var formulaire = $('retourForm');
    var courant = null, rappel = null, envoi = false;
    var elements = [], dernierAuto = '', observeModifie = false, efficaciteManuelle = false;

    function erreur(message) {
        $('retourErreur').textContent = message || '';
        $('retourErreur').hidden = !message;
    }

    function fermer() { if (dialogue.open) { dialogue.close(); } }

    function fr(v, n) {
        return isFinite(v) ? Number(v).toLocaleString('fr-FR', { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 }) : '–';
    }
    function nombreFr(v) { return String(v).replace('.', ','); }
    function valeur(id) { return $(id) ? $(id).value.trim() : ''; }
    function coches(id) {
        return Array.prototype.map.call($(id).querySelectorAll('input[type="checkbox"]:checked'), function (i) { return i.value; });
    }
    function choixRadio(nom) {
        var r = formulaire.querySelector('input[name="' + nom + '"]:checked');
        return r ? r.value : '';
    }
    function intervention() { return choixRadio('intervention') || 'realisee'; }
    function etatElement(id) {
        var r = formulaire.querySelector('input[name="triage-' + id + '"]:checked');
        return r ? r.value : '';
    }
    function mesureElement(id) {
        var champ = formulaire.querySelector('input[data-mesure="' + id + '"]');
        return champ ? champ.value.trim() : '';
    }

    /* Famille de l'action, d'après son texte : la plus spécifique d'abord. */
    function familleDe(texte) {
        var t = String(texte || '');
        if (/recherche de fuite|contr[ôo]le fuite|fuite/i.test(t)) { return 'fuite'; }
        if (/stagnation|purge|rin[çc]age/i.test(t)) { return 'purge'; }
        if (/sous-pression|surpression|PRV|vannes?|clapets?|consigne|pression/i.test(t)) { return 'pression'; }
        if (/pompe|pompage|pointe/i.test(t)) { return 'pompe'; }
        if (/b[âa]che|r[ée]servoir|niveau/i.test(t)) { return 'niveau'; }
        return 'pression';
    }

    /* Conseil de relevé adapté à la famille (aucun seuil, aucune valeur inventée). */
    function conseil(famille) {
        return {
            pression: 'Relevez la pression au nœud avant et après la manœuvre, puis l\'état de la PRV (amont, aval, consigne), des clapets et des vannes.',
            purge: 'Notez le débit et la durée de la purge, la pression avant, pendant et après, puis le chlore et la turbidité avant et après.',
            fuite: 'Relevez la pression sur chaque élément concerné, le débit de nuit ou minimum, et l\'état des vannes et clapets du secteur.',
            pompe: 'Relevez la pression à l\'aspiration et au refoulement, le débit, la fréquence et les heures de marche.',
            niveau: 'Relevez le niveau de la bâche ou du réservoir à l\'heure du relevé, ainsi que la pression au nœud.'
        }[famille] || '';
    }

    function rendreBande() {
        var bande = $('retourElementsBande');
        bande.innerHTML = '';
        elements.forEach(function (id) {
            var s = document.createElement('span');
            s.textContent = id;
            bande.appendChild(s);
        });
        bande.hidden = !elements.length;
    }

    /* Rappel des valeurs calculées pour chaque élément, avec les seuils du projet. */
    function rendrePrevisions(previsions, seuil, seuilMax) {
        var ul = $('retourPrevisions');
        ul.innerHTML = '';
        elements.forEach(function (id) {
            var p = (previsions || {})[id];
            if (!p || !isFinite(p.min) || !isFinite(p.max)) { return; }
            var li = document.createElement('li');
            var nom = document.createElement('b');
            nom.textContent = id;
            var val = document.createElement('span');
            val.textContent = fr(p.min, 1) + ' à ' + fr(p.max, 1) + ' m';
            li.appendChild(nom);
            li.appendChild(val);
            ul.appendChild(li);
        });
        if (isFinite(seuil) || isFinite(seuilMax)) {
            var plage = document.createElement('li');
            plage.className = 'hp-retour__prevision-plage';
            plage.textContent = 'Plage admissible : '
                + [isFinite(seuil) ? fr(seuil, 0) : null, isFinite(seuilMax) ? fr(seuilMax, 0) : null]
                    .filter(function (x) { return x !== null; }).join(' – ') + ' m';
            ul.appendChild(plage);
        }
        $('retourPrevisionsBloc').hidden = !ul.children.length;
    }

    /* Une ligne de tri par élément : normal, anomalie, non accessible, et une valeur facultative. */
    function rendreTriage() {
        var zone = $('retourTriage');
        zone.innerHTML = '';
        $('retourTriageVide').hidden = elements.length > 0;
        elements.forEach(function (id) {
            var ligne = document.createElement('div');
            ligne.className = 'hp-retour__triage-ligne';
            var tete = document.createElement('div');
            tete.className = 'hp-retour__triage-tete';
            var nom = document.createElement('b');
            nom.textContent = id;
            tete.appendChild(nom);
            ligne.appendChild(tete);
            var choix = document.createElement('div');
            choix.className = 'hp-retour__triage-choix';
            [['normal', 'Normal'], ['anomalie', 'Anomalie'], ['inaccessible', 'Non accessible']].forEach(function (x) {
                var label = document.createElement('label');
                var radio = document.createElement('input');
                radio.type = 'radio';
                radio.name = 'triage-' + id;
                radio.value = x[0];
                var span = document.createElement('span');
                span.textContent = x[1];
                label.appendChild(radio);
                label.appendChild(span);
                choix.appendChild(label);
            });
            var mesure = document.createElement('input');
            mesure.type = 'number';
            mesure.step = '0.1';
            mesure.inputMode = 'decimal';
            mesure.placeholder = 'm';
            mesure.dataset.mesure = id;
            mesure.setAttribute('aria-label', 'Valeur relevée à ' + id);
            choix.appendChild(mesure);
            ligne.appendChild(choix);
            zone.appendChild(ligne);
        });
    }

    /* Conclusion proposée d'après le tri, tant que l'utilisateur ne l'a pas changée lui-même. */
    function suggererEfficacite() {
        if (efficaciteManuelle) { return; }
        var choix = 'non_renseigne';
        if (intervention() === 'impossible') {
            choix = 'non_renseigne';
        } else {
            var n = { normal: 0, anomalie: 0, inaccessible: 0 };
            elements.forEach(function (id) { var e = etatElement(id); if (e) { n[e] += 1; } });
            var total = n.normal + n.anomalie + n.inaccessible;
            if (total) {
                if (n.anomalie && n.anomalie === total) { choix = 'inefficace'; }
                else if (n.anomalie || n.inaccessible) { choix = 'partiellement_efficace'; }
                else { choix = 'efficace'; }
            }
        }
        var radio = formulaire.querySelector('input[name="efficacite"][value="' + choix + '"]');
        if (radio) { radio.checked = true; }
    }

    function appliquerIntervention() {
        var impossible = intervention() === 'impossible';
        $('retourMotifChamp').hidden = !impossible;
        $('retourTriageBloc').hidden = impossible;
        $('retourMesuresBloc').hidden = impossible;
        suggererEfficacite();
    }

    /* Affiche les mesures secondaires seulement à la demande. */
    function appliquerExtras(visible) {
        dialogue.querySelectorAll('.hp-retour__extra').forEach(function (e) { e.hidden = !visible; });
        $('retourPlusBtn').setAttribute('aria-expanded', String(!!visible));
        $('retourPlusBtn').textContent = visible ? 'Moins de mesures' : 'Plus de mesures';
    }

    /* Affiche les mesures, organes et constats de la famille choisie, et masque les autres. */
    function appliquerFamille() {
        var famille = $('retourFamille').value;
        dialogue.querySelectorAll('.hp-retour__famille').forEach(function (bloc) {
            bloc.hidden = bloc.dataset.famille !== famille;
        });
        dialogue.querySelectorAll('#retourControles label, #retourConstats label').forEach(function (label) {
            var visible = (label.dataset.familles || '').split(/\s+/).indexOf(famille) >= 0;
            label.hidden = !visible;
            if (!visible) { label.querySelector('input').checked = false; }
        });
        var texte = conseil(famille);
        $('retourContexte').textContent = texte;
        $('retourContexte').hidden = !texte;
        majVolume();
    }

    /* Volume purgé = débit (l/s) × durée (min) × 60 / 1000. */
    function majVolume() {
        var sortie = $('retourPurgeVolume');
        if (!sortie) { return; }
        var q = parseFloat(valeur('retourPurgeDebit')), minutes = parseFloat(valeur('retourPurgeDuree'));
        sortie.textContent = isFinite(q) && isFinite(minutes) && q > 0 && minutes > 0
            ? (q * minutes * 60 / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + ' m³'
            : '–';
    }

    /* Note d'intervention composée à partir du tri, des mesures, des organes et des constats. */
    function composer() {
        var parties = [];
        function ajouter(t) { if (t) { parties.push(t); } }
        function m(id) { return valeur(id); }
        function mf(id) { return m(id) ? nombreFr(m(id)) : ''; }
        var statut = intervention();
        if (statut === 'impossible') {
            ajouter('intervention impossible' + (m('retourMotif') ? ' (' + m('retourMotif').toLowerCase() + ')' : ''));
        } else if (statut === 'partielle') {
            ajouter('intervention partielle');
        }
        elements.forEach(function (id) {
            if (statut === 'impossible') { return; }
            var e = etatElement(id), v = mesureElement(id);
            if (!e) { return; }
            var libelle = { normal: 'normal', anomalie: 'anomalie', inaccessible: 'non accessible' }[e];
            ajouter(id + ' : ' + libelle + (v ? ' (' + nombreFr(v) + ' m)' : ''));
        });
        if (statut !== 'impossible') {
            var famille = $('retourFamille').value;
            if (famille === 'pression') {
                var av = mf('retourPressionAvant'), ap = mf('retourPressionApres');
                if (av && ap) { ajouter('pression ' + av + ' m avant, ' + ap + ' m après'); }
                else if (av || ap) { ajouter('pression ' + (av || ap) + ' m'); }
                var prv = [['retourPrvAmont', 'amont'], ['retourPrvAval', 'aval'], ['retourPrvConsigne', 'consigne']]
                    .filter(function (x) { return mf(x[0]); })
                    .map(function (x) { return x[1] + ' ' + mf(x[0]) + ' m'; });
                if (prv.length) { ajouter('PRV ' + prv.join(' / ')); }
                if (mf('retourDebit')) { ajouter('débit ' + mf('retourDebit') + ' l/s'); }
                if (mf('retourVitesse')) { ajouter('vitesse ' + mf('retourVitesse') + ' m/s'); }
                if (mf('retourNiveauBache')) { ajouter('niveau de bâche ' + mf('retourNiveauBache') + ' m'); }
            } else if (famille === 'purge') {
                if (m('retourPurgeDebit') || m('retourPurgeDuree')) {
                    ajouter('purge' + (mf('retourPurgeDebit') ? ' ' + mf('retourPurgeDebit') + ' l/s' : '')
                        + (mf('retourPurgeDuree') ? ' pendant ' + mf('retourPurgeDuree') + ' min' : '')
                        + (m('retourPurgeDebit') && m('retourPurgeDuree') ? ' (' + $('retourPurgeVolume').textContent + ')' : ''));
                }
                var pressions = [['retourPurgePressionAvant', 'avant'], ['retourPurgePressionPendant', 'pendant'], ['retourPurgePressionApres', 'après']]
                    .filter(function (x) { return mf(x[0]); })
                    .map(function (x) { return mf(x[0]) + ' m ' + x[1]; });
                if (pressions.length) { ajouter('pression ' + pressions.join(', ')); }
                var chlore = [];
                if (mf('retourChloreAvant')) { chlore.push(mf('retourChloreAvant') + ' avant'); }
                if (mf('retourChloreApres')) { chlore.push(mf('retourChloreApres') + ' après'); }
                if (chlore.length) { ajouter('chlore ' + chlore.join(', ') + ' mg/l'); }
                var turbidite = [];
                if (mf('retourTurbiditeAvant')) { turbidite.push(mf('retourTurbiditeAvant') + ' avant'); }
                if (mf('retourTurbiditeApres')) { turbidite.push(mf('retourTurbiditeApres') + ' après'); }
                if (turbidite.length) { ajouter('turbidité ' + turbidite.join(', ') + ' NTU'); }
            } else if (famille === 'fuite') {
                if (mf('retourDebitNuit')) { ajouter('débit de nuit ' + mf('retourDebitNuit') + ' l/s'); }
                if (mf('retourDebitMinimum')) { ajouter('débit minimum ' + mf('retourDebitMinimum') + ' l/s'); }
                if (m('retourMethode')) { ajouter('méthode : ' + m('retourMethode').toLowerCase()); }
                if (m('retourVanneSecteur')) { ajouter('vanne de secteur ' + m('retourVanneSecteur').toLowerCase()); }
                if (mf('retourFuiteNiveau')) { ajouter('niveau de bâche ' + mf('retourFuiteNiveau') + ' m'); }
            } else if (famille === 'pompe') {
                var pompe = [['retourPompeAspiration', 'aspiration', 'm'], ['retourPompeRefoulement', 'refoulement', 'm'],
                    ['retourPompeDebit', 'débit', 'l/s'], ['retourPompeFrequence', 'fréquence', 'Hz']];
                var mesures = pompe.filter(function (x) { return mf(x[0]); }).map(function (x) { return x[1] + ' ' + mf(x[0]) + ' ' + x[2]; });
                if (mesures.length) { ajouter('pompe ' + mesures.join(', ')); }
                if (mf('retourPompeHeures')) { ajouter('heures de marche ' + mf('retourPompeHeures') + ' h'); }
            } else if (famille === 'niveau') {
                if (mf('retourNiveau')) { ajouter('niveau ' + mf('retourNiveau') + ' m'); }
                if (mf('retourNiveauPression')) { ajouter('pression au nœud ' + mf('retourNiveauPression') + ' m'); }
            }
        }
        var heure = m('retourHeure'), instrument = m('retourInstrument');
        if (heure || instrument) { parties.push((heure ? 'relevé à ' + heure : 'relevé') + (instrument ? ' (' + instrument.toLowerCase() + ')' : '')); }
        var texte = parties.length ? parties.join(' ; ') + '.' : '';
        var controles = coches('retourControles'), constats = coches('retourConstats');
        if (controles.length) { texte += (texte ? ' ' : '') + 'Organes : ' + controles.join(', ') + '.'; }
        if (constats.length) { texte += (texte ? ' ' : '') + 'Anomalies : ' + constats.join(', ') + '.'; }
        return texte;
    }

    /* Ne jamais écraser une note retouchée à la main : sauf demande explicite (bouton). */
    function rafraichirObserve(force) {
        var zone = $('retourObserve');
        if (force || !observeModifie || zone.value === dernierAuto) {
            var texte = composer();
            zone.value = texte;
            dernierAuto = texte;
            observeModifie = false;
        }
    }

    function ouvrir(action, apresEnregistrement) {
        courant = action || {};
        rappel = apresEnregistrement || null;
        formulaire.reset();
        erreur('');
        dernierAuto = '';
        observeModifie = false;
        efficaciteManuelle = false;
        elements = ((courant.elements || []).map(String)).filter(function (e, i, t) { return e && t.indexOf(e) === i; });
        var code = $('retourCode');
        code.textContent = courant.code || '';
        code.dataset.horizon = courant.horizon || '';
        code.hidden = !courant.code;
        $('retourAction').textContent = courant.texte || '';
        rendreBande();
        rendrePrevisions(courant.previsions || {}, Number(courant.seuil), Number(courant.seuilMax));
        rendreTriage();
        $('retourFamille').value = familleDe(courant.texte);
        appliquerFamille();
        appliquerExtras(false);
        appliquerIntervention();
        try {
            var op = localStorage.getItem('hpRetourOperateur');
            if (op) { $('retourOperateur').value = op; }
        } catch (e) { /* stockage indisponible : champ laissé vide */ }
        var maintenant = new Date();
        $('retourHeure').value = ('0' + maintenant.getHours()).slice(-2) + ':' + ('0' + maintenant.getMinutes()).slice(-2);
        dialogue.showModal();
        $('retourObserve').focus();
    }

    dialogue.querySelectorAll('[data-retour-fermer]').forEach(function (b) { b.addEventListener('click', fermer); });

    formulaire.addEventListener('input', function (e) {
        if (e.target === $('retourObserve')) { observeModifie = true; return; }
        if (e.target.matches('input, select, textarea')) {
            majVolume();
            if (e.target.dataset.mesure) { suggererEfficacite(); }
            rafraichirObserve(false);
        }
    });
    formulaire.addEventListener('change', function (e) {
        if (e.target.name === 'efficacite') { efficaciteManuelle = true; return; }
        if (e.target.name === 'intervention') { appliquerIntervention(); rafraichirObserve(false); return; }
        if (e.target === $('retourFamille')) { appliquerFamille(); rafraichirObserve(false); return; }
        if (/^triage-/.test(e.target.name || '')) { suggererEfficacite(); rafraichirObserve(false); return; }
        if (e.target.matches('input, select, textarea')) { majVolume(); rafraichirObserve(false); }
    });
    $('retourObserve').addEventListener('keydown', function (e) {
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); formulaire.requestSubmit(); }
    });
    $('retourComposer').addEventListener('click', function () { rafraichirObserve(true); });
    $('retourPlusBtn').addEventListener('click', function () { appliquerExtras(this.getAttribute('aria-expanded') !== 'true'); });
    $('retourNonFait').addEventListener('click', function () {
        var r = formulaire.querySelector('input[name="intervention"][value="impossible"]');
        if (r) { r.checked = true; }
        appliquerIntervention();
        rafraichirObserve(true);
        $('retourMotif').focus();
    });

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
                try { localStorage.setItem('hpRetourOperateur', donnees.operator); } catch (e) { /* stockage indisponible */ }
                fermer();
                if (rappel) { rappel(donnees); }
            })
            .catch(function () { erreur('Le serveur ne répond pas : le retour n\'a pas été enregistré.'); })
            .then(function () { envoi = false; $('retourEnregistrer').disabled = false; });
    });

    window.HPRetourTerrain = { ouvrir: ouvrir };
}());
