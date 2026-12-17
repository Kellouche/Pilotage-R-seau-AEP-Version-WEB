/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Poste de pilotage de l'atelier (lecture seule, aucune logique de calcul) :
 *         - sélecteurs segmentés (select[data-hp-segment]) synchronisés avec le champ d'origine ;
 *         - plan du réseau : neutre sans résultat, coloré par les pressions du dernier calcul ;
 *         - carte « Dernier calcul » et lien vers la page de résultats ;
 *         - synthèse de la page de résultats ;
 *         - frise des phases du calcul, pilotée par le pourcentage réel renvoyé par le serveur.
 *         Les résultats arrivent par l'événement « hp:resultats » publié par loadResults()
 *         (simulation_v2/_scripts.html) : un seul téléchargement.
 */
(function () {
    'use strict';

    var poste = document.querySelector('.hp-poste');
    if (!poste || !window.HPCarte) { return; }
    var $ = function (id) { return document.getElementById(id); };
    var fr = window.HPCarte.fr;
    var projetId = poste.dataset.projet;
    var vue = poste.dataset.vue;

    // ---------- Sélecteurs segmentés ----------
    function segmenter(select) {
        var groupe = document.createElement('div');
        groupe.className = 'hp-segment';
        groupe.setAttribute('role', 'radiogroup');
        var etiquette = document.querySelector('label[for="' + select.id + '"]');
        if (etiquette) {
            etiquette.id = etiquette.id || 'etiquette-' + select.id;
            groupe.setAttribute('aria-labelledby', etiquette.id);
        }
        select.insertAdjacentElement('afterend', groupe);

        function construire() {
            groupe.textContent = '';
            // Au-delà de 5 choix, les libellés seraient tronqués : la liste déroulante reste.
            var choix = Array.prototype.filter.call(select.options, function (o) { return o.value; });
            var segmente = choix.length > 0 && choix.length <= 5;
            groupe.hidden = !segmente;
            select.classList.toggle('visually-hidden', segmente);
            select.tabIndex = segmente ? -1 : 0;
            if (segmente) { select.setAttribute('aria-hidden', 'true'); } else { select.removeAttribute('aria-hidden'); }
            if (!segmente) { return; }
            Array.prototype.forEach.call(select.options, function (option) {
                if (!option.value) { return; }
                var bouton = document.createElement('button');
                bouton.type = 'button';
                bouton.setAttribute('role', 'radio');
                bouton.dataset.valeur = option.value;
                bouton.textContent = option.text.replace(/\s*\(.*\)\s*$/, '');
                bouton.title = option.text;
                bouton.addEventListener('click', function () {
                    if (select.value === option.value) { return; }
                    select.value = option.value;
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                    synchroniser();
                });
                groupe.appendChild(bouton);
            });
            groupe.style.setProperty('--hp-segments', Math.max(1, groupe.children.length));
            synchroniser();
        }
        function synchroniser() {
            Array.prototype.forEach.call(groupe.children, function (b) {
                var actif = b.dataset.valeur === select.value;
                b.classList.toggle('is-actif', actif);
                b.setAttribute('aria-checked', actif ? 'true' : 'false');
                b.tabIndex = actif ? 0 : -1;
            });
        }
        groupe.addEventListener('keydown', function (e) {
            var pas = (e.key === 'ArrowRight' || e.key === 'ArrowDown') ? 1 : (e.key === 'ArrowLeft' || e.key === 'ArrowUp') ? -1 : 0;
            if (!pas) { return; }
            e.preventDefault();
            var boutons = Array.prototype.slice.call(groupe.children);
            var i = boutons.indexOf(document.activeElement);
            var cible = boutons[(i + pas + boutons.length) % boutons.length];
            cible.click();
            cible.focus();
        });
        new MutationObserver(construire).observe(select, { childList: true });
        select.addEventListener('change', synchroniser);
        // Valeurs posées par le script (réglages chargés) sans événement « change »
        window.setInterval(synchroniser, 800);
        construire();
    }
    document.querySelectorAll('select[data-hp-segment]').forEach(segmenter);

    // ---------- Données ----------
    var reseau = null, resultats = null;
    var LIBELLES_STATUT = {
        OK: { texte: 'Conforme', etat: 'ok', icone: 'fa-circle-check' },
        ALERTE: { texte: 'Vigilance', etat: 'warn', icone: 'fa-triangle-exclamation' },
        CRITIQUE: { texte: 'Critique', etat: 'crit', icone: 'fa-circle-xmark' }
    };
    var statut = function (code) {
        return LIBELLES_STATUT[String(code || '').toUpperCase()] || { texte: 'Non évalué', etat: 'neutre', icone: 'fa-minus' };
    };

    function dateFr(iso) {
        if (!iso || iso.length < 16) { return ''; }
        return iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) + ' ' + iso.slice(11, 16);
    }

    function modeIndicatif(r) {
        var conf = (r.decision_intelligence || {}).confidence || {};
        return conf.status_data === 'indicatif_uniquement';
    }

    /* Décomptes du serveur (mêmes définitions que l'analyse détaillée) ; repli : extrêmes du plan. */
    function decomptes(r, compte) {
        var s = r.summary || {};
        var choisir = function (v, repli) { return isFinite(parseFloat(v)) ? parseFloat(v) : repli; };
        return {
            sous: choisir(s.nodes_pressure_non_conform_total, compte.souspression),
            sur: choisir(s.nodes_over_pressure, compte.surpression),
            vitesse: choisir(s.links_non_conform, compte.vitesse)
        };
    }

    function legende(liste, mode, s) {
        var items = mode === 'vitesse'
            ? [['ok', 'Vitesse max ' + fr(s.vmin, 1) + ' à ' + fr(s.vmax, 1) + ' m/s'], ['crit', '> ' + fr(s.vmax, 1) + ' m/s'], ['faible', '< ' + fr(s.vmin, 1) + ' m/s'], ['pompe', 'Pompe']]
            : mode === 'pression'
                ? [['ok', 'Conforme'], ['warn', 'Pression max > ' + fr(s.max) + ' m'], ['crit', 'Pression min < ' + fr(s.min) + ' m'], ['reservoir', 'Réservoir, bâche']]
                : [['noeud', 'Nœud'], ['pompe', 'Pompe'], ['reservoir', 'Réservoir, bâche']];
        liste.textContent = '';
        items.forEach(function (it) {
            var li = document.createElement('li');
            var pastille = document.createElement('i');
            pastille.className = 'hp-legende__pastille hp-legende__pastille--' + it[0];
            li.appendChild(pastille);
            li.appendChild(document.createTextNode(it[1]));
            liste.appendChild(li);
        });
        liste.hidden = false;
    }

    function brancherBascule(groupe, rendu) {
        if (!groupe) { return; }
        groupe.addEventListener('click', function (e) {
            var bouton = e.target.closest('button[data-mode]');
            if (!bouton) { return; }
            groupe.querySelectorAll('button').forEach(function (b) {
                var actif = b === bouton;
                b.classList.toggle('is-actif', actif);
                b.setAttribute('aria-pressed', actif ? 'true' : 'false');
            });
            rendu(bouton.dataset.mode);
        });
    }

    // ---------- Vue atelier ----------
    var modeAtelier = 'pression';

    function rendreAtelier() {
        if (!reseau) { return; }
        var modele = window.HPCarte.preparer(reseau, resultats);
        var mode = modele.avecResultats ? modeAtelier : 'neutre';
        var compte = window.HPCarte.dessiner($('planReseau'), modele, { mode: mode, rayon: 5, epaisseur: 2.2, marquer: true });
        $('sceneSous').textContent = modele.avecResultats
            ? (mode === 'vitesse' ? 'vitesses maximales du dernier calcul' : mode === 'pression' ? 'pressions extrêmes du dernier calcul' : 'topologie')
            : 'aucun calcul : lancez une simulation pour colorer le plan';
        legende($('legendePlan'), mode, modele.seuils);
        if (!modele.avecResultats) { return; }

        $('basculePlan').hidden = false;
        var r = resultats, s = r.summary || {}, st = statut(s.overall_status);
        var carte = $('carteDernier');
        carte.dataset.etat = st.etat;
        $('dernierDate').textContent = dateFr((r.project_info || {}).timestamp);
        $('dernierVerdict').textContent = st.texte;
        $('dernierMode').textContent = modeIndicatif(r) ? 'mode indicatif' : 'mode décisionnel';
        $('dernierPression').textContent = fr(s.pressure_min, 1) + ' / ' + fr(s.pressure_max, 1) + ' m';
        var d = decomptes(r, compte);
        $('dernierSurpression').textContent = fr(d.sous) + ' / ' + fr(d.sur);
        $('dernierVitesse').textContent = fr(d.vitesse) + ' / ' + fr(Object.keys((r.simulation || {}).link_velocity_stats || {}).length);
        carte.hidden = false;

        var lien = $('lienResultats');
        lien.classList.remove('is-desactive');
        lien.removeAttribute('aria-disabled');
        lien.removeAttribute('tabindex');
    }
    brancherBascule($('basculePlan'), function (mode) { modeAtelier = mode; rendreAtelier(); });

    // ---------- Vue résultats ----------
    var modeResultats = 'vitesse';

    function tuile(parent, o) {
        var t = document.createElement('div');
        t.className = 'hp-indicateur';
        t.dataset.etat = o.etat;
        t.innerHTML = '<p class="hp-indicateur__libelle"></p><p class="hp-indicateur__valeur"><span></span><small></small></p><p class="hp-indicateur__critere"></p>';
        t.querySelector('.hp-indicateur__libelle').textContent = o.libelle;
        t.querySelector('.hp-indicateur__valeur span').textContent = o.valeur;
        t.querySelector('.hp-indicateur__valeur small').textContent = o.unite || '';
        t.querySelector('.hp-indicateur__critere').textContent = o.critere;
        parent.appendChild(t);
    }

    function puce(id, texte) {
        var p = $(id);
        if (!p || !texte) { return; }
        p.querySelector('span').textContent = texte;
        p.hidden = false;
    }

    function rendrePlanResultats() {
        var modele = window.HPCarte.preparer(reseau, resultats);
        window.HPCarte.dessiner($('planResultats'), modele, { mode: modeResultats, rayon: 3.5, epaisseur: 2.4, marquer: true });
        $('planResultatsSous').textContent = modeResultats === 'vitesse' ? 'vitesses maximales' : 'pressions extrêmes';
        legende($('legendeResultats'), modeResultats, modele.seuils);
    }
    brancherBascule($('basculeResultats'), function (mode) { modeResultats = mode; rendrePlanResultats(); });

    var AGENTS = [['hydraulic', 'Hydraulicien', 'fa-water'], ['pressure', 'Pression', 'fa-gauge'], ['energy', 'Énergie', 'fa-bolt']];
    var HORIZONS = [['immediat_0_24h', 'Immédiat', '0 à 24 h'], ['court_terme_1_7j', 'Court terme', '1 à 7 jours'], ['structurel_plus_7j', 'Structurel', 'au-delà de 7 jours']];

    function rendreResultats() {
        if (!reseau || !resultats) { return; }
        var r = resultats, s = r.summary || {}, sim = r.simulation || {}, st = statut(s.overall_status);
        var modele = window.HPCarte.preparer(reseau, r);
        var compte = window.HPCarte.dessiner(document.createElementNS('http://www.w3.org/2000/svg', 'svg'), modele, {});
        var se = modele.seuils;
        var nbLiens = Object.keys(sim.link_velocity_stats || {}).length;
        var nbNoeuds = s.nodes_total || Object.keys(sim.node_pressure_stats || {}).length;
        var heures = modele.heures;
        var duree = heures.length ? heures[heures.length - 1] - heures[0] : null;
        var params = r.params_used || {};

        puce('puceDate', dateFr((r.project_info || {}).timestamp));
        puce('puceScenario', 'Scénario ' + (params.scenario_name || (r.project_info || {}).scenario || '—') + (duree ? ' · ' + fr(duree) + ' h' : ''));
        if (modeIndicatif(r)) { puce('puceMode', 'Mode indicatif'); }

        var bandeau = $('synBandeau');
        bandeau.dataset.etat = st.etat;
        $('synSceau').className = 'fas ' + st.icone;
        $('synVerdict').textContent = st.texte.toLowerCase();
        var d = decomptes(r, compte);
        var constats = $('synConstats');
        constats.textContent = '';
        [
            ['fa-gauge-high', fr(d.vitesse) + ' conduite' + (d.vitesse > 1 ? 's' : '') + ' sur ' + fr(nbLiens) + ' hors plage de vitesse (' + fr(se.vmin, 1) + ' à ' + fr(se.vmax, 1) + ' m/s)'],
            ['fa-arrow-down-wide-short', d.sous ? fr(d.sous) + ' nœud' + (d.sous > 1 ? 's' : '') + ' en sous-pression (minimum ' + fr(s.pressure_min, 1) + ' m)' : 'Aucun nœud en sous-pression (minimum ' + fr(s.pressure_min, 1) + ' m)'],
            ['fa-arrow-up-wide-short', d.sur ? fr(d.sur) + ' nœud' + (d.sur > 1 ? 's' : '') + ' en surpression (maximum ' + fr(s.pressure_max, 1) + ' m)' : 'Aucun nœud en surpression (maximum ' + fr(s.pressure_max, 1) + ' m)']
        ].forEach(function (c) {
            var li = document.createElement('li');
            li.innerHTML = '<i class="fas ' + c[0] + '" aria-hidden="true"></i>';
            li.appendChild(document.createTextNode(c[1]));
            constats.appendChild(li);
        });

        var conf = (r.decision_intelligence || {}).confidence || {};
        if (isFinite(conf.score)) {
            var manque = Array.isArray(conf.missing_inputs_count) ? conf.missing_inputs_count.length : 0;
            var niveaux = { low: 'Faible', medium: 'Moyen', high: 'Élevé' };
            $('synScore').textContent = fr(conf.score);
            $('synJauge').style.width = Math.max(0, Math.min(100, conf.score)) + '%';
            $('synConfiance').dataset.niveau = conf.level || '';
            $('synNiveau').textContent = (niveaux[conf.level] || 'Niveau non précisé') + (manque ? ' — ' + manque + ' donnée' + (manque > 1 ? 's' : '') + ' terrain manquante' + (manque > 1 ? 's' : '') : '');
            $('synConfiance').hidden = false;
        }

        var zone = $('synIndicateurs');
        zone.textContent = '';
        tuile(zone, { libelle: 'Pression minimale', valeur: fr(s.pressure_min, 1), unite: ' m', critere: 'critère ≥ ' + fr(se.min) + ' m', etat: s.pressure_min < se.min ? 'crit' : 'ok' });
        tuile(zone, { libelle: 'Pression maximale', valeur: fr(s.pressure_max, 1), unite: ' m', critere: 'critère ≤ ' + fr(se.max) + ' m' + (d.sur ? ' · ' + fr(d.sur) + ' nœud' + (d.sur > 1 ? 's' : '') + ' au-delà' : ''), etat: s.pressure_max > se.max ? 'warn' : 'ok' });
        tuile(zone, { libelle: 'Nœuds en sous-pression', valeur: fr(d.sous), unite: ' / ' + fr(nbNoeuds), critere: 'sous ' + fr(se.min) + ' m', etat: d.sous ? 'crit' : 'ok' });
        tuile(zone, { libelle: 'Conduites hors plage de vitesse', valeur: fr(d.vitesse), unite: ' / ' + fr(nbLiens), critere: fr(se.vmin, 1) + ' à ' + fr(se.vmax, 1) + ' m/s', etat: d.vitesse ? 'crit' : 'ok' });

        rendrePlanResultats();

        $('synPire').textContent = modele.pire || '—';
        $('synPireSous').textContent = 'Pression sur ' + (duree ? fr(duree) + ' h' : 'la période simulée') + ' · plage admissible ' + fr(se.min) + ' à ' + fr(se.max) + ' m';
        if (!window.HPCarte.courbe($('courbePire'), modele)) {
            $('synPireSous').textContent = 'Série horaire non disponible pour ce nœud.';
        }

        var agents = $('synAgents');
        agents.textContent = '';
        AGENTS.forEach(function (a) {
            var donnee = (r.agents || {})[a[0]];
            if (!donnee) { return; }
            var sa = statut(donnee.status);
            var li = document.createElement('li');
            li.className = 'hp-agent';
            li.innerHTML = '<span class="hp-agent__icone"><i class="fas ' + a[2] + '" aria-hidden="true"></i></span><span class="hp-agent__texte"><b></b><small></small></span><span class="hp-status hp-status--' + sa.etat + '"><i class="fas ' + sa.icone + '" aria-hidden="true"></i> </span>';
            li.querySelector('b').textContent = a[1];
            li.querySelector('small').textContent = String(donnee.analysis || '').replace(/^\[[^\]]*\]\s*/, '');
            li.querySelector('.hp-status').appendChild(document.createTextNode(sa.texte));
            agents.appendChild(li);
        });

        var parHorizon = (r.decision_intelligence || {}).actions_by_horizon || {};
        var total = 0;
        var actions = $('synActions');
        actions.textContent = '';
        HORIZONS.forEach(function (h) {
            var liste = Array.isArray(parHorizon[h[0]]) ? parHorizon[h[0]] : [];
            if (!liste.length) { return; }
            total += liste.length;
            var col = document.createElement('section');
            col.className = 'hp-horizon';
            col.innerHTML = '<h4 class="hp-horizon__titre"><span></span><small></small><span class="hp-horizon__nombre"></span></h4><ol class="hp-horizon__liste"></ol>';
            col.querySelector('h4 span').textContent = h[1];
            col.querySelector('h4 small').textContent = h[2];
            col.querySelector('.hp-horizon__nombre').textContent = liste.length;
            var ol = col.querySelector('ol');
            liste.forEach(function (a, i) {
                var li = document.createElement('li');
                li.textContent = typeof a === 'string' ? a : (a.action || '');
                if (i >= 3) { li.hidden = true; li.dataset.reste = '1'; }
                ol.appendChild(li);
            });
            if (liste.length > 3) {
                var plus = document.createElement('button');
                plus.type = 'button';
                plus.className = 'btn btn-ghost btn-sm hp-horizon__plus';
                plus.textContent = 'Voir les ' + (liste.length - 3) + ' autres';
                plus.addEventListener('click', function () {
                    ol.querySelectorAll('[data-reste]').forEach(function (li) { li.hidden = false; });
                    plus.remove();
                });
                col.appendChild(plus);
            }
            actions.appendChild(col);
        });
        if (total) {
            $('synActionsSous').textContent = total + ' action' + (total > 1 ? 's' : '') + ' proposée' + (total > 1 ? 's' : '') + ' par les agents, classée' + (total > 1 ? 's' : '') + ' par horizon.';
            $('synActionsBloc').hidden = false;
        }

        $('syntheseAttente').hidden = true;
        $('syntheseContenu').hidden = false;
    }

    // ---------- Carte de contexte du menu ----------
    function contexteMenu() {
        var carte = document.querySelector('.hp-project-chip');
        if (!carte || !resultats) { return; }
        var st = statut((resultats.summary || {}).overall_status);
        var ligne = carte.querySelector('.hp-project-chip__etat') || document.createElement('small');
        ligne.className = 'hp-project-chip__etat';
        ligne.dataset.etat = st.etat;
        ligne.textContent = st.texte + ' · ' + dateFr((resultats.project_info || {}).timestamp);
        carte.appendChild(ligne);
    }

    function rendre() {
        if (vue === 'resultats') { rendreResultats(); } else { rendreAtelier(); }
        contexteMenu();
    }

    document.addEventListener('hp:resultats', function (e) {
        resultats = e.detail || null;
        rendre();
    });

    fetch('/network_data/' + encodeURIComponent(projetId))
        .then(function (rep) { return rep.ok ? rep.json() : null; })
        .then(function (donnees) {
            reseau = donnees && donnees.success !== false ? donnees : { nodes: [], links: [] };
            rendre();
        })
        .catch(function () {
            reseau = { nodes: [], links: [] };
            $('sceneSous').textContent = 'plan indisponible';
        });

    if (vue === 'resultats') {
        // Sans résultat (projet jamais simulé), la page l'indique au lieu de rester en attente.
        fetch('/simulation_status/' + encodeURIComponent(projetId))
            .then(function (rep) { return rep.ok ? rep.json() : {}; })
            .then(function (etat) {
                if (etat.status === 'not_started' || etat.status === 'error') {
                    $('syntheseAttente').textContent = 'Aucun résultat pour ce projet : lancez une simulation depuis l\'atelier.';
                }
            })
            .catch(function () { /* l'attente reste affichée */ });
    }

    // ---------- Frise des phases du calcul (jalons réels du serveur) ----------
    var PHASES = [[0, 'Préparation du réseau'], [35, 'Simulation EPANET'], [55, 'Post-traitement'], [62, 'Rapports et cartes'], [85, 'Finalisation']];
    var frise = $('friseCalcul');
    var barre = $('simProgressBar');
    if (frise && barre) {
        PHASES.forEach(function (p) {
            var li = document.createElement('li');
            li.innerHTML = '<span class="hp-frise__point" aria-hidden="true"></span>';
            li.appendChild(document.createTextNode(p[1]));
            frise.appendChild(li);
        });
        var suivre = function () {
            var indeterminee = barre.classList.contains('progress-bar-animated');
            frise.hidden = indeterminee;
            if (indeterminee) { return; }
            var pct = parseFloat(barre.style.width) || 0;
            Array.prototype.forEach.call(frise.children, function (li, i) {
                var debut = PHASES[i][0];
                var fin = i + 1 < PHASES.length ? PHASES[i + 1][0] : 100;
                li.className = pct >= fin ? 'is-fait' : (pct >= debut ? 'is-cours' : '');
                li.setAttribute('aria-current', li.className === 'is-cours' ? 'step' : 'false');
            });
        };
        new MutationObserver(suivre).observe(barre, { attributes: true, attributeFilter: ['style', 'class'] });
        suivre();
    }
}());
