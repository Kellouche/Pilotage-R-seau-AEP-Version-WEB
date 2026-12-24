/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-24
 * Objet : Thème « Pompes et réservoirs » de la page de résultats (window.HPOuvrages), rempli à partir du
 *         bloc « ouvrages » du calcul (core/ouvrages.py) : constat, journée des ouvrages, détail et courbes
 *         de l'ouvrage choisi, points à vérifier. Aucune valeur inventée ; couleurs = jetons de tokens.css.
 */
(function () {
    'use strict';

    var LIGNE = 21, HAUT = 58, PREMIERS = 8, ORDRE = { crit: 0, warn: 1, ok: 2 };

    /* section : #theme-ouvrages ; o : bloc « ouvrages » (absent d'un calcul antérieur au 24/12/2026).
       outils : nav(cible, etat, html) et entree, l'entrée du sommaire ; attendu : le modèle a des ouvrages.
       Sans pompe ni réservoir, le thème et son entrée restent masqués. */
    function rendre(section, o, outils) {
        var A = window.HPAnalyse, O = A._outils, fr = A.fr, esc = A.texte, el = O.el, jeton = O.jeton;
        var role = function (nom) { return section.querySelector('[data-role="' + nom + '"]'); };
        var pompes = (o || {}).pompes || [], cuves = (o || {}).reservoirs || [];
        var ancien = !o && outils.attendu, present = pompes.length + cuves.length > 0 || ancien;
        section.hidden = !present;
        outils.entree.hidden = !present;
        if (!present) { return; }

        o = o || {};
        var T = o.heures, total = o.duree_h, vapeur = outils.vapeur || o.pression_vapeur_m, limite = fr(vapeur, 1).replace('-', '−') + ' m', choisi = null, onglet = pompes.length ? 'pompes' : 'reservoirs', tout = false;
        var parEtat = function (a, b) { return ORDRE[a.etat] - ORDRE[b.etat]; };
        var parNom = function (a, b) { return String(a.id).localeCompare(String(b.id), 'fr', { numeric: true }); };
        pompes = pompes.slice().sort(function (a, b) { return parEtat(a, b) || b.energie_kwh - a.energie_kwh || parNom(a, b); });
        cuves = cuves.slice().sort(function (a, b) { return parEtat(a, b) || b.au_minimum_h - a.au_minimum_h || parNom(a, b); });
        section.querySelectorAll('[data-bloc]').forEach(function (b) { b.hidden = !(b.dataset.bloc === 'pompes' ? pompes : cuves).length; });
        role('onglets').hidden = !pompes.length || !cuves.length;
        section.querySelector('.hp-ouv-colonnes').toggleAttribute('data-seule', !pompes.length || !cuves.length);

        var pl = function (n, mot) { return n > 1 ? mot + 's' : mot; };
        var critP = pompes.filter(function (p) { return p.etat === 'crit'; }), critC = cuves.filter(function (c) { return c.etat === 'crit'; });
        var libres = pompes.filter(function (p) { return p.continue && !p.commande; });
        var transferts = pompes.filter(function (p) { return p.marche_h > 0 && p.de_bache && p.vers_bache; });
        var negatives = pompes.filter(function (p) { return p.etat === 'warn'; });
        var instant = !(total > 0);
        var etat = critP.length + critC.length ? 'crit' : (libres.length + negatives.length ? 'warn' : 'ok');
        if (instant) { etat = 'neutre'; }
        outils.nav('theme-ouvrages', etat, instant ? '—' : critP.length + critC.length + '<small> / ' + (pompes.length + cuves.length) + '</small>');
        role('etat').dataset.etat = etat;
        role('etat').textContent = { crit: 'Critique', warn: 'Vigilance', ok: 'Conforme', neutre: 'Non évalué' }[etat];
        role('calcule').hidden = instant;
        if (instant) {
            role('phrase').textContent = ancien ? 'Ce calcul ne contient pas l\'analyse des pompes et des réservoirs. Relancez-le pour la voir.'
                : 'Le calcul porte sur un seul instant : il ne montre ni la marche des pompes ni les niveaux des réservoirs. Relancez-le sur 24 h.';
            role('chiffres').innerHTML = '';
            return;
        }

        // ---------- Constat ----------
        var phrases = [];
        if (libres.length) {
            phrases.push(fr(libres.length) + ' ' + pl(libres.length, 'pompe') + ' sur ' + fr(pompes.length) + (libres.length > 1 ? ' tournent' : ' tourne') + ' sans arrêt, faute de commande dans le modèle');
        } else if (pompes.length) {
            var arretees = pompes.filter(function (p) { return !(p.marche_h > 0); }).length;
            phrases.push(arretees === pompes.length ? 'aucune pompe ne fonctionne' : 'aucune pompe ne tourne sans arrêt faute de commande');
        }
        if (cuves.length) {
            phrases.push(critC.length ? fr(critC.length) + ' ' + pl(critC.length, 'réservoir') + ' sur ' + fr(cuves.length) + (critC.length > 1 ? ' descendent' : ' descend') + ' au niveau minimal pendant la période simulée'
                : 'aucun réservoir n\'atteint son niveau minimal');
        }
        var phrase = phrases.join(', et ') + '.';
        role('phrase').textContent = phrase.charAt(0).toUpperCase() + phrase.slice(1);

        var energie = pompes.reduce(function (s, p) { return s + p.energie_kwh; }, 0), chiffres = [];
        if (cuves.length) {
            chiffres.push([critC.length ? 'crit' : 'ok', critC.length, ' / ' + fr(cuves.length), critC.length
                ? pl(critC.length, 'réservoir') + ' au niveau minimal' + (critC[0].au_minimum_h > 0 ? ' · le plus long : ' + esc(critC[0].id) + ', ' + fr(critC[0].au_minimum_h, 1) + ' h' : '') : 'réservoir au niveau minimal']);
        }
        if (pompes.length) {
            chiffres.push([critP.length ? 'crit' : (negatives.length ? 'warn' : 'ok'), critP.length, ' / ' + fr(pompes.length),
                (critP.length > 1 ? 'pompes aspirent' : 'pompe aspire') + ' sous ' + limite + (critP.length ? ' : fonctionnement impossible en réalité' : '')
                    + (negatives.length ? ' · ' + fr(negatives.length) + (critP.length ? ' ' + pl(negatives.length, 'autre') : '') + ' en pression négative' : '')]);
            var transfert = transferts.reduce(function (s, p) { return s + p.energie_kwh; }, 0);
            chiffres.push([transferts.length ? 'warn' : 'neutre', energie / total * 24, ' kWh/jour', (o.demande_m3 > 0 && energie > 0 ? fr(energie / o.demande_m3, 2) + ' kWh par m³ distribué' : 'énergie absorbée par les pompes')
                + (transferts.length && energie > 0 ? ', dont ' + fr(transfert / energie * 100) + ' % pour ' + fr(transferts.length) + ' ' + pl(transferts.length, 'pompe') + ' entre bâches' : '')]);
        }
        role('chiffres').innerHTML = chiffres.map(function (c) {
            return '<div class="hp-res-chiffre" data-etat="' + c[0] + '"><p class="hp-res-chiffre__valeur">' + fr(c[1]) + '<small>' + c[2] + '</small></p><p class="hp-res-chiffre__libelle">' + c[3] + '</p></div>';
        }).join('');

        // ---------- Preuve : la période simulée, ouvrage par ouvrage ----------
        var planches = [], tCourant = 0;
        var heure = function (t) { var m = Math.round(t * 60); return Math.floor(m / 60) + ' h ' + String(m % 60).padStart(2, '0'); };
        var rang = function (t) { var i = 0; while (i < T.length - 1 && T[i + 1] <= t + 1e-6) { i++; } return i; };
        var pasAxe = total <= 8 ? 1 : total <= 24 ? 6 : total <= 72 ? 12 : 24;
        var graduations = [];
        for (var g0 = 0; g0 <= total + 1e-6; g0 += pasAxe) { graduations.push(g0); }
        var dMax = Math.max.apply(null, o.demande_ls.concat([0])), dureeCourte = function (h) { return fr(h, h >= 100 || Math.abs(h - Math.round(h)) < 0.05 ? 0 : 1) + ' h'; };
        var court = function (id, n) { id = String(id); return id.length > n ? id.slice(0, n - 1) + '…' : id; };

        function planche(svg, liste, dessiner, valeur) {
            if (!liste.length) { return; }
            svg.textContent = '';
            var W = svg.clientWidth || 440, g = 82, d = 50, H = HAUT + liste.length * LIGNE + 20;
            svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
            svg.setAttribute('height', H);
            var X = function (t) { return g + t / total * (W - g - d); };
            if (dMax > 0) {   // demande du réseau : repère commun aux deux planches
                var base = HAUT - 12, Y = function (v) { return base - Math.max(0, v) / dMax * (HAUT - 20); }, trace = 'M' + X(0) + ' ' + base;
                o.demande_ls.forEach(function (v, i) { trace += 'L' + X(T[i]).toFixed(1) + ' ' + Y(v).toFixed(1) + (i < T.length - 1 ? 'L' + X(T[i + 1]).toFixed(1) + ' ' + Y(v).toFixed(1) : ''); });
                el('path', { d: trace + 'L' + X(total) + ' ' + base + 'Z', 'data-marque': 'demande' }, svg);
                el('text', { x: 4, y: HAUT - 16 }, svg).textContent = 'Demande';
                el('text', { x: W - 2, y: 18, 'text-anchor': 'end' }, svg).textContent = fr(dMax, dMax < 10 ? 1 : 0) + ' l/s';
            }
            graduations.forEach(function (t) {
                el('line', { x1: X(t), x2: X(t), y1: HAUT - 8, y2: H - 16 }, svg);
                el('text', { x: X(t), y: H - 3, 'text-anchor': 'middle' }, svg).textContent = fr(t) + ' h';
            });
            liste.forEach(function (x, k) {
                var y = HAUT + k * LIGNE, G = el('g', { 'class': 'hp-ouv-ligne', tabindex: 0, role: 'button', 'aria-pressed': 'false' }, svg), v = valeur(x);
                G.hpOuvrage = x;
                G.setAttribute('aria-label', x.id + ', ' + v[2]);
                el('title', {}, G).textContent = x.id + ' · ' + v[2];
                el('rect', { 'class': 'hp-ouv-ligne__fond', x: 0, y: y - 2, width: W, height: LIGNE, rx: 3 }, G);
                el('text', { 'class': 'hp-ouv-nom', x: 4, y: y + 12 }, G).textContent = court(x.id, 12);
                dessiner(G, x, X, y);
                el('text', { x: W - 2, y: y + 12, 'text-anchor': 'end', 'class': v[1] ? 'hp-ouv-alerte' : '' }, G).textContent = v[0];
                G.addEventListener('click', function () { choisir(x); });
                G.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); choisir(x); } });
            });
            var trait = el('line', { 'class': 'hp-ouv-trait', y1: 4, y2: H - 16 }, svg);
            svg.onpointermove = function (e) {
                var r = svg.getBoundingClientRect();
                poser(Math.max(0, Math.min(total, (e.clientX - r.left - g) / (W - g - d) * total)));
            };
            planches.push({ X: X, trait: trait });
        }
        function plages(G, x, X, y, h) {
            x.plages.forEach(function (p) { el('rect', { x: X(p[0]).toFixed(1), y: y, width: Math.max(1.5, X(p[1]) - X(p[0])).toFixed(1), height: h, 'data-marque': p[2] }, G); });
        }
        function lignePompe(G, p, X, y) {
            el('line', { x1: X(0), x2: X(total), y1: y + 8, y2: y + 8 }, G);
            plages(G, p, X, y + 2, 12);
        }
        function ligneCuve(G, c, X, y) {
            var bas = y + 16, etendue = c.niveau_max_m - c.niveau_min_m;
            var Y = function (v) { return bas - (etendue > 0 ? Math.max(0, Math.min(1, (v - c.niveau_min_m) / etendue)) : 0) * 15; };
            el('rect', { x: X(0), y: y + 1, width: X(total) - X(0), height: 15, 'data-marque': 'cuve' }, G);
            el('path', { d: 'M' + X(0) + ' ' + bas + c.niveau_m.map(function (v, i) { return 'L' + X(T[i]).toFixed(1) + ' ' + Y(v).toFixed(1); }).join('') + 'L' + X(total) + ' ' + bas + 'Z', 'data-marque': 'niveau' }, G);
            plages(G, c, X, y + 1, 15);
        }
        function dessinerPreuve() {
            planches = [];
            planche(role('planche-pompes'), pompes, lignePompe, function (p) { return [dureeCourte(p.marche_h), false, 'en marche ' + dureeCourte(p.marche_h)]; });
            planche(role('planche-reservoirs'), cuves, ligneCuve, function (c) {
                return c.etat !== 'crit' ? ['—', false, 'au-dessus du niveau minimal'] : c.au_minimum_h > 0 ? [dureeCourte(c.au_minimum_h), true, 'au niveau minimal ' + dureeCourte(c.au_minimum_h)] : ['à la fin', true, 'au niveau minimal en fin de période'];
            });
            poser(tCourant);
            marquer();
        }
        function actives(liste, t) {
            return liste.filter(function (x) { return x.plages.some(function (p) { return p[0] <= t + 1e-6 && (t < p[1] || p[1] >= total - 1e-6); }); }).length;
        }
        function poser(t) {
            tCourant = t;
            role('instant').value = t;
            role('instant').setAttribute('aria-valuetext', heure(t));
            planches.forEach(function (p) { p.trait.setAttribute('x1', p.X(t)); p.trait.setAttribute('x2', p.X(t)); });
            var q = o.demande_ls[rang(t)];
            role('heure').textContent = heure(t);
            role('demande').textContent = fr(q, q < 10 ? 1 : 0) + ' l/s';
            role('en-marche').textContent = fr(actives(pompes, t)) + ' / ' + fr(pompes.length);
            role('au-minimum').textContent = fr(actives(cuves, t)) + ' / ' + fr(cuves.length);
        }
        function marquer() {
            section.querySelectorAll('.hp-ouv-ligne').forEach(function (g) { g.setAttribute('aria-pressed', String(g.hpOuvrage === choisi)); });
        }

        // ---------- Détail ----------
        var point = function (x) { return '<span class="hp-ouv-point" data-etat="' + x.etat + '"></span>' + esc(x.id); };
        var jauge = function (h, e) { return '<div class="hp-res-duree"><div class="hp-res-duree__jauge" data-etat="' + e + '"><div style="width:' + Math.min(100, h / total * 100).toFixed(1) + '%"></div></div>' + fr(h, 1) + ' h</div>'; };
        var TABLES = {
            pompes: { liste: pompes, tetes: ['Pompe', 'Marche', 'Démarr.', 'Débit (l/s)', 'Hauteur (m)', 'Énergie (kWh)', 'Aspiration min (m)'], ligne: function (p) {
                return [point(p), jauge(p.marche_h, 'neutre'), fr(p.demarrages), fr(p.debit_moyen_ls, 1), fr(p.hauteur_moyenne_m, 1), fr(p.energie_kwh), '<span class="hp-ouv-valeur" data-etat="' + p.etat + '">' + fr(p.aspiration_min_m, 1).replace(/^-0,0$/, '0,0') + '</span>'];
            } },
            reservoirs: { liste: cuves, tetes: ['Réservoir', 'Au minimum', 'Plein (h)', 'Début (m)', 'Fin (m)', 'Marnage (m)', 'Bilan (m³)'], ligne: function (c) {
                return [point(c), jauge(c.au_minimum_h, 'crit'), fr(c.plein_h, 1), fr(c.debut_m, 1), fr(c.fin_m, 1), fr(c.haut_m - c.bas_m, 1), (c.bilan_m3 > 0.5 ? '+' : '') + fr(c.bilan_m3)];
            } }
        };
        function rendreTable() {
            var t = TABLES[onglet], visibles = tout ? t.liste : t.liste.slice(0, PREMIERS);
            if (visibles.indexOf(choisi) < 0) { visibles = visibles.concat(choisi); }
            role('entetes').innerHTML = '<tr>' + t.tetes.map(function (x, i) { return '<th scope="col"' + (i > 1 ? ' class="hp-col-num"' : '') + '>' + x + '</th>'; }).join('') + '</tr>';
            role('lignes').textContent = '';
            visibles.forEach(function (x) {
                var tr = document.createElement('tr');
                tr.tabIndex = 0;
                tr.className = x === choisi ? 'is-choisi' : '';
                tr.innerHTML = t.ligne(x).map(function (v, i) { return '<td' + (i > 1 ? ' class="hp-col-num"' : '') + '>' + v + '</td>'; }).join('');
                tr.addEventListener('click', function () { choisir(x); });
                tr.addEventListener('keydown', function (e) { if (e.key === 'Enter') { choisir(x); } });
                role('lignes').appendChild(tr);
            });
            role('plus').hidden = t.liste.length <= PREMIERS;
            role('plus').textContent = tout ? 'Afficher les ' + PREMIERS + ' premiers' : 'Afficher les ' + fr(t.liste.length);
            section.querySelectorAll('[data-onglet]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.onglet === onglet)); });
        }

        /* reperes : [valeur, libellé, jeton de couleur, 'gauche' ou 'droite', dessous]. */
        function courbe(titre, id, sous, serie, options) {
            var bloc = document.createElement('div'), W = 420, H = 150, g = 38, d = 8, reperes = options.reperes || [];
            bloc.className = 'hp-ouv-courbe';
            bloc.innerHTML = '<p class="hp-res-courbe__tete">' + titre + (id ? ' <span>' + esc(id) + '</span>' : '') + '</p><p class="hp-res-courbe__sous">' + esc(sous) + '</p>';
            role('fiche').appendChild(bloc);
            var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': titre + (id ? ' ' + id : '') }, bloc);
            var valeurs = serie.filter(function (v) { return v !== null; }).concat(reperes.map(function (r) { return r[0]; }));
            if (!valeurs.length) { O.etiquette(svg, W / 2, H / 2, 'À l\'arrêt pendant toute la période', 'middle'); return; }
            var lo = Math.min.apply(null, valeurs), hi = Math.max.apply(null, valeurs);
            if (options.zero) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
            var marge = (hi - lo || 1) * 0.1;
            hi += marge;
            if (!options.zero || lo < 0) { lo -= marge; }
            var X = function (t) { return g + t / total * (W - g - d); }, Y = function (v) { return 8 + (hi - v) / (hi - lo) * (H - 28); };
            graduations.forEach(function (t, i) { O.etiquette(svg, X(t), H - 4, fr(t) + ' h', i === graduations.length - 1 && t > total - 0.01 ? 'end' : 'middle'); });
            for (var k = 0; k <= 3; k++) {
                var v = lo + (hi - lo) * k / 3;
                el('line', { x1: g, x2: W - d, y1: Y(v), y2: Y(v), stroke: jeton('--hp-chart-grid') }, svg);
                O.etiquette(svg, g - 5, Y(v) + 3, fr(v, hi - lo < 8 ? 1 : 0).replace(/^-0$/, '0'), 'end');
            }
            var trace = '', leve = true;
            serie.forEach(function (v, i) {
                if (v === null) { leve = true; return; }
                trace += (leve ? 'M' : 'L') + X(T[i]).toFixed(1) + ' ' + Y(v).toFixed(1);
                leve = false;
                if (options.escalier && i < T.length - 1) { trace += 'L' + X(T[i + 1]).toFixed(1) + ' ' + Y(v).toFixed(1); }
            });
            el('path', { d: trace, fill: 'none', stroke: jeton('--hp-accent'), 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg);
            reperes.forEach(function (r) {
                el('line', { x1: g, x2: W - d, y1: Y(r[0]), y2: Y(r[0]), stroke: jeton(r[2]), 'stroke-dasharray': '5 4', 'stroke-width': 1.4 }, svg);
                O.etiquette(svg, r[3] === 'gauche' ? g + 4 : W - d, Y(r[0]) + (r[4] ? 10 : -3), r[1], r[3] === 'gauche' ? 'start' : 'end').setAttribute('class', 'hp-ouv-repere');
            });
        }
        function reperesCuve(c, p) {
            var liste = [[c.niveau_min_m, 'niveau minimal', '--hp-crit-mark', 'gauche', true], [c.niveau_max_m, 'niveau maximal', '--hp-neutral-mark', 'gauche']];
            if (p && isFinite(p.commande.demarre)) { liste.push([p.commande.demarre, 'démarrage ' + fr(p.commande.demarre, 1) + ' m', '--hp-ok-mark', 'droite']); }
            if (p && isFinite(p.commande.arrete)) { liste.push([p.commande.arrete, 'arrêt ' + fr(p.commande.arrete, 1) + ' m', '--hp-warn-mark', 'droite']); }
            return liste;
        }
        var COMMANDES = { horaire: 'commandée à heure fixe', regle: 'commandée par une règle du modèle', profil: 'vitesse donnée par un profil du modèle' };
        function rendreFiche() {
            role('fiche').textContent = '';
            if (onglet === 'pompes') {
                var p = choisi, com = p.commande, cuve = com && com.type === 'niveau' && cuves.filter(function (c) { return c.id === com.reservoir; })[0];
                courbe('Débit de la pompe', p.id, 'l/s' + (p.puissance_kw === null ? '' : ' · ' + fr(p.puissance_kw, 1) + ' kW absorbés en moyenne') + ' · ' + fr(p.volume_m3) + ' m³ relevés', p.marche_h > 0 ? p.debit_ls : [null], { zero: true, escalier: true });
                if (cuve) { courbe('Réservoir qui la commande', cuve.id, 'Niveau en m · la pompe démarre et s\'arrête à ces seuils', cuve.niveau_m, { reperes: reperesCuve(cuve, p) }); }
                courbe('Pression à l\'aspiration', p.amont, 'm, pendant la marche' + (cuve ? '' : ' · ' + (com ? COMMANDES[com.type] || 'commandée par le niveau d\'un réservoir' : 'aucune commande dans le modèle')), p.aspiration_m,
                    { zero: true, escalier: true, reperes: p.aspiration_min_m !== null && p.aspiration_min_m < 0 ? [[vapeur, 'limite physique ' + limite, '--hp-crit-mark', 'droite']] : [] });
            } else {
                var c = choisi, liees = pompes.filter(function (x) { return x.commande && x.commande.reservoir === c.id; });
                courbe('Niveau du réservoir', c.id, 'm au-dessus du radier · ' + (liees.length ? 'commande ' + liees.map(function (x) { return x.id; }).join(', ') : 'ne commande aucune pompe'), c.niveau_m, { reperes: reperesCuve(c, liees[0]) });
                courbe('Débit échangé', '', 'l/s · positif : le réservoir se remplit', c.debit_ls, { zero: true, escalier: true });
            }
        }
        function choisir(x) {
            choisi = x;
            onglet = pompes.indexOf(x) >= 0 ? 'pompes' : 'reservoirs';
            rendreTable();
            rendreFiche();
            marquer();
        }

        // ---------- À vérifier ----------
        var baisse = cuves.filter(function (c) { return c.fin_m < c.debut_m - 0.5; });
        var points = [
            ['Pression d\'aspiration sous ' + limite + ' : l\'eau se vaporiserait. Vérifier la cote et l\'alimentation de', critP],
            ['Pression négative à l\'aspiration pendant la marche. Vérifier la cote et l\'alimentation de', negatives],
            ['Transfert d\'une bâche à l\'autre, sans lien direct avec la demande. Vérifier le débit réel de', transferts],
            ['Aucune commande de marche ni d\'arrêt dans le modèle. Confirmer le fonctionnement réel de', libres.filter(function (p) { return transferts.indexOf(p) < 0; })],
            ['Niveau plus bas à la fin qu\'au début, de plus de 0,5 m : ' + (baisse.length > 1 ? 'ces réservoirs ne se rechargent' : 'ce réservoir ne se recharge') + ' pas pendant la période', baisse]
        ].filter(function (v) { return v[1].length; });
        role('verifier').textContent = '';
        points.forEach(function (v) {
            var li = document.createElement('li');
            li.textContent = v[0] + ' : ';
            v[1].forEach(function (x) {
                var b = document.createElement('button');
                b.type = 'button';
                b.textContent = x.id;
                b.addEventListener('click', function () { choisir(x); section.querySelector('.hp-ouv-detail').scrollIntoView({ block: 'center', behavior: 'smooth' }); });
                li.appendChild(b);
            });
            role('verifier').appendChild(li);
        });
        if (!points.length) { role('verifier').innerHTML = '<li>Rien à signaler sur les pompes ni sur les réservoirs de ce modèle.</li>'; }
        role('note').textContent = pompes.length ? 'Énergie calculée par EPANET avec ' + (o.rendement_defaut ? 'son rendement par défaut' : 'le rendement du modèle') + ' (' + fr(o.rendement_pct) + ' % hors courbe propre à une pompe).' : '';
        role('note').hidden = !pompes.length;

        role('limite').textContent = limite;
        role('instant').max = total;
        role('instant').addEventListener('input', function () { poser(+this.value); });
        role('plus').addEventListener('click', function () { tout = !tout; rendreTable(); });
        section.querySelectorAll('[data-onglet]').forEach(function (b) { b.addEventListener('click', function () { tout = false; choisir(TABLES[b.dataset.onglet].liste[0]); }); });
        // Heure de plus forte demande : la plus parlante à l'ouverture.
        tCourant = T[o.demande_ls.indexOf(dMax)] || 0;
        choisir(TABLES[onglet].liste[0]);
        dessinerPreuve();
        // Largeur connue seulement quand la page est affichée ; redessin si elle change.
        var largeur = 0, cible = section.querySelector('.hp-ouv-colonnes');
        new ResizeObserver(function () { if (cible.clientWidth && cible.clientWidth !== largeur) { largeur = cible.clientWidth; dessinerPreuve(); } }).observe(cible);
    }

    window.HPOuvrages = { rendre: rendre };
}());
