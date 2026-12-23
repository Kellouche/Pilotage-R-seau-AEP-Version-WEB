/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-19
 * Objet : Ligne piézométrique d'un chemin critique (window.HPAnalysePiezo), pour le thème
 *         Chemins critiques de la page de résultats : charge et cote du terrain le long du
 *         chemin (distance cumulée), seuil de pression minimal traduit en charge, charge du
 *         réservoir en ligne statique, pertes de charge et déficit dû au relief au point le plus
 *         défavorable, pression en double flèche, pressions négatives aux deux niveaux de la
 *         6c-bis (notes de hp-plans.js). Lecture seule : rien n'est inventé, une cote absente
 *         n'est pas remplacée.
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';

    function fr(v, n) {
        if (v === null || v === undefined || !isFinite(v)) { return '-'; }
        return Number(v).toLocaleString('fr-FR', { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 });
    }
    function vc(v) { return fr(v, Number(v) % 1 ? 1 : 0); }
    function nombre(v, defaut) { var x = parseFloat(v); return isFinite(x) ? x : defaut; }
    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }
    function el(nom, attrs, parent) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        if (parent) { parent.appendChild(e); }
        return e;
    }
    function etiquette(svg, x, y, texte, ancre, couleur, fond) {
        var t = el('text', { x: x, y: y, 'text-anchor': ancre || 'start', 'font-size': 11, fill: couleur || jeton('--hp-chart-ink') }, svg);
        t.textContent = texte;
        if (fond) {
            var b = t.getBBox();
            svg.insertBefore(el('rect', { x: b.x - 2, y: b.y, width: b.width + 4, height: b.height, fill: fond, opacity: 0.92, rx: 2 }, svg), t);
        }
        return t;
    }
    function pasRond(etendue) {
        var brut = etendue / 5, p = Math.pow(10, Math.floor(Math.log10(brut))), r = brut / p;
        return (r <= 1 ? 1 : (r <= 2 ? 2 : (r <= 5 ? 5 : 10))) * p;
    }
    function fleche(svg, x, y1, y2, couleur) {
        var a = Math.min(y1, y2), b = Math.max(y1, y2);
        el('line', { x1: x, x2: x, y1: a, y2: b, stroke: couleur, 'stroke-width': 1.3 }, svg);
        [[a, 1], [b, -1]].forEach(function (ext) {
            el('polygon', { points: x + ',' + ext[0] + ' ' + (x - 4) + ',' + (ext[0] + 8 * ext[1]) + ' ' + (x + 4) + ',' + (ext[0] + 8 * ext[1]), fill: couleur }, svg);
        });
    }

    /* Points du chemin : charge décroissante par les pertes de charge, terrain lu au nœud.
       elevations = {id: cote}, chargeSource = charge du réservoir d'origine. */
    function points(chemin, elevations, chargeSource, seuilMin) {
        var charge = nombre(chargeSource, NaN), distance = 0;
        var pts = [{ x: 0, noeud: chemin.source, charge: charge, terrain: null, conduite: null }];
        ((chemin || {}).segments || []).forEach(function (sg) {
            distance += nombre(sg.length_m, 0);
            charge -= nombre(sg.head_loss_m, 0);
            var terrain = nombre((elevations || {})[String(sg.node_to)], NaN);
            pts.push({ x: distance, noeud: sg.node_to, charge: charge, terrain: isFinite(terrain) ? terrain : null, conduite: sg.pipe_id });
        });
        var seuil = nombre(seuilMin, NaN);
        pts.forEach(function (p) {
            if (p.terrain === null || !isFinite(p.charge)) { p.seuil = null; p.pression = null; }
            else { p.seuil = isFinite(seuil) ? p.terrain + seuil : null; p.pression = p.charge - p.terrain; }
        });
        var valides = pts.filter(function (p) { return p.pression !== null; });
        var pire = null;
        if (valides.length) {
            pire = valides.reduce(function (a, b) { return b.pression < a.pression ? b : a; });
            pire.pertes = chargeSource - pire.charge;
            pire.deficit = Math.max(0, pire.seuil - chargeSource);
        }
        var notes = window.HPPlans && window.HPPlans.notesPression
            ? window.HPPlans.notesPression(valides.map(function (p) { return p.pression; })) : [];
        return { points: pts, pire: pire, notes: notes, longueur: distance };
    }

    /* Dessine la ligne piézométrique dans un SVG (gabarit des courbes 6c-ter). */
    function profil(svg, donnees, options) {
        options = options || {};
        svg.textContent = '';
        var pts = (donnees || {}).points || [];
        if (!pts.length) { return null; }
        var W = 720, H = Math.max(340, nombre(options.hauteur, 340)), g = 62, d = 22, t = 34, b = 44;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var km = donnees.longueur >= 1000, div = km ? 1000 : 1, unite = km ? 'km' : 'm';
        var xs = pts.map(function (p) { return p.x / div; });
        var statique = nombre(options.chargeSource, pts[0].charge);
        var ys = [statique];
        pts.forEach(function (p) { [p.charge, p.terrain, p.seuil].forEach(function (v) { if (v !== null && v !== undefined && isFinite(v)) { ys.push(v); } }); });
        var bas = Math.min.apply(null, ys), haut = Math.max.apply(null, ys), marge = (haut - bas) * 0.1 || 1;
        bas -= marge; haut += marge;
        var X = function (i) { return g + xs[i] / (xs[xs.length - 1] || 1) * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas || 1)) * (H - t - b); };
        var pasY = pasRond(haut - bas), decY = pasY >= 1 ? 0 : 1;
        for (var vy = Math.ceil(bas / pasY) * pasY; vy <= haut; vy += pasY) {
            el('line', { x1: g, x2: W - d, y1: Y(vy), y2: Y(vy), stroke: jeton('--hp-chart-grid') }, svg);
            etiquette(svg, g - 6, Y(vy) + 4, fr(vy, decY), 'end');
        }
        var pasX = pasRond(xs[xs.length - 1]);
        for (var vx = 0; vx <= xs[xs.length - 1] + 1e-9; vx += pasX) {
            etiquette(svg, g + vx / (xs[xs.length - 1] || 1) * (W - g - d), H - b + 16, fr(vx, pasX >= 1 ? 0 : 2), 'middle');
        }
        etiquette(svg, W - d, H - 8, 'distance cumulée (' + unite + ')', 'end');
        etiquette(svg, g, 14, (options.instant ? options.instant + ' · ' : '') + 'charge et cote (m)', 'start');

        var solPixels = pts.map(function (p, i) { return { x: X(i), y: p.terrain }; })
            .filter(function (q) { return q.y !== null && q.y !== undefined && isFinite(q.y); })
            .map(function (q) { return { x: q.x, y: Y(q.y) }; });
        var sol = solPixels.map(function (q, i) { return (i ? 'L' : 'M') + q.x.toFixed(1) + ' ' + q.y.toFixed(1); }).join('');
        var aire = sol + solPixels.slice().reverse().map(function (q) { return 'L' + q.x.toFixed(1) + ' ' + (H - b).toFixed(1); }).join('') + 'Z';
        el('path', { d: aire, fill: jeton('--hp-neutral-mark'), 'fill-opacity': 0.22, stroke: 'none' }, svg);
        el('path', { d: sol, fill: 'none', stroke: jeton('--hp-neutral-mark'), 'stroke-width': 1.4 }, svg);

        var serie = function (cle) {
            var chemin = '', debut = true;
            pts.forEach(function (p, i) {
                if (p[cle] === null || p[cle] === undefined || !isFinite(p[cle])) { return; }
                chemin += (debut ? 'M' : 'L') + X(i).toFixed(1) + ' ' + Y(p[cle]).toFixed(1);
                debut = false;
            });
            return chemin;
        };
        el('path', { d: serie('seuil'), fill: 'none', stroke: jeton('--hp-crit-mark'), 'stroke-width': 1.2, 'stroke-dasharray': '5 4' }, svg);
        el('line', { x1: g, x2: W - d, y1: Y(statique), y2: Y(statique), stroke: jeton('--hp-chart-ink'), 'stroke-width': 1.4, 'stroke-dasharray': '2 4' }, svg);
        el('path', { d: serie('charge'), fill: 'none', stroke: jeton('--hp-accent'), 'stroke-width': 2.2, 'stroke-linejoin': 'round' }, svg);
        pts.forEach(function (p, i) {
            if (p.pression === null || p.pression === undefined) {
                var src = el('circle', { cx: X(i), cy: Y(p.charge), r: 4, fill: jeton('--hp-accent'), stroke: jeton('--hp-bg-surface'), 'stroke-width': 1 }, svg);
                el('title', {}, src).textContent = p.noeud + ' · réservoir · charge ' + vc(p.charge) + ' m';
                return;
            }
            var coul = p.pression < -10 ? jeton('--hp-crit-mark') : (p.pression < 0 ? jeton('--hp-warn-mark') : jeton('--hp-accent'));
            var point = el('circle', { cx: X(i), cy: Y(p.charge), r: 3.4, fill: coul, stroke: jeton('--hp-bg-surface'), 'stroke-width': 1 }, svg);
            el('title', {}, point).textContent = (p.noeud || '') + (p.conduite ? ' · ' + p.conduite : '')
                + ' · charge ' + vc(p.charge) + ' m · terrain ' + vc(p.terrain) + ' m · pression ' + vc(p.pression) + ' m';
        });
        etiquette(svg, g + 4, Y(statique) - 8, 'charge du réservoir : ' + vc(statique) + ' m', 'start', jeton('--hp-chart-ink'), jeton('--hp-bg-surface'));

        if (donnees.pire) {
            var pire = donnees.pire;
            var iMin = -1;
            pts.forEach(function (p, i) { if (p.noeud === pire.noeud && p.x === pire.x) { iMin = i; } });
            var x = X(iMin < 0 ? 0 : iMin);
            var cotes = [
                { y1: Y(pire.terrain), y2: Y(pire.charge), texte: 'pression ' + vc(pire.pression) + ' m', couleur: jeton('--hp-accent'), fleche: true },
                { y1: Y(pire.charge), y2: Y(statique), texte: 'pertes de charge ' + vc(pire.pertes) + ' m', couleur: jeton('--hp-chart-ink'), fleche: true }
            ];
            if (pire.deficit > 0) { cotes.push({ y1: Y(statique), y2: Y(pire.seuil), texte: 'déficit dû au relief ' + vc(pire.deficit) + ' m', couleur: jeton('--hp-crit-mark'), fleche: true }); }
            cotes.forEach(function (cd) { cd.milieu = (cd.y1 + cd.y2) / 2; });
            cotes.sort(function (a, b) { return a.milieu - b.milieu; });
            for (var k = 1; k < cotes.length; k++) {
                if (cotes[k].milieu - cotes[k - 1].milieu < 13) { cotes[k].milieu = cotes[k - 1].milieu + 13; }
            }
            cotes.forEach(function (cd) {
                if (Math.abs(cd.y1 - cd.y2) < 1) { return; }
                if (cd.fleche) { fleche(svg, x, cd.y1, cd.y2, cd.couleur); }
                var droite = x < W * 0.6;
                etiquette(svg, x + (droite ? 10 : -10), cd.milieu + 4, cd.texte, droite ? 'start' : 'end', cd.couleur, jeton('--hp-bg-surface'));
            });
            el('line', { x1: x, x2: x, y1: t, y2: H - b, stroke: '#333333', 'stroke-width': 0.7, 'stroke-dasharray': '2 3' }, svg);
        }
        return donnees;
    }

    /* Chemin le plus défavorable : plus basse pression, comme la publication. */
    function choisirChemin(chemins, elevations, charges, seuilMin) {
        var meilleur = null, pression = Infinity;
        Object.keys(chemins || {}).forEach(function (k) {
            var charge = nombre((charges || {})[(chemins[k] || {}).source], NaN);
            if (!isFinite(charge)) { return; }
            var donnees = points(chemins[k], elevations, charge, seuilMin);
            if (donnees.pire && donnees.pire.pression < pression) { pression = donnees.pire.pression; meilleur = k; }
        });
        return meilleur;
    }

    /* Légende identique à la publication, limitée à ce qui est réellement tracé. */
    function legende(donnees, seuils) {
        var seuilMin = nombre((seuils || {}).min, NaN);
        var items = [
            { libelle: 'Charge (ligne piézométrique)', couleur: jeton('--hp-accent'), forme: 'trait' },
            { libelle: 'Cote du terrain', couleur: jeton('--hp-neutral-mark'), forme: 'trait' }
        ];
        if (isFinite(seuilMin)) {
            items.push({ libelle: 'Charge minimale admissible (terrain + ' + vc(seuilMin) + ' m)', couleur: jeton('--hp-crit-mark'), forme: 'pointille' });
        }
        items.push({ libelle: 'Charge du réservoir (niveau d\'eau)', couleur: jeton('--hp-chart-ink'), forme: 'pointille' });
        var pts = (donnees || {}).points || [];
        if (pts.some(function (p) { return p.pression !== null && p.pression < 0; })) {
            items.push({ libelle: 'Dépression (pression < 0)', couleur: jeton('--hp-warn-mark'), forme: 'rond' });
        }
        if (pts.some(function (p) { return p.pression !== null && p.pression < -10; })) {
            items.push({ libelle: 'Demande non satisfaite (pression < -10 m)', couleur: jeton('--hp-crit-mark'), forme: 'rond' });
        }
        return items;
    }

    window.HPAnalysePiezo = { points: points, profil: profil, legende: legende, choisirChemin: choisirChemin, fr: fr, vc: vc };
}());
