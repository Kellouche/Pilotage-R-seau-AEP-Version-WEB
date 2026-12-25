/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Page « Arrêt d'ouvrage » : cartes sans et avec l'arrêt, eau fournie heure par heure, barres par heure de
 *         début (SVG). Un tracé par classe de points : un grand réseau reste léger. Couleurs : css/hp/arret.css.
 */
(function () {
    'use strict';

    var A = window.HPArret, nb = A.nb, hj = A.hj, esc = A.esc, PIED = 34;
    var f = function (v) { return v.toFixed(1); };
    var rond = function (m) { var e = Math.pow(10, Math.floor(Math.log10(m || 1))), q = m / e; return (q <= 1 ? 1 : q <= 2 ? 2 : q <= 5 ? 5 : 10) * e; };
    var svg = function (l, h, contenu) { return '<svg width="' + l + '" height="' + h + '" aria-hidden="true">' + contenu + '</svg>'; };

    /* Plan du réseau, prêt une fois pour toutes ; null si le fichier n'a pas de coordonnées. */
    function plan(reseau) {
        var ids = Object.keys(reseau.noeuds), x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
        ids.forEach(function (n) { var p = reseau.noeuds[n]; x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); });
        if (ids.length < 2 || !(x1 - x0 + y1 - y0 > 0)) { return null; }
        var W = 1000, MG = 50, HMAX = 1000, E = Math.min((W - 2 * MG) / Math.max(x1 - x0, 1e-9), (HMAX - 2 * MG) / Math.max(y1 - y0, 1e-9));
        var dx = (W - (x1 - x0) * E) / 2, H = Math.max(Math.round((y1 - y0) * E + 2 * MG + 40), 260);
        var P = { W: W, H: H, E: E, reseau: reseau, petit: ids.length > 1500 ? 0.55 : 1, liens: {} };
        P.xy = function (p) { return [dx + (p[0] - x0) * E, MG + (y1 - p[1]) * E]; };
        P.noeud = function (n) { return reseau.noeuds[n] ? P.xy(reseau.noeuds[n]) : null; };
        P.fond = reseau.liens.map(function (l) {
            var a = P.noeud(l[1]), b = P.noeud(l[2]);
            if (!a || !b) { return ''; }
            var t = [a].concat(l[4].map(P.xy), [b]);
            P.liens[l[0]] = t;
            return 'M' + t.map(function (p) { return f(p[0]) + ' ' + f(p[1]); }).join('L');
        }).join('');
        return P;
    }

    function carre(P, n, ferme, r) {
        var p = P.noeud(n);
        return p ? '<rect x="' + f(p[0] - r) + '" y="' + f(p[1] - r) + '" width="' + 2 * r + '" height="' + 2 * r + '" stroke-width="3" class="' + (ferme ? 'ao-c-source--fermee' : 'ao-c-source') + '"/>' : '';
    }
    function milieu(t) {
        var total = 0, parcouru = 0, i, d = [];
        for (i = 1; i < t.length; i++) { d.push(Math.hypot(t[i][0] - t[i - 1][0], t[i][1] - t[i - 1][1])); total += d[i - 1]; }
        for (i = 0; i < d.length; i++) {
            if (parcouru + d[i] >= total / 2) { var q = d[i] ? (total / 2 - parcouru) / d[i] : 0; return [t[i][0] + q * (t[i + 1][0] - t[i][0]), t[i][1] + q * (t[i + 1][1] - t[i][1])]; }
            parcouru += d[i];
        }
        return t[0];
    }
    var disque = function (p, r) { return 'M' + f(p[0] - r) + ' ' + f(p[1]) + 'a' + r + ' ' + r + ' 0 1 0 ' + 2 * r + ' 0a' + r + ' ' + r + ' 0 1 0 ' + -2 * r + ' 0'; };

    /* Couleurs des points, de la moins à la plus gênante. « ok », « bas » et « sec » décrivent le cas normal, sur les deux cartes ; la seconde
       ne change de couleur que là où l'arrêt agit : « touche » (moins bien desservi) et « prive » (sans eau). */
    var AVANT = ['ok', 'bas', 'sec'], RAYONS = { ok: 4, bas: 6.5, sec: 8, touche: 7, prive: 8.5 };
    function couleur(r, cas, k, i) {
        var e = cas ? r.effet(k, i) : '';
        return e === 'sec' ? 'prive' : e === 'passe' || e === 'aggrave' ? 'touche' : AVANT[r.sansArret(k, i)];
    }

    /* cas : 0 sans arrêt, 1 avec l'arrêt ; k : heure affichée, ou 'periode'. */
    function carte(P, r, ouvrages, k, cas) {
        var lots = { ok: '', bas: '', sec: '', touche: '', prive: '' }, s, i, p;
        for (i = 0; i < r.np; i++) {
            p = P.noeud(r.points[i]);
            if (p) { var c = couleur(r, cas, k, i); lots[c] += disque(p, RAYONS[c] * P.petit); }
        }
        s = '<path class="ao-c-lien" stroke-width="' + 2 * P.petit + '" d="' + P.fond + '"/>';
        Object.keys(lots).forEach(function (c) { if (lots[c]) { s += '<path class="ao-c-' + c + '" d="' + lots[c] + '"/>'; } });
        var arretes = {};
        ouvrages.forEach(function (o) { o.liens.forEach(function (l) { arretes[l] = 1; }); });
        P.reseau.ouvrages.forEach(function (o) {
            if (o.genre !== 'source' && o.genre !== 'reservoir') { return; }
            s += carre(P, o.id, o.arrete || cas && o.liens.every(function (l) { return arretes[l]; }), P.petit < 1 ? 7 : 9);
            p = P.noeud(o.id);
            if (p && P.petit === 1) { s += '<text x="' + f(Math.min(Math.max(p[0], 60), P.W - 60)) + '" y="' + f(p[1] + 34) + '" text-anchor="middle" font-size="20" class="ao-c-texte ao-c-halo">' + esc(o.id) + '</text>'; }
        });
        if (cas) {
            Object.keys(arretes).forEach(function (l) {
                var t = P.liens[l];
                if (!t) { return; }
                var m = milieu(t);
                s += '<path class="ao-c-arret" stroke-width="5" d="M' + t.map(function (q) { return f(q[0]) + ' ' + f(q[1]); }).join('L') + '"/>'
                    + '<circle cx="' + f(m[0]) + '" cy="' + f(m[1]) + '" r="13" class="ao-c-marque" stroke-width="3"/><path class="ao-c-arret" stroke-width="3.5" d="M' + f(m[0] - 5) + ' ' + f(m[1] - 5) + 'l10 10m0 -10l-10 10"/>';
            });
        }
        var yb = P.H - 22, parUnite = P.reseau.metres_par_unite;
        if (parUnite) {
            var longueur = rond(150 / P.E * parUnite), u = longueur / parUnite * P.E;
            s += '<path d="M50 ' + (yb - 6) + 'v6h' + f(u) + 'v-6" class="ao-c-arret" stroke-width="2"/><text x="' + f(60 + u) + '" y="' + (yb + 2) + '" font-size="20" class="ao-c-texte">' + (longueur >= 1000 ? nb(longueur / 1000) + ' km' : nb(longueur) + ' m') + '</text>';
        }
        s += '<path d="M' + (P.W - 45) + ' 62l9 -30l9 30l-9 -7z" class="ao-c-nord"/><text x="' + (P.W - 36) + '" y="26" text-anchor="middle" font-size="20" class="ao-c-texte">N</text>';
        return '<svg viewBox="0 0 ' + P.W + ' ' + P.H + '" role="img" data-carte="' + cas + '" aria-label="Carte du réseau ' + (cas ? 'avec l\'arrêt' : 'sans arrêt') + (k === 'periode' ? ' sur toute la période' : ' à ' + hj(k)) + '">' + s + '<circle class="ao-c-vise" r="13" cx="-50" cy="-50"/></svg>';
    }

    /* Point le plus proche du curseur, à moins de 30 unités du plan ; -1 sinon. */
    function viser(P, r, dessin, x, y) {
        var m = dessin.getScreenCTM();
        if (!m) { return -1; }
        var q = new DOMPoint(x, y).matrixTransform(m.inverse()), mieux = -1, d2 = 900;
        for (var i = 0; i < r.np; i++) {
            var p = P.noeud(r.points[i]);
            if (p) { var e = (p[0] - q.x) * (p[0] - q.x) + (p[1] - q.y) * (p[1] - q.y); if (e < d2) { d2 = e; mieux = i; } }
        }
        return mieux;
    }

    function legende(r, reserves, k, cas) {
        var pastille = function (c, texte, n) { return '<li>' + svg(16, 16, '<circle class="ao-c-' + c + '" cx="8" cy="8" r="' + RAYONS[c] * 0.8 + '"/>') + '<span>' + texte + ' : <strong>' + nb(n) + '</strong></span></li>'; };
        var liste = function (lignes) { return '<ul class="ao-legende">' + lignes + '</ul>'; }, s = A.seuil(r.seuil), source = reserves ? 'Source ou réservoir' : 'Source';
        var avant = function (n) { return pastille('ok', 'Bien desservi (' + s + ' ou plus)', n[0]) + pastille('bas', 'Mal desservi (sous ' + s + ')', n[1]) + pastille('sec', 'Sans eau', n[2]); };
        var reperes = '<li>' + svg(16, 16, '<rect x="3" y="3" width="10" height="10" class="ao-c-source"/>') + source + '</li>'
            + '<li>' + svg(16, 16, '<rect x="3" y="3" width="10" height="10" class="ao-c-source--fermee" stroke-width="1.8"/>') + source + (reserves ? ' à l\'arrêt' : ' fermée') + '</li>';
        if (!cas) { return liste(avant(r.compterSansArret(k)) + reperes); }
        var b = r.bilan(k), dont = function (neufs, deja) {
            var t = !neufs && !deja ? '' : !deja ? 'bien desservi' + (neufs > 1 ? 's' : '') + ' sans l\'arrêt' : !neufs ? 'déjà mal desservi' + (deja > 1 ? 's' : '') + ' sans l\'arrêt'
                : 'dont ' + A.pl(neufs, 'bien desservi', 'bien desservis') + ' sans l\'arrêt et ' + A.pl(deja, 'déjà mal desservi', 'déjà mal desservis');
            return t ? '<li class="ao-dont">' + t + '</li>' : '';
        };
        return '<div><p class="ao-groupe">Touchés par l\'arrêt</p>' + liste(pastille('touche', 'Moins bien desservi à cause de l\'arrêt', b.nouveauxBas + b.dejaBas) + dont(b.nouveauxBas, b.dejaBas) + pastille('prive', 'Sans eau à cause de l\'arrêt', b.nouveauxSec + b.dejaSec) + dont(b.nouveauxSec, b.dejaSec))
            + '<p class="ao-groupe">Autres points : mêmes couleurs que sans arrêt</p>' + liste(avant(r.compterInchanges(k)))
            + '<p class="ao-groupe">Ouvrages</p>' + liste('<li>' + svg(16, 16, '<circle cx="8" cy="8" r="6.5" class="ao-c-marque" stroke-width="1.5"/><path class="ao-c-arret" stroke-width="1.8" d="M5.5 5.5l5 5m0 -5l-5 5"/>') + 'Ouvrage arrêté</li>' + reperes) + '</div>';
    }

    function cadre(L, HT, G, max, unite) {
        var pas = rond(max / 4), y = function (v) { return HT - 34 - v / max * (HT - 64); }, s = '';
        for (var v = 0; v <= max * 1.001; v += pas) {
            s += '<line class="ao-g-grille" x1="' + G + '" x2="' + (L - 12) + '" y1="' + f(y(v)) + '" y2="' + f(y(v)) + '"/><text class="ao-g-axe" x="' + (G - 8) + '" y="' + f(y(v) + 4) + '" text-anchor="end">' + nb(v, pas < 0.1 ? 2 : pas < 1 ? 1 : 0) + '</text>';
        }
        return { s: s + '<text class="ao-g-axe" x="' + G + '" y="14">' + unite + '</text>', y: y };
    }

    /* largeur : place disponible, en pixels ; le graphe est tracé à cette longueur, ses textes gardent leur taille (608 : largeur minimale, au-delà de l'écran on fait défiler). */
    function longueur(largeur) { return Math.max(608, Math.round(largeur || 860)); }

    function debit(r, largeur) {
        var vue = r.courbe.filter(function (x) { return r.f <= 24 && r.courbe[0].k <= 0 || x.k >= r.a - 3; }), d0 = vue[0].k, d1 = vue[vue.length - 1].k + 1;
        if (r.f <= 24 && d0 >= 0) { vue = vue.filter(function (x) { return x.k < d0 + 24; }); d1 = vue[vue.length - 1].k + 1; }
        var L = longueur(largeur), HT = L > 1200 ? 330 : 270, G = 56, X = function (k) { return G + (k - d0) / (d1 - d0) * (L - G - 12); };
        var c = cadre(L, HT, G, Math.max.apply(null, vue.map(function (x) { return Math.max(x.sans, x.avec); })) * 1.12, 'm³/h');
        var marche = function (q) { return vue.map(function (x, j) { return (j ? 'L' : 'M') + f(X(x.k)) + ' ' + f(c.y(x[q])) + 'H' + f(X(x.k + 1)); }).join(''); };
        var s = '<rect class="ao-g-zone" x="' + f(X(r.a)) + '" y="24" width="' + f(X(r.b) - X(r.a)) + '" height="' + (HT - 58) + '"/>' + c.s, k;
        vue.forEach(function (x) {
            if (x.k >= r.a && x.k < r.f && x.sans > x.avec) { s += '<rect class="ao-g-manque" x="' + f(X(x.k)) + '" width="' + f(X(x.k + 1) - X(x.k)) + '" y="' + f(c.y(x.sans)) + '" height="' + f(c.y(x.avec) - c.y(x.sans)) + '"/>'; }
        });
        s += '<path class="ao-g-avec" d="' + marche('avec') + '"/><path class="ao-g-sans" d="' + marche('sans') + '"/><text class="ao-g-axe" x="' + f((X(r.a) + X(r.b)) / 2) + '" y="38" text-anchor="middle">Arrêt</text>';
        var pas = d1 - d0 > 36 ? 6 : 3;
        for (k = Math.ceil(d0 / pas) * pas; k <= d1; k += pas) { s += '<text class="ao-g-axe" x="' + f(X(k)) + '" y="' + (HT - 12) + '" text-anchor="middle">' + (k === 24 && d1 === 24 ? '24 h' : A.heure(k)) + '</text>'; }
        [[24, 'Lendemain'], [48, 'Surlendemain']].forEach(function (j) {
            if (j[0] > d0 && j[0] < d1) { s += '<path class="ao-c-lien" stroke-width="1" stroke-dasharray="2 3" d="M' + f(X(j[0])) + ' 24V' + (HT - 34) + '"/><text class="ao-g-axe" x="' + f(X(j[0]) + 5) + '" y="' + (HT - 42) + '">' + j[1] + '</text>'; }
        });
        vue.forEach(function (x) {
            var sec = x.k >= r.a && x.k < r.f ? '\nPoints sans eau : ' + nb(r.compter(1, x.k).sec) : '';
            s += '<rect class="ao-g-cible" x="' + f(X(x.k)) + '" y="24" width="' + f(X(x.k + 1) - X(x.k)) + '" height="' + (HT - 58) + '" data-bulle="De ' + hj(x.k) + ' à ' + hj(x.k + 1) + '\nSans arrêt : ' + nb(x.sans, 1) + ' m³/h\nAvec l\'arrêt : ' + nb(x.avec, 1) + ' m³/h' + sec + '"/>';
        });
        return '<div class="ao-defile"><svg class="ao-g-svg" viewBox="0 0 ' + L + ' ' + HT + '" role="img" aria-label="Eau fournie heure par heure, sans et avec l\'arrêt">' + s + '</svg></div><ul class="ao-legende"><li>'
            + svg(28, 10, '<path class="ao-g-sans" d="M0 5h28"/>') + 'Sans arrêt</li><li>' + svg(28, 10, '<path class="ao-g-avec" d="M0 5h28"/>') + 'Avec l\'arrêt</li><li>' + svg(16, 12, '<rect class="ao-g-manque" width="16" height="12"/>') + 'Eau non fournie à cause de l\'arrêt</li></ul>';
    }

    /* Une barre par heure de début : [{ debut, sec, passe, perdu }]. */
    function creneaux(r, tous, mieux, largeur) {
        var L = longueur(largeur), HT = L > 1200 ? 310 : 250, G = 56, pas = (L - G - 12) / 24, c = cadre(L, HT, G, Math.max.apply(null, tous.map(function (x) { return x.perdu; }).concat(0.1)) * 1.15, 'm³ non fournis'), s = c.s, marques = [];
        tous.forEach(function (x, i) {
            var X = G + i * pas, y = c.y(Math.max(x.perdu, 0)), choisi = x.debut === r.a, meilleur = x.debut === mieux;
            s += '<rect class="ao-g-barre' + (choisi ? ' ao-g-barre--choix' : meilleur ? ' ao-g-barre--mieux' : '') + '" x="' + f(X + pas * 0.15) + '" width="' + f(pas * 0.7) + '" y="' + f(y) + '" height="' + f(Math.max(c.y(0) - y, 1)) + '" rx="2"/><text class="ao-g-axe" x="' + f(X + pas / 2) + '" y="' + (HT - 16) + '" text-anchor="middle">' + x.debut + ' h</text>';
            if (choisi || meilleur) {
                var haut = Math.min.apply(null, tous.slice(Math.max(0, i - 1), i + 2).map(function (q) { return c.y(Math.max(q.perdu, 0)); }));
                var proche = marques.some(function (j) { return i - j < 4; });
                marques.push(i);
                s += '<text class="ao-g-fort ao-c-halo" x="' + f(Math.min(Math.max(X + pas / 2, G + 46), L - 50)) + '" y="' + f(haut - (proche ? 22 : 6)) + '" text-anchor="middle">' + (choisi ? 'Choisi' : 'Le moins gênant') + '</text>';
            }
            s += '<rect class="ao-g-cible ao-g-cible--clic" x="' + f(X) + '" y="24" width="' + f(pas) + '" height="' + (HT - 44) + '" data-debut="' + x.debut + '" data-bulle="De ' + x.debut + ' h à ' + hj(x.debut + r.b - r.a) + '\nPoints sans eau : ' + nb(x.sec) + '\nPassent sous ' + A.seuil(r.seuil) + ' : ' + nb(x.passe) + '\nNon fourni : ' + A.vol(x.perdu) + '"/>';
        });
        return '<div class="ao-defile"><svg class="ao-g-svg" viewBox="0 0 ' + L + ' ' + HT + '" role="img" aria-label="Eau non fournie selon l\'heure de début de l\'arrêt">' + s + '</svg></div><p class="ao-aide">Heure de début de l\'arrêt. Le classement retient d\'abord le moins de points sans eau, puis le moins d\'eau non fournie.</p>';
    }

    window.HPArretFigures = { plan: plan, milieu: milieu, rond: rond, carte: carte, couleur: couleur, viser: viser, legende: legende, debit: debit, creneaux: creneaux };
}());
