/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-26
 * Objet : Page « Arrêt d'ouvrage » : lecture de la comparaison calculée par le serveur (grilles heure par point),
 *         écriture des nombres, des heures et des noms d'ouvrages. Aucun calcul hydraulique ici.
 */
(function () {
    'use strict';

    var GENRES = {
        conduite: ['Conduite', 'conduites'], pompe: ['Pompe', 'pompes'], vanne: ['Vanne', 'vannes'],
        source: ['Source', 'sources'], reservoir: ['Réservoir', 'réservoirs'],
        point: ['Point', 'points']   // page « Incendie » : un poteau se place à un point du modèle
    };
    var EFFETS = { 1: 'sec', 2: 'passe', 3: 'aggrave' };

    function esc(t) {
        return String(t).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
    }
    var formateurs = {};
    function nb(v, d) {
        d = d || 0;
        formateurs[d] = formateurs[d] || new Intl.NumberFormat('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d });
        return formateurs[d].format(Math.abs(v) < 0.5 * Math.pow(10, -d) ? 0 : v);
    }
    function pl(n, un, plusieurs) { return nb(n) + ' ' + (Math.abs(n) > 1 ? plusieurs : un); }
    function vol(v) { return nb(v, Math.abs(v) < 100 ? 1 : 0) + ' m³'; }
    /* Vers le bas : une pression sous le seuil ne s'affiche jamais égale au seuil. */
    function metres(p) { return nb(Math.floor(p * 10 + 1e-6) / 10, 1) + ' m'; }
    function seuil(v) { return nb(v, v === Math.round(v) ? 0 : 1) + ' m'; }
    function enListe(t) { return t.length < 2 ? t.join('') : t.slice(0, -1).join(', ') + ' et ' + t[t.length - 1]; }

    /* k : heures comptées depuis minuit du jour où l'arrêt commence. */
    function heure(k) { return ((k % 24) + 24) % 24 + ' h'; }
    function hj(k) { return k <= 24 ? (k < 0 ? heure(k) : k + ' h') : heure(k) + (k <= 48 ? ' le lendemain' : ' le surlendemain'); }

    function nom(o) { return GENRES[o.genre][0] + ' ' + o.id; }
    function detail(o) {
        if (o.genre === 'point') { return 'Point du modèle'; }
        if (o.genre === 'source' || o.genre === 'reservoir') {
            return (o.liens.length > 1 ? o.liens.length + ' liaisons fermées : ' : 'Liaison fermée : ') + o.liens.slice(0, 4).join(', ') + (o.liens.length > 4 ? '…' : '');
        }
        var t = [];
        if (o.genre === 'conduite' && o.diametre) { t.push('Diamètre ' + nb(o.diametre, o.diametre % 1 ? 1 : 0) + ' mm'); }
        if (o.genre === 'conduite' && o.longueur) { t.push(nb(o.longueur) + ' m'); }
        t.push((t.length ? 'de ' : 'De ') + o.de + ' à ' + o.a);
        return t.join(', ');
    }

    function decoder(texte, Type) {
        var brut = atob(texte), octets = new Uint8Array(brut.length);
        for (var i = 0; i < brut.length; i++) { octets[i] = brut.charCodeAt(i); }
        return new Type(octets.buffer);
    }

    /* Comparaison reçue du serveur, prête à afficher. « n » heures observées à partir de « a ». */
    function lire(reponse, demande) {
        var g = reponse.grilles, np = reponse.points.length, a = reponse.debut, r = {
            demande: demande, t: reponse.totaux, points: reponse.points, np: np, seuil: reponse.seuil, pda: reponse.pda, a: a, b: a + reponse.duree,
            f: a + reponse.duree + reponse.suites, suites: reponse.suites, methode: reponse.methode, durees: reponse.durees, creneaux: reponse.creneaux,
            coefficient: reponse.coefficient, debits: reponse.debit_des_ouvrages, desequilibre: reponse.desequilibre, ecartees: reponse.ecartees, manque: reponse.manque_sans, pireH: a + reponse.pire_heure
        };
        r.n = r.f - r.a;
        r.touches = reponse.touches.map(function (p) { return Object.assign({}, p, { id: reponse.points[p.point], effet: EFFETS[p.effet] }); });
        r.courbe = reponse.par_heure.map(function (x, s) { return { k: a + s - reponse.debut_calcul, sans: x.sans, avec: x.avec }; });
        var v = {
            p0: decoder(g.pression_sans, Int16Array), p1: decoder(g.pression_avec, Int16Array), e0: decoder(g.etat_sans, Uint8Array), ef: decoder(g.effet, Uint8Array),
            e1: decoder(g.etat_avec, Uint8Array), d: decoder(g.demande, Float32Array), s0: decoder(g.part_sans, Uint16Array), s1: decoder(g.part_avec, Uint16Array)
        };
        function lecteur(cle, echelle) { return function (k, i) { return v[cle][(k - a) * np + i] / echelle; }; }
        r.pression = [lecteur('p0', 10), lecteur('p1', 10)];
        r.etat = [lecteur('e0', 1), lecteur('e1', 1)];   // 0 servi en entier, 1 sous le seuil, 2 sans eau
        r.recu = [lecteur('s0', 10000), lecteur('s1', 10000)];
        r.besoin = lecteur('d', 1);
        /* Toute la période : état le plus défavorable de chaque point sans l'arrêt, et ce que l'arrêt lui fait. */
        r.pire = new Uint8Array(np);
        v.e0.forEach(function (e, j) { if (e > r.pire[j % np]) { r.pire[j % np] = e; } });
        /* Effet de l'arrêt sur un point, sur la période ou à une heure : sec, passe (bien desservi sans l'arrêt), aggrave (mal desservi
           sans l'arrêt), normal (mal desservi sans l'arrêt, rien d'aggravé) ou '' (bien desservi dans les deux cas). */
        var periode = Array.from(r.pire, function (e) { return e ? 'normal' : ''; });
        r.touches.forEach(function (p) { periode[p.point] = p.effet; });
        r.effet = function (k, i) { return k === 'periode' ? periode[i] : EFFETS[v.ef[(k - a) * np + i]] || (v.e0[(k - a) * np + i] ? 'normal' : ''); };
        r.sansArret = function (k, i) { return k === 'periode' ? r.pire[i] : v.e0[(k - a) * np + i]; };
        r.compterEffets = function (k) {
            var n = { '': 0, normal: 0, aggrave: 0, passe: 0, sec: 0 };
            for (var i = 0; i < np; i++) { n[r.effet(k, i)]++; }
            return n;
        };
        r.compterSansArret = function (k) {
            var n = [0, 0, 0];
            for (var i = 0; i < np; i++) { n[r.sansArret(k, i)]++; }
            return n;
        };
        /* Points mal desservis avec l'arrêt : tous ceux du cas normal, plus ceux que l'arrêt ajoute. « sec » : dont sans eau.
           Le total n'est donc jamais inférieur au cas normal ; c'est la somme des points colorés de la seconde carte. */
        r.bilan = function (k) {
            var avant = r.compterSansArret(k), b = { avant: avant[1] + avant[2], secAvant: avant[2], sec: avant[2], nouveauxSec: 0, nouveauxBas: 0, dejaSec: 0, dejaBas: 0 };
            for (var i = 0; i < np; i++) {
                var e = r.effet(k, i), s = r.sansArret(k, i);
                if (e === 'sec') { b[s ? 'dejaSec' : 'nouveauxSec']++; if (s !== 2) { b.sec++; } } else if (e === 'passe') { b.nouveauxBas++; } else if (e === 'aggrave') { b.dejaBas++; }
            }
            b.nouveaux = b.nouveauxSec + b.nouveauxBas;
            b.aggraves = b.dejaSec + b.dejaBas;
            b.total = b.avant + b.nouveaux;
            return b;
        };
        /* Points que l'arrêt ne touche pas, selon leur état sans l'arrêt : [bien desservis, mal desservis, sans eau]. */
        r.compterInchanges = function (k) {
            var n = [0, 0, 0];
            for (var i = 0; i < np; i++) { var e = r.effet(k, i); if (!e || e === 'normal') { n[r.sansArret(k, i)]++; } }
            return n;
        };
        r.plusBasse = function (cas, i) { var m = Infinity; for (var k = r.a; k < r.f; k++) { m = Math.min(m, r.pression[cas](k, i)); } return m; };
        r.compter = function (cas, k) {
            var n = { bas: 0, sec: 0 };
            for (var i = 0; i < np; i++) { var e = r.etat[cas](k, i); if (e === 2) { n.sec++; } else if (e === 1) { n.bas++; } }
            return n;
        };
        return r;
    }

    /* Le créneau le moins gênant : d'abord le moins de points sans eau, puis le moins d'eau non fournie. */
    function meilleur(tous) {
        return tous.slice().sort(function (x, y) { return x.sec - y.sec || Math.round(x.perdu * 10) - Math.round(y.perdu * 10) || x.debut - y.debut; })[0].debut;
    }

    window.HPArret = {
        GENRES: GENRES, esc: esc, nb: nb, pl: pl, vol: vol, metres: metres, seuil: seuil, enListe: enListe, heure: heure, hj: hj, nom: nom, detail: detail, lire: lire, meilleur: meilleur
    };
}());
