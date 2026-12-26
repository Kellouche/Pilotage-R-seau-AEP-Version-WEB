/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-26
 * Objet : Plan du réseau (SVG) et courbe de pression du nœud le plus défavorable ; mise en évidence
 *         de conduites (surligner) et d'un élément (cibler) pour la page de résultats ; infobulles
 *         des éléments selon le mode du plan (pression, vitesse, topologie) et couleur distincte
 *         des jonctions en topologie ; réservoir carré, bâche en losange ; repères des pompes et
 *         des vannes sur demande (options.symboles).
 *         Lecture seule : coordonnées de /network_data/<projet>, statistiques et séries de
 *         /get_project_results/<projet>, seuils = paramètres réellement utilisés par le calcul.
 *         Couleurs : jetons --hp-carte-* (ou --hp-carte-papier-* à l'impression) et --hp-chart-*. Aucune valeur inventée :
 *         sans résultat, le plan reste neutre.
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';

    function el(nom, attrs, parent) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs || {}).forEach(function (k) {
            if (attrs[k] !== '' && attrs[k] !== null && attrs[k] !== undefined) { e.setAttribute(k, attrs[k]); }
        });
        if (parent) { parent.appendChild(e); }
        return e;
    }

    function infobulle(parent, texte) {
        var t = el('title', {}, parent);
        t.textContent = texte;
    }

    function jeton(nom) {
        return getComputedStyle(document.documentElement).getPropertyValue(nom).trim();
    }

    // Un formateur par nombre de décimales : toLocaleString en recrée un à chaque appel (des secondes sur un grand réseau).
    var formateurs = {};
    function formateur(n) {
        return formateurs[n] || (formateurs[n] = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: n, maximumFractionDigits: n }));
    }
    function fr(v, n) {
        if (v === null || v === undefined || !isFinite(v)) { return '—'; }
        return formateur(n || 0).format(Number(v));
    }

    function nombre(v, defaut) {
        var x = parseFloat(v);
        return isFinite(x) ? x : defaut;
    }

    /* Assemble le modèle d'affichage à partir des deux réponses du serveur. */
    function preparer(reseau, resultats) {
        reseau = reseau || {};
        resultats = resultats || {};
        var sim = resultats.simulation || {};
        var params = resultats.params_used || {};
        var pression = sim.node_pressure_stats || {};
        var vitesse = sim.link_velocity_stats || {};
        var coords = reseau.coordinates || {};

        // Même jugement que les compteurs : la plage du projet ne vaut que pour les abonnés (hp-lecture.js).
        var L = window.HPLecture, lecture = L ? L.preparer(reseau, resultats) : null;
        var noeuds = (reseau.nodes || []).map(function (n) {
            var c = coords[n.id] || n, p = pression[n.id] || null;
            return { id: String(n.id), x: nombre(c.x, 0), y: nombre(c.y, 0), t: n.type, p: p, e: lecture && p && n.type === 'junction' ? L.juger(lecture, n.id, p.min, p.max) : null };
        });
        var legendes = lecture ? L.legendes(lecture) : { bas: '', haut: '' };
        var liens = (reseau.links || []).map(function (l) {
            return { id: String(l.id), a: String(l.from), b: String(l.to), t: l.type, v: vitesse[l.id] || null };
        });
        var pire = resultats.summary && resultats.summary.worst_node != null ? String(resultats.summary.worst_node) : null;
        var series = sim.node_pressure_ts || {};
        return {
            noeuds: noeuds,
            liens: liens,
            pire: pire,
            heures: sim.time_hours || [],
            seriePire: pire && Array.isArray(series[pire]) ? series[pire] : [],
            avecResultats: Object.keys(pression).length > 0,
            seuils: {
                min: nombre(params.seuil, NaN),
                max: nombre(params.seuil_max, NaN),
                bas: legendes.bas, haut: legendes.haut,
                vmin: nombre(params.seuil_vitesse_min, NaN),
                vmax: nombre(params.seuil_vitesse_max, NaN)
            }
        };
    }

    function etatNoeud(n, s) {
        if (!n.p || n.p.max === undefined || n.t !== 'junction') { return 'neutre'; }
        if (n.e) { return n.e === 'douteux' ? 'warn' : n.e; }
        if (n.p.min < s.min) { return 'crit'; }
        if (n.p.max > s.max) { return 'warn'; }
        return 'ok';
    }

    function etatLien(l, s) {
        if (l.t === 'pump') { return 'pompe'; }
        var v = l.v && l.v.max;
        if (v === undefined || v === null) { return 'neutre'; }
        if (v > s.vmax) { return 'crit'; }
        if (v < s.vmin) { return 'faible'; }
        return 'ok';
    }

    /* Repère au milieu d'un ouvrage trop court pour être vu : pompe (triangle), vanne (nœud papillon). */
    function symbole(parent, type, x, y, r, couleur, fond) {
        var t = r * 1.7;
        var points = type === 'pump' ? [[-t, -t], [t, 0], [-t, t]] : [[-t, -t * 0.7], [t, t * 0.7], [t, -t * 0.7], [-t, t * 0.7]];
        var forme = el('polygon', {
            class: 'hp-carte-symbole', fill: couleur, stroke: fond, 'stroke-width': 1.2,
            points: points.map(function (p) { return (x + p[0]).toFixed(2) + ',' + (y + p[1]).toFixed(2); }).join(' ')
        }, parent);
        forme.style.transformBox = 'fill-box';
        forme.style.transformOrigin = 'center';
    }

    /* Plan du réseau. options.mode : 'pression' | 'vitesse' | 'neutre'. */
    function dessiner(svg, modele, options) {
        options = options || {};
        while (svg.firstChild) { svg.removeChild(svg.firstChild); }
        if (!modele.noeuds.length) { return { surpression: 0, souspression: 0, vitesse: 0 }; }

        var p = options.palette || '--hp-carte-';   // '--hp-carte-papier-' : plan imprimé sur fond clair
        var c = {
            fond: jeton(p + 'fond'), lien: jeton(p + 'lien'), noeud: jeton(p + 'noeud'),
            jonction: jeton(p + 'jonction'),
            ok: jeton(p + 'ok'), warn: jeton(p + 'warn'), crit: jeton(p + 'crit'),
            faible: jeton(p + 'faible'), pompe: jeton(p + 'pompe'), vanne: jeton(p + 'vanne'), reservoir: jeton(p + 'reservoir')
        };
        var s = modele.seuils;
        var rayon = options.rayon || 5;
        var epaisseur = options.epaisseur || 2.2;
        var mode = modele.avecResultats ? (options.mode || 'pression') : 'neutre';

        var pos = {};
        modele.noeuds.forEach(function (n) { pos[n.id] = n; });
        var xs = modele.noeuds.map(function (n) { return n.x; });
        var ys = modele.noeuds.map(function (n) { return n.y; });
        var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
        var minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
        var etendueX = (maxX - minX) || 1, etendueY = (maxY - minY) || 1;
        var L = 1000, H = Math.max(200, 1000 * etendueY / etendueX), m = 30;
        svg.setAttribute('viewBox', (-m) + ' ' + (-m) + ' ' + (L + 2 * m) + ' ' + (H + 2 * m));
        svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
        svg.hpRepere = { L: L, H: H };   // étendue du réseau dans le repère du plan (hp-plan-outils.js)
        svg.hpCadre = { minX: minX, minY: minY, etendueX: etendueX, etendueY: etendueY, L: L, H: H };
        var px = function (x) { return (x - minX) / etendueX * L; };
        var py = function (y) { return H - (y - minY) / etendueY * H; };

        var gl = el('g', {}, svg), gn = el('g', {}, svg), gs = el('g', { 'pointer-events': 'none' }, svg);
        var compte = { surpression: 0, souspression: 0, vitesse: 0 };

        modele.liens.forEach(function (l) {
            var a = pos[l.a], b = pos[l.b];
            if (!a || !b) { return; }
            var e = mode === 'vitesse' ? etatLien(l, s) : (l.t === 'pump' ? 'pompe' : 'neutre');
            if (etatLien(l, s) === 'crit') { compte.vitesse += 1; }
            var trait = el('line', {
                'data-id': l.id,
                x1: px(a.x), y1: py(a.y), x2: px(b.x), y2: py(b.y),
                stroke: { crit: c.crit, faible: c.faible, ok: c.ok, pompe: c.pompe, neutre: c.lien }[e],
                'stroke-width': e === 'pompe' ? epaisseur * 2.2 : (e === 'crit' ? epaisseur * 1.6 : epaisseur),
                'stroke-linecap': 'round',
                'stroke-dasharray': e === 'faible' ? '4 5' : ''
            }, gl);
            var texte = ({ pump: 'Pompe ', valve: 'Vanne ' }[l.t] || 'Conduite ') + l.id;
            if (mode === 'vitesse' && l.v && l.t !== 'pump') { texte += ' · vitesse max ' + fr(l.v.max, 2) + ' m/s'; }
            infobulle(trait, texte);
            if (options.symboles && (l.t === 'pump' || l.t === 'valve')) {
                symbole(gs, l.t, (px(a.x) + px(b.x)) / 2, (py(a.y) + py(b.y)) / 2, rayon, l.t === 'pump' ? c.pompe : c.vanne, c.fond);
            }
        });

        modele.noeuds.forEach(function (n) {
            var x = px(n.x), y = py(n.y);
            if (n.t !== 'junction') {
                var r = rayon * 2.6;
                var bloc = el('rect', { 'data-id': n.id, x: x - r / 2, y: y - r / 2, width: r, height: r, rx: 2, fill: c.reservoir, stroke: c.fond, 'stroke-width': 2 }, gn);
                if (n.t === 'reservoir') { bloc.setAttribute('data-losange', '1'); bloc.style.transformBox = 'fill-box'; bloc.style.transformOrigin = 'center'; bloc.style.transform = 'rotate(45deg)'; }
            infobulle(bloc, (n.t === 'tank' ? 'Réservoir ' : 'Bâche ') + n.id);
                return;
            }
            var etat = etatNoeud(n, s);
            if (etat === 'warn') { compte.surpression += 1; }
            if (etat === 'crit') { compte.souspression += 1; }
            var affiche = mode === 'pression' ? etat : 'neutre';
            var point = el('circle', {
                'data-id': n.id,
                cx: x, cy: y, r: affiche === 'warn' || affiche === 'crit' ? rayon * 1.5 : rayon,
                fill: { crit: c.crit, warn: c.warn, ok: c.ok, neutre: c.jonction }[affiche],
                stroke: c.fond, 'stroke-width': 1.5
            }, gn);
            infobulle(point, 'Nœud ' + n.id + (mode === 'pression' && n.p ? ' · pression au sol ' + fr(n.p.min, 1) + ' à ' + fr(n.p.max, 1) + ' m' : ''));
            if (options.marquer && mode === 'pression' && n.id === modele.pire) {
                el('circle', { cx: x, cy: y, r: rayon * 4, fill: 'none', stroke: c.warn, 'stroke-width': 2, 'pointer-events': 'none' }, gn);
            }
        });
        return compte;
    }

    /* Courbe de pression du nœud le plus défavorable, plage admissible grisée. */
    function courbe(svg, modele) {
        while (svg.firstChild) { svg.removeChild(svg.firstChild); }
        var serie = modele.seriePire, h = modele.heures, s = modele.seuils;
        if (!serie.length || serie.length !== h.length) { return false; }
        var W = 600, Hh = 220, g = 40, d = 10, t = 12, b = 26;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + Hh);
        var haut = Math.max(s.max * 1.15, Math.max.apply(null, serie) * 1.05);
        var bas = Math.min(0, Math.min.apply(null, serie));
        var dureeH = (h[h.length - 1] - h[0]) || 1;
        var X = function (i) { return g + (h[i] - h[0]) / dureeH * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas)) * (Hh - t - b); };
        var c = {
            bande: jeton('--hp-ok-bg'), grille: jeton('--hp-chart-grid'), axe: jeton('--hp-chart-ink-secondary'),
            ligne: jeton('--hp-accent'), alerte: jeton('--hp-warn-mark'), crit: jeton('--hp-crit-mark')
        };
        el('rect', { x: g, y: Y(s.max), width: W - g - d, height: Y(s.min) - Y(s.max), fill: c.bande }, svg);
        var pasV = haut > 120 ? 40 : 20;
        for (var v = 0; v <= haut; v += pasV) {
            el('line', { x1: g, x2: W - d, y1: Y(v), y2: Y(v), stroke: c.grille, 'stroke-width': 1 }, svg);
            var tv = el('text', { x: g - 6, y: Y(v) + 4, 'text-anchor': 'end', 'font-size': 11, fill: c.axe }, svg);
            tv.textContent = v;
        }
        var pasH = dureeH > 48 ? 24 : 6;
        for (var hh = Math.ceil(h[0]); hh <= h[h.length - 1]; hh += pasH) {
            var xh = g + (hh - h[0]) / dureeH * (W - g - d);
            var th = el('text', { x: xh, y: Hh - 8, 'text-anchor': 'middle', 'font-size': 11, fill: c.axe }, svg);
            th.textContent = hh + ' h';
        }
        el('path', {
            d: serie.map(function (val, i) { return (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(val).toFixed(1); }).join(' '),
            fill: 'none', stroke: c.ligne, 'stroke-width': 2, 'stroke-linejoin': 'round'
        }, svg);
        serie.forEach(function (val, i) {
            var hors = val > s.max ? c.alerte : (val < s.min ? c.crit : null);
            var point = el('circle', { cx: X(i), cy: Y(val), r: hors ? 4 : 8, fill: hors || 'transparent' }, svg);
            infobulle(point, fr(h[i], 2) + ' h · ' + fr(val, 1) + ' m');
        });
        return true;
    }


    /* Superpose des chemins colorés (branches critiques, profils) au plan déjà dessiné.
       series = [{ id, noeuds: [id...], libelle, etiquette, couleur }]. Les étiquettes des
       terminaux restent dans le cadre et ne se chevauchent pas. Retourne les entrées de légende. */
    function superposer(svg, modele, series, options) {
        options = options || {};
        var cadre = svg.hpCadre;
        if (!cadre) { return []; }
        var pos = {};
        modele.noeuds.forEach(function (n) { pos[n.id] = n; });
        var px = function (x) { return (x - cadre.minX) / cadre.etendueX * cadre.L; };
        var py = function (y) { return cadre.H - (y - cadre.minY) / cadre.etendueY * cadre.H; };
        var couche = el('g', { class: 'hp-carte-chemins' }, svg);
        var legendes = [];
        var couleurs = ['#ff6b5e', '#ffb547', '#35c3cf', '#c084fc', '#8fa7be', '#f472b6', '#a3e635', '#fb923c',
            '#60a5fa', '#34d399', '#facc15', '#e879f9', '#f87171', '#22d3ee', '#a78bfa', '#4ade80'];

        (series || []).forEach(function (serie, i) {
            var points = (serie.noeuds || []).filter(function (id) { return pos[id]; });
            if (points.length < 2) { return; }
            var couleur = serie.couleur || couleurs[i % couleurs.length];
            var trace = el('polyline', {
                points: points.map(function (id) { return px(pos[id].x).toFixed(1) + ',' + py(pos[id].y).toFixed(1); }).join(' '),
                fill: 'none', stroke: couleur, 'stroke-width': options.epaisseur || 3.4,
                'stroke-linejoin': 'round', 'stroke-linecap': 'round', 'data-id': serie.id
            }, couche);
            var infobulleSerie = el('title', {}, trace);
            infobulleSerie.textContent = serie.libelle || serie.id;

            var terminal = points[points.length - 1];
            var etiquette = el('text', {
                'data-etiquette': '1', 'data-tx': px(pos[terminal].x), 'data-ty': py(pos[terminal].y), 'font-weight': 600,
                fill: options.couleurTexte || '#e5e7eb', stroke: options.couleurHalo || '#0b1220', 'paint-order': 'stroke'
            }, couche);
            etiquette.textContent = serie.etiquette || serie.id;

            legendes.push({ id: serie.id, couleur: couleur, libelle: serie.libelle || serie.id });
        });
        placerEtiquettes(svg);
        return legendes;
    }

    /* Étiquettes des terminaux : 11 px à l'écran quel que soit le zoom, dans la partie visible, sans chevauchement ; un trait
       les relie au terminal quand elles s'en éloignent. Sans place libre, l'étiquette est masquée : la légende nomme le chemin.
       Rappelé par hp-plan-outils.js à chaque changement de vue ou de taille du plan. */
    function placerEtiquettes(svg) {
        var textes = Array.prototype.slice.call(svg.querySelectorAll('text[data-etiquette]')), vue = svg.viewBox.baseVal, cadre = svg.getBoundingClientRect();
        svg.querySelectorAll('line[data-rappel]').forEach(function (l) { l.remove(); });
        if (!textes.length || !cadre.width || !vue || !vue.width) { return; }
        var u = 1 / Math.min(cadre.width / vue.width, cadre.height / vue.height);   // un pixel, en unités du plan
        var mx = (cadre.width * u - vue.width) / 2, my = (cadre.height * u - vue.height) / 2, bord = 3 * u;
        var x0 = vue.x - mx + bord, x1 = vue.x + vue.width + mx - bord, y0 = vue.y - my + bord, y1 = vue.y + vue.height + my - bord;
        var bouts = textes.map(function (e) { return { x: Number(e.dataset.tx), y: Number(e.dataset.ty) }; }), places = [];
        textes.forEach(function (e, i) {
            var t = bouts[i], h = 14 * u, place = null, ecart = 2 * u;
            e.removeAttribute('display');
            e.setAttribute('font-size', 11 * u);
            e.setAttribute('stroke-width', 3 * u);
            var w = e.getComputedTextLength() || e.textContent.length * 6.4 * u;
            var libre = function (b, strict) {
                return b.x >= x0 && b.x + w <= x1 && b.y >= y0 && b.y + h <= y1
                    && !places.some(function (r) { return b.x < r.x + r.w + ecart && b.x + w + ecart > r.x && b.y < r.y + h + ecart && b.y + h + ecart > r.y; })
                    && !(strict && bouts.some(function (q) { return q.x > b.x - ecart && q.x < b.x + w + ecart && q.y > b.y - ecart && q.y < b.y + h + ecart; }));
            };
            // Terminal hors de la vue : rien à nommer. Sinon, cercles de plus en plus larges autour de lui.
            if (t.x >= x0 && t.x <= x1 && t.y >= y0 && t.y <= y1) {
                [true, false].some(function (strict) {
                    for (var d = 8; d <= 120 && !place; d += 14) {
                        var r = d * u, haut = t.y - r - h, bas = t.y + r, mi = t.y - h / 2, droite = t.x + r, gauche = t.x - r - w, centre = t.x - w / 2;
                        place = [[droite, mi], [gauche, mi], [droite, haut], [droite, bas], [gauche, haut], [gauche, bas], [centre, haut], [centre, bas]]
                            .map(function (c) { return { x: c[0], y: c[1], w: w }; }).filter(function (b) { return libre(b, strict); })[0] || null;
                    }
                    return place;
                });
            }
            if (!place) { e.setAttribute('display', 'none'); return; }
            places.push(place);
            // Ancrée du côté du terminal : dans une image exportée, la police peut être plus étroite.
            var cote = place.x + w <= t.x ? 1 : place.x >= t.x ? 0 : 0.5;
            e.setAttribute('text-anchor', cote === 1 ? 'end' : cote ? 'middle' : 'start');
            e.setAttribute('x', place.x + cote * w);
            e.setAttribute('y', place.y + 11 * u);
            var ax = Math.max(place.x, Math.min(place.x + w, t.x)), ay = Math.max(place.y, Math.min(place.y + h, t.y));
            if (Math.hypot(ax - t.x, ay - t.y) > 14 * u) {
                el('line', { 'data-rappel': '1', x1: t.x, y1: t.y, x2: ax, y2: ay, stroke: e.getAttribute('fill'), 'stroke-width': u, 'stroke-opacity': 0.7 }, e.parentNode);
            }
        });
    }

    /* Surligne des conduites du plan : etats = { id: 'crit' | 'warn' }, actifs = { id: true } (les
       autres conduites surlignées sont estompées) ; appel sans état : retour au dessin neutre. */
    function surligner(svg, etats, actifs) {
        var c = { crit: jeton('--hp-carte-crit'), warn: jeton('--hp-carte-warn'), lien: jeton('--hp-carte-lien') };
        svg.querySelectorAll('line[data-surligne]').forEach(function (l) {
            l.removeAttribute('data-surligne');
            l.setAttribute('stroke', c.lien);
            l.setAttribute('stroke-width', l.dataset.epaisseur || 2);
            l.removeAttribute('stroke-opacity');
        });
        Object.keys(etats || {}).forEach(function (id) {
            var l = svg.querySelector('line[data-id="' + CSS.escape(id) + '"]');
            if (!l) { return; }
            if (!l.dataset.epaisseur) { l.dataset.epaisseur = l.getAttribute('stroke-width'); }
            var actif = !actifs || actifs[id];
            l.setAttribute('data-surligne', etats[id]);
            l.setAttribute('stroke', c[etats[id]] || c.warn);
            l.setAttribute('stroke-width', etats[id] === 'crit' ? 6 : (actif ? 3.6 : 2.4));
            l.setAttribute('stroke-opacity', actif ? 1 : 0.35);
            l.parentNode.appendChild(l);
        });
    }

    /* Cercles de visée autour d'un nœud ou du milieu d'une conduite (un seul à la fois). */
    function cibler(svg, id) {
        var ancien = svg.querySelector('.hp-carte-cible');
        if (ancien) { ancien.remove(); }
        var e = id ? svg.querySelector('[data-id="' + CSS.escape(String(id)) + '"]') : null;
        if (!e) { return false; }
        var cx, cy;
        if (e.tagName === 'line') {
            cx = (+e.getAttribute('x1') + +e.getAttribute('x2')) / 2;
            cy = (+e.getAttribute('y1') + +e.getAttribute('y2')) / 2;
        } else if (e.tagName === 'rect') {
            cx = +e.getAttribute('x') + +e.getAttribute('width') / 2;
            cy = +e.getAttribute('y') + +e.getAttribute('height') / 2;
        } else {
            cx = +e.getAttribute('cx');
            cy = +e.getAttribute('cy');
        }
        var g = el('g', { class: 'hp-carte-cible', 'pointer-events': 'none' }, svg);
        var trait = jeton('--hp-rail-text-strong');
        el('circle', { cx: cx, cy: cy, r: 22, fill: 'none', stroke: trait, 'stroke-width': 2.5 }, g);
        el('circle', { cx: cx, cy: cy, r: 34, fill: 'none', stroke: trait, 'stroke-opacity': 0.35, 'stroke-width': 1.5 }, g);
        if (svg.hpOutils && svg.hpOutils.montrer) { svg.hpOutils.montrer([[cx, cy]]); }   // plan agrandi : l'élément choisi revient à l'écran
        return true;
    }

    /* Anneaux persistants autour des éléments marqués (points de mesure ajoutés au terrain). */
    function marquer(svg, ids) {
        Array.prototype.forEach.call(svg.querySelectorAll('.hp-carte-marque'), function (g) { g.remove(); });
        var couleur = jeton('--hp-carte-ok'), vus = {};
        (ids || []).forEach(function (id) {
            id = String(id || '');
            if (!id || vus[id]) { return; }
            vus[id] = true;
            var e = svg.querySelector('[data-id="' + CSS.escape(id) + '"]');
            if (!e) { return; }
            var cx, cy;
            if (e.tagName === 'line') {
                cx = (+e.getAttribute('x1') + +e.getAttribute('x2')) / 2;
                cy = (+e.getAttribute('y1') + +e.getAttribute('y2')) / 2;
            } else if (e.tagName === 'rect') {
                cx = +e.getAttribute('x') + +e.getAttribute('width') / 2;
                cy = +e.getAttribute('y') + +e.getAttribute('height') / 2;
            } else {
                cx = +e.getAttribute('cx');
                cy = +e.getAttribute('cy');
            }
            var g = el('g', { class: 'hp-carte-marque', 'pointer-events': 'none' }, svg);
            el('circle', { cx: cx, cy: cy, r: 14, fill: 'none', stroke: couleur, 'stroke-width': 2 }, g);
        });
    }

    window.HPCarte = { preparer: preparer, dessiner: dessiner, superposer: superposer, placerEtiquettes: placerEtiquettes, courbe: courbe, surligner: surligner, cibler: cibler, marquer: marquer, fr: fr, etatNoeud: etatNoeud, etatLien: etatLien };
}());
