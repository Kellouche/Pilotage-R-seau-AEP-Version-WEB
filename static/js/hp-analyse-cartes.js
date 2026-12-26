/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-19
 * Date de modification : 2026-12-26
 * Objet : Cartes et classes de vitesse de window.HPAnalyse, séparées de hp-analyse.js pour rester
 *         sous 600 lignes : carte des heures hors plage par jonction, classes de vitesse de pointe
 *         (bornes 0,1 et 0,3 m/s gardées sous le seuil d'autocurage), répartition du linéaire,
 *         carte des conduites par classe. Chargé après hp-analyse.js ; aucune valeur inventée.
 */
(function () {
    'use strict';
    var A = window.HPAnalyse;
    if (!A || !A._outils) { return; }
    var o = A._outils, fr = o.fr, nombre = o.nombre, jeton = o.jeton, valeurCourte = o.valeurCourte,
        el = o.el, bulle = o.bulle, etiquette = o.etiquette, couleurs = o.couleurs;

    /* Carte des durées hors plage : chaque jonction colorée par les heures passées sous le
       seuil minimal, anneau rouge pour celles qui dépassent le seuil maximal. Un clic
       transmet la jonction à options.choisir (liaison avec la courbe horaire). */
    function carteDurees(svg, reseau, durees, seuils, options) {
        // La grille de HPPlanOutils, si elle est déjà posée, survit à un nouveau tracé.
        Array.prototype.slice.call(svg.childNodes).forEach(function (n) {
            if (!(n.classList && n.classList.contains('hp-plan-grille'))) { svg.removeChild(n); }
        });
        options = options || {};
        var c = couleurs(), L = 1000, m = 30;
        var co = (reseau || {}).coordinates || {}, liens = (reseau || {}).links || [];
        var noeuds = (reseau || {}).nodes || Object.keys(co).map(function (id) {
            return { id: id, type: ((reseau || {}).types || {})[id] || 'junction' };
        });
        var pts = noeuds.filter(function (n) { return co[n.id] && isFinite(co[n.id].x) && isFinite(co[n.id].y); });
        if (!pts.length) { svg.setAttribute('viewBox', '0 0 ' + L + ' 400'); etiquette(svg, L / 2, 200, 'Coordonnées du réseau indisponibles', 'middle'); return null; }
        var xs = pts.map(function (n) { return +co[n.id].x; }), ys = pts.map(function (n) { return +co[n.id].y; });
        var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs), minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
        var etendueX = (maxX - minX) || 1, etendueY = (maxY - minY) || 1;
        var H = Math.max(200, L * etendueY / etendueX);
        svg.setAttribute('viewBox', (-m) + ' ' + (-m) + ' ' + (L + 2 * m) + ' ' + (H + 2 * m));
        svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
        svg.hpRepere = { L: L, H: H };   // repère du plan pour HPPlanOutils (grille, échelle, curseur)
        svg.hpCadre = { minX: minX, minY: minY, etendueX: etendueX, etendueY: etendueY, L: L, H: H };
        var X = function (x) { return (x - minX) / etendueX * L; }, Y = function (y) { return H - (y - minY) / etendueY * H; };
        var smin = nombre((seuils || {}).min, NaN), smax = nombre((seuils || {}).max, NaN);
        liens.forEach(function (l) {
            var a = co[l.from], bb = co[l.to];
            if (a && bb) { el('line', { 'data-id': l.id, x1: X(a.x), y1: Y(a.y), x2: X(bb.x), y2: Y(bb.y), stroke: c.grille, 'stroke-width': 1 }, svg); }
        });
        var total = nombre(options.total, 0);
        if (!(total > 0)) { total = Math.max.apply(null, [1].concat(Object.keys(durees || {}).map(function (id) { return nombre((durees[id] || {}).sous, 0); }))); }
        var classes = classesDuree(total);
        var classe = function (h) { return classes[rangDuree(h, classes)]; };
        var groupes = {}, aDessus = false, aSources = false;
        pts.forEach(function (n) {
            var dd = durees[n.id] || {}, source = n.type && n.type !== 'junction';
            var cx = X(co[n.id].x), cy = Y(co[n.id].y);
            if (source) {
                aSources = true;
                bulle(el('rect', { 'data-id': n.id, x: cx - 5, y: cy - 5, width: 10, height: 10, rx: 2, fill: c.faible }, svg), n.id + ' · réservoir ou bâche (pas de durée de service)');
                return;
            }
            var cl = classe(nombre(dd.sous, 0));
            groupes[cl.jeton] = (groupes[cl.jeton] || 0) + 1;
            var r = options.selection === n.id ? 8 : 5;
            var point = el('circle', { 'data-id': n.id, cx: cx, cy: cy, r: r, fill: jeton(cl.jeton), stroke: options.selection === n.id ? c.encre : c.fond, 'stroke-width': options.selection === n.id ? 2 : 1 }, svg);
            if (nombre(dd.dessus, 0) > 0) {
                aDessus = true;
                el('circle', { cx: cx, cy: cy, r: r + 3, fill: 'none', stroke: c.sur, 'stroke-width': 2 }, svg);
            }
            bulle(point, n.id + ' · ' + fr(nombre(dd.min, 0), 1) + ' à ' + fr(nombre(dd.max, 0), 1) + ' ' + (options.unite || 'm')
                + ' · ' + fr(nombre(dd.sous, 0)) + ' h sous ' + valeurCourte(smin) + ' · ' + fr(nombre(dd.dessus, 0)) + ' h au-dessus de ' + valeurCourte(smax));
            if (options.choisir) {
                point.setAttribute('tabindex', '0');
                point.setAttribute('role', 'button');
                point.setAttribute('aria-label', n.id + ', choisir ce nœud');
                var choisir = function () { options.choisir(n.id); };
                point.addEventListener('click', choisir);
                point.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); choisir(); } });
            }
        });
        var legende = classes.map(function (cl) { return { couleur: jeton(cl.jeton), libelle: cl.libelle, forme: 'rond' }; });
        if (aDessus) { legende.push({ couleur: c.sur, libelle: 'au-dessus du seuil max', forme: 'anneau' }); }
        if (aSources) { legende.push({ couleur: c.faible, libelle: 'réservoir, bâche', forme: 'carre' }); }
        return {
            classes: classes.map(function (cl) { return { libelle: cl.libelle, jeton: cl.jeton }; }),
            groupes: groupes, total: pts.length, legende: legende,
            cadre: { minX: minX, maxX: maxX, minY: minY, maxY: maxY }
        };
    }
    /* Classes de durée sous le seuil : la carte et la répartition en pourcentage lisent les mêmes. */
    function classesDuree(total) {
        var hc = function (v) { return fr(v, v % 1 ? 1 : 0); };
        return [
            { max: 0, jeton: '--hp-ok-mark', libelle: '0 h' },
            { max: total * 0.25, jeton: '--hp-warn-mark', libelle: 'jusqu\'à ' + hc(total * 0.25) + ' h' },
            { max: total * 0.5, jeton: '--hp-series-2', libelle: hc(total * 0.25) + ' à ' + hc(total * 0.5) + ' h' },
            { max: Infinity, jeton: '--hp-crit-mark', libelle: 'plus de ' + hc(total * 0.5) + ' h' }
        ];
    }
    function rangDuree(h, classes) { for (var i = 0; i < classes.length; i++) { if (h <= classes[i].max) { return i; } } return classes.length - 1; }

    // ---------- Classes de vitesse de pointe et répartition du linéaire ----------
    /* Mêmes classes et mêmes couleurs que core/figures_vitesses.py (publication). */
    var CLASSES_VITESSE = [
        { cle: 'nul', max: 0, libelle: 'Débit nul', couleur: '#9ca3af' },
        { cle: 'tres_bas', max: 0.1, libelle: 'Moins de 0,1 m/s', couleur: '#1d4ed8' },
        { cle: 'bas', max: 0.3, libelle: '0,1 à 0,3 m/s', couleur: '#3b82f6' },
        { cle: 'autocurage', max: null, libelle: '0,3 à 0,5 m/s', couleur: '#93c5fd' },
        { cle: 'ok', max: null, libelle: '0,5 à 1,5 m/s', couleur: '#0fa3b1' },
        { cle: 'haut', max: Infinity, libelle: 'Plus de 1,5 m/s', couleur: '#dc3c3d' }
    ];
    /* Bornes fixes 0,1 et 0,3 gardées seulement sous le seuil d'autocurage : aucune classe vide
       du type « 0,3 à 0,3 m/s ». Sans seuils dans le projet, aucune classe (rien d'inventé). */
    function classesVitesse(seuils) {
        var vmin = nombre((seuils || {}).min, NaN), vmax = nombre((seuils || {}).max, NaN);
        if (!isFinite(vmin) || !isFinite(vmax)) { return []; }
        var bornes = [0.1, 0.3].filter(function (b) { return b < vmin; }).concat([vmin]);
        var stagnation = CLASSES_VITESSE.slice(1, 4);
        var classes = [CLASSES_VITESSE[0]].concat(bornes.map(function (b, i) {
            return { cle: stagnation[i].cle, max: b, couleur: stagnation[i].couleur,
                libelle: i ? valeurCourte(bornes[i - 1]) + ' à ' + valeurCourte(b) + ' m/s' : 'Moins de ' + valeurCourte(b) + ' m/s' };
        }));
        classes.push({ cle: 'ok', max: vmax, couleur: CLASSES_VITESSE[4].couleur, libelle: valeurCourte(vmin) + ' à ' + valeurCourte(vmax) + ' m/s' });
        classes.push({ cle: 'haut', max: Infinity, couleur: CLASSES_VITESSE[5].couleur, libelle: 'Plus de ' + valeurCourte(vmax) + ' m/s' });
        return classes;
    }
    function classeVitesse(valeur, classes) {
        if (!(valeur > 0)) { return classes[0]; }
        for (var i = 1; i < classes.length; i++) { if (valeur <= classes[i].max) { return classes[i]; } }
        return classes[classes.length - 1];
    }
    /* Barres horizontales du linéaire par classe : km, pourcentage et effectif écrits. */
    function repartition(svg, lignes, total) { repartitions(svg, [{ lignes: lignes }], total); }
    /* Plusieurs répartitions du même linéaire, l'une sous l'autre, à la même échelle : [{ titre (facultatif), lignes }]. */
    function repartitions(svg, groupes, total) {
        svg.textContent = '';
        var c = couleurs(), W = o.largeur(svg, 640), serre = W < 520, pas = serre ? 42 : (groupes.length > 1 ? 25 : 30), g = serre ? 4 : 150, d = serre ? 172 : 210, haut = 0, places = [];   // serré : le nom passe au-dessus de sa barre
        groupes.forEach(function (gr) {
            if (gr.titre) { etiquette(svg, 4, haut + 18, gr.titre, 'start', c.encre).setAttribute('font-weight', '600'); haut += 24; }
            gr.lignes.forEach(function (l, i) { places.push([l, haut + 8 + i * pas + (serre ? 12 : 0)]); });
            haut += 14 + gr.lignes.length * pas;
        });
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + (haut + 4));
        var m = Math.max.apply(null, places.map(function (p) { return p[0].valeur; }).concat([0])) || 1;
        places.forEach(function (place) {
            var l = place[0], y = place[1], larg = l.valeur / m * (W - g - d);
            etiquette(svg, serre ? g : g - 8, serre ? y - 1 : y + 14, l.libelle, serre ? 'start' : 'end');
            var barre = el('rect', { x: g, y: y + 4, width: Math.max(1, larg), height: 14, rx: 3, fill: l.couleur }, svg);
            var pct = total > 0 ? l.valeur / total * 100 : 0;
            etiquette(svg, g + larg + 6, y + 15, fr(l.valeur, l.valeur < 1 ? 2 : 1) + ' km · ' + fr(pct, pct < 1 ? 1 : 0) + ' % · ' + fr(l.n), 'start', c.encre);
            bulle(barre, l.libelle + ' · ' + fr(l.valeur, 2) + ' km · ' + fr(l.n) + ' conduites');
        });
    }
    /* Carte des conduites colorées par classe de vitesse de pointe. Compatible avec HPPlanOutils
       (repère du plan, grille, barre d'outils) ; renvoie la légende des classes présentes.
       elements = [{id, classe, couleur, libelle, pointe, longueur, diametre}] ;
       options = {selection, choisir, classes}. */
    function carteVitesses(svg, reseau, elements, options) {
        Array.prototype.slice.call(svg.childNodes).forEach(function (n) {
            if (!(n.classList && n.classList.contains('hp-plan-grille'))) { svg.removeChild(n); }
        });
        options = options || {};
        var c = couleurs(), L = 1000, m = 30;
        var co = (reseau || {}).coordinates || {}, liens = (reseau || {}).links || [];
        var noeuds = (reseau || {}).nodes || Object.keys(co).map(function (id) { return { id: id, type: ((reseau || {}).types || {})[id] || 'junction' }; });
        var parId = {};
        (elements || []).forEach(function (e) { parId[e.id] = e; });
        var pts = noeuds.filter(function (n) { return co[n.id] && isFinite(co[n.id].x) && isFinite(co[n.id].y); });
        if (!pts.length) { svg.setAttribute('viewBox', '0 0 ' + L + ' 400'); etiquette(svg, L / 2, 200, 'Coordonnées du réseau indisponibles', 'middle'); return null; }
        var xs = pts.map(function (n) { return +co[n.id].x; }), ys = pts.map(function (n) { return +co[n.id].y; });
        var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs), minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
        var etendueX = (maxX - minX) || 1, etendueY = (maxY - minY) || 1;
        var H = Math.max(200, L * etendueY / etendueX);
        svg.setAttribute('viewBox', (-m) + ' ' + (-m) + ' ' + (L + 2 * m) + ' ' + (H + 2 * m));
        svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
        svg.hpRepere = { L: L, H: H };
        svg.hpCadre = { minX: minX, minY: minY, etendueX: etendueX, etendueY: etendueY, L: L, H: H };
        var X = function (x) { return (x - minX) / etendueX * L; }, Y = function (y) { return H - (y - minY) / etendueY * H; };
        liens.forEach(function (l) {
            var a = co[l.from], b = co[l.to], info = parId[l.id];
            if (!a || !b || !info) { return; }
            var actif = options.selection === l.id;
            var trait = el('line', { 'data-id': l.id, x1: X(a.x), y1: Y(a.y), x2: X(b.x), y2: Y(b.y), stroke: info.couleur, 'stroke-width': actif ? 5 : 2.4, 'stroke-linecap': 'round', 'stroke-opacity': actif ? 1 : 0.85 }, svg);
            bulle(trait, l.id + ' · pointe ' + fr(info.pointe, 2) + ' m/s'
                + (info.diametre !== undefined ? ' · DN' + fr(info.diametre, info.diametre % 1 ? 1 : 0) : '')
                + (info.longueur !== undefined ? ' · ' + fr(info.longueur, 1) + ' m' : ''));
            var zone = el('line', { x1: X(a.x), y1: Y(a.y), x2: X(b.x), y2: Y(b.y), stroke: 'transparent', 'stroke-width': 9, tabindex: 0, role: 'button', 'aria-label': l.id + ', choisir cette conduite' }, svg);
            if (options.choisir) {
                var choisir = function () { options.choisir(l.id); };
                zone.addEventListener('click', choisir);
                zone.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); choisir(); } });
            }
        });
        pts.forEach(function (n) {
            var type = ((reseau || {}).types || {})[n.id] || n.type;
            if (type === 'junction') { el('circle', { cx: X(co[n.id].x), cy: Y(co[n.id].y), r: 2.6, fill: c.faible }, svg); }
            else { el('rect', { x: X(co[n.id].x) - 5, y: Y(co[n.id].y) - 5, width: 10, height: 10, rx: 2, fill: c.faible, stroke: c.fond }, svg); }
        });
        var legende = ((options.classes) || []).map(function (cl) {
            var n = (elements || []).filter(function (e) { return e.classe === cl.cle; }).length;
            return n ? { couleur: cl.couleur, libelle: cl.libelle + ' (' + fr(n) + ')', forme: 'trait' } : null;
        }).filter(function (x) { return !!x; });
        if (pts.some(function (n) { var type = ((reseau || {}).types || {})[n.id] || n.type; return type !== 'junction'; })) {
            legende.push({ couleur: c.faible, libelle: 'réservoir, bâche', forme: 'carre' });
        }
        return { legende: legende, cadre: { minX: minX, maxX: maxX, minY: minY, maxY: maxY } };
    }

    A.carteDurees = carteDurees;
    A.carteVitesses = carteVitesses;
    A.classesVitesse = classesVitesse;
    A.classeVitesse = classeVitesse;
    A.repartition = repartition;
    A.repartitions = repartitions;
    A.classesDuree = classesDuree;
    A.rangDuree = rangDuree;
}());
