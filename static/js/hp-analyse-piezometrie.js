/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-25
 * Objet : Ligne piézométrique d'un trajet de l'eau (window.HPAnalysePiezo), commune à la page de résultats et à la
 *         galerie : graphe (terrain, plage de service, ligne piézométrique, pompes, vannes, pertes par kilomètre),
 *         phrase, bilan des charges, légende et valeurs. Le trajet vient de hp-trajet.js : ses charges sont celles
 *         d'EPANET, rien n'est recalculé. Une pression est jugée par hp-lecture.js, seule règle du projet (ADR 0016).
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';
    var PLAGE_FOND = 0.16;                                                  // même teinte sur le graphe et dans la légende
    var CLASSES_PERTE = [[1, 0.1], [5, 0.35], [10, 0.65], [Infinity, 1]];   // m/km : une teinte, du clair au foncé

    function fr(v, n) {
        var x = Number(v).toLocaleString('fr-FR', { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 });
        return /[1-9]/.test(x) ? x.replace('-', '\u2212') : x.replace('-', '');
    }
    function vc(v) { return fr(v, Number(v) % 1 ? 1 : 0); }
    function esc(t) { return window.HPAnalyse.texte(t); }
    function heure(h) { return window.HPLecture.heure(h); }
    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }
    function el(nom, attrs, parent, texte) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        if (texte !== undefined) { e.textContent = texte; }
        if (parent) { parent.appendChild(e); }
        return e;
    }
    function pasRond(etendue, n) {
        var brut = etendue / n, p = Math.pow(10, Math.floor(Math.log10(brut))), r = brut / p;
        return (r <= 1 ? 1 : (r <= 2 ? 2 : (r <= 5 ? 5 : 10))) * p;
    }
    /* Identifiant d'ouvrage sans le préfixe que certains logiciels ajoutent à l'export. */
    function court(id) { return String(id).replace(/^~@/, ''); }
    function etat(m, p) { return p.type === 'junction' ? window.HPLecture.juger(m.lecture, p.id, p.pression, p.pression) : 'ok'; }
    function conduite(p) { return Boolean(p.lien) && p.lien.type !== 'pump' && p.lien.type !== 'valve'; }
    function nomSource(p) { return (p.type === 'tank' ? 'réservoir ' : 'bâche ') + p.id; }

    // ---------- Phrase, bilan, valeurs ----------
    /* Conduites du trajet qui perdent le plus de charge, la plus forte d'abord. */
    function pertes(t, combien) {
        return t.points.filter(function (p) { return conduite(p) && p.lien.perte > 0; }).map(function (p) { return p.lien; })
            .sort(function (a, b) { return b.perte - a.perte; }).slice(0, combien);
    }
    function phrase(m, t, seuils) {
        var fin = t.points[t.points.length - 1], e = etat(m, fin), v = fin.pression, pn = m.lecture.pn, plus = pertes(t, 1)[0];
        var plage = isFinite(seuils.min) && isFinite(seuils.max);
        var verdict = e === 'douteux' ? ', mais l\'altitude de ce nœud est à vérifier.'
            : !fin.desservi ? ', sur un nœud sans abonné' + (e === 'crit' ? ' : elle est négative.' : e === 'warn' ? ' : au-dessus de la pression nominale' + (pn ? ' PN' + pn.bar : '') + '.' : '.')
            : !plage ? '.' : e === 'crit' ? ', sous le minimum de ' + vc(seuils.min) + ' m.' : e === 'warn' ? ', au-dessus du maximum de ' + vc(seuils.max) + ' m.'
            : ', dans la plage de ' + vc(seuils.min) + ' à ' + vc(seuils.max) + ' m.';
        return {
            etat: e === 'douteux' ? 'warn' : e,
            texte: 'À ' + heure(m.heures[t.i]) + ', l\'eau arrive à ' + t.cible + ' avec ' + fr(v, 1) + ' m de pression' + verdict
                + (plus && t.bilan.conduites > 1 ? ' La conduite ' + plus.id + (isFinite(plus.diametre) ? ' (DN ' + fr(plus.diametre) + ', ' + fr(plus.longueur / 1000, 2) + ' km)' : '')
                    + ' prend à elle seule ' + fr(plus.perte, 1) + ' m, soit ' + fr(plus.perte / t.bilan.conduites * 100) + ' % des pertes.' : '')
        };
    }
    /* Départ + pompes − conduites − vannes − altitude = pression ; une vanne ou une pompe sans effet n'est pas citée. */
    function bilan(t) {
        var b = t.bilan;
        return [
            { signe: '', valeur: b.depart, libelle: 'charge au départ' },
            { signe: '+', valeur: b.pompes, libelle: 'ajoutés par les pompes', facultatif: true },
            { signe: '\u2212', valeur: b.conduites, libelle: 'perdus dans les conduites' },
            { signe: '\u2212', valeur: b.vannes, libelle: 'réduits par les vannes', facultatif: true },
            { signe: '\u2212', valeur: b.altitude, libelle: 'altitude à l\'arrivée' },
            { signe: '=', valeur: b.pression, libelle: 'pression à l\'arrivée' }
        ].filter(function (c) { return !c.facultatif || Math.abs(c.valeur) >= 0.05; });
    }
    function tableau(t) {
        return {
            entetes: ['Nœud', 'Arrivée par', 'Distance (km)', 'Terrain (m)', 'Charge (m)', 'Pression (m)', 'Diamètre (mm)', 'Vitesse (m/s)', 'Perte (m/km)'],
            decimales: [null, null, 2, 1, 1, 1, 0, 2, 1],
            lignes: t.points.map(function (p) {
                var c = conduite(p);
                return [p.id, p.lien ? p.lien.id : '', p.x / 1000, p.terrain, p.charge, p.type === 'junction' ? p.pression : null,
                    c ? p.lien.diametre : null, c ? p.lien.vitesse : null, c ? p.lien.unitaire : null];
            })
        };
    }
    function legende(m, t, seuils) {
        var a = function (test) { return t.points.some(test); };
        var ouvrage = function (type) { return a(function (p) { return p.lien && p.lien.type === type && Math.abs(p.lien.perte) >= 0.5; }); };
        return [
            { forme: 'trait', couleur: jeton('--hp-info-mark'), libelle: 'Ligne piézométrique (charge)' },
            a(function (p) { return etat(m, p) === 'crit'; }) ? { forme: 'trait', couleur: jeton('--hp-crit-mark'), libelle: 'Pression insuffisante' } : null,
            isFinite(seuils.min) && isFinite(seuils.max) ? { forme: 'pave', couleur: 'color-mix(in srgb, ' + jeton('--hp-ok-mark') + ' ' + PLAGE_FOND * 100 + '%, ' + jeton('--hp-bg-surface') + ')', libelle: 'Pression admise : ' + vc(seuils.min) + ' à ' + vc(seuils.max) + ' m au-dessus du terrain' } : null,
            { forme: 'pave', couleur: jeton('--hp-gray-300'), libelle: 'Terrain' },
            ouvrage('pump') ? { forme: 'pompe', couleur: jeton('--hp-info-mark'), libelle: 'Pompe' } : null,
            ouvrage('valve') ? { forme: 'vanne', couleur: jeton('--hp-info-mark'), libelle: 'Vanne' } : null,
            { forme: 'pave', couleur: jeton('--hp-ink-700'), libelle: 'Barre du bas : perte par km, du clair (moins de 1 m) au foncé (plus de 10 m)' }
        ].filter(Boolean);
    }
    function legendeHtml(m, t, seuils) {
        return legende(m, t, seuils).map(function (x) { return '<li><i class="hp-piezo-cle" data-forme="' + x.forme + '" style="background-color:' + x.couleur + '"></i>' + esc(x.libelle) + '</li>'; }).join('');
    }

    // ---------- Graphe : une seule échelle, en mètres ----------
    /* options : { largeur, hauteur (px), police, bulle (élément HTML, facultatif) }. */
    function graphe(svg, m, t, seuils, options) {
        var W = Math.max(300, Math.round(options.largeur)), H = Math.max(300, Math.round(options.hauteur)), police = options.police || 11, etroit = W < 560;
        var g = 14 + police * 2.9, d = 18, haut = police * 3.6, pied = police * 5.6 + 14, bas = H - pied, y2 = bas + 14, h2 = 14, L = t.longueur || 1, pts = t.points;
        var plage = isFinite(seuils.min) && isFinite(seuils.max), encre = jeton('--hp-text-secondary'), noir = jeton('--hp-text'), fond = jeton('--hp-bg-surface');
        var bleu = jeton('--hp-info-mark'), rouge = jeton('--hp-crit-mark'), fin = pts[pts.length - 1];
        svg.textContent = '';
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        svg.setAttribute('aria-label', 'Ligne piézométrique de ' + t.source + ' à ' + t.cible + ', de ' + fr(pts[0].charge) + ' à ' + fr(fin.charge) + ' m de charge');
        var ys = [];
        pts.forEach(function (p) { ys.push(p.charge, p.terrain); if (plage) { ys.push(p.terrain + seuils.min); } });
        var v0 = Math.min.apply(null, ys), v1 = Math.max.apply(null, ys), marge = (v1 - v0) * 0.06 || 1;
        v0 -= marge; v1 += marge;
        var X = function (x) { return g + x / L * (W - g - d); }, Y = function (v) { return haut + (v1 - v) / (v1 - v0) * (bas - haut); };
        var ecrire = function (x, y, texte, ancre, couleur, taille) { return el('text', { x: x, y: y, 'text-anchor': ancre, 'font-size': taille || police, fill: couleur }, svg, texte); };
        var pasY = pasRond(v1 - v0, 5);
        for (var v = Math.ceil(v0 / pasY) * pasY; v <= v1; v += pasY) {
            el('line', { x1: g, x2: W - d, y1: Y(v), y2: Y(v), stroke: jeton('--hp-chart-grid') }, svg);
            ecrire(g - 7, Y(v) + police * 0.36, fr(v, pasY < 1 ? 1 : 0), 'end', encre);
        }
        ecrire(6, police + 4, 'Hauteur (m)', 'start', encre);

        var contour = function (f, retour) {
            return (retour ? pts.slice().reverse() : pts).map(function (p, k) {
                return (k || retour ? 'L' : 'M') + X(p.x).toFixed(1) + ' ' + Math.max(haut, Math.min(bas, Y(f(p)))).toFixed(1);
            }).join('');
        };
        var sol = function (p) { return p.terrain; };
        if (plage) {
            el('path', { d: contour(function (p) { return p.terrain + seuils.max; }) + contour(function (p) { return p.terrain + seuils.min; }, true) + 'Z', fill: jeton('--hp-ok-mark'), 'fill-opacity': PLAGE_FOND }, svg);
            // Ses deux bords ; celui du haut est absent quand la limite sort du graphe.
            [seuils.min, seuils.max].forEach(function (s) {
                pts.forEach(function (p, k) {
                    var a = pts[k - 1];
                    if (k && X(p.x) - X(a.x) > 3 && p.terrain + s <= v1 && a.terrain + s <= v1) { el('line', { x1: X(a.x), y1: Y(a.terrain + s), x2: X(p.x), y2: Y(p.terrain + s), stroke: jeton('--hp-ok-mark'), 'stroke-width': 1.2, 'stroke-dasharray': '5 4' }, svg); }
                });
            });
        }
        el('path', { d: contour(sol) + 'L' + X(L) + ' ' + bas + 'L' + X(0) + ' ' + bas + 'Z', fill: jeton('--hp-gray-300') }, svg);
        el('path', { d: contour(sol), fill: 'none', stroke: jeton('--hp-gray-500'), 'stroke-width': 1.5 }, svg);
        // Bleue ; rouge jusqu'au nœud où la pression manque.
        pts.forEach(function (p, k) {
            if (!k) { return; }
            var a = pts[k - 1], saut = !conduite(p);
            el('line', { x1: X(a.x), y1: Y(a.charge), x2: X(p.x), y2: Y(p.charge), stroke: !saut && etat(m, p) === 'crit' ? rouge : bleu, 'stroke-width': saut ? 2 : 2.6, 'stroke-dasharray': saut ? '3 3' : 'none', 'stroke-linecap': 'round' }, svg);
        });
        pts.forEach(function (p) { if (etat(m, p) === 'crit') { el('circle', { cx: X(p.x), cy: Y(p.charge), r: 4.5, fill: rouge, stroke: fond, 'stroke-width': 2 }, svg); } });

        // Étiquettes : seuls les effets visibles sont écrits, sans en superposer deux.
        var pris = [], ligne = police + 3;
        var poser = function (x, y, texte, gras) {
            var l = texte.length * police * 0.56, x0 = Math.max(g, Math.min(W - d - l, x - l / 2)), yy = y;
            for (var k = 0; k < 9 && pris.some(function (r) { return x0 < r[1] + 6 && x0 + l > r[0] - 6 && Math.abs(yy - r[2]) < ligne; }); k++) { yy -= ligne; }
            if (yy < police * 2.4) { return; }
            pris.push([x0, x0 + l, yy]);
            el('text', { x: x0, y: yy, 'font-size': police, 'font-weight': gras ? 600 : 500, fill: noir, stroke: fond, 'stroke-width': 4, 'paint-order': 'stroke' }, svg, texte);
        };
        poser(X(0) + 40, Y(pts[0].charge) - 12, (pts[0].type === 'tank' ? 'Réservoir ' : 'Bâche ') + t.source + ' · ' + fr(pts[0].charge) + ' m', true);
        pts.forEach(function (p, k) {
            if (!k || conduite(p) || Math.abs(p.lien.perte) < 0.5) { return; }
            var pompe = p.lien.type === 'pump', a = pts[k - 1], x = X(p.x), cy = Y((p.charge + a.charge) / 2);
            el('path', { d: 'M' + (x - 6) + ' ' + (cy + (pompe ? 5 : -5)) + 'l6 ' + (pompe ? -11 : 11) + 'l6 ' + (pompe ? 11 : -11) + 'z', fill: bleu, stroke: fond, 'stroke-width': 2, 'paint-order': 'stroke' }, svg);
            poser(x, Y(Math.max(p.charge, a.charge)) - 9, court(p.lien.id) + ' ' + (p.lien.perte < 0 ? '+' : '\u2212') + fr(Math.abs(p.lien.perte)) + ' m');
        });
        // Pression à l'arrivée : l'écart entre la ligne et le terrain.
        el('line', { x1: X(L), x2: X(L), y1: Y(fin.charge), y2: Y(fin.terrain), stroke: noir, 'stroke-width': 1.5 }, svg);
        [fin.charge, fin.terrain].forEach(function (q) { el('line', { x1: X(L) - 5, x2: X(L) + 5, y1: Y(q), y2: Y(q), stroke: noir, 'stroke-width': 1.5 }, svg); });
        // Sans place entre la ligne et le terrain, la valeur s'écrit au-dessus.
        var serre = Math.abs(Y(fin.charge) - Y(fin.terrain)) < police * 2.6, hautFin = Math.min(Y(fin.charge), Y(fin.terrain));
        el('text', { x: X(L) - (serre ? 0 : 10), y: serre ? hautFin - 11 : Math.min(bas - 4, (Y(fin.charge) + Y(fin.terrain)) / 2 + 4), 'text-anchor': 'end', 'font-size': police + 1, 'font-weight': 600, fill: noir, stroke: fond, 'stroke-width': 4, 'paint-order': 'stroke' }, svg, 'pression ' + fr(fin.pression, 1) + ' m');

        if (plage) { nommerPlage(); }

        /* Nom de la bande, écrit dedans, à droite de préférence, sans toucher la ligne ni une autre étiquette. */
        function nommerPlage() {
            var a = function (x, f) {   // valeur de f à l'abscisse x (pixels), entre deux points du trajet
                var k = 1;
                while (k < pts.length - 1 && X(pts[k].x) < x) { k += 1; }
                var p = pts[k - 1], q = pts[k], e = X(q.x) - X(p.x);
                return f(p) + (e ? Math.max(0, Math.min(1, (x - X(p.x)) / e)) : 1) * (f(q) - f(p));
            };
            var etendue = vc(seuils.min) + ' à ' + vc(seuils.max) + ' m';
            [['Pression admise', 'de ' + etendue + ' au-dessus du terrain'], ['Pression admise', etendue], ['Pression admise : ' + etendue]].some(function (textes) {
                var l = Math.max.apply(null, textes.map(function (x) { return x.length; })) * police * 0.56, h = textes.length * ligne + 4;
                for (var x0 = W - d - l - 8; x0 >= g + 8; x0 -= 12) {
                    var hautB = haut, basB = bas, l0 = Infinity, l1 = -Infinity;
                    for (var n = 0; n <= 12; n++) {
                        var x = x0 + l * n / 12, sol2 = a(x, sol), y = Y(a(x, function (p) { return p.charge; }));
                        hautB = Math.max(hautB, Y(sol2 + seuils.max)); basB = Math.min(basB, Y(sol2 + seuils.min));
                        l0 = Math.min(l0, y); l1 = Math.max(l1, y);
                    }
                    for (var y0 = hautB + 4; y0 + h <= basB - 4; y0 += 6) {
                        var libre = (y0 + h < l0 - 8 || y0 > l1 + 8) && !pris.some(function (r) { return x0 < r[1] + 8 && x0 + l > r[0] - 8 && y0 < r[2] + 6 && y0 + h > r[2] - ligne; });
                        if (libre) {
                            textes.forEach(function (texte, k) { el('text', { x: x0 + l, y: y0 + ligne * (k + 1) - 2, 'text-anchor': 'end', 'font-size': police, 'font-weight': k ? 400 : 600, fill: jeton('--hp-ok-text') }, svg, texte); });
                            return true;
                        }
                    }
                }
                return false;
            });
        }

        // Barre du bas : perte de charge par kilomètre de chaque conduite.
        pts.forEach(function (p, k) {
            if (!k || !conduite(p)) { return; }
            var a = X(pts[k - 1].x), b = X(p.x), classe = CLASSES_PERTE.filter(function (c) { return p.lien.unitaire < c[0]; })[0];
            if (!classe) { return; }
            el('rect', { x: a, y: y2, width: Math.max(0.6, b - a - (b - a > 5 ? 1 : 0)), height: h2, fill: jeton('--hp-ink-700'), 'fill-opacity': classe[1] }, svg);
        });
        var pasX = pasRond(L / 1000, etroit ? 4 : 7);
        for (var q = 0; q <= L / 1000 + 1e-9; q += pasX) { ecrire(X(q * 1000), y2 + h2 + police + 5, fr(q, pasX < 0.1 ? 2 : pasX < 1 ? 1 : 0), q ? 'middle' : 'start', encre); }
        ecrire(W - d, H - 8, 'Distance parcourue par l\'eau (km)', 'end', encre);
        if (!etroit) { ecrire(g, H - 8, 'Barre : perte de charge par km', 'start', encre); }
        if (options.bulle) { survol(svg, m, pts, options.bulle, { X: X, Y: Y, W: W, H: H, haut: haut, bas: y2 + h2, couleur: bleu, fond: fond }); }
    }

    /* Repère et valeurs du point le plus proche, à la souris, au doigt ou aux flèches du clavier. */
    function survol(svg, m, pts, bulle, c) {
        var repere = el('g', { visibility: 'hidden', 'data-repere': '1' }, svg), courant = 0;
        var trait = el('line', { y1: c.haut, y2: c.bas, stroke: jeton('--hp-text-tertiary') }, repere);
        var rond = el('circle', { r: 5, fill: c.couleur, stroke: c.fond, 'stroke-width': 2 }, repere);
        function rang(nom, valeur) { return '<dt>' + nom + '</dt><dd>' + valeur + '</dd>'; }
        function montrer(k) {
            courant = Math.max(0, Math.min(pts.length - 1, k));
            var p = pts[courant], l = p.lien, x = c.X(p.x), cadre = svg.getBoundingClientRect(), gx = x * cadre.width / c.W;
            repere.setAttribute('visibility', 'visible');
            trait.setAttribute('x1', x); trait.setAttribute('x2', x);
            rond.setAttribute('cx', x); rond.setAttribute('cy', c.Y(p.charge));
            bulle.innerHTML = '<strong>' + esc(p.id) + '</strong>' + (p.type !== 'junction' ? (p.type === 'tank' ? 'réservoir' : 'bâche') : p.desservi ? 'nœud desservi' : 'nœud sans abonné')
                + '<dl>' + rang('Charge', fr(p.charge, 1) + ' m') + rang('Terrain', fr(p.terrain, 1) + ' m') + (p.type === 'junction' ? rang('Pression', fr(p.pression, 1) + ' m') : '')
                + (l ? rang('Arrivée par', esc(court(l.id))) : '')
                + (conduite(p) ? (isFinite(l.diametre) ? rang('Diamètre', fr(l.diametre) + ' mm') : '') + rang('Vitesse', fr(l.vitesse, 2) + ' m/s') + (isFinite(l.unitaire) ? rang('Perte', fr(l.unitaire, 1) + ' m/km') : '')
                    : l ? rang(l.type === 'pump' ? 'Pompe' : 'Vanne', (l.perte < 0 ? '+' : '\u2212') + fr(Math.abs(l.perte), 1) + ' m') : '') + '</dl>';
            bulle.hidden = false;
            bulle.style.left = Math.max(0, Math.min(cadre.width - bulle.offsetWidth, gx > cadre.width / 2 ? gx - bulle.offsetWidth - 14 : gx + 14)) + 'px';
        }
        svg.onpointermove = function (ev) {
            var r = svg.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * c.W, y = (ev.clientY - r.top) / r.height * c.H, choisi = 0, mieux = Infinity;
            // Deux points d'un même ouvrage sont à la même distance : la hauteur les départage.
            pts.forEach(function (p, k) { var e = Math.abs(c.X(p.x) - x) + Math.abs(c.Y(p.charge) - y) * 0.02; if (e < mieux) { mieux = e; choisi = k; } });
            montrer(choisi);
        };
        svg.onpointerleave = svg.onblur = function () { repere.setAttribute('visibility', 'hidden'); bulle.hidden = true; };
        svg.onkeydown = function (ev) { var s = { ArrowRight: 1, ArrowLeft: -1 }[ev.key]; if (s) { ev.preventDefault(); ev.stopPropagation(); montrer(courant + s); } };
    }

    window.HPAnalysePiezo = { graphe: graphe, phrase: phrase, bilan: bilan, pertes: pertes, tableau: tableau, legende: legende, legendeHtml: legendeHtml, etat: etat, nomSource: nomSource, fr: fr, vc: vc };
}());
