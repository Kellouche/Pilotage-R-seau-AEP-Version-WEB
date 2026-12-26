/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-26
 * Objet : Page « Arrêt d'ouvrage » : plan du réseau où l'on choisit les ouvrages d'un clic. Un genre d'ouvrage à la
 *         fois est mis en avant ; les conduites sont colorées par classe de diamètre (ADR 0029). Couleurs : css/hp/arret.css.
 */
(function () {
    'use strict';

    var A = window.HPArret, nb = A.nb, esc = A.esc;
    var ORDRE = ['conduite', 'pompe', 'vanne', 'source', 'reservoir'], ZOOM_MAX = 200, PORTEE = 11, GROUPE = 10;
    // Diamètre intérieur maximal (mm) et nom : caractérisation nationale des réseaux d'eau potable français (ADR 0029).
    var CLASSES_DN = [[55, 'DN 50 et moins'], [90, 'DN 60 à 80'], [113, 'DN 100'], [175, 'DN 125 à 150'], [275, 'DN 200 à 250'], [Infinity, 'DN 300 et plus']];
    var UN = { conduite: 'une conduite', pompe: 'une pompe', vanne: 'une vanne', source: 'une source', reservoir: 'un réservoir' };
    var FORMES = {
        pompe: '<circle r="8"/><path class="ao-p-creux" d="M-3 -4.5L5 0L-3 4.5Z"/>', vanne: '<path d="M-8 -5.5L8 5.5V-5.5L-8 5.5Z"/>',
        source: '<rect x="-6.5" y="-6.5" width="13" height="13"/>', reservoir: '<rect x="-6.5" y="-6.5" width="13" height="13"/>'
    };
    var f = function (v) { return v.toFixed(2); };

    /* Classe de diamètre d'une conduite (rang dans CLASSES_DN) ; -1 si le modèle n'en donne pas. */
    function classeDn(diametre) { return diametre > 0 ? CLASSES_DN.findIndex(function (c) { return diametre <= c[0]; }) : -1; }
    function distance(p, a, b) {
        var dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy, t = l2 ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2)) : 0;
        return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
    }
    function trace(t) { return 'M' + t.map(function (p) { return f(p[0]) + ' ' + f(p[1]); }).join('L'); }

    /* o : {plan (HPArretFigures.plan), milieu, rond, choisis(), basculer(cle), annoncer(texte, x, y)}. */
    function creer(o) {
        var P = o.plan, ouvrages = P.reseau.ouvrages, parGenre = {}, permis = null, genre = '', base = [25, 25, P.W - 50, P.H - 75], vue = base.slice(), groupes = [], glisse = null, cherche = null;
        ouvrages.forEach(function (x) { (parGenre[x.genre] = parGenre[x.genre] || []).push(x); });
        var racine = document.createElement('div');
        racine.className = 'ao-plan';
        racine.innerHTML = '<div class="ao-plan__titre-ligne"><h2>Choisissez les ouvrages à arrêter sur le plan</h2></div><div class="ao-plan__tete"><div class="ao-plan__genres" role="group" aria-label="Ouvrages à montrer sur le plan"></div>'
            + '<div class="ao-plan__zoom" role="group" aria-label="Zoom du plan"><button type="button" class="btn btn-outline-secondary btn-sm" data-zoom="moins" aria-label="Zoom arrière"><i class="fas fa-minus" aria-hidden="true"></i></button>'
            + '<button type="button" class="btn btn-outline-secondary btn-sm" data-zoom="plus" aria-label="Zoom avant"><i class="fas fa-plus" aria-hidden="true"></i></button>'
            + '<button type="button" class="btn btn-outline-secondary btn-sm" data-zoom="tout">Tout le réseau</button></div></div>'
            + '<div class="ao-plan__scene"><svg role="img"><path class="ao-p-fond"/><g data-c="contexte"></g><g data-c="theme"></g><path class="ao-p-survol"/><g data-c="choisis"></g></svg>'
            + '<svg class="ao-plan__nord" width="24" height="34" aria-hidden="true"><path d="M3 32l9 -20l9 20l-9 -5z" class="ao-c-nord"/><text x="12" y="10" text-anchor="middle" font-size="11" class="ao-c-texte">N</text></svg>'
            + '<div class="ao-plan__echelle" aria-hidden="true"><i></i><span></span></div><div class="ao-plan__pile" hidden></div></div><ul class="ao-legende"></ul><p class="ao-aide"></p>';
        var svg = racine.querySelector('.ao-plan__scene > svg'), couche = function (c) { return svg.querySelector('[data-c="' + c + '"]'); }, pile = racine.querySelector('.ao-plan__pile'), survol = svg.querySelector('.ao-p-survol');
        racine.firstChild.appendChild(o.recherche);
        svg.querySelector('.ao-p-fond').setAttribute('d', P.fond);

        function lieu(x) {
            if (x.genre === 'source' || x.genre === 'reservoir') { return P.noeud(x.id); }
            return P.liens[x.id] ? o.milieu(P.liens[x.id]) : null;
        }
        /* Unités du plan par pixel : les symboles gardent leur taille à l'écran. */
        function parPixel() { var b = svg.getBoundingClientRect(); return b.width ? Math.max(vue[2] / b.width, vue[3] / b.height) : 1; }
        function poser(p, u, contenu, classe) { return '<g transform="translate(' + f(p[0]) + ' ' + f(p[1]) + ') scale(' + u.toFixed(5) + ')" class="' + (classe || '') + '">' + contenu + '</g>'; }

        function dessinerTheme() {
            var s = '';
            if (genre === 'conduite') {
                var lots = CLASSES_DN.map(function () { return ''; }), fermees = '', sans = '';
                parGenre.conduite.forEach(function (x) {
                    var t = P.liens[x.id], k = classeDn(x.diametre);
                    if (!t) { return; }
                    if (x.arrete) { fermees += trace(t); } else if (k < 0) { sans += trace(t); } else { lots[k] += trace(t); }
                });
                s = (sans ? '<path class="ao-p-sans" d="' + sans + '"/>' : '') + lots.map(function (d, i) { return d ? '<path class="ao-p-d ao-p-d' + (i + 1) + '" d="' + d + '"/>' : ''; }).join('') + (fermees ? '<path class="ao-p-ferme" d="' + fermees + '"/>' : '');
            }
            couche('theme').innerHTML = s;
        }
        /* Largeur réelle d'un nom, mesurée en gras : « @ » ou « W » débordent d'une moyenne par lettre. */
        var crayon = document.createElement('canvas').getContext('2d');
        function largeur(texte) { crayon.font = '600 12px ' + getComputedStyle(svg).fontFamily; return crayon.measureText(texte).width; }
        /* Symboles, étiquettes et ouvrages choisis : redessinés à chaque zoom. */
        function dessinerSymboles() {
            var u = parPixel(), s = '', contexte = '', boites = [], libres = function (b) { return !boites.some(function (x) { return b[0] < x[2] && b[2] > x[0] && b[1] < x[3] && b[3] > x[1]; }); };
            /* D'abord les ouvrages choisis : leur nom passe avant celui des voisins. */
            var c = '', place = function (p, texte, essais) {
                var w = largeur(texte) + 6, t = null;
                essais.some(function (q) {
                    var x0 = q[2] === 'start' ? q[0] : q[2] === 'end' ? q[0] - w : q[0] - w / 2, b = [p[0] + x0 * u, p[1] + (q[1] - 11) * u, p[0] + (x0 + w) * u, p[1] + (q[1] + 3) * u];
                    if (b[0] < vue[0] || b[2] > vue[0] + vue[2] || !libres(b)) { return false; }
                    boites.push(b);
                    t = q;
                    return true;
                });
                return t ? '<text x="' + t[0] + '" y="' + t[1] + '" text-anchor="' + t[2] + '" font-size="12" class="ao-c-texte ao-p-halo">' + esc(texte) + '</text>' : '';
            }, COTES = [[12, 4, 'start'], [-12, 4, 'end'], [0, 22, 'middle'], [0, -13, 'middle']];
            var pris = o.choisis().map(function (cle) { return ouvrages.find(function (y) { return y.cle === cle; }); });
            pris.forEach(function (x) { var p = lieu(x); if (p) { boites.push([p[0] - 10 * u, p[1] - 10 * u, p[0] + 10 * u, p[1] + 10 * u]); } });
            pris.forEach(function (x) {
                var p = lieu(x);
                c += x.liens.map(function (l) { return P.liens[l] ? '<path class="ao-p-choisi" d="' + trace(P.liens[l]) + '"/>' : ''; }).join('');
                if (p) { c += poser(p, u, '<circle r="9" class="ao-c-marque" stroke-width="2"/><path class="ao-c-arret" stroke-width="2.4" d="M-3.5 -3.5l7 7m0 -7l-7 7"/>' + place(p, x.id, COTES), 'ao-p-fort'); }
            });
            couche('choisis').innerHTML = c;
            groupes = [];
            ['source', 'reservoir'].forEach(function (g) {
                if (g !== genre) { (parGenre[g] || []).forEach(function (x) { var p = lieu(x); if (p) { contexte += poser(p, u * 0.6, FORMES[g], 'ao-p-contexte'); } }); }
            });
            if (genre !== 'conduite') {
                (parGenre[genre] || []).forEach(function (x) {
                    var p = lieu(x);
                    if (!p) { return; }
                    var g = groupes.find(function (y) { return Math.hypot(y.p[0] - p[0], y.p[1] - p[1]) < GROUPE * u; });
                    if (g) { g.liste.push(x); } else { groupes.push({ p: p, liste: [x] }); }
                });
                groupes.forEach(function (g) { boites.push([g.p[0] - 9 * u, g.p[1] - 9 * u, g.p[0] + 9 * u, g.p[1] + 9 * u]); });
                groupes.forEach(function (g) {
                    var seul = g.liste.length === 1, m = seul && pris.indexOf(g.liste[0]) >= 0 ? '' : place(g.p, seul ? g.liste[0].id : g.liste.length + ' ' + A.GENRES[genre][1], COTES);
                    s += poser(g.p, u, FORMES[genre] + m, 'ao-p-symbole' + (g.liste.every(function (x) { return x.arrete; }) ? ' est-ferme' : ''));
                });
                couche('theme').innerHTML = s;
            }
            couche('contexte').innerHTML = contexte;
            var m = P.reseau.metres_par_unite, echelle = racine.querySelector('.ao-plan__echelle');
            echelle.hidden = !m;
            if (m) {
                var metres = o.rond(90 * u / P.E * m), l = metres / m * P.E / u;
                if (l > 150) { metres /= 2; l /= 2; }
                echelle.firstChild.style.width = f(l) + 'px';
                echelle.lastChild.textContent = metres >= 1000 ? nb(metres / 1000, metres % 1000 ? 1 : 0) + ' km' : nb(metres, metres < 5 ? 1 : 0) + ' m';
            }
        }
        function appliquer() {
            svg.setAttribute('viewBox', vue.map(f).join(' '));
            var z = base[2] / vue[2];
            svg.style.touchAction = z > 1.01 ? 'none' : '';
            svg.classList.toggle('est-zoome', z > 1.01);
            racine.querySelector('[data-zoom="moins"]').disabled = racine.querySelector('[data-zoom="tout"]').disabled = z <= 1.01;
            racine.querySelector('[data-zoom="plus"]').disabled = z >= ZOOM_MAX * 0.99;
            dessinerSymboles();
        }
        function dansLaVue(p) { return [0, 1].every(function (i) { return p[i] > vue[i] + vue[i + 2] * 0.06 && p[i] < vue[i] + vue[i + 2] * 0.94; }); }
        function borner() { [0, 1].forEach(function (i) { vue[i] = Math.max(base[i], Math.min(base[i] + base[i + 2] - vue[i + 2], vue[i])); }); }
        function zoomer(facteur, centre) {
            var z = Math.max(1, Math.min(ZOOM_MAX, base[2] / vue[2] * facteur)), r = base[2] / z / vue[2], c = centre || (cherche && dansLaVue(cherche) ? cherche : [vue[0] + vue[2] / 2, vue[1] + vue[3] / 2]);
            vue = [c[0] - (c[0] - vue[0]) * r, c[1] - (c[1] - vue[1]) * r, vue[2] * r, vue[3] * r];
            borner();
            pile.hidden = true;
            appliquer();
        }

        function dessinerTete() {
            racine.querySelector('.ao-plan__genres').innerHTML = ORDRE.filter(function (g) { return parGenre[g] && (!permis || permis.indexOf(g) >= 0); }).map(function (g) {
                var nom = A.GENRES[g][1];
                return '<button type="button" class="btn btn-sm ' + (g === genre ? 'btn-primary' : 'btn-outline-secondary') + '" aria-pressed="' + (g === genre) + '" data-montrer="' + g + '">' + nom.charAt(0).toUpperCase() + nom.slice(1) + '</button>';
            }).join('');
            var trait = function (c) { return '<svg width="26" height="10" aria-hidden="true"><path class="' + c + '" d="M1 5H25"/></svg>'; }, l = [];
            if (genre === 'conduite') {
                var presentes = parGenre.conduite.map(function (x) { return x.arrete ? null : classeDn(x.diametre); });
                CLASSES_DN.forEach(function (c, i) { if (presentes.indexOf(i) >= 0) { l.push(trait('ao-p-d ao-p-d' + (i + 1)) + c[1]); } });
                if (presentes.indexOf(-1) >= 0) { l.push(trait('ao-p-sans') + 'Diamètre inconnu'); }
            }
            if ((parGenre[genre] || []).some(function (x) { return x.arrete; })) { l.push((genre === 'conduite' ? trait('ao-p-ferme') : '<svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true"><g class="ao-p-symbole est-ferme">' + FORMES[genre] + '</g></svg>') + 'Déjà à l\'arrêt dans le modèle'); }
            if (['source', 'reservoir'].some(function (g) { return g !== genre && parGenre[g]; })) { l.push('<svg width="12" height="12" viewBox="-8 -8 16 16" aria-hidden="true"><g class="ao-p-contexte">' + FORMES.source + '</g></svg>' + (genre === 'source' ? 'Réservoir' : genre === 'reservoir' || !parGenre.reservoir ? 'Source' : 'Source ou réservoir')); }
            l.push('<svg width="18" height="18" viewBox="-9 -9 18 18" aria-hidden="true"><circle r="7.5" class="ao-c-marque" stroke-width="1.6"/><path class="ao-c-arret" stroke-width="2" d="M-3 -3l6 6m0 -6l-6 6"/></svg>À arrêter');
            racine.querySelector('.ao-legende').innerHTML = (genre === 'conduite' ? '<li class="ao-plan__titre">Diamètre</li>' : '') + l.map(function (x) { return '<li>' + x + '</li>'; }).join('');
            racine.querySelector('.ao-aide').textContent = 'Cliquez sur ' + UN[genre] + ' pour l\'arrêter, cliquez encore pour l\'enlever. Ctrl + molette pour zoomer, puis faites glisser le plan.'
                + (genre === 'conduite' ? ' Classes de diamètre : étude nationale française des réseaux d\'eau potable (Irstea, 2018), selon le diamètre intérieur.' : '');
            svg.setAttribute('aria-label', 'Plan du réseau, ' + A.GENRES[genre][1] + ' en évidence. La recherche permet le même choix au clavier.');
        }

        /* Ouvrages sous le curseur : la conduite la plus proche, ou tous ceux d'un même groupe de symboles. */
        function viser(e) {
            var m = svg.getScreenCTM();
            if (!m) { return []; }
            var q = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse()), p = [q.x, q.y], mieux = null, d = PORTEE * parPixel();
            if (genre === 'conduite') {
                parGenre.conduite.forEach(function (x) {
                    var t = P.liens[x.id];
                    for (var i = 1; t && i < t.length; i++) { var v = distance(p, t[i - 1], t[i]); if (v < d) { d = v; mieux = x; } }
                });
                return mieux ? [mieux] : [];
            }
            groupes.forEach(function (g) { var v = Math.hypot(g.p[0] - p[0], g.p[1] - p[1]); if (v < d * 1.3) { d = v / 1.3; mieux = g; } });
            return mieux ? mieux.liste : [];
        }
        function decrire(l) {
            if (l.length > 1) { return l.length + ' ' + A.GENRES[genre][1] + ' au même endroit\n' + l.slice(0, 6).map(function (x) { return x.id; }).join(', ') + '\nCliquez pour choisir'; }
            var x = l[0];
            var k = genre === 'conduite' ? classeDn(x.diametre) : -1;
            return A.nom(x) + '\n' + (k >= 0 ? 'Classe ' + CLASSES_DN[k][1] + '\n' : '') + (x.arrete ? 'Déjà à l\'arrêt dans le modèle' : A.detail(x) + '\n' + (o.choisis().indexOf(x.cle) >= 0 ? 'Cliquez pour ne plus l\'arrêter' : 'Cliquez pour l\'arrêter'));
        }
        function dessinerPile(l) {
            pile.innerHTML = '<strong>' + l.length + ' ' + A.GENRES[genre][1] + ' au même endroit</strong>' + l.map(function (x) {
                var pris = o.choisis().indexOf(x.cle) >= 0;
                return '<button type="button" data-pile="' + esc(x.cle) + '" aria-pressed="' + pris + '"' + (x.arrete ? ' disabled' : '') + '><i class="' + (pris ? 'fas fa-square-check' : 'far fa-square') + '" aria-hidden="true"></i><span>' + esc(x.id) + '<small>' + (x.arrete ? 'Déjà à l\'arrêt dans le modèle' : esc(A.detail(x))) + '</small></span></button>';
            }).join('');
        }
        function ouvrirPile(l, e) {
            dessinerPile(l);
            pile.hidden = false;
            pile.liste = l;
            var s = pile.parentNode.getBoundingClientRect(), b = pile.getBoundingClientRect();
            pile.style.left = Math.max(8, Math.min(e.clientX - s.left + 10, s.width - b.width - 8)) + 'px';
            pile.style.top = Math.max(8, Math.min(e.clientY - s.top + 10, s.height - b.height - 8)) + 'px';
        }

        svg.addEventListener('pointerdown', function (e) { if (e.button === 0) { glisse = { x: e.clientX, y: e.clientY, vue: vue.slice(), bouge: false }; } });
        svg.addEventListener('pointermove', function (e) {
            if (glisse && (glisse.bouge || Math.hypot(e.clientX - glisse.x, e.clientY - glisse.y) > 5)) {
                if (!glisse.bouge) { glisse.bouge = true; svg.setPointerCapture(e.pointerId); pile.hidden = true; }
                var u = parPixel();
                vue[0] = glisse.vue[0] - (e.clientX - glisse.x) * u; vue[1] = glisse.vue[1] - (e.clientY - glisse.y) * u;
                borner();
                o.annoncer('');
                appliquer();
                return;
            }
            var l = e.pointerType === 'touch' ? [] : viser(e);
            svg.classList.toggle('est-visee', !!l.length && !l[0].arrete);
            survol.setAttribute('d', l.length === 1 && !l[0].arrete ? l[0].liens.map(function (i) { return P.liens[i] ? trace(P.liens[i]) : ''; }).join('') : '');
            o.annoncer(l.length && pile.hidden ? decrire(l) : '', e.clientX, e.clientY);
        });
        svg.addEventListener('pointerup', function (e) {
            var clic = glisse && !glisse.bouge;
            glisse = null;
            if (!clic) { return; }
            var l = viser(e);
            pile.hidden = true;
            if (l.length > 1) { o.annoncer(''); ouvrirPile(l, e); } else if (l.length && !l[0].arrete) { o.basculer(l[0].cle); if (e.pointerType !== 'touch') { o.annoncer(decrire(l), e.clientX, e.clientY); } }
        });
        svg.addEventListener('pointercancel', function () { glisse = null; });
        svg.addEventListener('pointerleave', function () { survol.setAttribute('d', ''); o.annoncer(''); });
        svg.addEventListener('wheel', function (e) {
            if (!e.ctrlKey && !e.metaKey) { return; }
            e.preventDefault();
            var q = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
            zoomer(e.deltaY < 0 ? 1.3 : 1 / 1.3, [q.x, q.y]);
        }, { passive: false });
        racine.addEventListener('click', function (e) {
            var x = e.target.closest('[data-montrer]'), z = e.target.closest('[data-zoom]'), p = e.target.closest('[data-pile]');
            if (x) { montrer(x.dataset.montrer); racine.querySelector('[data-montrer="' + genre + '"]').focus(); }
            if (z && z.dataset.zoom === 'tout') { vue = base.slice(); pile.hidden = true; appliquer(); } else if (z) { zoomer(z.dataset.zoom === 'plus' ? 1.6 : 1 / 1.6); }
            if (p) { o.basculer(p.dataset.pile); dessinerPile(pile.liste); }
        });
        document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { pile.hidden = true; } });
        document.addEventListener('pointerdown', function (e) { if (!racine.contains(e.target)) { pile.hidden = true; } });
        new ResizeObserver(function () { if (svg.getBoundingClientRect().width) { appliquer(); } }).observe(svg);

        function montrer(g) {
            if (!parGenre[g] || (permis && permis.indexOf(g) < 0)) { return; }
            genre = g;
            pile.hidden = true;
            dessinerTete();
            dessinerTheme();
            appliquer();
        }
        /* Ouvrage trouvé par la recherche : son genre passe en évidence et il revient à l'écran, sans changer le zoom. Les boutons
           de zoom partent ensuite de lui. */
        function situer(x) {
            var p = lieu(x);
            if (genre !== x.genre) { montrer(x.genre); }
            cherche = p;
            if (!p) { return; }
            if (!dansLaVue(p)) { vue[0] = p[0] - vue[2] / 2; vue[1] = p[1] - vue[3] / 2; borner(); }
            pile.hidden = true;
            appliquer();
            survol.setAttribute('d', x.liens.map(function (i) { return P.liens[i] ? trace(P.liens[i]) : ''; }).join(''));
        }
        /* liste : genres permis, ou null pour tous. */
        function limiter(liste) {
            permis = liste;
            var possibles = ORDRE.filter(function (g) { return parGenre[g] && (!permis || permis.indexOf(g) >= 0); });
            if (possibles.length) { montrer(possibles.indexOf(genre) >= 0 ? genre : possibles[0]); }
        }
        limiter(null);
        return { element: racine, montrer: montrer, limiter: limiter, situer: situer, rafraichir: dessinerSymboles };
    }

    window.HPArretPlan = { creer: creer, classeDn: classeDn, CLASSES_DN: CLASSES_DN };
}());
