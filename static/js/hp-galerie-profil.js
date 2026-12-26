/**
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-19
 * Date de modification : 2026-12-26
 * Objet : Galerie des sorties — profil de perte de charge interactif, à la place des images
 *         profil_pdc_*. Un seul chemin à la fois (choisi dans le panneau de lecture), un seul axe :
 *         pression au nœud selon la distance depuis la source, seuils du projet, tronçon qui perd
 *         le plus de charge mis en évidence. Données : profils de chute de pression du calcul
 *         (/galerie/<projet>/plans), même scénario que l'image ; aucune valeur ni seuil par défaut.
 *         Pressions sous la pression de vapeur (HPPlans.SEUIL_PRESSION_VAPEUR_M) : EPANET impose la
 *         demande que la source ne peut pas fournir ; le chemin est dit « demande non satisfaite »,
 *         sans tracé ni chiffre de pression, avec ce que l'exploitant et le bureau d'études ont à faire
 *         (HPGalerieDetails.conseil) et le bilan des avertissements EPANET du scénario.
 *         Toutes les sources ouvertes, seule l'arrivée en juge ; un point du trajet sous cette limite est signalé à part.
 *         Bilan de demande (ADR 0009) : en PDA, débit livré, déficit et jonctions non servies en
 *         tête des chiffres clés ; un nœud sous la pression minimale est dit « non servi ».
 */
