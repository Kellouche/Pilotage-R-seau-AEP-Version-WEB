/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Choix du trajet affiché (window.HPChemins), commun à la page de résultats et à la galerie : les cinq points
 *         d'arrivée les plus défavorables, puis, source par source, ses chemins les plus critiques, cinq au plus
 *         (ADR 0023) ; heure au choix. Une source sans chemin critique est montrée mais non sélectionnable. Les mêmes points donnent les indicateurs de la note. Trajets : hp-trajet.js.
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
        // Chaque source avec ses seuls chemins critiques, un par trajet, le plus bas d'abord.
        var parSource = {};
        sources.forEach(function (s) { parSource[s] = T.defavorables(m, COMBIEN, s); });
        o.choix.innerHTML = '<div><label for="' + id('source') + '">Source</label><select class="form-select form-select-sm" id="' + id('source') + '" data-champ="source"></select></div>'
            + '<div><label for="' + id('arrivee') + '">Ses chemins les plus critiques</label><select class="form-select form-select-sm" id="' + id('arrivee') + '" data-champ="arrivee"></select></div>';
        o.instant.innerHTML = '<output for="' + id('heure') + '"></output><input type="range" id="' + id('heure') + '" min="0" max="' + (m.heures.length - 1) + '" step="1" aria-label="Heure affichée">'
            + '<button type="button" class="btn btn-sm btn-outline-secondary">Heure la plus défavorable</button>';
        o.instant.hidden = m.heures.length < 2;
        var arrivee = o.choix.querySelector('[data-champ="arrivee"]'), source = o.choix.querySelector('[data-champ="source"]');
        var curseur = o.instant.querySelector('input'), affichee = o.instant.querySelector('output');

        function pireInstant(cible) {
            var serie = (m.pressions[cible] || []).map(Number), min = Math.min.apply(null, serie);
            return Math.max(0, serie.indexOf(min));
        }
        function remplirListes() {
            source.innerHTML = sources.map(function (s) {
                return '<option value="' + esc(s) + '"' + (parSource[s].length || s === etat.source ? '' : ' disabled') + '>' + esc(P.nomSource(m.noeuds[s])) + (parSource[s].length ? '' : (parSource[s].partiel ? ' · absente des 400 points les plus bas' : ' · aucun chemin critique')) + '</option>';
            }).join('');
            source.value = etat.source;
            var liste = parSource[etat.source] || [], connu = liste.some(function (e) { return e.id === etat.cible; });
            // Point affiché mais non critique (réseau conforme) : il reste écrit dans la liste.
            arrivee.innerHTML = (connu ? [] : m.top.filter(function (e) { return e.id === etat.cible; })).concat(liste).map(function (e) {
                return '<option value="' + esc(e.id) + '">' + esc(e.id) + ' · ' + fr(e.min, fr(e.min, 1) === fr(m.lecture.min, 1) ? 2 : 1) + ' m à ' + heure(m.heures[e.i]) + '</option>';
            }).join('');
            arrivee.value = etat.cible;
            arrivee.disabled = arrivee.options.length < 2;
        }
        function rendre() {
            var t = T.trajet(m, etat.source, etat.cible, etat.i), dispo = T.sources(m, etat.cible, etat.i), quand = heure(m.heures[etat.i]);
            curseur.value = etat.i;
            affichee.textContent = quand;
            curseur.setAttribute('aria-valuetext', quand);
            o.top.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(m.top[b.dataset.rang].id === etat.cible)); });
            remplirListes();
            o.surTrajet(t, etat, t ? '' : 'À ' + quand + ', l\'eau de ' + etat.source + ' n\'arrive pas à ' + etat.cible + (dispo.length ? ' : ce nœud est alimenté par ' + dispo.map(function (s) { return s.id; }).join(', ') + '.' : '.'));
        }
        function choisir(e) {
            etat = { cible: e.id, source: e.source, i: e.i };
            rendre();
        }
        o.top.addEventListener('click', function (ev) {
            var b = ev.target.closest('button');
            if (b) { choisir(m.top[b.dataset.rang]); }
        });
        arrivee.addEventListener('change', function () {
            var e = parSource[etat.source].concat(m.top).filter(function (x) { return x.id === arrivee.value; })[0];
            if (e) { choisir(e); }
        });
        source.addEventListener('change', function () { var e = parSource[source.value][0]; if (e) { choisir(e); } });
        curseur.addEventListener('input', function () { etat.i = Number(curseur.value); rendre(); });
        o.instant.querySelector('button').addEventListener('click', function () { etat.i = pireInstant(etat.cible); rendre(); });

        choisir(o.depart ? { id: o.depart.cible, source: o.depart.source, i: o.depart.i } : m.top[0]);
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

    /* Nom du fichier d'un trajet : chaque chemin et chaque heure ont le leur, sans caractère refusé par Windows. */
    function nomFichier(projet, m, t, extension) {
        return [projet, 'ligne_piezometrique', t.source, t.cible, window.HPLecture.heure(m.heures[t.i])].join('_').replace(/[\\/:*?"<>|\s]+/g, '_') + extension;
    }
    /* Image PNG du trajet affiché, redessinée à taille fixe : la même sur téléphone et sur grand écran.
       o : { m, t, seuils, origine (projet, scénario, date) } ; rend la promesse de l'image. */
    function image(o) {
        var P = window.HPAnalysePiezo, atelier = document.createElement('div'), t = o.t;
        atelier.className = 'visually-hidden';
        atelier.setAttribute('aria-hidden', 'true');
        atelier.innerHTML = '<svg width="1000" height="560"></svg><ul>' + P.legendeHtml(o.m, t, o.seuils) + '</ul>';
        document.body.appendChild(atelier);
        var svg = atelier.firstChild, retirer = function () { atelier.remove(); };
        P.graphe(svg, o.m, t, o.seuils, { largeur: 1000, hauteur: 560, police: 13 });
        var promesse = window.HPGalerieExport.png({
            svg: svg, titre: 'Ligne piézométrique de ' + t.source + ' à ' + t.cible,
            sous: 'À ' + window.HPLecture.heure(o.m.heures[t.i]) + ' · ' + P.fr(t.longueur / 1000, 1) + ' km',
            mentions: [P.phrase(o.m, t, o.seuils).texte,
                'Bilan : ' + P.bilan(t).map(function (c) { return (c.signe ? c.signe + ' ' : '') + P.fr(c.valeur, 1) + ' m ' + c.libelle; }).join(' ') + '.', o.origine],
            legendes: [atelier.lastChild]
        });
        promesse.then(retirer, retirer);
        return promesse;
    }

    window.HPChemins = { preparer: preparer, creer: creer, indicateurs: indicateurs, image: image, nomFichier: nomFichier };
}());
