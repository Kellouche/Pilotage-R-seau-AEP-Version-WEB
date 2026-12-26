/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-26
 * Objet : Bibliothèque de lecture des résultats (window.HPAnalyse), utilisée par hp-resultats.js :
 *         histogramme à seuils, courbe horaire à l'échelle de l'élément, enveloppe du réseau
 *         (centiles, médiane, maximum, heure critique ou heure de pointe), cartes et classes de
 *         vitesse dans hp-analyse-cartes.js (chargé après ce fichier),
 *         profil de charge, jauge, comparaison actuel/variante, tableau classé, durée hors plage.
 *         Graphiques SVG en lecture seule : aucune valeur inventée, couleurs = jetons de
 *         tokens.css. Casse des scénarios partagée (HPAnalyse.scenario).
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';

    // Un formateur par nombre de décimales : toLocaleString en recrée un à chaque appel (des secondes sur un grand réseau).
    var formateurs = {};
    function formateur(n) {
        return formateurs[n] || (formateurs[n] = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: n, maximumFractionDigits: n }));
    }
    function fr(v, n) {
        if (v === null || v === undefined || !isFinite(v)) { return '—'; }
        return formateur(n || 0).format(Number(v));
    }
    function nombre(v, defaut) { var x = parseFloat(v); return isFinite(x) ? x : defaut; }
    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }
    function texte(v) {
        return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    /* Valeur courte : entière sans décimale (« 25 »), sinon une décimale (« 0,5 », « 1,5 »). */
    function valeurCourte(v) { return fr(v, !isFinite(v) || !(v % 1) ? 0 : (Math.abs(v * 10 - Math.round(v * 10)) < 1e-9 ? 1 : 2)); }
    function el(nom, attrs, parent) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        if (parent) { parent.appendChild(e); }
        return e;
    }
    /* Dessin ajusté à sa place : il est tracé à la largeur réellement disponible, puis retracé quand elle change. Ses textes gardent
       leur taille au lieu de rétrécir avec lui. « dessiner » trace le graphe dans svg et renvoie son résultat. */
    var LARGEUR_MIN = 160, LARGEUR_MAX = 1000;
    function ajuster(svg, dessiner) {
        var place = function () { var l = Math.round(svg.getBoundingClientRect().width); return l ? Math.max(LARGEUR_MIN, Math.min(LARGEUR_MAX, l)) : 0; };
        svg.hpDessiner = dessiner;
        svg.hpLargeur = place();
        if (!svg.hpSuivi && window.ResizeObserver) {
            svg.hpSuivi = new ResizeObserver(function () {
                var l = place();
                if (!l || l === svg.hpLargeur) { return; }
                var choisie = Array.prototype.findIndex.call(svg.children, function (x) { return x.getAttribute('aria-pressed') === 'true'; });
                svg.hpLargeur = l;
                svg.hpDessiner();
                if (choisie >= 0) { svg.children[choisie].setAttribute('aria-pressed', 'true'); }
            });
            svg.hpSuivi.observe(svg);
        }
        return dessiner();
    }
    function largeur(svg, defaut) { return svg.hpLargeur || defaut; }
    function hauteur(svg, defaut, part, max) { return svg.hpLargeur ? Math.round(Math.max(defaut * 0.9, Math.min(max, svg.hpLargeur * part))) : defaut; }
    function bulle(parent, contenu) { el('title', {}, parent).textContent = contenu; }
    function etiquette(svg, x, y, contenu, ancre, couleur) {
        var t = el('text', { x: x, y: y, 'text-anchor': ancre || 'start', 'font-size': 11, fill: couleur || jeton('--hp-chart-ink-secondary') }, svg);
        t.textContent = contenu;
        return t;
    }
    function couleurs() {
        return {
            ok: jeton('--hp-accent'), sous: jeton('--hp-crit-mark'), sur: jeton('--hp-warn-mark'),
            faible: jeton('--hp-neutral-mark'), grille: jeton('--hp-chart-grid'), encre: jeton('--hp-chart-ink'),
            plage: jeton('--hp-ok-bg'), trait: jeton('--hp-accent'), fond: jeton('--hp-bg-surface')
        };
    }

    /* Durée (h) pendant laquelle la série vérifie le test : chaque instant vaut jusqu'au suivant.
       Une série à un seul instant (régime permanent) n'a pas de durée mesurable : NaN, jamais 0. */
    function dureeHors(serie, heures, test) {
        if (!serie || !heures || serie.length < 2 || heures.length < 2) { return NaN; }
        var total = 0;
        for (var i = 0; i < serie.length - 1 && i < heures.length - 1; i++) {
            if (test(serie[i])) { total += heures[i + 1] - heures[i]; }
        }
        return total;
    }

    // ---------- Histogramme (barres colorées par zone, seuils en pointillés) ----------
    /* Au-delà de CLASSES_MAX barres, les valeurs lointaines (une pression de -61 000 m rendue par EPANET sur un modèle
       faux, par exemple) écrasent tout : elles sont regroupées dans une classe à chaque bout, « < » et « > ». */
    var CLASSES_MAX = 24, CLASSES_SOUS = 5;
    function histogramme(svg, valeurs, pas, bornes, unite, zone) {
        svg.textContent = '';
        var c = couleurs(), W = largeur(svg, 520), H = hauteur(svg, 230, 0.44, 380), g = 34, b = 34, t = 12;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        if (!valeurs.length) { etiquette(svg, W / 2, H / 2, 'Aucune valeur calculée', 'middle'); return; }
        var lo = Math.floor(Math.min.apply(null, valeurs) / pas) * pas;
        var hi = Math.ceil(Math.max.apply(null, valeurs) / pas) * pas;
        if (hi <= lo) { hi = lo + pas; }
        var n = Math.round((hi - lo) / pas), sous = false, sur = false;
        if (n > CLASSES_MAX) {
            var bas = bornes.length ? Math.floor(bornes[0][0] / pas) * pas - CLASSES_SOUS * pas : lo;
            sous = lo < bas - pas;
            if (sous || (bornes.length && lo > bornes[bornes.length - 1][0])) { lo = bas - pas; }   // les seuils restent visibles
            sur = hi > lo + CLASSES_MAX * pas;
            if (sur) { hi = lo + CLASSES_MAX * pas; }
            n = Math.round((hi - lo) / pas);
        }
        var compte = new Array(n).fill(0);
        valeurs.forEach(function (v) { compte[Math.max(0, Math.min(n - 1, Math.floor((v - lo) / pas)))]++; });
        var m = Math.max.apply(null, compte) || 1, bw = (W - g - 8) / n, dec = pas < 1 ? 1 : 0;
        var Y = function (k) { return t + (1 - k / m) * (H - t - b); };
        [0, m / 2, m].forEach(function (k) {
            el('line', { x1: g, x2: W - 8, y1: Y(k), y2: Y(k), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(k) + 4, fr(Math.round(k)), 'end');
        });
        compte.forEach(function (k, i) {
            var x0 = lo + i * pas, x1 = x0 + pas, haut = Math.max(k ? 2 : 0, H - b - Y(k));
            var barre = el('rect', { x: g + i * bw + 1, y: H - b - haut, width: Math.max(1, bw - 2), height: haut, rx: 3, fill: zone(x0, x1, c) }, svg);
            var bout = sous && i === 0 ? '< ' + fr(x1, dec) : (sur && i === n - 1 ? '> ' + fr(x0, dec) : '');
            bulle(barre, (bout || fr(x0, dec) + ' à ' + fr(x1, dec)) + ' ' + unite + ' : ' + k);
            if (bout) { etiquette(svg, g + (i + 0.5) * bw, H - b + 16, bout, 'middle'); } else if (n <= 16 || (i % 2 === 0 && !(sous && i === 2) && !(sur && i === n - 2))) { etiquette(svg, g + i * bw, H - b + 16, fr(x0, dec), 'middle'); }
        });
        bornes.forEach(function (bo) {
            if (bo[0] < lo || bo[0] > hi) { return; }
            var x = g + (bo[0] - lo) / pas * bw;
            el('line', { x1: x, x2: x, y1: t, y2: H - b, stroke: c.encre, 'stroke-dasharray': '4 3' }, svg);
            etiquette(svg, x + 4, t + 10, bo[1], 'start', c.encre);
        });
        etiquette(svg, W - 8, H - 4, unite, 'end');
    }

    // ---------- Courbe horaire d'un élément : échelle ajustée à ses valeurs ----------
    /* Centile par interpolation linéaire entre valeurs voisines (q de 0 à 1). */
    function centile(valeursTriees, q) {
        if (!valeursTriees.length) { return 0; }
        if (valeursTriees.length === 1) { return valeursTriees[0]; }
        var pos = q * (valeursTriees.length - 1), bas = Math.floor(pos), haut = Math.min(bas + 1, valeursTriees.length - 1);
        return valeursTriees[bas] + (valeursTriees[haut] - valeursTriees[bas]) * (pos - bas);
    }
    /* Pas de graduation « rond » (1, 2 ou 5 × 10^k) pour environ quatre intervalles. */
    function pasRond(etendue) {
        var brut = etendue / 4, puissance = Math.pow(10, Math.floor(Math.log10(brut)));
        var r = brut / puissance;
        return (r <= 1 ? 1 : (r <= 2 ? 2 : (r <= 5 ? 5 : 10))) * puissance;
    }
    /* Graduations de temps toutes les 3 h (journée courte) ou 6 h ; heures entières « 9 h ». */
    function graduationsTemps(svg, h0, h1, X, y) {
        var pas = (h1 - h0) <= 36 && X(h0 + 3) - X(h0) >= 34 ? 3 : 6;   // place serrée : une heure sur deux, sans chevauchement
        for (var v = Math.ceil(h0 / pas) * pas; v <= h1 + 1e-9; v += pas) {
            var ancre = Math.abs(v - h0) < 1e-9 ? 'start' : (Math.abs(v - h1) < 1e-9 ? 'end' : 'middle');
            etiquette(svg, X(v), y, fr(v, pas % 1 ? 2 : 0) + ' h', ancre);
        }
    }
    /* L'échelle couvre la série et le seuil concerné (celui qu'elle franchit, sinon le plus proche),
       pour que deux éléments différents donnent deux courbes lisibles. Renvoie le minimum et le
       maximum de la série et leurs indices, pour le résumé affiché sous la courbe. */
    /* Régime permanent : un seul instant simulé (modèle sans variation horaire). Une valeur,
       les seuils concernés, aucune durée à lire. */
    function permanent(svg, valeur, lo, hi, unite) {
        var c = couleurs(), W = largeur(svg, 600), H = 200, g = 44, d = 12, t = 14, b = 28;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var vals = [valeur];
        if (isFinite(lo)) { vals.push(lo); }
        if (isFinite(hi)) { vals.push(hi); }
        var bas = Math.min.apply(null, vals), haut = Math.max.apply(null, vals);
        var marge = Math.max((haut - bas) * 0.1, 0.5);
        bas -= marge; haut += marge;
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas || 1)) * (H - t - b); };
        [[lo, 'min'], [hi, 'max']].forEach(function (s) {
            if (!isFinite(s[0])) { return; }
            el('line', { x1: g, x2: W - d, y1: Y(s[0]), y2: Y(s[0]), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            etiquette(svg, W - d - 4, Y(s[0]) - 5, 'seuil ' + s[1] + ' ' + fr(s[0], s[0] < 10 ? 1 : 0) + ' ' + unite, 'end', c.encre);
        });
        etiquette(svg, g - 6, Y(valeur) + 4, fr(valeur, 1), 'end');
        el('line', { x1: g, x2: W - d, y1: Y(valeur), y2: Y(valeur), stroke: c.trait, 'stroke-width': 2 }, svg);
        el('circle', { cx: (g + W - d) / 2, cy: Y(valeur), r: 6, fill: c.trait }, svg);
        etiquette(svg, g, H - 8, 'Régime permanent : un seul instant simulé, aucune durée à lire', 'start');
        return { min: valeur, max: valeur, heureMin: NaN, heureMax: NaN, permanent: true };
    }
    function courbe(svg, serie, heures, lo, hi, unite, options) {
        options = options || {};
        svg.textContent = '';
        var c = couleurs(), W = largeur(svg, 600), H = Math.max(hauteur(svg, 200, 0.34, 340), nombre(options.hauteur, 0)), g = 44, d = 12, t = options.titre ? 34 : 10, b = 24;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        if (options.titre) { etiquette(svg, g, 17, options.titre, 'start', c.encre).setAttribute('font-weight', '600'); }
        if (!serie || !serie.length || !heures || !heures.length) { etiquette(svg, W / 2, H / 2, 'Série horaire indisponible', 'middle'); return null; }
        var n = Math.min(serie.length, heures.length), vals = serie.slice(0, n);
        if (n < 2) { return permanent(svg, vals[0], lo, hi, unite); }
        var vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals);
        var seuils = [];
        if (vmin < lo) { seuils.push(lo); }
        if (vmax > hi) { seuils.push(hi); }
        var bas = Math.min.apply(null, seuils.concat([vmin])), haut = Math.max.apply(null, seuils.concat([vmax]));
        var etendue = Math.max(haut - bas, 1e-6), marge = etendue * 0.08;
        bas -= marge; haut += marge;
        var pas = pasRond(haut - bas), dec = pas >= 1 ? 0 : (pas >= 0.1 ? 1 : 2);
        var h0 = heures[0], h1 = heures[n - 1];
        var X = function (i) { return g + (heures[i] - h0) / (h1 - h0 || 1) * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas || 1)) * (H - t - b); };
        var yHaut = Math.max(t, Y(hi)), yBas = Math.min(H - b, Y(lo));
        if (yBas > yHaut) { el('rect', { x: g, y: yHaut, width: W - g - d, height: yBas - yHaut, fill: c.plage }, svg); }
        for (var v0 = Math.ceil(bas / pas) * pas; v0 <= haut; v0 += pas) {
            el('line', { x1: g, x2: W - d, y1: Y(v0), y2: Y(v0), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(v0) + 4, fr(Math.abs(v0) < pas / 1e6 ? 0 : v0, dec), 'end');
        }
        var nomsSeuils = { min: options.libelleSeuilMin || 'seuil min', max: options.libelleSeuilMax || 'seuil max' };
        [[lo, 'min'], [hi, 'max']].forEach(function (s) {
            if (!isFinite(s[0]) || s[0] < bas || s[0] > haut) { return; }
            el('line', { x1: g, x2: W - d, y1: Y(s[0]), y2: Y(s[0]), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            var lib = etiquette(svg, W - d - 4, Y(s[0]) - 5, nomsSeuils[s[1]] + ' ' + valeurCourte(s[0]) + ' ' + unite, 'end', c.encre);
            var bo = lib.getBBox();
            svg.insertBefore(el('rect', { x: bo.x - 3, y: bo.y - 1, width: bo.width + 6, height: bo.height + 2, rx: 3, fill: c.fond, opacity: 0.9 }), lib);
        });
        var horsCadre = [];
        if (isFinite(lo) && vmin >= lo) { horsCadre.push(nomsSeuils.min + ' ' + valeurCourte(lo) + ' ' + unite); }
        if (isFinite(hi) && vmax <= hi) { horsCadre.push(nomsSeuils.max + ' ' + valeurCourte(hi) + ' ' + unite); }
        if (horsCadre.length) {
            // À gauche, à la hauteur la plus éloignée de la courbe et des lignes de seuil.
            var genes = vals.slice(0, Math.max(2, Math.ceil(n * 0.45))).map(Y).concat([lo, hi].filter(function (x) { return x >= bas && x <= haut; }).map(Y));
            var libre = function (y) { return Math.min.apply(null, genes.map(function (z) { return Math.abs(z - (y - 4)); })); };
            var yHors = [H - b - 6, t + 14, (t + H - b) / 2, t + 34, H - b - 26].reduce(function (m, y) { return libre(y) > libre(m) + 4 ? y : m; });
            var texteHors = etiquette(svg, g + 4, yHors, horsCadre.join(' · ') + ', hors cadre', 'start', c.encre);
            var boHors = texteHors.getBBox();
            svg.insertBefore(el('rect', { x: boHors.x - 2, y: boHors.y - 1, width: boHors.width + 4, height: boHors.height + 2, rx: 2, fill: c.fond, opacity: 0.9 }), texteHors);
        }
        graduationsTemps(svg, h0, h1, function (h) { return g + (h - h0) / (h1 - h0 || 1) * (W - g - d); }, H - 6);
        var trace = '';
        for (var i = 0; i < n; i++) { trace += (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(vals[i]).toFixed(1); }
        el('path', { d: trace, fill: 'none', stroke: c.trait, 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg);
        var iMin = vals.indexOf(vmin), iMax = vals.indexOf(vmax);
        [iMin, iMax].forEach(function (j) {
            el('circle', { cx: X(j), cy: Y(vals[j]), r: 7.5, fill: 'none', stroke: c.encre, 'stroke-width': 1.2 }, svg);
        });
        for (var j = 0; j < n; j++) {
            var v = vals[j], hors = v > hi || v < lo;
            var critique = options.critiqueAuDessus ? (v > hi) : (v < lo);
            var point = el('circle', { cx: X(j), cy: Y(v), r: hors ? 4 : 7, fill: hors ? (critique ? c.sous : c.sur) : 'transparent' }, svg);
            if (hors) { point.setAttribute('stroke', c.fond); point.setAttribute('stroke-width', 1.5); }
            bulle(point, fr(heures[j], 2) + ' h · ' + fr(v, 2) + ' ' + unite);
        }
        return { min: vmin, max: vmax, heureMin: heures[iMin], heureMax: heures[iMax] };
    }

    // ---------- Enveloppe horaire : minimum, médiane et maximum de toutes les séries à chaque instant ----------
    /* Enveloppe d'un régime permanent : distribution des valeurs à l'unique instant simulé. */
    function permanentEnveloppe(svg, series, lo, hi, unite) {
        var c = couleurs(), W = 720, H = 230, g = 44, d = 64, t = 26, b = 40;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var v = series.map(function (sr) { return Number(sr[0]); }).filter(isFinite).sort(function (a, b) { return a - b; });
        if (!v.length) { etiquette(svg, W / 2, H / 2, 'Séries horaires indisponibles', 'middle'); return null; }
        var med = v.length % 2 ? v[(v.length - 1) >> 1] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2;
        // Seuils absents (NaN) : ni plage ni ligne de seuil, jamais de valeur de repli.
        var bornes = [lo, hi].filter(isFinite).concat([v[0], v[v.length - 1]]);
        var bas = Math.min.apply(null, bornes), haut = Math.max.apply(null, bornes);
        var marge = (haut - bas) * 0.06 || 1; bas -= marge; haut += marge;
        var Y = function (x) { return t + (1 - (x - bas) / (haut - bas || 1)) * (H - t - b); };
        if (isFinite(lo) && isFinite(hi)) { el('rect', { x: g, y: Y(hi), width: W - g - d, height: Math.max(0, Y(lo) - Y(hi)), fill: c.plage }, svg); }
        [[lo, 'min'], [hi, 'max']].forEach(function (s) {
            if (!isFinite(s[0])) { return; }
            el('line', { x1: g, x2: W - d, y1: Y(s[0]), y2: Y(s[0]), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            etiquette(svg, W - d + 6, Y(s[0]) + 4, 'seuil ' + s[1] + ' ' + valeurCourte(s[0]) + ' ' + unite, 'start', c.encre);
        });
        [['max', v[v.length - 1], c.trait], ['médiane', med, c.trait], ['min', v[0], c.sous]].forEach(function (x) {
            el('line', { x1: g, x2: W - d, y1: Y(x[1]), y2: Y(x[1]), stroke: x[2], 'stroke-width': x[0] === 'médiane' ? 2.4 : 1.4 }, svg);
            etiquette(svg, W - d + 6, Y(x[1]) + 4, x[0], 'start', x[2]);
        });
        var hors = v.filter(function (x) { return x < lo || x > hi; }).length;
        etiquette(svg, g, H - 10, 'Régime permanent : un seul instant simulé · ' + fr(v.length) + ' éléments · ' + fr(hors) + ' hors plage', 'start');
        return { permanent: true, heureCritique: NaN, horsCritique: hors, total: v.length, minCritique: v[0], medianeCritique: med, maxCritique: v[v.length - 1] };
    }
    /* options.pointe : heure de pointe de la demande (lue dans le .inp) annotée à la place de
       l'heure la plus hors plage ; options.hauteur : hauteur du repère (230 au moins), pour qu'une
       courbe affichée en grand occupe sa zone (courbe et profil acceptent la même option). */
    /* Statistiques du réseau à chaque instant : ce que trace l'enveloppe, et ce qu'exporte la galerie. */
    function pointsEnveloppe(series, heures, lo, hi) {
        series = series.filter(function (sr) { return sr && sr.length >= heures.length; });
        return series.length ? heures.map(function (h, i) {
            var v = series.map(function (sr) { return Number(sr[i]); }).filter(isFinite).sort(function (x, y) { return x - y; });
            var m = v.length >> 1, med = v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
            return { h: h, min: v[0], p10: centile(v, 0.10), med: med, p90: centile(v, 0.90), max: v[v.length - 1], hors: v.filter(function (x) { return x < lo || x > hi; }).length, total: v.length };
        }) : [];
    }
    function enveloppe(svg, series, heures, lo, hi, unite, options) {
        options = options || {};
        svg.textContent = '';
        var c = couleurs(), W = 720, H = Math.max(230, nombre(options.hauteur, 230)), g = 44, d = 64, t = 26, b = 24;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var n = heures.length;
        series = series.filter(function (sr) { return sr && sr.length >= n; });
        if (!n || !series.length) { etiquette(svg, W / 2, H / 2, 'Séries horaires indisponibles', 'middle'); return null; }
        if (n === 1) { return permanentEnveloppe(svg, series, lo, hi, unite); }
        var pts = pointsEnveloppe(series, heures, lo, hi);
        var bornes = [lo, hi].filter(isFinite).concat(pts.map(function (p) { return p.min; }), pts.map(function (p) { return p.max; }));
        var bas = Math.min.apply(null, bornes), haut = Math.max.apply(null, bornes);
        var marge = (haut - bas) * 0.06; bas -= marge; haut += marge;
        var pas = pasRond(haut - bas), dec = pas >= 1 ? 0 : 1, h0 = heures[0], h1 = heures[n - 1];
        var X = function (h) { return g + (h - h0) / (h1 - h0 || 1) * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas || 1)) * (H - t - b); };
        var yHaut = Math.max(t, Y(hi)), yBas = Math.min(H - b, Y(lo));
        if (yBas > yHaut) { el('rect', { x: g, y: yHaut, width: W - g - d, height: yBas - yHaut, fill: c.plage }, svg); }
        for (var v0 = Math.ceil(bas / pas) * pas; v0 <= haut; v0 += pas) {
            el('line', { x1: g, x2: W - d, y1: Y(v0), y2: Y(v0), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(v0) + 4, fr(Math.abs(v0) < pas / 1e6 ? 0 : v0, dec), 'end');
        }
        [lo, hi].forEach(function (s0) {
            if (!isFinite(s0) || s0 < bas || s0 > haut) { return; }
            el('line', { x1: g, x2: W - d, y1: Y(s0), y2: Y(s0), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            var lib = etiquette(svg, g + 6, Y(s0) - 5, 'seuil ' + valeurCourte(s0) + ' ' + unite, 'start', c.encre), bo = lib.getBBox();
            svg.insertBefore(el('rect', { x: bo.x - 3, y: bo.y - 1, width: bo.width + 6, height: bo.height + 2, rx: 3, fill: c.fond, opacity: 0.9 }), lib);
        });
        graduationsTemps(svg, h0, h1, X, H - 6);
        var ligne = function (cle) { return pts.map(function (p, i) { return (i ? 'L' : 'M') + X(p.h).toFixed(1) + ' ' + Y(p[cle]).toFixed(1); }).join(''); };
        var bande = function (a, b) { return pts.map(function (p, i) { return (i ? 'L' : 'M') + X(p.h).toFixed(1) + ' ' + Y(p[b]).toFixed(1); }).join('') + pts.slice().reverse().map(function (p) { return 'L' + X(p.h).toFixed(1) + ' ' + Y(p[a]).toFixed(1); }).join('') + 'Z'; };
        el('path', { d: bande('min', 'max'), fill: c.trait, 'fill-opacity': 0.10, stroke: 'none' }, svg);
        el('path', { d: bande('p10', 'p90'), fill: c.trait, 'fill-opacity': 0.24, stroke: 'none' }, svg);
        el('path', { d: ligne('max'), fill: 'none', stroke: c.trait, 'stroke-width': 1.2 }, svg);
        el('path', { d: ligne('p90'), fill: 'none', stroke: c.trait, 'stroke-width': 1, 'stroke-dasharray': '4 3' }, svg);
        el('path', { d: ligne('med'), fill: 'none', stroke: c.trait, 'stroke-width': 2.4, 'stroke-linejoin': 'round' }, svg);
        el('path', { d: ligne('p10'), fill: 'none', stroke: c.sous, 'stroke-width': 1, 'stroke-dasharray': '4 3' }, svg);
        el('path', { d: ligne('min'), fill: 'none', stroke: c.sous, 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg);
        var crit = pts.reduce(function (a, p) { return p.hors > a.hors || (p.hors === a.hors && p.min < a.min) ? p : a; }, pts[0]);
        var pointe = nombre(options.pointe, NaN), avecPointe = isFinite(pointe) && pointe >= h0 && pointe <= h1;
        var hRepere = avecPointe ? pointe : crit.h;
        el('line', { x1: X(hRepere), x2: X(hRepere), y1: t - 4, y2: H - b, stroke: c.encre, 'stroke-width': 1 }, svg);
        etiquette(svg, X(hRepere), t - 10, avecPointe
            ? 'heure de pointe (débit total maximal) : ' + fr(pointe, pointe % 1 ? 2 : 0) + ' h'
            : fr(crit.h, crit.h % 1 ? 2 : 0) + ' h : ' + fr(crit.hors) + ' hors plage', X(hRepere) > W / 2 ? 'end' : 'start', c.encre);
        var dernier = pts[n - 1];
        var etiquettes = [['max', dernier.max], ['90e', dernier.p90], ['médiane', dernier.med], ['10e', dernier.p10], ['min', dernier.min]]
            .map(function (x) { return { texte: x[0], y: Y(x[1]), couleur: (x[0] === 'min' || x[0] === '10e') ? c.sous : c.trait }; })
            .sort(function (a, b) { return a.y - b.y; });
        for (var j = 1; j < etiquettes.length; j++) {
            if (etiquettes[j].y - etiquettes[j - 1].y < 11) { etiquettes[j].y = etiquettes[j - 1].y + 11; }
        }
        etiquettes.forEach(function (e) { etiquette(svg, W - d + 6, e.y + 4, e.texte, 'start', e.couleur); });
        var larg = (W - g - d) / (n - 1 || 1);
        pts.forEach(function (p) {
            var zone = el('rect', { x: X(p.h) - larg / 2, y: t, width: larg, height: H - t - b, fill: 'transparent' }, svg);
            bulle(zone, fr(p.h, 2) + ' h · min ' + fr(p.min, 1) + ' · 10e ' + fr(p.p10, 1) + ' · médiane ' + fr(p.med, 1) + ' · 90e ' + fr(p.p90, 1) + ' · max ' + fr(p.max, 1) + ' ' + unite + ' · ' + fr(p.hors) + ' / ' + fr(p.total) + ' hors plage');
        });
        return { heureCritique: crit.h, horsCritique: crit.hors, total: crit.total, minCritique: crit.min, medianeCritique: crit.med };
    }

    // ---------- Profil de charge : perte cumulée le long d'un chemin, goulot en rouge ----------
    function profilCharge(svg, segments, goulot) {
        svg.textContent = '';
        var c = couleurs(), W = 600, H = 200, g = 40, d = 12, t = 22, b = 24;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        if (!segments || !segments.length) { etiquette(svg, W / 2, H / 2, 'Tronçons indisponibles', 'middle'); return; }
        var pts = [[0, 0]], x = 0, y = 0;
        segments.forEach(function (sg) { x += nombre(sg.length_m, 0); y += nombre(sg.head_loss_m, 0); pts.push([x, y, sg]); });
        var ymax = Math.max(1, y) * 1.1;
        var X = function (v) { return g + v / (x || 1) * (W - g - d); };
        var Y = function (v) { return t + v / ymax * (H - t - b); };
        [0, ymax / 2, ymax].forEach(function (v) {
            el('line', { x1: g, x2: W - d, y1: Y(v), y2: Y(v), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(v) + 4, fr(v), 'end');
        });
        etiquette(svg, g, 12, 'perte de charge cumulée (m), vers le bas');
        etiquette(svg, g, H - 6, '0 km');
        etiquette(svg, W - d, H - 6, fr(x / 1000, 2) + ' km', 'end');
        for (var i = 1; i < pts.length; i++) {
            var sg = pts[i][2], estGoulot = sg.pipe_id === goulot;
            var trait = el('line', { x1: X(pts[i - 1][0]), y1: Y(pts[i - 1][1]), x2: X(pts[i][0]), y2: Y(pts[i][1]),
                stroke: estGoulot ? c.sous : c.trait, 'stroke-width': estGoulot ? 4 : 2.2, 'stroke-linecap': 'round' }, svg);
            bulle(trait, sg.pipe_id + ' · DN' + fr(sg.diameter_mm) + ' · ' + fr(sg.length_m) + ' m · ' + fr(sg.head_loss_m, 2) + ' m perdus (' + fr(sg.head_loss_per_km, 1) + ' m/km)');
        }
    }

    // ---------- Barres horizontales : conduites qui perdent le plus de charge, sélection au clic ou au clavier ----------
    function barres(svg, lignes, unite, choisir) {
        var c = couleurs(), W = largeur(svg, 360), H = 30, g = 84, fin = W - 72;
        var m = Math.max.apply(null, lignes.map(function (l) { return l.perte; }).concat([0])) || 1;
        function selectionner(groupe) {
            Array.prototype.forEach.call(svg.children, function (x) { x.setAttribute('aria-pressed', x === groupe ? 'true' : 'false'); });
        }
        svg.textContent = '';
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + Math.max(H, lignes.length * H));
        svg.setAttribute('role', 'group');
        lignes.forEach(function (l, i) {
            var y = i * H, w = Math.max(2, l.perte / m * (fin - g - 48));
            var description = [l.id + ' : ' + fr(l.perte, 2) + ' ' + unite + ' perdus', l.detail, l.description].filter(Boolean).join(', ');
            var ligne = el('g', { class: 'hp-res-barre', role: 'button', tabindex: 0, 'aria-pressed': 'false', 'aria-label': description + '. Montrer sur le plan' }, svg);
            bulle(ligne, description);
            el('rect', { class: 'hp-res-barre__fond', x: 1, y: y + 1, width: W - 2, height: H - 2, rx: 4 }, ligne);
            etiquette(ligne, g - 6, y + 19, l.id.length > 12 ? l.id.slice(0, 11) + '…' : l.id, 'end', c.encre);
            el('rect', { x: g, y: y + 9, width: w, height: 12, rx: 3, fill: l.forte ? c.sous : c.trait }, ligne);
            etiquette(ligne, g + w + 6, y + 19, fr(l.perte, 1) + ' ' + unite, 'start', c.encre);
            if (l.detail) { etiquette(ligne, W - 6, y + 19, l.detail, 'end'); }
            var activer = function () { selectionner(ligne); choisir(l); };
            ligne.addEventListener('click', activer);
            ligne.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); activer(); } });
        });
        return { deselectionner: function () { selectionner(null); } };
    }

    // ---------- Jauge semi-circulaire (indice de confiance sur 100) ----------
    function jauge(svg, score) {
        svg.textContent = '';
        var cx = 60, cy = 62, r = 50, f = Math.max(0, Math.min(1, (nombre(score, 0)) / 100));
        var point = function (x) { var a = Math.PI - x * Math.PI; return [cx + r * Math.cos(a), cy - r * Math.sin(a)]; };
        var arc = function (a, b) { var p0 = point(a), p1 = point(b); return 'M' + p0[0] + ' ' + p0[1] + ' A' + r + ' ' + r + ' 0 0 1 ' + p1[0] + ' ' + p1[1]; };
        svg.setAttribute('viewBox', '0 0 120 70');
        el('path', { d: arc(0, 1), fill: 'none', stroke: jeton('--hp-bg-muted'), 'stroke-width': 10, 'stroke-linecap': 'round' }, svg);
        if (f > 0) {
            el('path', { d: arc(0, f), fill: 'none', stroke: jeton(f < 0.5 ? '--hp-warn-mark' : (f < 0.75 ? '--hp-eau-500' : '--hp-ok-mark')), 'stroke-width': 10, 'stroke-linecap': 'round' }, svg);
        }
    }

    // ---------- Haltère : taux actuel → taux avec la variante (0 à 100 %) ----------
    function haltere(svg, avant, apres) {
        svg.textContent = '';
        var c = couleurs(), W = largeur(svg, 300), g = 8, d = 8;
        svg.setAttribute('viewBox', '0 0 ' + W + ' 44');
        var X = function (x) { return g + Math.max(0, Math.min(100, x)) / 100 * (W - g - d); };
        el('line', { x1: X(0), x2: X(100), y1: 16, y2: 16, stroke: c.grille, 'stroke-width': 6, 'stroke-linecap': 'round' }, svg);
        el('line', { x1: X(avant), x2: X(apres), y1: 16, y2: 16, stroke: c.encre, 'stroke-width': 2 }, svg);
        el('circle', { cx: X(avant), cy: 16, r: 6, fill: jeton('--hp-neutral-mark') }, svg);
        el('circle', { cx: X(apres), cy: 16, r: 6, fill: c.trait }, svg);
        // Près des bords, les étiquettes s'écartent de leur point pour rester entières.
        var bas = Math.max(42, Math.min(W - 50, X(Math.min(avant, apres)))), haut = Math.max(bas + 6, Math.min(W - 44, X(Math.max(avant, apres))));
        etiquette(svg, avant < apres ? bas : haut, 40, fr(avant, 1) + ' %', avant < apres ? 'end' : 'start');
        etiquette(svg, avant < apres ? haut : bas, 40, fr(apres, 1) + ' %', avant < apres ? 'start' : 'end', c.encre);
    }

    // ---------- Tableau classé : une ligne choisie à la fois, 8 lignes puis « tout afficher » ----------
    /* Renvoie { choisir(element) } pour choisir une ligne depuis l'extérieur (liste de choix) :
       une ligne choisie au-delà des huit premières s'ajoute à la suite, sans déplier le tableau. */
    function tableau(corps, bouton, elements, ligneHtml, choisir) {
        var VISIBLES = 8, tout = false, choisi = elements.length ? elements[0] : null;
        function dessiner() {
            corps.textContent = '';
            var visibles = elements.slice(0, tout ? elements.length : VISIBLES);
            if (choisi && visibles.indexOf(choisi) < 0) { visibles.push(choisi); }
            visibles.forEach(function (e) {
                var tr = document.createElement('tr');
                tr.tabIndex = 0;
                tr.innerHTML = ligneHtml(e);
                var marquer = function () { tr.classList.add('is-choisi'); tr.setAttribute('aria-selected', 'true'); };
                if (e === choisi) { marquer(); }
                var activer = function () {
                    Array.prototype.forEach.call(corps.children, function (r) { r.classList.remove('is-choisi'); r.removeAttribute('aria-selected'); });
                    marquer();
                    choisi = e;
                    choisir(e);
                };
                tr.addEventListener('click', activer);
                tr.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); activer(); } });
                corps.appendChild(tr);
            });
            bouton.hidden = elements.length <= VISIBLES;
            bouton.textContent = tout ? 'Afficher les ' + VISIBLES + ' premiers' : 'Afficher les ' + fr(elements.length);
        }
        bouton.onclick = function () { tout = !tout; dessiner(); };
        dessiner();
        if (choisi) { choisir(choisi); }
        return {
            choisir: function (e) {
                var rang = elements.indexOf(e);
                if (rang < 0) { return false; }
                choisi = e;
                dessiner();
                choisir(e);
                return true;
            }
        };
    }
    function barreDuree(duree, total, etat) {
        if (!isFinite(duree)) { return '<span title="Un seul instant simulé : aucune durée à mesurer">—</span>'; }
        var pct = total > 0 ? Math.min(100, duree / total * 100) : 0;
        return '<div class="hp-res-duree"><div class="hp-res-duree__jauge" data-etat="' + (etat || 'crit') + '"><div style="width:' + pct.toFixed(1) + '%"></div></div>' + fr(duree) + ' h</div>';
    }
    // Nom de scénario en casse de phrase, identique aux figures du calcul.
    function formaterScenario(valeur) {
        var texte = String(valeur === null || valeur === undefined ? '' : valeur).trim();
        if (!texte) { return ''; }
        var connus = {
            normal: 'celui du modèle', jour: 'jour', nuit: 'nuit', pointe: 'pointe',
            creuse: 'heures creuses', futur: 'futur', ete: 'été', hiver: 'hiver',
            incendie: 'incendie', panne_pompe: 'panne pompe', futur_10ans: 'futur 10 ans',
            secheresse: 'sécheresse', base: 'base', ensemble: 'ensemble'
        };
        var cle = texte.toLowerCase();
        if (connus[cle]) { return connus[cle]; }
        if (/^source_only:/i.test(texte)) {
            var source = texte.split(':')[1];
            return source ? 'source ' + source.trim() + ' seule' : 'source seule';
        }
        if (texte === texte.toUpperCase() && texte.indexOf('_') >= 0) { return texte.toLowerCase().replace(/_/g, ' '); }
        return texte;
    }

    /* Profil de demande d'un calcul (ADR 0031), ou ancien scénario : { nom, libelle, phrase }. */
    function demande(resultats) {
        var r = resultats || {}, meta = r.simulation_metadata || {}, code = (r.params_used || {}).scenario_name || (r.project_info || {}).scenario;
        var nom = meta.demande ? meta.demande.nom : formaterScenario(code), facteur = nombre((meta.scenario || {}).demand_factor, NaN);
        if (!nom) { return { nom: '', libelle: '—', phrase: '' }; }
        if (!meta.demande && String(code).toLowerCase() === 'normal') { return { nom: nom, libelle: nom, phrase: 'demande du modèle' }; }
        var fois = isFinite(facteur) && facteur !== 1 ? ' ×' + fr(facteur, 3).replace(/,?0+$/, '') : '';
        if (nom === 'Demande modifiée') { return { nom: nom, libelle: nom + fois, phrase: 'demande modifiée' + fois }; }   // valeurs non enregistrées
        return { nom: nom, libelle: nom + (fois ? ' · demande' + fois : ''), phrase: 'demande « ' + nom + ' »' + fois };
    }
    /* Nom d'un profil comparé ; les comparaisons d'avant l'ADR 0031 n'ont que des codes. */
    function profilCompare(workflow, code) {
        var nom = ((workflow || {}).noms || {})[code] || formaterScenario(code);
        return nom.charAt(0).toUpperCase() + nom.slice(1);
    }

    // ---------- Pas de calcul (ADR 0013) ----------
    function dureePas(s) { return s % 3600 === 0 ? fr(s / 3600) + ' h' : s % 60 === 0 ? fr(s / 60) + ' min' : fr(s) + ' s'; }
    /* « 1 min (modèle : 1 h) · 97 instants (un par quart d'heure) » ; null si le pas n'est pas connu. */
    function pasCalcul(p, meta, instants) {
        var s = nombre(p.time_step_s, NaN), modele = nombre((meta.pas_calcul || {}).modele_s, NaN);
        if (!(s > 0)) { return null; }
        return dureePas(s) + (isFinite(modele) && modele !== s ? ' (modèle : ' + dureePas(modele) + ')' : '') + (instants ? ' · ' + fr(instants) + (instants > 1 ? ' instants' : ' instant') + (s < 900 && instants > 1 ? " (un par quart d'heure)" : '') : '');
    }
    /* {etat, titre, texte} si des réservoirs oscillaient artificiellement, sinon null. */
    function messagePas(pas) {
        if (!pas || !(pas.reservoirs || []).length) { return null; }
        var tries = pas.reservoirs.slice().sort(function (a, b) { return a.localeCompare(b, 'fr', { numeric: true }); });
        var noms = tries.length > 4 ? tries.slice(0, 4).join(', ') + '…' : tries.join(', ').replace(/, ([^,]*)$/, ' et $1');
        return pas.stable
            ? { etat: 'info', titre: 'Pas de calcul affiné à ' + dureePas(pas.pas_s) + '.',
                texte: 'Au pas du modèle (' + dureePas(pas.modele_s) + '), le niveau de ' + noms + ' oscillait sans raison physique et faussait les pressions.' }
            : { etat: 'warn', titre: 'Pas de calcul trop grand (' + dureePas(pas.pas_s) + ').',
                texte: 'Le niveau de ' + noms + ' oscille sans raison physique : pressions et vitesses sont faussées. Relancez avec le pas « Automatique ».' };
    }

    /* Ce que mesure l'indice de confiance. Barème : build_decision_confidence (core/decision_intelligence.py). */
    function sensConfiance(conf) {
        var n = Array.isArray(conf.missing_inputs_count) ? conf.missing_inputs_count.length : 0;
        return "L'indice de confiance juge les données dont dispose le calcul, pas l'état du réseau."
            + (n ? ' Il part de 50 ; ' + fr(n) + (n > 1 ? ' données manquantes lui retirent ' : ' donnée manquante lui retire ') + fr(Math.min(25, n * 8)) + ' points.' : '');
    }

    window.HPAnalyse = {
        pasCalcul: pasCalcul, sensConfiance: sensConfiance, messagePas: messagePas,
        fr: fr, nombre: nombre, texte: texte, scenario: formaterScenario, demande: demande, profilCompare: profilCompare, dureeHors: dureeHors, histogramme: histogramme, courbe: courbe, enveloppe: enveloppe,
        profilCharge: profilCharge, barres: barres, ajuster: ajuster, jauge: jauge, haltere: haltere, tableau: tableau, barreDuree: barreDuree,
        // Outils internes partagés avec hp-analyse-cartes.js (cartes des durées et des vitesses).
        _outils: { fr: fr, nombre: nombre, jeton: jeton, valeurCourte: valeurCourte, el: el, bulle: bulle, etiquette: etiquette, couleurs: couleurs, largeur: largeur, hauteur: hauteur, pointsEnveloppe: pointsEnveloppe }
    };
}());
