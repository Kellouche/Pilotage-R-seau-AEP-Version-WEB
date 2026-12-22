/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-22
 * Date de modification : 2026-12-22
 * Objet : Graphiques de l'écran « Données terrain » (window.HPTerrainGraphes) : profil horaire de la
 *         demande modifiable à la souris, au doigt ou au clavier, et courbe des relevés face au
 *         calcul EPANET. Couleurs : css/hp/terrain.css.
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';
    var fr = function (v, n) { return Number(v).toLocaleString('fr-FR', { minimumFractionDigits: n, maximumFractionDigits: n }); };

    /* 24 barres ajustables. changer(valeurs) est appelé à chaque modification ; annoncer(texte) décrit l'heure visée. */
    function profil(zone, changer, annoncer) {
        var valeurs = [], maximum = 2, glisse = false;
        for (var h = 0; h < 24; h++) {
            var barre = document.createElement('div');
            barre.setAttribute('role', 'slider');
            barre.tabIndex = h ? -1 : 0;
            barre.setAttribute('aria-label', h + ' h');
            barre.setAttribute('aria-valuemin', 0);
            zone.appendChild(barre);
        }
        var barres = Array.prototype.slice.call(zone.children);

        function peindre() {
            barres.forEach(function (b, i) {
                b.style.setProperty('--facteur', Math.min(1, valeurs[i] / maximum));
                b.setAttribute('aria-valuemax', fr(maximum, 1).replace(',', '.'));
                b.setAttribute('aria-valuenow', valeurs[i].toFixed(2));
            });
        }
        function fixer(i, v) {
            valeurs[i] = Math.round(Math.max(0, Math.min(maximum, v)) * 100) / 100;
            peindre();
            changer(valeurs.slice());
            decrire(i);
        }
        function decrire(i) { annoncer(i + ' h : facteur ' + fr(valeurs[i], 2)); }
        function viser(ev) {
            var r = zone.getBoundingClientRect();
            var i = Math.max(0, Math.min(23, Math.floor((ev.clientX - r.left) / r.width * 24)));
            if (glisse) { fixer(i, (1 - (ev.clientY - r.top) / r.height) * maximum); } else { decrire(i); }
        }
        zone.addEventListener('pointerdown', function (ev) {
            if (ev.button !== 0) { return; }
            glisse = true;
            zone.setPointerCapture(ev.pointerId);
            viser(ev);
        });
        zone.addEventListener('pointermove', viser);
        ['pointerup', 'pointercancel'].forEach(function (n) { zone.addEventListener(n, function () { glisse = false; }); });
        zone.addEventListener('keydown', function (ev) {
            var i = barres.indexOf(document.activeElement);
            if (i < 0) { return; }
            var pas = { ArrowUp: 0.05, ArrowDown: -0.05, PageUp: 0.25, PageDown: -0.25 }[ev.key];
            var saut = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
            if (pas) { ev.preventDefault(); fixer(i, valeurs[i] + pas); }
            if (saut && barres[i + saut]) {
                ev.preventDefault();
                barres[i].tabIndex = -1;
                barres[i + saut].tabIndex = 0;
                barres[i + saut].focus();
                decrire(i + saut);
            }
        });
        return {
            montrer: function (nouvelles, origine) {
                valeurs = nouvelles.slice();
                maximum = Math.max(2, Math.ceil(Math.max.apply(null, valeurs) * 1.2 * 2) / 2);
                zone.dataset.origine = origine;
                peindre();
            }
        };
    }

    function el(nom, attrs, parent, texte) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        if (texte) { e.textContent = texte; }
        parent.appendChild(e);
        return e;
    }

    /* Points mesurés [{h, v}] et série calculée (heures, valeurs) sur 24 h. */
    function courbe(svg, points, heures, valeurs, unite) {
        svg.textContent = '';
        var calcul = heures.map(function (h, i) { return { h: h, v: valeurs[i] }; }).filter(function (p) { return p.h <= heures[0] + 24; });
        svg.toggleAttribute('hidden', !points.length || !calcul.length);
        if (!points.length || !calcul.length) { return; }
        var L = 350, H = 130, g = 32, b = 18, t = 16;
        svg.setAttribute('viewBox', '0 0 ' + L + ' ' + H);
        svg.setAttribute('aria-label', 'Relevés et valeurs calculées sur 24 heures, en ' + unite);
        var tous = points.concat(calcul).map(function (p) { return p.v; });
        var bas = Math.min.apply(null, tous), haut = Math.max.apply(null, tous);
        var marge = (haut - bas) * 0.08 || 1;
        bas -= marge; haut += marge;
        var h0 = heures[0];
        var X = function (h) { return g + (((h - h0) % 24 + 24) % 24) / 24 * (L - g - 8); };
        var Y = function (v) { return t + (haut - v) / (haut - bas) * (H - t - b); };
        [haut - marge, bas + marge].forEach(function (v) {
            el('line', { class: 'axe', x1: g, x2: L - 8, y1: Y(v), y2: Y(v) }, svg);
            el('text', { x: g - 4, y: Y(v) + 3, 'text-anchor': 'end' }, svg, fr(v, Math.abs(v) < 10 ? 1 : 0));
        });
        [0, 6, 12, 18].forEach(function (h) { el('text', { x: g + h / 24 * (L - g - 8), y: H - 4, 'text-anchor': 'middle' }, svg, ((h0 + h) % 24) + ' h'); });
        el('path', { class: 'calcul', d: calcul.map(function (p, i) {
            return (i ? 'L' : 'M') + (i && p.h - h0 >= 24 ? L - 8 : X(p.h)).toFixed(1) + ' ' + Y(p.v).toFixed(1);
        }).join(' ') }, svg);
        points.forEach(function (p) { el('circle', { class: 'mesure', cx: X(p.h), cy: Y(p.v), r: 4 }, svg); });
        el('circle', { class: 'mesure', cx: g + 5, cy: 6, r: 3.5 }, svg);
        el('text', { x: g + 12, y: 10 }, svg, 'Mesuré');
        el('line', { class: 'calcul', x1: g + 62, x2: g + 78, y1: 6, y2: 6 }, svg);
        el('text', { x: g + 82, y: 10 }, svg, 'Calculé (' + unite + ')');
    }

    window.HPTerrainGraphes = { profil: profil, courbe: courbe };
}());
