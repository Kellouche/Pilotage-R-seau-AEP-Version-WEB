/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-26
 * Objet : Outils des plans de la vue résultats (window.HPPlanOutils) : grille graduée en
 *         coordonnées du modèle (axes x et y), barre d'outils (zoom avant, zoom arrière, vue
 *         d'ensemble, échelle graphique, position du curseur en x et y), déplacement du plan à la
 *         souris (glisser) et zoom Ctrl + molette centré sur le curseur. Le plan est dessiné par
 *         hp-carte.js (svg.hpRepere) ; les coordonnées affichées sont celles du fichier .inp.
 *         Coordonnées en pieds (modèle américain) : axes en pieds, échelle graphique en mètres.
 *         Un élément choisi hors de la vue agrandie y est amené, sans changer le zoom (svg.hpOutils.montrer).
 *         Barres de défilement facultatives : [data-role="defil-x"] et [data-role="defil-y"].
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';
    var ZOOM_MAX = 40, PAS = 1.5, PIED = 0.3048;

    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }
    // Un formateur par nombre de décimales : toLocaleString en recrée un à chaque appel (des secondes sur un grand réseau).
    var formateurs = {};
    function formateur(n) {
        return formateurs[n] || (formateurs[n] = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: n, maximumFractionDigits: n }));
    }
    function fr(v, n) { return formateur(n || 0).format(Number(v)); }
    function el(nom, attrs, parent) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        if (parent) { parent.appendChild(e); }
        return e;
    }
    /* Pas « rond » (1, 2 ou 5 × 10^k) proche de la valeur demandée. */
    function pasRond(brut) {
        var p = Math.pow(10, Math.floor(Math.log10(brut))), r = brut / p;
        return (r < 1.5 ? 1 : (r < 3.5 ? 2 : (r < 7.5 ? 5 : 10))) * p;
    }
    function decimales(pas) { return pas >= 1 ? 0 : Math.min(3, Math.ceil(-Math.log10(pas))); }

    /* Règle d'unité : rapport médian longueur de conduite / distance sur le plan ≈ 1 → « m ».
       Même règle que core.plot_layout.unite_plan. coordonnees = { id: {x, y} },
       liens = [{ id, from, to }], segments = [{ pipe_id, length_m }]. unitesUs : modèle en pieds, dont les
       longueurs sont déjà converties en mètres → « pi » si le rapport vaut 0,3048 à 10 % près. */
    function unite(coordonnees, liens, segments, unitesUs) {
        var co = coordonnees || {}, parId = {};
        (liens || []).forEach(function (l) { parId[String(l.id)] = l; });
        var rapports = [];
        (segments || []).forEach(function (sg) {
            var l = parId[String(sg.pipe_id)], a = l && co[l.from], b = l && co[l.to];
            var dist = a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
            var longueur = Number(sg.length_m);
            if (dist > 0 && longueur > 0) { rapports.push(longueur / dist); }
        });
        rapports.sort(function (a, b) { return a - b; });
        var med = rapports.length ? rapports[Math.floor(rapports.length / 2)] : NaN;
        if (unitesUs && med > 0.9 * PIED && med < 1.1 * PIED) { return 'pi'; }
        return med > 0.9 && med < 1.1 ? 'm' : '';
    }

    /* Repère : plan (unités du viewBox) ↔ coordonnées du modèle. brut = { minX, maxX, minY, maxY }
       des coordonnées du .inp ; sans elles, le plan est gradué dans ses propres unités. */
    function repere(svg, brut, unite) {
        var R = svg.hpRepere || { L: 1000, H: 1000 };
        var ok = brut && isFinite(brut.minX) && brut.maxX > brut.minX;
        var k = ok ? (brut.maxX - brut.minX) / R.L : 1;
        return {
            x: function (u) { return ok ? brut.minX + u * k : u; },
            y: function (v) { return ok ? brut.minY + (R.H - v) * k : R.H - v; },
            k: k,
            unite: ok ? (unite || '') : ''
        };
    }

    function equiper(scene, svg, brut, unite) {
        var barre = scene.querySelector('[data-role="barre"]');
        if (!barre || !svg.getAttribute('viewBox')) { return null; }
        var base = svg.getAttribute('viewBox').split(/\s+/).map(Number);
        var vue = base.slice();
        var rep = repere(svg, brut, unite);
        var grille = el('g', { class: 'hp-plan-grille', 'pointer-events': 'none' });
        svg.insertBefore(grille, svg.firstChild);
        var c = { trait: jeton('--hp-carte-lien'), texte: jeton('--hp-carte-texte'), fond: jeton('--hp-carte-fond') };
        var sortieEchelle = barre.querySelector('[data-role="echelle"]');
        var traitEchelle = barre.querySelector('[data-role="echelle-trait"]');
        var sortieCurseur = barre.querySelector('[data-role="curseur"]');
        var sortieZoom = barre.querySelector('[data-role="zoom"]');

        function pixelsParUnite() {
            var b = svg.getBoundingClientRect();
            return b.width ? Math.min(b.width / vue[2], b.height / vue[3]) : 0;
        }
        function texteCurseur(u, v, dec) { return 'x ' + fr(rep.x(u), dec) + ' · y ' + fr(rep.y(v), dec) + (rep.unite ? ' ' + rep.unite : ''); }
        /* Place des coordonnées réservée d'avance (zoom maximal compris) : le survol ne change pas la mise en page.
           Elle ne fait que grandir, pour ne pas osciller avec la taille du plan. */
        var reserve = 0;
        function reserverCurseur() {
            var dec = decimales(rep.k * base[2] / vue[2] / (pixelsParUnite() * ZOOM_MAX));
            var n = Math.max(texteCurseur(base[0], base[1], dec).length, texteCurseur(base[0] + base[2], base[1] + base[3], dec).length);
            if (n > reserve) { reserve = n; sortieCurseur.style.minWidth = 'min(100%, ' + n + 'ch)'; }
        }
        /* Grille : lignes aux valeurs rondes des coordonnées du modèle, libellés sur les bords. */
        function dessinerGrille() {
            grille.textContent = '';
            var ppu = pixelsParUnite();
            if (!ppu) { return; }
            reserverCurseur();
            window.HPCarte.placerEtiquettes(svg);   // suivent la vue et la taille du plan, comme la grille
            var parPixel = 1 / ppu, police = 10.5 * parPixel;
            var pas = pasRond(rep.k * 90 * parPixel), dec = decimales(pas);
            // Vue étroite : écarter les graduations pour que les libellés ne se chevauchent pas (borné).
            for (var essai = 0; essai < 12 && pas / rep.k * ppu < 90; essai++) { pas = pasRond(pas * 3); dec = decimales(pas); }
            // Partie réellement visible : le cadre peut être plus large ou plus haut que la vue.
            var cadre = svg.getBoundingClientRect();
            var mx = Math.max(0, (cadre.width / ppu - vue[2]) / 2), my = Math.max(0, (cadre.height / ppu - vue[3]) / 2);
            var x0 = vue[0] - mx, y0 = vue[1] - my, x1 = vue[0] + vue[2] + mx, y1 = vue[1] + vue[3] + my;
            var depart = Math.ceil(rep.x(x0) / pas) * pas, coin = (depart - rep.x(0)) / rep.k < x0 + 62 * parPixel;   // coin bas gauche déjà pris par la première abscisse
            for (var vx = depart; (vx - rep.x(0)) / rep.k <= x1; vx += pas) {
                var u = (vx - rep.x(0)) / rep.k;
                el('line', { x1: u, x2: u, y1: y0, y2: y1, stroke: c.trait, 'stroke-opacity': 0.35, 'stroke-width': parPixel, 'stroke-dasharray': (3 * parPixel) + ' ' + (4 * parPixel) }, grille);
                // Libellé du bord droit ancré à la fin pour ne jamais déborder du plan.
                var auBord = u > x1 - 45 * parPixel;
                el('text', {
                    x: auBord ? u - 3 * parPixel : u + 3 * parPixel,
                    y: y1 - 4 * parPixel,
                    'font-size': police,
                    'text-anchor': auBord ? 'end' : 'start',
                    fill: c.texte
                }, grille).textContent = fr(vx, dec);
            }
            var hautModele = rep.y(y0), basModele = rep.y(y1);
            for (var vy = Math.ceil(basModele / pas) * pas; vy <= hautModele; vy += pas) {
                var v = (rep.y(0) - vy) / rep.k;
                el('line', { x1: x0, x2: x1, y1: v, y2: v, stroke: c.trait, 'stroke-opacity': 0.35, 'stroke-width': parPixel, 'stroke-dasharray': (3 * parPixel) + ' ' + (4 * parPixel) }, grille);
                if (coin && v > y1 - 16 * parPixel) { continue; }
                el('text', { x: x0 + 4 * parPixel, y: v - 3 * parPixel, 'font-size': police, fill: c.texte }, grille).textContent = fr(vy, dec);
            }
            el('text', { x: x1 - 4 * parPixel, y: y0 + 12 * parPixel, 'font-size': police, 'text-anchor': 'end', fill: c.texte }, grille)
                .textContent = 'x, y' + (rep.unite ? ' (' + (rep.unite === 'pi' ? 'pieds' : rep.unite) + ')' : ' (unités du plan)') + ' · maille ' + fr(pas, dec) + (rep.unite ? ' ' + rep.unite : '');
            // Échelle graphique : longueur ronde proche de 80 px.
            var enMetres = rep.unite === 'pi' ? PIED : 1, uniteEchelle = rep.unite === 'pi' ? 'm' : rep.unite;
            var longueur = pasRond(rep.k * enMetres * 80 * parPixel);
            traitEchelle.style.width = (longueur / enMetres / rep.k * ppu).toFixed(1) + 'px';
            sortieEchelle.textContent = longueur >= 1000 && uniteEchelle === 'm' ? fr(longueur / 1000, decimales(longueur / 1000)) + ' km' : fr(longueur, decimales(longueur)) + (uniteEchelle ? ' ' + uniteEchelle : ' u.');
        }
        /* Taille des symboles : grossit moins vite que le zoom, pour garder un plan lisible. */
        function symboles(z) {
            var f = Math.pow(z, 0.75);
            svg.querySelectorAll('line[data-id], circle').forEach(function (e) {
                if (e.tagName === 'line') { e.style.strokeWidth = (parseFloat(e.getAttribute('stroke-width')) || 2) / f; }
                else { e.style.r = (parseFloat(e.getAttribute('r')) || 3) / f; e.style.strokeWidth = (parseFloat(e.getAttribute('stroke-width')) || 1) / f; }
            });
            svg.querySelectorAll('rect[data-id], .hp-carte-symbole').forEach(function (e) {
                e.style.transformBox = 'fill-box';
                e.style.transformOrigin = 'center';
                e.style.transform = 'scale(' + (1 / f) + ')' + (e.dataset.losange ? ' rotate(45deg)' : '');
            });
        }
        function appliquer() {
            svg.setAttribute('viewBox', vue.join(' '));
            var z = base[2] / vue[2];
            symboles(z);
            dessinerGrille();
            sortieZoom.textContent = '×' + fr(z, z < 10 ? 1 : 0);
            svg.style.touchAction = z > 1.01 ? 'none' : '';
            svg.classList.toggle('is-zoome', z > 1.01);
            regler();
        }
        /* Barres de défilement : position de la vue dans l'étendue du plan, longueur du curseur = part visible. */
        var barres = [['x', 0, 2], ['y', 1, 3]].map(function (a) {
            var champ = scene.querySelector('[data-role="defil-' + a[0] + '"]');
            if (champ) {
                champ.addEventListener('input', function () {
                    vue[a[1]] = base[a[1]] + champ.value / 1000 * (base[a[2]] - vue[a[2]]);
                    svg.setAttribute('viewBox', vue.join(' '));
                    dessinerGrille();
                });
            }
            return { champ: champ, o: a[1], t: a[2] };
        });
        function regler() {
            barres.forEach(function (b) {
                if (!b.champ) { return; }
                var libre = base[b.t] - vue[b.t];
                b.champ.disabled = libre < 1e-6 * base[b.t];
                b.champ.value = b.champ.disabled ? 0 : Math.max(0, Math.min(1000, (vue[b.o] - base[b.o]) / libre * 1000));
                b.champ.style.setProperty('--hp-pouce', Math.max(8, vue[b.t] / base[b.t] * 100) + '%');
            });
        }
        /* Le plan reste accroché à son cadre : on ne peut pas le perdre hors de l'écran. */
        function borner() {
            [[0, 2], [1, 3]].forEach(function (a) { vue[a[0]] = Math.max(base[a[0]], Math.min(base[a[0]] + base[a[1]] - vue[a[1]], vue[a[0]])); });
        }
        function zoomer(facteur, cx, cy) {
            var z = base[2] / (vue[2] / facteur);
            if (z > ZOOM_MAX) { facteur = vue[2] / (base[2] / ZOOM_MAX); }
            if (z < 1) { vue = base.slice(); appliquer(); return; }
            if (cx === undefined) { cx = vue[0] + vue[2] / 2; cy = vue[1] + vue[3] / 2; }
            vue = [cx - (cx - vue[0]) / facteur, cy - (cy - vue[1]) / facteur, vue[2] / facteur, vue[3] / facteur];
            borner();
            appliquer();
        }
        /* Vue agrandie : amène les points voulus à l'écran, zoom inchangé ; rien ne bouge s'ils y sont déjà.
           Trop étendus pour la vue, le dernier point (l'arrivée) l'emporte. */
        function montrer(points) {
            if (!points.length || base[2] / vue[2] <= 1.01) { return; }
            var bords = [0, 1].map(function (a) { var v = points.map(function (p) { return p[a]; }); return [Math.min.apply(null, v), Math.max.apply(null, v)]; });
            var visible = bords.every(function (b, a) { var marge = vue[a + 2] * 0.06; return b[0] >= vue[a] + marge && b[1] <= vue[a] + vue[a + 2] - marge; });
            if (visible) { return; }
            var tient = bords.every(function (b, a) { return b[1] - b[0] <= vue[a + 2] * 0.88; }), fin = points[points.length - 1];
            [0, 1].forEach(function (a) { vue[a] = (tient ? (bords[a][0] + bords[a][1]) / 2 : fin[a]) - vue[a + 2] / 2; });
            borner();
            appliquer();
        }
        function versPlan(ev) {
            var p = svg.createSVGPoint();
            p.x = ev.clientX; p.y = ev.clientY;
            return p.matrixTransform(svg.getScreenCTM().inverse());
        }

        barre.addEventListener('click', function (ev) {
            var b = ev.target.closest('[data-zoom]');
            if (!b) { return; }
            if (b.dataset.zoom === 'plus') { zoomer(PAS); }
            else if (b.dataset.zoom === 'moins') { zoomer(1 / PAS); }
            else { vue = base.slice(); appliquer(); }
        });
        svg.addEventListener('wheel', function (ev) {
            if (!ev.ctrlKey && !ev.metaKey) { return; }
            ev.preventDefault();
            var p = versPlan(ev);
            zoomer(ev.deltaY < 0 ? 1.2 : 1 / 1.2, p.x, p.y);
        }, { passive: false });

        var glisse = null;
        svg.addEventListener('pointerdown', function (ev) {
            if (ev.button !== 0 || base[2] / vue[2] <= 1.01) { return; }
            ev.preventDefault();   // pas de sélection de texte pendant le glisser
            glisse = { x: ev.clientX, y: ev.clientY, vue: vue.slice(), ppu: pixelsParUnite(), parti: false };
        });
        svg.addEventListener('pointermove', function (ev) {
            // Le plan ne prend la souris qu'une fois tiré : un simple clic reste sur l'élément visé.
            if (glisse && !glisse.parti && Math.hypot(ev.clientX - glisse.x, ev.clientY - glisse.y) > 3) {
                glisse.parti = true;
                svg.setPointerCapture(ev.pointerId);
                svg.classList.add('is-glisse');
            }
            if (glisse && glisse.parti) {
                vue[0] = glisse.vue[0] - (ev.clientX - glisse.x) / glisse.ppu;
                vue[1] = glisse.vue[1] - (ev.clientY - glisse.y) / glisse.ppu;
                borner();
                svg.setAttribute('viewBox', vue.join(' '));
                dessinerGrille();
                regler();
            }
            var p = versPlan(ev), dec = decimales(rep.k / pixelsParUnite());
            sortieCurseur.textContent = texteCurseur(p.x, p.y, dec);
        });
        function lacher() { glisse = null; svg.classList.remove('is-glisse'); }
        svg.addEventListener('pointerup', lacher);
        svg.addEventListener('pointercancel', lacher);
        svg.addEventListener('pointerleave', function () {
            if (glisse && !glisse.parti) { glisse = null; }
            if (!glisse) { sortieCurseur.textContent = 'x — · y —'; }
        });
        if (window.ResizeObserver) { new ResizeObserver(function () { dessinerGrille(); }).observe(svg); }

        appliquer();
        svg.hpOutils = {
            montrer: montrer,
            rafraichir: function () { symboles(base[2] / vue[2]); },
            /* Après un nouveau dessin dans le même svg : grille, zoom et position conservés. */
            reprendre: function () { svg.insertBefore(grille, svg.firstChild); appliquer(); }
        };
        return svg.hpOutils;
    }

    /* Échelle graphique et flèche du nord sur un plan exporté (version papier de la note).
       Dessinées seulement si l'unité est métrique ; sinon une note de pied le dit. */
    function orner(svg, unite) {
        var R = svg.hpRepere, C = svg.hpCadre;
        if (!R || !C) { return false; }
        var base = (svg.getAttribute('viewBox') || '').split(/\s+/).map(Number);
        var x0 = base[0], y0 = base[1], w = base[2], h = base[3];
        var trait = '#1f2937', fond = '#ffffff';
        if (unite !== 'm') {
            el('text', { x: x0 + w / 2, y: y0 + h - 6, 'text-anchor': 'middle', 'font-size': 11, fill: trait }, svg)
                .textContent = 'Coordonnées sans unité vérifiée : échelle et orientation non garanties';
            return false;
        }
        var parPlan = C.etendueX / C.L;
        var pas = pasRond(parPlan * 160);
        var longueur = pas / parPlan;
        var x = x0 + w * 0.06, y = y0 + h * 0.93;
        el('rect', { x: x - 6, y: y - 18, width: longueur + 12, height: 28, fill: fond, 'fill-opacity': 0.85 }, svg);
        el('line', { x1: x, x2: x + longueur, y1: y, y2: y, stroke: trait, 'stroke-width': 2.5 }, svg);
        [x, x + longueur].forEach(function (t) {
            el('line', { x1: t, x2: t, y1: y - 5, y2: y + 5, stroke: trait, 'stroke-width': 2 }, svg);
        });
        el('text', { x: x + longueur / 2, y: y - 6, 'text-anchor': 'middle', 'font-size': 12, fill: trait }, svg)
            .textContent = fr(pas, decimales(pas)) + ' m';
        var nx = x0 + w * 0.95, ny = y0 + h * 0.08;
        el('line', { x1: nx, x2: nx, y1: ny + 42, y2: ny + 6, stroke: trait, 'stroke-width': 2.5 }, svg);
        el('polygon', { points: (nx - 6) + ',' + (ny + 14) + ' ' + nx + ',' + ny + ' ' + (nx + 6) + ',' + (ny + 14), fill: trait }, svg);
        el('text', { x: nx, y: ny - 2, 'text-anchor': 'middle', 'font-size': 14, 'font-weight': 'bold', fill: trait }, svg).textContent = 'N';
        return true;
    }

    window.HPPlanOutils = { equiper: equiper, unite: unite, pasRond: pasRond, orner: orner };
}());
