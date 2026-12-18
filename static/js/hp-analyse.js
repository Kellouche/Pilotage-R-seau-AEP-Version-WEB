/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-18
 * Objet : Bibliothèque de lecture des résultats (window.HPAnalyse), utilisée par hp-resultats.js :
 *         histogramme à seuils, courbe horaire à l'échelle de l'élément (seuil concerné en
 *         pointillés, minimum et maximum marqués), profil de charge d'un chemin, barres de perte de
 *         charge, enveloppe horaire du réseau (minimum, médiane, maximum, heure critique), jauge de confiance, comparaison actuel/variante, tableau classé à ligne choisie
 *         (pilotable par une liste de choix), durée hors plage. Graphiques SVG en lecture seule : aucune
 *         valeur inventée, couleurs = jetons de tokens.css. Casse des scénarios partagée
 *         (HPAnalyse.scenario).
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';

    function fr(v, n) {
        if (v === null || v === undefined || !isFinite(v)) { return '—'; }
        return Number(v).toLocaleString('fr-FR', { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 });
    }
    function nombre(v, defaut) { var x = parseFloat(v); return isFinite(x) ? x : defaut; }
    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }
    function texte(v) {
        return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function el(nom, attrs, parent) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        if (parent) { parent.appendChild(e); }
        return e;
    }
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

    /* Durée (h) pendant laquelle la série vérifie le test : chaque instant vaut jusqu'au suivant. */
    function dureeHors(serie, heures, test) {
        var total = 0;
        for (var i = 0; i < serie.length - 1 && i < heures.length - 1; i++) {
            if (test(serie[i])) { total += heures[i + 1] - heures[i]; }
        }
        return total;
    }

    // ---------- Histogramme (barres colorées par zone, seuils en pointillés) ----------
    function histogramme(svg, valeurs, pas, bornes, unite, zone) {
        svg.textContent = '';
        var c = couleurs(), W = 520, H = 230, g = 34, b = 34, t = 12;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        if (!valeurs.length) { etiquette(svg, W / 2, H / 2, 'Aucune valeur calculée', 'middle'); return; }
        var lo = Math.floor(Math.min.apply(null, valeurs) / pas) * pas;
        var hi = Math.ceil(Math.max.apply(null, valeurs) / pas) * pas;
        if (hi <= lo) { hi = lo + pas; }
        var n = Math.round((hi - lo) / pas), compte = new Array(n).fill(0);
        valeurs.forEach(function (v) { compte[Math.min(n - 1, Math.floor((v - lo) / pas))]++; });
        var m = Math.max.apply(null, compte) || 1, bw = (W - g - 8) / n, dec = pas < 1 ? 1 : 0;
        var Y = function (k) { return t + (1 - k / m) * (H - t - b); };
        [0, m / 2, m].forEach(function (k) {
            el('line', { x1: g, x2: W - 8, y1: Y(k), y2: Y(k), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(k) + 4, fr(Math.round(k)), 'end');
        });
        compte.forEach(function (k, i) {
            var x0 = lo + i * pas, x1 = x0 + pas, haut = Math.max(k ? 2 : 0, H - b - Y(k));
            var barre = el('rect', { x: g + i * bw + 1, y: H - b - haut, width: Math.max(1, bw - 2), height: haut, rx: 3, fill: zone(x0, x1, c) }, svg);
            bulle(barre, fr(x0, dec) + ' à ' + fr(x1, dec) + ' ' + unite + ' : ' + k);
            if (n <= 16 || i % 2 === 0) { etiquette(svg, g + i * bw, H - b + 16, fr(x0, dec), 'middle'); }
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
    /* Pas de graduation « rond » (1, 2 ou 5 × 10^k) pour environ quatre intervalles. */
    function pasRond(etendue) {
        var brut = etendue / 4, puissance = Math.pow(10, Math.floor(Math.log10(brut)));
        var r = brut / puissance;
        return (r <= 1 ? 1 : (r <= 2 ? 2 : (r <= 5 ? 5 : 10))) * puissance;
    }
    /* L'échelle couvre la série et le seuil concerné (celui qu'elle franchit, sinon le plus proche),
       pour que deux éléments différents donnent deux courbes lisibles. Renvoie le minimum et le
       maximum de la série et leurs indices, pour le résumé affiché sous la courbe. */
    function courbe(svg, serie, heures, lo, hi, unite) {
        svg.textContent = '';
        var c = couleurs(), W = 600, H = 200, g = 44, d = 12, t = 10, b = 24;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        if (!serie || serie.length < 2 || heures.length < 2) { etiquette(svg, W / 2, H / 2, 'Série horaire indisponible', 'middle'); return null; }
        var n = Math.min(serie.length, heures.length), vals = serie.slice(0, n);
        var vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals);
        var seuils = [];
        if (vmin < lo) { seuils.push(lo); }
        if (vmax > hi) { seuils.push(hi); }
        if (!seuils.length) { seuils.push(vmin - lo <= hi - vmax ? lo : hi); }
        var bas = Math.min.apply(null, seuils.concat([vmin])), haut = Math.max.apply(null, seuils.concat([vmax]));
        var etendue = Math.max(haut - bas, (hi - lo) * 0.1), marge = etendue * 0.08, milieu = (bas + haut) / 2;
        bas = Math.min(bas, milieu - etendue / 2) - marge;
        haut = Math.max(haut, milieu + etendue / 2) + marge;
        var pas = pasRond(haut - bas), dec = pas >= 1 ? 0 : (pas >= 0.1 ? 1 : 2);
        var h0 = heures[0], h1 = heures[n - 1];
        var X = function (i) { return g + (heures[i] - h0) / (h1 - h0 || 1) * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas || 1)) * (H - t - b); };
        var yHaut = Y(Math.min(hi, haut)), yBas = Y(Math.max(lo, bas));
        if (yBas > yHaut) { el('rect', { x: g, y: yHaut, width: W - g - d, height: yBas - yHaut, fill: c.plage }, svg); }
        for (var v0 = Math.ceil(bas / pas) * pas; v0 <= haut; v0 += pas) {
            el('line', { x1: g, x2: W - d, y1: Y(v0), y2: Y(v0), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(v0) + 4, fr(Math.abs(v0) < pas / 1e6 ? 0 : v0, dec), 'end');
        }
        [[lo, 'min'], [hi, 'max']].forEach(function (s) {
            if (s[0] < bas || s[0] > haut) { return; }
            el('line', { x1: g, x2: W - d, y1: Y(s[0]), y2: Y(s[0]), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            var lib = etiquette(svg, W - d - 4, Y(s[0]) - 5, 'seuil ' + s[1] + ' ' + fr(s[0], s[0] < 10 ? 1 : 0) + ' ' + unite, 'end', c.encre);
            var bo = lib.getBBox();
            svg.insertBefore(el('rect', { x: bo.x - 3, y: bo.y - 1, width: bo.width + 6, height: bo.height + 2, rx: 3, fill: c.fond, opacity: 0.9 }), lib);
        });
        for (var k = 0; k <= 4; k++) {
            etiquette(svg, g + k / 4 * (W - g - d), H - 6, fr(h0 + (h1 - h0) * k / 4) + ' h', k === 0 ? 'start' : (k === 4 ? 'end' : 'middle'));
        }
        var trace = '';
        for (var i = 0; i < n; i++) { trace += (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(vals[i]).toFixed(1); }
        el('path', { d: trace, fill: 'none', stroke: c.trait, 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg);
        var iMin = vals.indexOf(vmin), iMax = vals.indexOf(vmax);
        [iMin, iMax].forEach(function (j) {
            el('circle', { cx: X(j), cy: Y(vals[j]), r: 7.5, fill: 'none', stroke: c.encre, 'stroke-width': 1.2 }, svg);
        });
        for (var j = 0; j < n; j++) {
            var v = vals[j], hors = v > hi || v < lo;
            var point = el('circle', { cx: X(j), cy: Y(v), r: hors ? 4 : 7, fill: hors ? (v > hi ? c.sur : c.sous) : 'transparent' }, svg);
            if (hors) { point.setAttribute('stroke', c.fond); point.setAttribute('stroke-width', 1.5); }
            bulle(point, fr(heures[j], 2) + ' h · ' + fr(v, 2) + ' ' + unite);
        }
        return { min: vmin, max: vmax, heureMin: heures[iMin], heureMax: heures[iMax] };
    }

    // ---------- Enveloppe horaire : minimum, médiane et maximum de toutes les séries à chaque instant ----------
    function enveloppe(svg, series, heures, lo, hi, unite) {
        svg.textContent = '';
        var c = couleurs(), W = 720, H = 230, g = 44, d = 64, t = 26, b = 24;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var n = heures.length;
        series = series.filter(function (sr) { return sr && sr.length >= n; });
        if (n < 2 || !series.length) { etiquette(svg, W / 2, H / 2, 'Séries horaires indisponibles', 'middle'); return null; }
        var pts = heures.map(function (h, i) {
            var v = series.map(function (sr) { return Number(sr[i]); }).filter(isFinite).sort(function (x, y) { return x - y; });
            var m = v.length >> 1, med = v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
            return { h: h, min: v[0], med: med, max: v[v.length - 1], hors: v.filter(function (x) { return x < lo || x > hi; }).length, total: v.length };
        });
        var bas = Math.min(lo, Math.min.apply(null, pts.map(function (p) { return p.min; })));
        var haut = Math.max(hi, Math.max.apply(null, pts.map(function (p) { return p.max; })));
        var marge = (haut - bas) * 0.06; bas -= marge; haut += marge;
        var pas = pasRond(haut - bas), dec = pas >= 1 ? 0 : 1, h0 = heures[0], h1 = heures[n - 1];
        var X = function (h) { return g + (h - h0) / (h1 - h0 || 1) * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas || 1)) * (H - t - b); };
        el('rect', { x: g, y: Y(hi), width: W - g - d, height: Y(lo) - Y(hi), fill: c.plage }, svg);
        for (var v0 = Math.ceil(bas / pas) * pas; v0 <= haut; v0 += pas) {
            el('line', { x1: g, x2: W - d, y1: Y(v0), y2: Y(v0), stroke: c.grille }, svg);
            etiquette(svg, g - 6, Y(v0) + 4, fr(Math.abs(v0) < pas / 1e6 ? 0 : v0, dec), 'end');
        }
        [lo, hi].forEach(function (s0) {
            el('line', { x1: g, x2: W - d, y1: Y(s0), y2: Y(s0), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            var lib = etiquette(svg, g + 6, Y(s0) - 5, 'seuil ' + fr(s0) + ' ' + unite, 'start', c.encre), bo = lib.getBBox();
            svg.insertBefore(el('rect', { x: bo.x - 3, y: bo.y - 1, width: bo.width + 6, height: bo.height + 2, rx: 3, fill: c.fond, opacity: 0.9 }), lib);
        });
        for (var k = 0; k <= 4; k++) {
            etiquette(svg, X(h0 + (h1 - h0) * k / 4), H - 6, fr(h0 + (h1 - h0) * k / 4) + ' h', k === 0 ? 'start' : (k === 4 ? 'end' : 'middle'));
        }
        var ligne = function (cle) { return pts.map(function (p, i) { return (i ? 'L' : 'M') + X(p.h).toFixed(1) + ' ' + Y(p[cle]).toFixed(1); }).join(''); };
        var aire = ligne('max') + pts.slice().reverse().map(function (p) { return 'L' + X(p.h).toFixed(1) + ' ' + Y(p.min).toFixed(1); }).join('') + 'Z';
        el('path', { d: aire, fill: c.trait, 'fill-opacity': 0.14, stroke: 'none' }, svg);
        el('path', { d: ligne('max'), fill: 'none', stroke: c.trait, 'stroke-width': 1.2 }, svg);
        el('path', { d: ligne('med'), fill: 'none', stroke: c.trait, 'stroke-width': 2.4, 'stroke-linejoin': 'round' }, svg);
        el('path', { d: ligne('min'), fill: 'none', stroke: c.sous, 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg);
        var crit = pts.reduce(function (a, p) { return p.hors > a.hors || (p.hors === a.hors && p.min < a.min) ? p : a; }, pts[0]);
        el('line', { x1: X(crit.h), x2: X(crit.h), y1: t - 4, y2: H - b, stroke: c.encre, 'stroke-width': 1 }, svg);
        etiquette(svg, X(crit.h), t - 10, fr(crit.h, crit.h % 1 ? 2 : 0) + ' h : ' + fr(crit.hors) + ' hors plage', X(crit.h) > W / 2 ? 'end' : 'start', c.encre);
        var dernier = pts[n - 1];
        [['max', dernier.max], ['médiane', dernier.med], ['min', dernier.min]].forEach(function (x, i, tab) {
            var y = Y(x[1]);
            if (i && Math.abs(y - Y(tab[i - 1][1])) < 12) { y = Y(tab[i - 1][1]) + 12; }
            etiquette(svg, W - d + 6, y + 4, x[0], 'start', x[0] === 'min' ? c.sous : c.trait);
        });
        var larg = (W - g - d) / (n - 1 || 1);
        pts.forEach(function (p) {
            var zone = el('rect', { x: X(p.h) - larg / 2, y: t, width: larg, height: H - t - b, fill: 'transparent' }, svg);
            bulle(zone, fr(p.h, 2) + ' h · min ' + fr(p.min, 1) + ' · médiane ' + fr(p.med, 1) + ' · max ' + fr(p.max, 1) + ' ' + unite + ' · ' + fr(p.hors) + ' / ' + fr(p.total) + ' hors plage');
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

    // ---------- Barres horizontales : perte de charge par chemin, couleur par goulot ----------
    var COULEURS_GROUPES = ['--hp-series-8', '--hp-series-2', '--hp-series-7', '--hp-series-1', '--hp-series-3', '--hp-series-4'];
    function barres(svg, lignes, groupes, unite) {
        svg.textContent = '';
        var c = couleurs(), W = 520, g = 70, d = 44, H = 34 + lignes.length * 18;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var m = Math.max.apply(null, lignes.map(function (l) { return l.valeur; }).concat([0])) || 1;
        var couleur = function (grp) { return jeton(COULEURS_GROUPES[Math.max(0, groupes.indexOf(grp)) % COULEURS_GROUPES.length]); };
        lignes.forEach(function (l, i) {
            var y = 6 + i * 18, w = l.valeur / m * (W - g - d);
            etiquette(svg, g - 6, y + 11, l.libelle, 'end');
            bulle(el('rect', { x: g, y: y + 2, width: Math.max(1, w), height: 12, rx: 3, fill: couleur(l.groupe) }, svg), l.libelle + ' · ' + fr(l.valeur, 2) + ' ' + unite + ' · goulot ' + l.groupe);
            etiquette(svg, g + w + 6, y + 12, fr(l.valeur, 1) + ' ' + unite, 'start', c.encre);
        });
        var x = g, yL = 14 + lignes.length * 18;
        groupes.forEach(function (grp) {
            el('rect', { x: x, y: yL, width: 10, height: 10, rx: 2, fill: couleur(grp) }, svg);
            x += 24 + etiquette(svg, x + 14, yL + 9, 'goulot ' + grp).getComputedTextLength();
        });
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
        var c = couleurs(), W = 300, g = 8, d = 8;
        svg.setAttribute('viewBox', '0 0 ' + W + ' 44');
        var X = function (x) { return g + Math.max(0, Math.min(100, x)) / 100 * (W - g - d); };
        el('line', { x1: X(0), x2: X(100), y1: 16, y2: 16, stroke: c.grille, 'stroke-width': 6, 'stroke-linecap': 'round' }, svg);
        el('line', { x1: X(avant), x2: X(apres), y1: 16, y2: 16, stroke: c.encre, 'stroke-width': 2 }, svg);
        el('circle', { cx: X(avant), cy: 16, r: 6, fill: jeton('--hp-neutral-mark') }, svg);
        el('circle', { cx: X(apres), cy: 16, r: 6, fill: c.trait }, svg);
        etiquette(svg, X(avant), 40, fr(avant, 1) + ' %', avant < apres ? 'end' : 'start');
        etiquette(svg, X(apres), 40, fr(apres, 1) + ' %', avant < apres ? 'start' : 'end', c.encre);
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
        var pct = total > 0 ? Math.min(100, duree / total * 100) : 0;
        return '<div class="hp-res-duree"><div class="hp-res-duree__jauge" data-etat="' + (etat || 'crit') + '"><div style="width:' + pct.toFixed(1) + '%"></div></div>' + fr(duree) + ' h</div>';
    }
    // Nom de scénario en casse de phrase, identique aux figures du calcul.
    function formaterScenario(valeur) {
        var texte = String(valeur === null || valeur === undefined ? '' : valeur).trim();
        if (!texte) { return ''; }
        var connus = {
            normal: 'normal', jour: 'jour', nuit: 'nuit', pointe: 'pointe',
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
        if (texte === texte.toUpperCase()) { return texte.toLowerCase().replace(/_/g, ' '); }
        return texte;
    }

    window.HPAnalyse = {
        fr: fr, nombre: nombre, texte: texte, scenario: formaterScenario, dureeHors: dureeHors, histogramme: histogramme, courbe: courbe, enveloppe: enveloppe,
        profilCharge: profilCharge, barres: barres, jauge: jauge, haltere: haltere, tableau: tableau, barreDuree: barreDuree
    };
}());
