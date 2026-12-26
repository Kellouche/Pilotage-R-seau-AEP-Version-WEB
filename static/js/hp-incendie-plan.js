/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Page « Incendie » : plan du réseau où l'on choisit les poteaux, puis où se lisent le débit disponible et l'effet
 *         d'un incendie. Les symboles gardent leur taille à l'écran quel que soit le zoom. Couleurs : css/hp/incendie.css.
 */
(function () {
    'use strict';

    var A = window.HPArret, F = window.HPArretFigures, nb = A.nb, esc = A.esc, ZOOM_MAX = 200, PORTEE = 14;
    var f = function (v) { return v.toFixed(2); };
    var disque = function (p, r) { return 'M' + f(p[0] - r) + ' ' + f(p[1]) + 'a' + f(r) + ' ' + f(r) + ' 0 1 0 ' + f(2 * r) + ' 0a' + f(r) + ' ' + f(r) + ' 0 1 0 ' + f(-2 * r) + ' 0'; };
    var crayon = null;
    function largeur(texte) { crayon = crayon || document.createElement('canvas').getContext('2d'); crayon.font = '600 12px sans-serif'; return crayon.measureText(texte).width * 1.08; }

    /* Symbole d'un poteau, en pixels : anneau noir, cœur à la couleur de son résultat (noir tant que rien n'est calculé). */
    function poteau(classe, vise) { return '<circle r="' + (vise ? 11 : 9) + '" class="in-anneau' + (vise ? ' in-anneau--vise' : '') + '"/><circle r="' + (vise ? 6 : 5) + '" class="' + (classe ? 'in-' + classe : 'in-coeur') + '"/>'; }

    /* etat : { lots: [{ classe, rayon, points: [id] }], poteaux: [{ id, classe, vise }] } ; u : unités du plan par pixel. */
    function dessin(P, etat, vue, u) {
        var s = '', noms = '', boites = [], taille = P.petit < 1 ? 0.75 : 1;
        etat.lots.forEach(function (l) {
            var d = l.points.map(function (id) { var p = P.noeud(id); return p ? disque(p, l.rayon * taille * u) : ''; }).join('');
            if (d) { s += '<path class="' + l.classe + '" d="' + d + '"/>'; }
        });
        var libre = function (b) { return b[0] > vue[0] && b[2] < vue[0] + vue[2] && !boites.some(function (x) { return b[0] < x[2] && b[2] > x[0] && b[1] < x[3] && b[3] > x[1]; }); };
        function nommer(p, texte, ecart, fort) {
            var w = largeur(texte) + 4;
            [[ecart, 4, 'start'], [-ecart, 4, 'end'], [0, ecart + 11, 'middle'], [0, -ecart - 3, 'middle']].some(function (q) {
                var x = q[2] === 'start' ? q[0] : q[2] === 'end' ? q[0] - w : -w / 2, b = [p[0] + x * u, p[1] + (q[1] - 11) * u, p[0] + (x + w) * u, p[1] + (q[1] + 3) * u];
                if (!libre(b)) { return false; }
                boites.push(b);
                noms += '<g transform="translate(' + f(p[0]) + ' ' + f(p[1]) + ') scale(' + u.toFixed(5) + ')"><text x="' + q[0] + '" y="' + q[1] + '" text-anchor="' + q[2] + '" font-size="12"' + (fort ? ' font-weight="600"' : '') + ' class="ao-c-texte ao-p-halo">' + esc(texte) + '</text></g>';
                return true;
            });
        }
        var sources = P.reseau.ouvrages.map(function (o) { return { id: o.id, p: P.noeud(o.id) }; }).filter(function (o) { return o.p; });
        var poteaux = etat.poteaux.map(function (x) { return { x: x, p: P.noeud(x.id) }; }).filter(function (o) { return o.p; }).sort(function (a, b) { return (a.x.vise ? 1 : 0) - (b.x.vise ? 1 : 0); });
        poteaux.concat(sources).forEach(function (o) { boites.push([o.p[0] - 9 * u, o.p[1] - 9 * u, o.p[0] + 9 * u, o.p[1] + 9 * u]); });
        sources.forEach(function (o) { s += '<rect class="in-source" x="' + f(o.p[0] - 5 * u) + '" y="' + f(o.p[1] - 5 * u) + '" width="' + f(10 * u) + '" height="' + f(10 * u) + '"/>'; });
        poteaux.forEach(function (o) { s += '<g transform="translate(' + f(o.p[0]) + ' ' + f(o.p[1]) + ') scale(' + u.toFixed(5) + ')">' + poteau(o.x.classe, o.x.vise) + '</g>'; });
        poteaux.slice().reverse().forEach(function (o) { nommer(o.p, o.x.id, o.x.vise ? 15 : 13, true); });
        sources.forEach(function (o) { nommer(o.p, o.id, 9, false); });
        return s + noms;
    }

    /* Barre d'échelle : { largeur en pixels, texte }, ou null si le plan n'est pas à l'échelle. */
    function echelle(P, u) {
        var m = P.reseau.metres_par_unite;
        if (!m) { return null; }
        var metres = F.rond(90 * u / P.E * m), l = metres / m * P.E / u;
        if (l > 150) { metres /= 2; l /= 2; }
        return { l: l, texte: metres >= 1000 ? nb(metres / 1000, metres % 1000 ? 1 : 0) + ' km' : nb(metres, metres < 5 ? 1 : 0) + ' m' };
    }
    function cadre(P) { return [25, 25, P.W - 50, P.H - 50]; }

    /* Le même plan, fixe, pour le rapport imprimé. */
    function figure(P, etat, titre) {
        var v = cadre(P), u = v[2] / 660, e = echelle(P, u), y = v[1] + v[3] - 10 * u;
        return '<svg viewBox="' + v.map(f).join(' ') + '" role="img" aria-label="' + esc(titre) + '" class="ao-plan"><path class="ao-p-fond" d="' + P.fond + '"/>' + dessin(P, etat, v, u)
            + (e ? '<g transform="translate(' + f(v[0] + 10 * u) + ' ' + f(y) + ') scale(' + u.toFixed(5) + ')"><path class="ao-c-arret" stroke-width="2" d="M0 -5v5h' + f(e.l) + 'v-5"/><text x="' + f(e.l + 6) + '" y="1" font-size="12" class="ao-c-texte">' + e.texte + '</text></g>' : '')
            + '<g transform="translate(' + f(v[0] + v[2] - 30 * u) + ' ' + f(v[1] + 4 * u) + ') scale(' + u.toFixed(5) + ')"><path d="M3 32l9 -20l9 20l-9 -5z" class="ao-c-nord"/><text x="12" y="10" text-anchor="middle" font-size="11" class="ao-c-texte">N</text></g></svg>';
    }

    /* o : { plan, cibles: [id], cliquer(id), decrire(id), annoncer(texte, x, y) }. */
    function creer(o) {
        var P = o.plan, base = cadre(P), vue = base.slice(), etat = { lots: [], poteaux: [] }, glisse = null, cherche = null;
        var racine = document.createElement('div');
        racine.className = 'ao-plan';
        racine.innerHTML = '<div class="ao-plan__scene in-scene"><svg role="img"><path class="ao-p-fond" d="' + P.fond + '"/><g></g><circle class="in-vise" r="0"/></svg>'
            + '<svg class="ao-plan__nord" width="24" height="34" aria-hidden="true"><path d="M3 32l9 -20l9 20l-9 -5z" class="ao-c-nord"/><text x="12" y="10" text-anchor="middle" font-size="11" class="ao-c-texte">N</text></svg>'
            + '<div class="ao-plan__echelle" aria-hidden="true"><i></i><span></span></div></div>';
        var zoom = document.createElement('div');
        zoom.className = 'ao-plan__zoom';
        zoom.setAttribute('role', 'group');
        zoom.setAttribute('aria-label', 'Zoom du plan');
        zoom.innerHTML = '<button type="button" class="btn btn-outline-secondary btn-sm" data-zoom="moins" aria-label="Zoom arrière"><i class="fas fa-minus" aria-hidden="true"></i></button><button type="button" class="btn btn-outline-secondary btn-sm" data-zoom="plus" aria-label="Zoom avant"><i class="fas fa-plus" aria-hidden="true"></i></button><button type="button" class="btn btn-outline-secondary btn-sm" data-zoom="tout">Tout le réseau</button>';
        var svg = racine.querySelector('svg'), couche = svg.querySelector('g'), vise = svg.querySelector('.in-vise');

        function parPixel() { var b = svg.getBoundingClientRect(); return b.width ? Math.max(vue[2] / b.width, vue[3] / b.height) : 1; }
        function appliquer() {
            var u = parPixel(), z = base[2] / vue[2], e = echelle(P, u), barre = racine.querySelector('.ao-plan__echelle');
            svg.setAttribute('viewBox', vue.map(f).join(' '));
            svg.style.touchAction = z > 1.01 ? 'none' : '';
            zoom.querySelector('[data-zoom="moins"]').disabled = zoom.querySelector('[data-zoom="tout"]').disabled = z <= 1.01;
            zoom.querySelector('[data-zoom="plus"]').disabled = z >= ZOOM_MAX * 0.99;
            couche.innerHTML = dessin(P, etat, vue, u);
            barre.hidden = !e;
            if (e) { barre.firstChild.style.width = f(e.l) + 'px'; barre.lastChild.textContent = e.texte; }
        }
        function borner() { [0, 1].forEach(function (i) { vue[i] = Math.max(base[i], Math.min(base[i] + base[i + 2] - vue[i + 2], vue[i])); }); }
        function dansLaVue(p) { return [0, 1].every(function (i) { return p[i] > vue[i] + vue[i + 2] * 0.06 && p[i] < vue[i] + vue[i + 2] * 0.94; }); }
        function zoomer(facteur, centre) {
            var z = Math.max(1, Math.min(ZOOM_MAX, base[2] / vue[2] * facteur)), r = base[2] / z / vue[2], c = centre || (cherche && dansLaVue(cherche) ? cherche : [vue[0] + vue[2] / 2, vue[1] + vue[3] / 2]);
            vue = [c[0] - (c[0] - vue[0]) * r, c[1] - (c[1] - vue[1]) * r, vue[2] * r, vue[3] * r];
            borner();
            appliquer();
        }
        function auPlan(e) { return new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse()); }
        /* Point le plus proche du curseur ; un poteau passe devant ses voisins. */
        function viser(e) {
            if (!svg.getScreenCTM()) { return ''; }
            var q = auPlan(e), u = parPixel(), proche = function (liste, portee) {
                var mieux = '', d = portee * u;
                liste.forEach(function (id) { var p = P.noeud(id), v = p ? Math.hypot(p[0] - q.x, p[1] - q.y) : Infinity; if (v < d) { d = v; mieux = id; } });
                return mieux;
            };
            return proche(etat.poteaux.map(function (x) { return x.id; }), 9) || proche(o.cibles, PORTEE);
        }
        function montrer(id) {
            var p = id && P.noeud(id);
            vise.setAttribute('r', p ? 13 * parPixel() : 0);
            vise.style.strokeWidth = 2 * parPixel();
            if (p) { vise.setAttribute('cx', p[0]); vise.setAttribute('cy', p[1]); }
        }
        svg.addEventListener('pointerdown', function (e) { if (e.button === 0) { glisse = { x: e.clientX, y: e.clientY, vue: vue.slice(), bouge: false }; } });
        svg.addEventListener('pointermove', function (e) {
            if (glisse && (glisse.bouge || Math.hypot(e.clientX - glisse.x, e.clientY - glisse.y) > 5)) {
                if (!glisse.bouge) { glisse.bouge = true; svg.setPointerCapture(e.pointerId); }
                var u = parPixel();
                vue[0] = glisse.vue[0] - (e.clientX - glisse.x) * u; vue[1] = glisse.vue[1] - (e.clientY - glisse.y) * u;
                borner();
                o.annoncer('');
                appliquer();
                return;
            }
            var id = e.pointerType === 'touch' ? '' : viser(e);
            montrer(id);
            o.annoncer(id ? o.decrire(id) : '', e.clientX, e.clientY);
        });
        svg.addEventListener('pointerup', function (e) {
            var clic = glisse && !glisse.bouge, id = clic ? viser(e) : '';
            glisse = null;
            if (id) { o.cliquer(id); if (e.pointerType !== 'touch') { o.annoncer(o.decrire(id), e.clientX, e.clientY); } }
        });
        svg.addEventListener('pointercancel', function () { glisse = null; });
        svg.addEventListener('pointerleave', function () { montrer(''); o.annoncer(''); });
        svg.addEventListener('wheel', function (e) {
            if (!e.ctrlKey && !e.metaKey) { return; }
            e.preventDefault();
            var q = auPlan(e);
            zoomer(e.deltaY < 0 ? 1.3 : 1 / 1.3, [q.x, q.y]);
        }, { passive: false });
        zoom.addEventListener('click', function (e) {
            var z = e.target.closest('[data-zoom]');
            if (z && z.dataset.zoom === 'tout') { vue = base.slice(); appliquer(); } else if (z) { zoomer(z.dataset.zoom === 'plus' ? 1.6 : 1 / 1.6); }
        });
        new ResizeObserver(function () { if (svg.getBoundingClientRect().width) { appliquer(); } }).observe(svg);

        return {
            element: racine, zoom: zoom,
            peindre: function (e, titre) { etat = e; svg.setAttribute('aria-label', titre); montrer(''); appliquer(); },
            /* Point trouvé par la recherche : il revient à l'écran, sans changer le zoom ; les boutons de zoom partent de lui. */
            situer: function (id) {
                cherche = P.noeud(id);
                if (!cherche) { return; }
                if (!dansLaVue(cherche)) { vue[0] = cherche[0] - vue[2] / 2; vue[1] = cherche[1] - vue[3] / 2; borner(); }
                appliquer();
                montrer(id);
            }
        };
    }

    window.HPIncendiePlan = { creer: creer, figure: figure, poteau: poteau };
}());
