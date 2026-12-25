/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-25
 * Objet : Poste de pilotage de l'atelier (lecture seule, aucune logique de calcul) :
 *         - sélecteurs segmentés (select[data-hp-segment]) synchronisés avec le champ d'origine ;
 *         - plan du réseau : neutre sans résultat, coloré par les pressions du dernier calcul ;
 *         - outils du plan (hp-plan-outils.js) et infobulles des éléments (hp-infobulle.js) ;
 *         - légende de la topologie, limitée aux ouvrages présents dans le modèle ;
 *         - carte « Dernier calcul » et lien vers la page de résultats ;
 *         - publication du réseau (« hp:reseau ») pour la vue résultats (hp-resultats.js) ;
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

    /* Mêmes décomptes que la page de résultats : jonctions et conduites hors plage sur la durée simulée. */
    function decomptes(r) {
        var d = window.HPResultatsDonnees.deriver(r, reseau, window.HPAnalyse, [['', 'I', '', '']]);
        return {
            min: d.pireA ? d.pireA.min : NaN, max: d.maxP, sous: d.sousA, sur: d.surP, distinct: d.distinct,
            vitesse: d.horsV.length, conduites: d.liens.length
        };
    }

    function legende(liste, mode, s) {
        var items = mode === 'vitesse'
            ? [['ok', 'Vitesse max ' + fr(s.vmin, 1) + ' à ' + fr(s.vmax, 1) + ' m/s'], ['crit', '> ' + fr(s.vmax, 1) + ' m/s'], ['faible', '< ' + fr(s.vmin, 1) + ' m/s'], ['pompe', 'Pompe'], ['vanne', 'Vanne'], ['reservoir', 'Réservoir'], ['bache', 'Bâche']]
            : mode === 'pression'
                ? [['ok', 'Conforme'], ['warn', 'Pression max ' + s.haut], ['crit', 'Pression min ' + s.bas], ['pompe', 'Pompe'], ['vanne', 'Vanne'], ['reservoir', 'Réservoir'], ['bache', 'Bâche']]
                : [['noeud', 'Nœud de jonction'], ['lien', 'Conduite'], ['pompe', 'Pompe'], ['vanne', 'Vanne'], ['reservoir', 'Réservoir'], ['bache', 'Bâche']];
        var presents = {};
        reseau.nodes.concat(reseau.links).forEach(function (e) { presents[{ tank: 'reservoir', reservoir: 'bache', pump: 'pompe', valve: 'vanne' }[e.type]] = true; });
        items = items.filter(function (it) { return ['pompe', 'vanne', 'reservoir', 'bache'].indexOf(it[0]) < 0 || presents[it[0]]; });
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
    var modeAtelier = 'pression', outils = null, bulle = null;

    /* Barre d'outils posée au premier dessin, puis conservée (zoom et position) d'un mode à l'autre. */
    function equiperPlan(modele) {
        if (!window.HPPlanOutils || !window.HPPlans) { return; }
        if (outils) { outils.reprendre(); } else {
            var segments = reseau.links.map(function (l) { return { pipe_id: l.id, length_m: l.length }; });
            var unite = window.HPPlanOutils.unite(reseau.coordinates, reseau.links, segments, reseau.unites_us);
            outils = window.HPPlanOutils.equiper(document.querySelector('.hp-scene'), $('planReseau'), window.HPPlans.cadre(reseau), unite);
        }
        if (window.HPInfobulle) {
            bulle = bulle || window.HPInfobulle.brancher($('vuePlan'), $('planReseau'), $('infobullePlan'));
            bulle.actualiser(reseau, modele);
        }
    }

    function rendreAtelier() {
        if (!reseau) { return; }
        var modele = window.HPCarte.preparer(reseau, resultats);
        var mode = modele.avecResultats ? modeAtelier : 'neutre';
        window.HPCarte.dessiner($('planReseau'), modele, { mode: mode, rayon: 5, epaisseur: 2.2, marquer: true, symboles: true });
        equiperPlan(modele);
        document.dispatchEvent(new CustomEvent('hp:plan'));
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
        var d = decomptes(r);
        // Les abonnés seulement, quand le modèle les distingue des pompes, des vannes et des nœuds de passage.
        $('dernierPressionNom').textContent = d.distinct ? 'Pression min / max des abonnés' : 'Pression min / max';
        $('dernierPression').textContent = fr(d.min, 1) + ' / ' + fr(d.max, 1) + ' m';
        $('dernierSurpressionNom').textContent = d.distinct ? 'Abonnés en sous- / surpression' : 'Nœuds en sous- / surpression';
        $('dernierSurpression').textContent = fr(d.sous) + ' / ' + fr(d.sur);
        $('dernierVitesse').textContent = fr(d.vitesse) + ' / ' + fr(d.conduites);
        carte.hidden = false;

        var lien = $('lienResultats');
        lien.classList.remove('is-desactive');
        lien.removeAttribute('aria-disabled');
        lien.removeAttribute('tabindex');
    }
    brancherBascule($('basculePlan'), function (mode) { modeAtelier = mode; rendreAtelier(); });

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
        if (vue !== 'resultats') { rendreAtelier(); }
        contexteMenu();
    }

    document.addEventListener('hp:resultats', function (e) {
        resultats = e.detail || null;
        rendre();
    });

    /* Le réseau n'est publié qu'une fois tous les scripts en place : reçu plus tôt, il serait perdu pour ceux qui
       l'attendent (hp-resultats.js est chargé après celui-ci) et la page resterait sur « Chargement des résultats… ». */
    var scriptsPrets = document.readyState !== 'loading' ? Promise.resolve()
        : new Promise(function (suite) { document.addEventListener('DOMContentLoaded', suite, { once: true }); });
    var lecture = fetch('/network_data/' + encodeURIComponent(projetId))
        .then(function (rep) { return rep.ok ? rep.json() : null; })
        .catch(function () { return 'indisponible'; });
    Promise.all([lecture, scriptsPrets]).then(function (recu) {
        var donnees = recu[0], panne = donnees === 'indisponible';
        reseau = donnees && !panne && donnees.success !== false ? donnees : { nodes: [], links: [] };
        if (panne) { $('sceneSous').textContent = 'plan indisponible'; } else { rendre(); }
        document.dispatchEvent(new CustomEvent('hp:reseau', { detail: reseau }));
    });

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