(function () {
    'use strict';

    var A = window.HPAnalyse, O = A && A._outils;
    var fr = A.fr, el = O.el, bulle = O.bulle, etiquette = O.etiquette, vc = O.valeurCourte;
    var UNITES_DEBIT = { LPS: 'l/s', LPM: 'l/min', MLD: 'Ml/j', CMH: 'm³/h', CMD: 'm³/j' };

    function estNombre(v) { return v !== null && v !== undefined && v !== '' && isFinite(v); }

    /* Bilan de demande d'un scénario : bloc « demande » et unité de débit traduite (ADR 0009). */
    function demandeScenario(bilan, cle) {
        var bloc = (bilan || {})[cle] || {}, d = bloc.demande;
        if (!d || typeof d !== 'object') { return null; }
        var copie = {};
        Object.keys(d).forEach(function (k) { copie[k] = d[k]; });
        copie.unite_debit = UNITES_DEBIT[bloc.unite_debit] || bloc.unite_debit || '';
        return copie;
    }

    function modeDemande(bilan, cle) {
        return /^source_only:/.test(cle) ? demandeScenario(bilan, cle) : null;
    }

    function texteDemande(d) {
        if (!d) { return ''; }
        if (d.mode === 'PDA') {
            if (!estNombre(d.pmin) || !estNombre(d.preq) || !estNombre(d.pexp)) { return ''; }
            var origine = function (cle) { return (d.du_modele || []).indexOf(cle) >= 0 ? ' (fichier EPANET)' : ''; };
            return 'Calcul EPANET en demande dépendante de la pression : pression minimale ' + vc(d.pmin) + ' m' + origine('pmin')
                + ', pression requise ' + vc(d.preq) + ' m' + (d.preq > 0.1 ? ' (pression minimale choisie dans les paramètres)' : '')
                + ', exposant ' + vc(d.pexp) + origine('pexp') + '.' + (d.note ? ' ' + d.note : '');
        }
        return d.raison ? 'Seuil de pression du projet non défini : calcul en demande imposée.' : '';
    }

    /* Chiffres clés de la demande en tête des lectures (PDA uniquement). */
    function clesDemande(d) {
        var cles = [];
        if (!d || d.mode !== 'PDA') { return cles; }
        if (estNombre(d.debit_livre) && estNombre(d.debit_demande) && d.unite_debit) {
            cles.push({ valeur: fr(d.debit_livre, 1), unite: d.unite_debit,
                libelle: 'Débit livré sur ' + fr(d.debit_demande, 1) + ' demandés' });
        }
        if (estNombre(d.deficit_pct)) {
            cles.push({ valeur: fr(d.deficit_pct, 0), unite: '%', libelle: 'Déficit' });
        }
        if (estNombre(d.jonctions_non_servies) && estNombre(d.jonctions_total)) {
            cles.push({ valeur: fr(d.jonctions_non_servies), unite: '/ ' + fr(d.jonctions_total),
                libelle: 'Jonctions non servies' });
        }
        return cles;
    }

    function phraseDemande(ch) {
        var d = ch.demande;
        if (!ch.modePDA || !d) { return ''; }
        if (!estNombre(d.debit_livre) || !estNombre(d.debit_demande) || !estNombre(d.deficit_pct)
            || !estNombre(d.instant_h) || !d.unite_debit) { return ''; }
        return ch.source + ' seule livre ' + fr(d.debit_livre, 1) + ' ' + d.unite_debit
            + ' sur ' + fr(d.debit_demande, 1) + ' demandés (déficit ' + fr(d.deficit_pct, 0)
            + ' %) à ' + fr(d.instant_h, d.instant_h % 1 ? 2 : 0) + ' h.';
    }

    /* Une décimale, aucune au-delà de 100 (les grands écarts du scénario source seule). */
    function m(v) { return fr(v, Math.abs(v) >= 100 ? 0 : 1); }
    function nomFichier(f) { return String(f.chemin || '').split('/').pop().replace(/\.[^.]+$/, ''); }
    function estProfil(f) { return /^profil_pdc_/.test(nomFichier(f)); }
    function seule(f) { return /(^|_)source_/.test(nomFichier(f).replace(/^profil_pdc_(profils_chute_pression_)?/, '')); }
    function sourceDe(f) {
        var t = String(f.sous || '').match(/^source (.+?)(?: seule|, sources ensemble)$/);
        return t ? t[1] : '';
    }
    function cleScenario(f) { return seule(f) ? 'source_only:' + sourceDe(f) : 'ensemble'; }
    function scenario(f, bilan) {
        var src = sourceDe(f), cle = cleScenario(f);
        var d = modeDemande(bilan, cle), extra = d ? texteDemande(d) : '';
        return (seule(f)
            ? 'Scénario : ' + src + ' seule en service, les autres sources fermées (EPANET relancé).'
            : 'Scénario : fonctionnement normal, toutes les sources ouvertes ; chemins alimentés par ' + src + '.')
            + (extra ? ' ' + extra : '') + noteEpanet(bilan, cle);
    }
    /* Avertissements « negative pressures » d'EPANET pour un scénario (texte vide si aucun ou inconnu). */
    function instantsNegatifs(bilan, cle) {
        var b = (bilan || {})[cle] || {}, n = 0;
        Object.keys(b.avertissements || {}).forEach(function (msg) { if (/negative pressure/i.test(msg)) { n += Number(b.avertissements[msg]) || 0; } });
        return { n: n, total: Number(b.pas_total) || 0 };
    }
    function noteEpanet(bilan, cle) {
        var x = instantsNegatifs(bilan, cle);
        return x.n ? ' EPANET signale des pressions négatives à ' + fr(x.n) + (x.total ? ' instants sur ' + fr(x.total) : ' instants') + '.' : '';
    }
    function seuilVapeur() { return window.HPPlans ? window.HPPlans.SEUIL_PRESSION_VAPEUR_M : -10; }

    /* Chemins du scénario de l'image, avec leurs grandeurs mesurées, du plus bas à l'arrivée au plus haut. */
    function chemins(f, profils, bilan) {
        var src = sourceDe(f), estSeule = seule(f), cle = cleScenario(f);
        var d = modeDemande(bilan, cle);
        var modePDA = !!(d && d.mode === 'PDA');
        var aPmin = modePDA && estNombre(d.pmin);
        var pmin = aPmin ? Number(d.pmin) : NaN;
        return (profils || []).filter(function (pr) {
            var scen = String(pr.scenario || '');
            return pr.source === src && (estSeule ? scen === 'source_only:' + src : scen === 'ensemble');
        }).map(function (pr) {
            var pts = (pr.points || []).filter(function (p) { return isFinite(p.distance_km) && isFinite(p.pression_m) && isFinite(p.chute_m); });
            var pire = null;
            for (var i = 1; i < pts.length; i++) {
                var perte = pts[i].chute_m - pts[i - 1].chute_m;
                if (!pire || perte > pire.perte) { pire = { i: i, perte: perte, segment: pts[i].segment, longueur: pts[i].distance_km - pts[i - 1].distance_km }; }
            }
            var dernier = pts[pts.length - 1] || {};
            var bas = pts.filter(function (p) { return p.pression_m < seuilVapeur(); }).sort(function (a, b) { return a.pression_m - b.pression_m; })[0];
            return {
                cible: pr.cible, source: pr.source, seule: estSeule, heure: estNombre(pr.heure_h) ? Number(pr.heure_h) : NaN, points: pts, pire: pire,
                nonSatisfaite: aPmin
                    ? pts.some(function (p) { return p.pression_m <= pmin; })
                    : (estSeule ? !!bas : dernier.pression_m < seuilVapeur()),
                impossible: aPmin ? null : bas || null,
                pmin: pmin, modePDA: modePDA, demande: modePDA ? d : null,
                arrivee: dernier.pression_m, perte: dernier.chute_m, longueur: dernier.distance_km,
                pente: dernier.distance_km > 0 ? dernier.chute_m / dernier.distance_km : NaN
            };
        }).filter(function (c) { return c.points.length >= 2; })
            .sort(function (a, b) { return a.arrivee - b.arrivee; });
    }

    function pas(etendue) {
        var brut = etendue / 5, p = Math.pow(10, Math.floor(Math.log10(brut || 1))), r = brut / p;
        return (r <= 1 ? 1 : (r <= 2 ? 2 : (r <= 5 ? 5 : 10))) * p;
    }

    /* Texte coupé à la largeur du repère : un caractère vaut un peu moins de la moitié de la taille de police. */
    function couper(texte, parLigne) {
        var lignes = [], ligne = '';
        texte.split(' ').forEach(function (mot) {
            if (ligne && (ligne + ' ' + mot).length > parLigne) { lignes.push(ligne); ligne = mot; } else { ligne = ligne ? ligne + ' ' + mot : mot; }
        });
        return lignes.concat(ligne);
    }
    /* Point non alimenté : pas de courbe de pressions non physiques ; ce que cela veut dire et qui fait quoi. */
    function tracerNonSatisfait(svg, ch, H, ctx) {
        ctx = ctx || {};
        var c = O.couleurs(), W = Math.max(300, Math.min(720, ctx.largeur ? ctx.largeur() : 720)), marge = W < 520 ? 14 : 40, k = window.HPGalerieDetails.conseil(ch, ctx), lignes = [[k.titre, W < 520 ? 15 : 18, true, c.sous]];
        var ajouter = function (texte, gras, ecart) { couper(texte, Math.floor((W - 2 * marge) / 7.1)).forEach(function (l, i) { lignes.push([l, 14, gras, c.encre, i ? 0 : ecart]); }); };
        ajouter(k.sens, false, 10);
        k.faire.forEach(function (x) { ajouter(x[0], true, 12); ajouter(x[1].charAt(0).toUpperCase() + x[1].slice(1), false, 0); });
        if (k.reserve) { ajouter(k.reserve, false, 14); }
        var haut = lignes.reduce(function (s, l) { return s + 21 + (l[4] || 0); }, 0), y = Math.max(28, (H - haut) / 2 + 14);
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + Math.max(H, haut + 36));
        lignes.forEach(function (l) {
            y += l[4] || 0;
            var e = etiquette(svg, marge, y, l[0], 'start', l[3]);
            e.setAttribute('font-size', String(l[1]));
            if (l[2]) { e.setAttribute('font-weight', '600'); }
            y += 21;
        });
    }

    /* Tracé SVG d'un chemin ; lo, hi : seuils du projet (NaN si non définis). */
    function tracer(svg, ch, lo, hi, hauteur, ctx) {
        svg.textContent = '';
        var c = O.couleurs(), W = 720, H = Math.max(300, hauteur || 0), g = 56, d = 24, t = 34, b = 46;
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        svg.classList.toggle('gal-courbe--texte', ch.nonSatisfaite);   // un texte suit la largeur de l'écran
        if (ch.nonSatisfaite) { tracerNonSatisfait(svg, ch, H, ctx); return; }
        var pts = ch.points, vals = pts.map(function (p) { return p.pression_m; });
        var vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals), bornes = vals.slice();
        if (isFinite(lo)) { bornes.push(lo); }
        if (isFinite(hi) && vmax > hi) { bornes.push(hi); }
        var bas = Math.min.apply(null, bornes), haut = Math.max.apply(null, bornes);
        var marge = (haut - bas) * 0.08 || 1; bas -= marge; haut += marge;
        var L = ch.longueur || 1;
        var X = function (km) { return g + km / L * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - bas) / (haut - bas)) * (H - t - b); };
        // Plage conforme entre les deux seuils, si les deux sont définis.
        if (isFinite(lo) && isFinite(hi)) {
            var y1 = Math.max(t, Y(hi)), y2 = Math.min(H - b, Y(lo));
            if (y2 > y1) { el('rect', { x: g, y: y1, width: W - g - d, height: y2 - y1, fill: c.plage }, svg); }
        }
        var py = pas(haut - bas), dec = py >= 1 ? 0 : 1;
        for (var v = Math.ceil(bas / py) * py; v <= haut; v += py) {
            el('line', { x1: g, x2: W - d, y1: Y(v), y2: Y(v), stroke: c.grille }, svg);
            etiquette(svg, g - 8, Y(v) + 4, fr(Math.abs(v) < py / 1e6 ? 0 : v, dec), 'end');
        }
        var px = pas(L), decx = px >= 1 ? 0 : (px >= 0.1 ? 1 : 2);
        for (var k = 0; k <= L + 1e-9; k += px) {
            el('line', { x1: X(k), x2: X(k), y1: H - b, y2: H - b + 5, stroke: c.encre }, svg);
            etiquette(svg, X(k), H - b + 19, fr(k, decx), 'middle');
        }
        etiquette(svg, g, t - 14, 'Pression au sol (m)', 'start', c.encre);
        etiquette(svg, W - d, H - 6, 'Distance depuis la source (km)', 'end', c.encre);
        el('line', { x1: g, x2: W - d, y1: H - b, y2: H - b, stroke: c.encre }, svg);
        if (bas < 0 && haut > 0) { el('line', { x1: g, x2: W - d, y1: Y(0), y2: Y(0), stroke: c.encre, 'stroke-width': 1.2 }, svg); }
        if (isFinite(hi) && vmax <= hi) { etiquette(svg, W - d, t - 14, 'seuil maximal ' + vc(hi) + ' m, hors cadre', 'end', c.encre); }
        [[lo, 'seuil minimal'], [hi, 'seuil maximal']].forEach(function (s) {
            if (!isFinite(s[0]) || s[0] < bas || s[0] > haut || (s[0] === hi && vmax <= hi)) { return; }
            el('line', { x1: g, x2: W - d, y1: Y(s[0]), y2: Y(s[0]), stroke: c.encre, 'stroke-dasharray': '6 4' }, svg);
            fond(svg, etiquette(svg, g + 6, Y(s[0]) - 6, s[1] + ' ' + vc(s[0]) + ' m', 'start', c.encre), c);
        });
        // Ligne de pression, puis le tronçon qui perd le plus de charge, plus épais.
        var trace = pts.map(function (p, i) { return (i ? 'L' : 'M') + X(p.distance_km).toFixed(1) + ' ' + Y(p.pression_m).toFixed(1); }).join('');
        el('path', { d: trace, fill: 'none', stroke: c.trait, 'stroke-width': 2.5, 'stroke-linejoin': 'round' }, svg);
        if (ch.pire && ch.pire.perte > 0) {
            var a = pts[ch.pire.i - 1], z = pts[ch.pire.i];
            var seg = el('line', { x1: X(a.distance_km), y1: Y(a.pression_m), x2: X(z.distance_km), y2: Y(z.pression_m), stroke: O.jeton('--hp-series-2'), 'stroke-width': 7, 'stroke-linecap': 'round', opacity: 0.85 }, svg);
            bulle(seg, troncon(z).replace(/^l/, 'L') + ' : perte de charge ' + fr(ch.pire.perte, 1) + ' m sur ' + fr(ch.pire.longueur * 1000, 0) + ' m');
        }
        pts.forEach(function (p, i) {
            var hors = (isFinite(lo) && p.pression_m < lo) || (isFinite(hi) && p.pression_m > hi);
            var sous = isFinite(lo) && p.pression_m < lo;
            var pt = el('circle', { cx: X(p.distance_km), cy: Y(p.pression_m), r: i === pts.length - 1 ? 7 : 4.5,
                fill: hors ? (sous ? c.sous : c.sur) : c.ok, stroke: c.fond, 'stroke-width': 1.5 }, svg);
            var perte = i ? p.chute_m - pts[i - 1].chute_m : 0;
            bulle(pt, p.noeud + ' · ' + fr(p.distance_km, 2) + ' km · pression au sol ' + fr(p.pression_m, 1) + ' m · perte de charge cumulée '
                + fr(p.chute_m, 1) + ' m' + (i ? ' · ' + troncon(p) + ' : ' + fr(perte, 1) + ' m' : ''));
        });
        var arr = pts[pts.length - 1];
        var yArr = Y(arr.pression_m);
        etiquette(svg, g, H - 6, 'Départ : ' + ch.source, 'start', c.encre);
        fond(svg, etiquette(svg, X(arr.distance_km), yArr + 34 < H - b ? yArr + 28 : yArr - 22, 'Arrivée ' + ch.cible + ' · ' + fr(arr.pression_m, 1) + ' m', 'end', c.encre), c);
    }

    /* Fond opaque sous une étiquette, pour qu'elle reste lisible sur les courbes. */
    function fond(svg, lib, c) {
        var bo = lib.getBBox();
        svg.insertBefore(el('rect', { x: bo.x - 4, y: bo.y - 2, width: bo.width + 8, height: bo.height + 4, rx: 3, fill: c.fond, opacity: 0.92 }), lib);
        return lib;
    }

    /* Désignation du tronçon : identifiant de conduite, sinon le nœud où il arrive (scénario source seule). */
    function troncon(p) {
        return p.segment && p.segment !== p.noeud ? 'le tronçon ' + p.segment : 'le tronçon qui arrive au nœud ' + p.noeud;
    }

    /* Liste des chemins (boutons) au-dessus, puis légende de la symbologie, dans le panneau.
       La liste n'est pas une légende : elle est rangée dans son propre bloc. */
    function liste(zoneListe, zoneLegende, tous, actif, choisir) {
        zoneListe.innerHTML = '';
        zoneLegende.innerHTML = '';
        var ul = document.createElement('ul');
        ul.className = 'gal-chemins';
        tous.forEach(function (ch, i) {
            var li = document.createElement('li'), bouton = document.createElement('button');
            bouton.type = 'button';
            bouton.className = 'gal-chemin';
            bouton.setAttribute('aria-pressed', String(i === actif));
            bouton.innerHTML = '<span class="gal-chemin__cible"></span><span class="gal-chemin__detail"></span>';
            var etat = ch.nonSatisfaite ? (ch.modePDA ? 'non servi' : 'demande non satisfaite') : fr(ch.arrivee, 1) + ' m';
            bouton.firstChild.textContent = 'Vers ' + ch.cible + ' · ' + etat;
            bouton.lastChild.textContent = ch.nonSatisfaite
                ? (ch.modePDA ? 'aucun débit livré · ' + fr(ch.longueur, 2) + ' km'
                    : 'pressions non physiques selon EPANET · ' + fr(ch.longueur, 2) + ' km')
                : 'perte ' + fr(ch.perte, 1) + ' m · ' + fr(ch.pente, 1) + ' m/km · ' + fr(ch.longueur, 2) + ' km';
            bouton.addEventListener('click', function () { choisir(i); });
            li.appendChild(bouton);
            ul.appendChild(li);
        });
        zoneListe.appendChild(ul);
        if (tous[actif].nonSatisfaite) { return; }
        var c = O.couleurs(), leg = document.createElement('ul'), ch = tous[actif];
        var lo = zoneLegende.dataset.lo === '' ? NaN : Number(zoneLegende.dataset.lo), hi = zoneLegende.dataset.hi === '' ? NaN : Number(zoneLegende.dataset.hi);
        var items = [[c.ok, isFinite(lo) || isFinite(hi) ? 'Pression dans la plage' : 'Nœud du chemin']];
        if (ch.points.some(function (p) { return p.pression_m < lo; })) { items.push([c.sous, 'Sous le seuil minimal']); }
        if (ch.points.some(function (p) { return p.pression_m > hi; })) { items.push([c.sur, 'Au-dessus du seuil maximal']); }
        if (ch.pire && ch.pire.perte > 0) { items.push([O.jeton('--hp-series-2'), 'Tronçon qui perd le plus de charge']); }
        leg.className = 'hp-res-scene__legende';
        items.forEach(function (it) {
                var li = document.createElement('li'), pastille = document.createElement('span');
                pastille.className = 'hp-res-pastille-carte';
                pastille.style.background = it[0];
                li.appendChild(pastille);
                li.appendChild(document.createTextNode(it[1]));
                leg.appendChild(li);
            });
        zoneLegende.appendChild(leg);
    }

    function lecture(ch, lo) {
        var debit = phraseDemande(ch);
        if (ch.nonSatisfaite) { return debit; }   // le reste est écrit à la place du graphe
        var phrase = (debit ? debit + ' ' : '') + 'Depuis ' + ch.source + ', l\'eau perd ' + fr(ch.perte, 1) + ' m de charge sur ' + fr(ch.longueur, 2)
            + ' km jusqu\'à ' + ch.cible + '.';
        if (ch.pire && ch.pire.perte > 0 && ch.perte > 0) {
            var t = troncon(ch.points[ch.pire.i]);
            phrase += ' ' + t.charAt(0).toUpperCase() + t.slice(1) + ' est celui qui en perd le plus : ' + fr(ch.pire.perte, 1)
                + ' m sur ' + fr(ch.pire.longueur * 1000, 0) + ' m, soit ' + fr(ch.pire.perte / ch.perte * 100, 0) + ' % du total.';
        }
        if (ch.arrivee < 0) {
            phrase += ch.modePDA
                ? ' Dépression à l\'arrivée (' + fr(ch.arrivee, 1) + ' m).'
                : ' Dépression à l\'arrivée (' + fr(ch.arrivee, 1) + ' m) : la demande n\'y est pas servie.';
        } else if (isFinite(lo)) {
            phrase += ' Pression au sol à l\'arrivée ' + fr(ch.arrivee, 1) + ' m, ' + (ch.arrivee < lo ? 'sous le' : 'au-dessus du') + ' seuil minimal de ' + vc(lo) + ' m.';
        }
        if (ch.impossible) {
            phrase += ' En chemin, EPANET calcule ' + fr(ch.impossible.pression_m, 1) + ' m au nœud ' + ch.impossible.noeud
                + ' : c\'est impossible en réalité, vérifiez l\'altitude de ce nœud ou l\'aspiration de la pompe.';
        }
        return phrase;
    }

    /* opts : { svg, profils, bilan, liste, legende, lo, hi, hauteur, contexte ({ reseau, demande }), ajuster(fn), surChemin(cles, lecture, chemin) } */
    function afficher(f, opts) {
        var cle = cleScenario(f), d = modeDemande(opts.bilan, cle);
        var pda = d && d.mode === 'PDA' ? d : null;
        var enTete = pda ? clesDemande(pda) : [];
        var tous = chemins(f, opts.profils, opts.bilan);
        if (!tous.length) { return false; }
        function choisir(i) {
            var ch = tous[i];
            opts.legende.dataset.lo = isFinite(opts.lo) ? String(opts.lo) : '';
            opts.legende.dataset.hi = isFinite(opts.hi) ? String(opts.hi) : '';
            // Liste et légende d'abord : la hauteur du repère est mesurée sur la scène restante.
            liste(opts.liste || opts.legende, opts.legende, tous, i, choisir);
            var hauteur = typeof opts.hauteur === 'function' ? opts.hauteur() : opts.hauteur;
            opts.ajuster(function () { tracer(opts.svg, ch, opts.lo, opts.hi, hauteur, opts.contexte); });
            opts.svg.setAttribute('aria-label', 'Profil de pression de ' + ch.source + ' à ' + ch.cible);
            var neg = instantsNegatifs(opts.bilan, cle);
            var cles = enTete.concat(ch.nonSatisfaite ? [
                { valeur: ch.modePDA ? 'Non servi' : 'Non alimenté', unite: '', libelle: 'Arrivée ' + ch.cible + ' dans ce scénario' },
                { valeur: fr(ch.longueur, 2), unite: 'km', libelle: 'Longueur du chemin' }
            ].concat(neg.total ? [{ valeur: fr(neg.n), unite: '/ ' + fr(neg.total), libelle: 'Instants avec pressions négatives (EPANET)' }] : []) : [
                { valeur: m(ch.arrivee), unite: 'm', libelle: 'Pression au sol à l\'arrivée (' + ch.cible + ')' },
                { valeur: m(ch.perte), unite: 'm', libelle: 'Perte de charge totale' },
                { valeur: m(ch.pente), unite: 'm/km', libelle: 'Perte de charge moyenne' },
                { valeur: fr(ch.longueur, 2), unite: 'km', libelle: 'Longueur du chemin' }
            ]).slice(0, 4);
            opts.surChemin(cles, lecture(ch, opts.lo), ch);
        }
        choisir(0);
        return true;
    }

    window.HPGalerieProfil = {
        estProfil: estProfil, scenario: scenario, noteEpanet: noteEpanet, chemins: chemins, afficher: afficher,
        demandeScenario: demandeScenario, texteDemande: texteDemande, clesDemande: clesDemande, lecture: lecture
    };
}());
