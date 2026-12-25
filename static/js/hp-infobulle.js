/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Infobulle immédiate des éléments du plan (window.HPInfobulle) : nature (nœud, conduite,
 *         pompe, vanne, réservoir, bâche), identifiant et caractéristiques lues dans le modèle ;
 *         pressions et vitesses du dernier calcul s'il existe. L'élément retenu est le plus proche
 *         du pointeur : un point de quelques pixels reste facile à désigner. Lecture seule.
 */
(function () {
    'use strict';

    var NOMS = { junction: 'Nœud', reservoir: 'Bâche', tank: 'Réservoir', pipe: 'Conduite', pump: 'Pompe', valve: 'Vanne' };
    var PORTEE_NOEUD = 9, PORTEE_LIEN = 7, PORTEE_OUVRAGE = 5;   // pixels

    function fiche(e, mesure) {
        var fr = window.HPCarte.fr, lignes = [];
        var ajouter = function (nom, valeur, decimales, unite) {
            if (typeof valeur === 'number' && isFinite(valeur)) { lignes.push(nom + ' : ' + fr(valeur, decimales) + (unite ? ' ' + unite : '')); }
        };
        if (e.from !== undefined) {
            if (e.type === 'pipe') {
                ajouter('Diamètre', e.diameter, 0, 'mm');
                ajouter('Longueur', e.length, 1, 'm');
            }
            lignes.push('De ' + e.from + ' à ' + e.to);
            if (mesure && e.type === 'pipe') { ajouter('Vitesse maximale', mesure.max, 2, 'm/s'); }
        } else {
            ajouter(e.type === 'junction' ? 'Altitude' : 'Cote du radier', e.elevation, 1, 'm');
            ajouter('Charge', e.head, 1, 'm');
            if (mesure && e.type === 'junction') { lignes.push('Pression au sol : ' + fr(mesure.min, 1) + ' à ' + fr(mesure.max, 1) + ' m'); }
        }
        return lignes;
    }

    function distanceSegment(px, py, a, b) {
        var dx = b.x - a.x, dy = b.y - a.y, n = dx * dx + dy * dy;
        var t = n ? Math.max(0, Math.min(1, ((px - a.x) * dx + (py - a.y) * dy) / n)) : 0;
        return Math.hypot(px - a.x - t * dx, py - a.y - t * dy);
    }

    function brancher(vue, svg, bulle) {
        var noeuds = [], liens = [], attente = 0, courant = null;

        /* Positions prises sur le dessin lui-même : aucune seconde règle de projection à maintenir. */
        function actualiser(reseau, modele) {
            var parId = function (liste) { var o = {}; liste.forEach(function (e) { o[String(e.id)] = e; }); return o; };
            var n = parId(reseau.nodes || []), l = parId(reseau.links || []);
            var p = parId(modele.noeuds), v = parId(modele.liens);
            noeuds = []; liens = [];
            svg.querySelectorAll('[data-id]').forEach(function (e) {
                var titre = e.querySelector('title'), id = e.dataset.id, a = function (nom) { return +e.getAttribute(nom); };
                if (titre) { titre.remove(); }   // une seule infobulle à l'écran
                if (e.tagName === 'line' && l[id]) {
                    liens.push({ e: l[id], m: (v[id] || {}).v, a: { x: a('x1'), y: a('y1') }, b: { x: a('x2'), y: a('y2') } });
                } else if (e.tagName === 'circle' && n[id]) {
                    noeuds.push({ e: n[id], m: (p[id] || {}).p, x: a('cx'), y: a('cy') });
                } else if (e.tagName === 'rect' && n[id]) {
                    noeuds.push({ e: n[id], x: a('x') + a('width') / 2, y: a('y') + a('height') / 2 });
                }
            });
            masquer();
        }

        function chercher(x, y, parPixel) {
            var meilleur = null, d = PORTEE_OUVRAGE * parPixel;
            // Le repère d'une pompe ou d'une vanne recouvre souvent les deux nœuds qui la bordent.
            liens.forEach(function (l) {
                if (l.e.type === 'pipe') { return; }
                var ecart = Math.hypot((l.a.x + l.b.x) / 2 - x, (l.a.y + l.b.y) / 2 - y);
                if (ecart < d) { d = ecart; meilleur = l; }
            });
            noeuds.forEach(function (n) {
                var ecart = Math.hypot(n.x - x, n.y - y);
                if (n.e.type !== 'junction' && ecart < d) { d = ecart; meilleur = n; }
            });
            if (meilleur) { return meilleur; }
            d = PORTEE_NOEUD * parPixel;
            noeuds.forEach(function (n) {
                // À distance comparable, un ouvrage l'emporte sur la jonction voisine.
                var ecart = Math.hypot(n.x - x, n.y - y) - (n.e.type === 'junction' ? 0 : 3 * parPixel);
                if (ecart < d) { d = ecart; meilleur = n; }
            });
            if (meilleur) { return meilleur; }
            d = PORTEE_LIEN * parPixel;
            liens.forEach(function (l) {
                var ecart = distanceSegment(x, y, l.a, l.b) - (l.e.type === 'pipe' ? 0 : 3 * parPixel);
                if (ecart < d) { d = ecart; meilleur = l; }
            });
            return meilleur;
        }

        function masquer() { bulle.hidden = true; courant = null; }

        function montrer(ev) {
            var matrice = svg.getScreenCTM();
            if (!matrice || svg.classList.contains('is-glisse')) { masquer(); return; }
            var point = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(matrice.inverse());
            var trouve = chercher(point.x, point.y, 1 / matrice.a);
            if (!trouve) { masquer(); return; }
            if (trouve !== courant) {
                courant = trouve;
                bulle.textContent = '';
                var titre = document.createElement('strong');
                titre.textContent = (NOMS[trouve.e.type] || 'Élément') + ' ' + trouve.e.id;
                bulle.appendChild(titre);
                fiche(trouve.e, trouve.m).forEach(function (ligne) {
                    var s = document.createElement('span');
                    s.textContent = ligne;
                    bulle.appendChild(s);
                });
                bulle.hidden = false;
            }
            var cadre = vue.getBoundingClientRect(), x = ev.clientX - cadre.left, y = ev.clientY - cadre.top;
            var gauche = x + 14 + bulle.offsetWidth > cadre.width ? x - 14 - bulle.offsetWidth : x + 14;
            bulle.style.left = Math.max(0, gauche) + 'px';
            bulle.style.top = Math.max(0, Math.min(cadre.height - bulle.offsetHeight, y + 14)) + 'px';
        }

        function suivre(ev) {
            if (attente) { cancelAnimationFrame(attente); }
            attente = requestAnimationFrame(function () { attente = 0; montrer(ev); });
        }
        svg.addEventListener('pointermove', suivre);
        svg.addEventListener('pointerdown', suivre);   // écran tactile : un appui montre l'élément
        svg.addEventListener('pointerleave', function (ev) {
            if (attente) { cancelAnimationFrame(attente); attente = 0; }
            if (ev.pointerType !== 'touch') { masquer(); }
        });
        return { actualiser: actualiser };
    }

    window.HPInfobulle = { brancher: brancher };
}());
