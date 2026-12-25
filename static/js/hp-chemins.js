/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Choix du trajet affiché (window.HPChemins), commun à la page de résultats et à la galerie : les cinq points
 *         d'arrivée les plus défavorables, puis la liste de tous les autres chemins critiques, et eux seuls (ADR 0023) ;
 *         source et heure au choix. Une source dont l'eau n'arrive pas au nœud à cette heure est montrée mais non
 *         sélectionnable. Les mêmes points donnent les indicateurs de la note. Trajets : hp-trajet.js.
 */
(function () {
    'use strict';

    var COMBIEN = 5;
    var dernierNumero = 0;

    /* Contexte des trajets d'un calcul ; null si les séries horaires manquent ou ne sont pas en unités métriques. */
    function preparer(d, reseau) {
        if (!d || !d.lecture || !d.heures.length || (d.unitesUs && !d.unitesConverties)) { return null; }
        var m = window.HPTrajet.preparer(reseau, d.r, d.lecture);
        m.top = window.HPTrajet.defavorables(m, COMBIEN);
        return m.top.length ? m : null;
    }

    /* o : { m, top, choix, instant (éléments à remplir), depart (choix à reprendre), surTrajet(trajet ou null, choix, message) } */
    function creer(o) {
        var P = window.HPAnalysePiezo, T = window.HPTrajet, esc = window.HPAnalyse.texte, heure = window.HPLecture.heure;
        var m = o.m, fr = P.fr, numero = dernierNumero += 1, etat = null;
        var id = function (nom) { return 'chemin-' + nom + '-' + numero; };
        var sources = Object.keys(m.noeuds).filter(function (x) { return m.noeuds[x].type !== 'junction'; });

        o.top.innerHTML = m.top.map(function (e, k) {
            var j = window.HPLecture.juger(m.lecture, e.id, e.min, e.min), n = e.voisins.length;
            return '<li><button type="button" data-rang="' + k + '"><span class="hp-chemins__rang">' + (k + 1) + '</span><strong>' + esc(e.id) + '</strong>'
                + '<span class="hp-chemins__pression"><i class="hp-chemins__point" data-etat="' + j + '" role="img" aria-label="' + (j === 'crit' ? 'critique' : j === 'warn' ? 'vigilance' : 'conforme') + '"></i>' + fr(e.min, 1) + ' m</span>'
                + '<small>à ' + heure(m.heures[e.i]) + ', depuis ' + esc(e.source) + (n ? ' · ' + fr(n) + ' voisin' + (n > 1 ? 's' : '') : '') + '</small></button></li>';
        }).join('');
        var restants = {}, groupes = T.critiques(m, m.top), nombre = 0;
        groupes.forEach(function (g) { g.points.forEach(function (e) { restants[e.id] = e; nombre += 1; }); });
        o.choix.innerHTML = '<div><label for="' + id('arrivee') + '">Nœud d\'arrivée critique</label><select class="form-select form-select-sm" id="' + id('arrivee') + '" data-champ="arrivee"' + (nombre ? '' : ' disabled') + '>'
            + '<option value="">' + (nombre > 1 ? 'Choisir parmi ' + fr(nombre) : nombre ? 'Choisir' : 'Aucun autre chemin critique') + '</option>'
            + groupes.map(function (g) {
                return '<optgroup label="' + (g.rang === null ? 'Autres chemins' : 'Même trajet que ' + (g.rang + 1) + ' · ' + esc(m.top[g.rang].id)) + '">' + g.points.map(function (e) {
                    return '<option value="' + esc(e.id) + '">' + esc(e.id) + ' · ' + fr(e.min, fr(e.min, 1) === fr(m.lecture.min, 1) ? 2 : 1) + ' m à ' + heure(m.heures[e.i]) + '</option>';
                }).join('') + '</optgroup>';
            }).join('') + '</select></div>'
            + '<div><label for="' + id('source') + '">Source</label><select class="form-select form-select-sm" id="' + id('source') + '" data-champ="source"></select></div>';
        o.instant.innerHTML = '<output for="' + id('heure') + '"></output><input type="range" id="' + id('heure') + '" min="0" max="' + (m.heures.length - 1) + '" step="1" aria-label="Heure affichée">'
            + '<button type="button" class="btn btn-sm btn-outline-secondary">Heure la plus défavorable</button>';
        o.instant.hidden = m.heures.length < 2;
        var arrivee = o.choix.querySelector('[data-champ="arrivee"]'), source = o.choix.querySelector('[data-champ="source"]');
        var curseur = o.instant.querySelector('input'), affichee = o.instant.querySelector('output');

        function pireInstant(cible) {
            var serie = (m.pressions[cible] || []).map(Number), min = Math.min.apply(null, serie);
            return Math.max(0, serie.indexOf(min));
        }
        function remplirSources(dispo) {
            var arrive = {};
            dispo.forEach(function (s) { arrive[s.id] = true; });
            var option = function (x, exclue) { return '<option value="' + esc(x) + '"' + (exclue ? ' disabled' : '') + '>' + esc(P.nomSource(m.noeuds[x])) + '</option>'; };
            var exclues = sources.filter(function (x) { return !arrive[x]; });
            // La source demandée reste visible même si son eau n'arrive plus à l'heure choisie.
            source.innerHTML = '<option value="">La plus rapide' + (dispo[0] ? ' (' + esc(dispo[0].id) + ')' : '') + '</option>'
                + (dispo.length ? '<optgroup label="Alimentent ce nœud à cette heure">' + dispo.map(function (s) { return option(s.id); }).join('') + '</optgroup>' : '')
                + (exclues.length ? '<optgroup label="N\'y arrivent pas à cette heure">' + exclues.map(function (x) { return option(x, x !== etat.source); }).join('') + '</optgroup>' : '');
            source.value = etat.source || '';
        }
        function rendre() {
            var t = T.trajet(m, etat.source, etat.cible, etat.i), dispo = T.sources(m, etat.cible, etat.i), quand = heure(m.heures[etat.i]);
            arrivee.value = restants[etat.cible] ? etat.cible : '';
            curseur.value = etat.i;
            affichee.textContent = quand;
            curseur.setAttribute('aria-valuetext', quand);
            o.top.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(m.top[b.dataset.rang].id === etat.cible)); });
            remplirSources(dispo);
            o.surTrajet(t, etat, t ? '' : etat.source
                ? 'À ' + quand + ', l\'eau de ' + etat.source + ' n\'arrive pas à ' + etat.cible + (dispo.length ? ' : ce nœud est alimenté par ' + dispo.map(function (s) { return s.id; }).join(', ') + '.' : '.')
                : 'À ' + quand + ', aucune eau n\'arrive à ' + etat.cible + '.');
        }
        function choisir(cible, imposee, i) {
            etat = { cible: cible, source: imposee || null, i: i };
            rendre();
        }
        o.top.addEventListener('click', function (ev) {
            var b = ev.target.closest('button');
            if (b) { choisir(m.top[b.dataset.rang].id, null, m.top[b.dataset.rang].i); }
        });
        arrivee.addEventListener('change', function () {
            var e = restants[arrivee.value] || m.top[0];   // liste remise à vide : retour au premier chemin
            choisir(e.id, null, e.i);
        });
        source.addEventListener('change', function () { etat.source = source.value || null; rendre(); });
        curseur.addEventListener('input', function () { etat.i = Number(curseur.value); rendre(); });
        o.instant.querySelector('button').addEventListener('click', function () { etat.i = pireInstant(etat.cible); rendre(); });

        var depart = o.depart || { cible: m.top[0].id, source: null, i: m.top[0].i };
        choisir(depart.cible, depart.source, depart.i);
        return { etat: function () { return etat; } };
    }

    /* Indicateurs de la note : la pression de chaque point défavorable, jugée comme partout ailleurs, puis les pertes du
       trajet le plus défavorable. Lignes { libelle, valeur, critere, etat, mot }. */
    function indicateurs(m, seuils) {
        var P = window.HPAnalysePiezo, L = window.HPLecture, fr = P.fr;
        var lignes = m.top.map(function (e) {
            var j = L.juger(m.lecture, e.id, e.min, e.min), n = e.voisins.length, limite = j === 'warn' ? seuils.max : seuils.min;
            return {
                libelle: 'Pression · ' + e.id + ' à ' + L.heure(m.heures[e.i]) + ', depuis ' + e.source + (n ? ' (' + fr(n) + ' voisin' + (n > 1 ? 's' : '') + ' sur le même trajet)' : ''),
                valeur: fr(e.min, 1) + ' m', critere: isFinite(limite) ? (j === 'warn' ? '\u2264 ' : '\u2265 ') + P.vc(limite) + ' m' : '—',
                etat: j, mot: j === 'ok' ? 'Conforme' : 'Hors critère'
            };
        });
        var t = window.HPTrajet.trajet(m, null, m.top[0].id, m.top[0].i), plus = P.pertes(t, 1)[0];
        lignes.push({
            libelle: 'Perte de charge dans les conduites · de ' + t.source + ' à ' + t.cible
                + (plus ? ', dont ' + fr(plus.perte, 1) + ' m sur ' + plus.id + (isFinite(plus.diametre) ? ' (DN ' + fr(plus.diametre) + ')' : '') : ''),
            valeur: fr(t.bilan.conduites, 1) + ' m', critere: '—', etat: 'neutre', mot: 'Information'
        });
        return lignes;
    }

    window.HPChemins = { preparer: preparer, creer: creer, indicateurs: indicateurs };
}());
