/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Page « Incendie » : lecture du calcul du serveur, verdict, tableau des poteaux, débit heure par heure, effet sur
 *         les autres points et rapport A4. Toutes les valeurs viennent d'EPANET ; aucun calcul hydraulique ici.
 */
(function () {
    'use strict';

    var A = window.HPArret, F = window.HPArretFigures, nb = A.nb, pl = A.pl, esc = A.esc, hj = A.hj;
    var TOLERANCE = 0.05, MAXI = 500, SENSIBLE = 0.05;   // au-delà de MAXI, un poteau est limité par lui-même, pas par le réseau
    var CLASSES = {
        oui: ['ok', 'Suffisant'], moitie: ['warn', 'Insuffisant'], peu: ['crit', 'Très insuffisant'], rien: ['crit', 'Ne donne rien']
    };
    var f = function (v) { return v.toFixed(1); };

    function decoder(texte, Type) {
        var brut = atob(texte), octets = new Uint8Array(brut.length);
        for (var i = 0; i < brut.length; i++) { octets[i] = brut.charCodeAt(i); }
        return new Type(octets.buffer);
    }

    /* Un nombre court, arrondi vers le bas : un débit insuffisant ne s'affiche jamais égal au débit demandé. */
    function debit(v) {
        if (v === null) { return 'non calculé'; }
        if (v > MAXI) { return 'plus de ' + MAXI + ' m³/h'; }
        var x = v < 100 ? Math.floor(v * 10 + 1e-6) / 10 : Math.floor(v + 1e-6);
        return nb(x, x % 1 ? 1 : 0) + ' m³/h';
    }
    function besoinLu(v) { return nb(v, v % 1 ? 1 : 0) + ' m³/h'; }
    function metres(p) { return p === null ? '–' : A.metres(Math.max(p, 0)); }
    function classe(v, besoin) { return v === null ? 'inconnu' : v >= besoin - TOLERANCE ? 'oui' : v >= besoin / 2 ? 'moitie' : v >= 0.1 ? 'peu' : 'rien'; }

    function lire(lu, demande) {
        var r = {
            demande: demande, besoin: lu.debit_demande, reste: lu.pression_demande, duree: lu.duree, a: lu.debut, b: lu.debut + lu.duree, pointe: lu.pointe, seuil: lu.seuil, pda: lu.pda,
            coefficient: lu.coefficient, points: lu.points, carte: lu.carte, etatSans: decoder(lu.etat_sans, Uint8Array), pSans: decoder(lu.pression_sans, Int16Array)
        };
        r.heures = Array.from({ length: r.duree }, function (_, k) { return (r.a + k) % 24; });
        r.poteaux = lu.poteaux.map(function (x) {
            var vus = r.heures.map(function (h) { return x.disponible[h]; }).filter(function (v) { return v !== null; });
            /* Débit tenu pendant l'incendie s'il ne suffit pas ; sinon, tout ce que le point pourrait donner. */
            var valeur = x.tenu ? Math.max.apply(null, [r.besoin].concat(vus.length ? [Math.min.apply(null, vus)] : [])) : x.debit_mini;
            var faible = x.disponible.reduce(function (m, v, h) { return v !== null && (m < 0 || v < x.disponible[m]) ? h : m; }, -1);
            var sans = r.heures.map(function (h) { return x.pression_sans[h]; }).filter(function (v) { return v !== null; });
            return Object.assign({}, x, { valeur: valeur, classe: x.tenu ? 'oui' : classe(valeur, r.besoin), faible: faible, sans: sans.length ? Math.min.apply(null, sans) : null, effet: decoder(x.effet, Uint8Array), p: decoder(x.pression, Int16Array) });
        });
        r.tenus = r.poteaux.filter(function (x) { return x.tenu; });
        r.parFaiblesse = r.poteaux.slice().sort(function (x, y) { return x.valeur - y.valeur || x.id.localeCompare(y.id, 'fr', { numeric: true }); });
        return r;
    }

    function periode(r) { return 'de ' + r.a + ' h à ' + hj(r.b); }
    function rappel(r) { return pl(r.poteaux.length, 'poteau', 'poteaux') + ', ' + besoinLu(r.besoin) + ' pendant ' + r.duree + ' h, en gardant ' + A.seuil(r.reste); }

    function verdict(r) {
        var n = r.poteaux.length, ok = r.tenus.length, besoin = besoinLu(r.besoin), tenue = ' pendant ' + r.duree + ' h', faible = r.parFaiblesse[0], suite = [];
        var titre = n === 1
            ? 'Le poteau ' + esc(faible.id) + (ok ? ' donne ' : ' ne donne pas ') + besoin + tenue
            : (ok === n ? 'Les ' + n + ' poteaux donnent ' : ok ? nb(ok) + ' poteau' + (ok > 1 ? 'x' : '') + ' sur ' + n + (ok > 1 ? ' donnent ' : ' donne ') : 'Aucun des ' + n + ' poteaux ne donne ') + besoin + tenue;
        var quoi = faible.classe === 'rien' ? 'il ne donne rien en gardant ' + A.seuil(r.reste) + ' de pression' : (faible.tenu ? 'il pourrait donner ' : '') + debit(faible.valeur) + (faible.tenu ? '' : ' au plus') + ' en gardant ' + A.seuil(r.reste) + ' de pression';
        suite.push((n === 1 ? quoi.charAt(0).toUpperCase() + quoi.slice(1) : 'Le plus faible est ' + esc(faible.id) + ' : ' + quoi) + '.');
        if (n === 1) { suite.push(detailEffet(r, faible)); } else { suite.push('Chaque poteau est vérifié seul : un seul incendie à la fois.'); }
        return { titre: titre, suite: suite.join(' ') };
    }

    /* Même décompte que « Arrêt d'ouvrage » (ADR 0028, point 20) : le total avec l'incendie comprend le cas normal. */
    function titreEffet(r, x) {
        var e = x.effets, neufs = e.total - e.avant;
        return 'Incendie au poteau ' + esc(x.id) + ' : ' + (e.total ? pl(e.total, 'autre point mal desservi', 'autres points mal desservis') + (neufs && e.avant ? ' au lieu de ' + nb(e.avant) : neufs ? '' : ', autant que sans l\'incendie') : 'aucun autre point mal desservi');
    }
    function detailEffet(r, x) {
        var e = x.effets, s = A.seuil(r.seuil), neufs = e.nouveaux_sec + e.nouveaux_bas, deja = e.deja_sec + e.deja_bas, perdu = e.sans - e.avec;
        var ajoute = e.nouveaux_sec && e.nouveaux_bas ? ' : ' + nb(e.nouveaux_sec) + ' sans eau et ' + nb(e.nouveaux_bas) + ' sous ' + s : ', ' + (neufs > 1 ? 'tous ' : '') + (e.nouveaux_sec ? 'sans eau' : 'sous ' + s);
        return (neufs ? 'L\'incendie ajoute ' + pl(neufs, 'point mal desservi', 'points mal desservis') + ajoute + '.' : 'L\'incendie n\'ajoute aucun point mal desservi.')
            + (deja ? ' Il aggrave aussi ' + pl(deja, 'point qui l\'était déjà', 'points qui l\'étaient déjà') + (e.deja_sec ? ', dont ' + nb(e.deja_sec) + ' qu\'il prive d\'eau' : '') + '.' : '')
            + (perdu > SENSIBLE ? ' Les abonnés reçoivent ' + A.vol(perdu) + ' de moins, sur ' + A.vol(e.sans) + '.' : '');
    }

    function etiquette(x) { var c = CLASSES[x.classe]; return '<span class="hp-status hp-status--' + c[0] + '">' + c[1] + '</span>'; }
    /* Le débit tenu peut être plus bas que toutes les valeurs horaires : l'incendie vide les réservoirs ou une pompe change entre deux heures. */
    function faible(x) { return !x.tenu && (x.faible < 0 || x.valeur < x.disponible[x.faible] - TOLERANCE) ? debit(x.valeur) + ', pendant l\'incendie' : x.faible < 0 ? '–' : debit(x.disponible[x.faible]) + ', à ' + x.faible + ' h'; }
    /* « boutons » : tableau de la page ; sans eux, tableau du rapport, plus étroit et sans l'heure la plus faible. */
    function tableau(r, boutons) {
        return '<div class="ao-defile"><table class="ao-table' + (boutons ? '' : ' in-table-a4') + '"><thead><tr><th scope="col">Poteau</th><th scope="col">Pour ' + besoinLu(r.besoin) + '</th><th scope="col" class="n">Débit<br>disponible</th>' + (boutons ? '<th scope="col" class="n">Au plus faible<br>de la journée</th>' : '') + '<th scope="col" class="n">Pression au sol<br>sans incendie</th><th scope="col" class="n">Pression au sol<br>pendant l\'incendie</th><th scope="col" class="n">Points mal desservis<br>ajoutés</th>' + (boutons && r.voir ? '<th></th>' : '') + '</tr></thead><tbody>'
            + r.parFaiblesse.map(function (x) {
                return '<tr><th scope="row">' + esc(x.id) + '</th><td>' + etiquette(x) + '</td><td class="n">' + debit(x.valeur) + (boutons ? '</td><td class="n">' + faible(x) : '') + '</td><td class="n">' + metres(x.sans) + '</td><td class="n">' + metres(x.pression_mini) + '</td><td class="n">' + nb(x.effets.nouveaux_sec + x.effets.nouveaux_bas) + '</td>'
                    + (boutons && r.voir ? '<td class="n in-actions"><button type="button" class="btn btn-outline-primary btn-sm" data-effet="' + esc(x.id) + '">Voir l\'effet</button></td>' : '') + '</tr>';
            }).join('') + '</tbody></table></div>';
    }

    /* Heures de début où le débit est disponible pendant toute la durée, réservoirs à leur niveau normal ; regroupées en plages. */
    function quand(r, x) {
        var bons = [], l = [], besoin = besoinLu(r.besoin) + ' pendant ' + r.duree + ' h', k, n;
        for (k = 0; k < 24; k++) {
            for (n = 0; n < r.duree; n++) { var v = x.disponible[(k + n) % 24]; if (v === null || v < r.besoin - TOLERANCE) { break; } }
            if (n === r.duree) { bons.push(k); }
        }
        if (!bons.length) { return 'À aucune heure ' + esc(x.id) + ' ne peut donner ' + besoin + '.'; }
        if (bons.length === 24) { return esc(x.id) + ' peut donner ' + besoin + ', à toute heure.'; }
        bons.forEach(function (h, i) { if (i && bons[i - 1] === h - 1) { l[l.length - 1][1] = h; } else { l.push([h, h]); } });
        return esc(x.id) + ' peut donner ' + besoin + ' si l\'incendie commence ' + A.enListe(l.map(function (p) { return p[0] === p[1] ? 'à ' + p[0] + ' h' : 'entre ' + p[0] + ' h et ' + p[1] + ' h'; })) + '.';
    }
    function courbe(r, x, place) {
        var L = Math.max(608, Math.round(place || 860)), HT = L > 1200 ? 330 : 280, G = 56, pas = (L - G - 12) / 24, v = x.disponible.map(function (d) { return d === null ? null : Math.min(d, MAXI); });
        var max = Math.max.apply(null, v.concat(r.besoin)) * 1.15, y = function (q) { return HT - 34 - q / max * (HT - 64); }, s = '', g, cran = F.rond(max / 6);
        for (g = 0; g <= max; g += cran) { s += '<line class="ao-g-grille" x1="' + G + '" x2="' + (L - 12) + '" y1="' + f(y(g)) + '" y2="' + f(y(g)) + '"/><text class="ao-g-axe" x="' + (G - 8) + '" y="' + f(y(g) + 4) + '" text-anchor="end">' + nb(g, cran < 1 ? 1 : 0) + '</text>'; }
        s += '<text class="ao-g-axe" x="' + G + '" y="14">m³/h</text>';
        v.forEach(function (q, k) {
            var X = G + k * pas, dans = r.heures.indexOf(k) >= 0;
            s += (dans ? '<rect class="ao-g-zone" x="' + f(X) + '" y="24" width="' + f(pas) + '" height="' + (HT - 58) + '"/>' : '')
                + (q === null ? '' : '<rect class="in-' + classe(q, r.besoin) + '" x="' + f(X + pas * 0.15) + '" width="' + f(pas * 0.7) + '" y="' + f(y(q)) + '" height="' + f(Math.max(y(0) - y(q), 1)) + '" rx="2"/>')
                + '<text class="' + (dans ? 'ao-g-fort' : 'ao-g-axe') + '" x="' + f(X + pas / 2) + '" y="' + (HT - 16) + '" text-anchor="middle">' + k + ' h</text>'
                + '<rect class="ao-g-cible" x="' + f(X) + '" y="24" width="' + f(pas) + '" height="' + (HT - 44) + '" data-bulle="À ' + k + ' h\nDébit disponible : ' + debit(x.disponible[k]) + '\nPression au sol sans incendie : ' + metres(x.pression_sans[k]) + '"/>';
        });
        s += '<path class="in-besoin-trait" d="M' + G + ' ' + f(y(r.besoin)) + 'H' + (L - 12) + '"/><path class="in-besoin-trait" d="M' + (L - 172) + ' 10h26"/><text class="ao-g-fort" x="' + (L - 14) + '" y="14" text-anchor="end">Demandé : ' + besoinLu(r.besoin) + '</text>';
        return '<div class="ao-defile"><svg class="ao-g-svg" viewBox="0 0 ' + L + ' ' + HT + '" role="img" aria-label="Débit disponible au poteau ' + esc(x.id) + ', heure par heure">' + s + '</svg></div>'
            + '<p class="ao-aide">Débit que le point peut donner à chaque heure en gardant ' + A.seuil(r.reste) + ', réservoirs à leur niveau normal. Zone claire : heures de plus forte consommation, retenues pour la vérification.</p>';
    }

    /* Ce que l'utilisateur doit savoir avant de se fier aux chiffres. */
    function reserves(r) {
        var l = [], sans = r.poteaux.filter(function (x) { return x.desequilibre.length; });
        if (sans.length) { l.push('EPANET n\'a pas trouvé d\'équilibre à certaines heures pour ' + A.enListe(sans.map(function (x) { return esc(x.id); })) + ' : ces valeurs sont à prendre avec prudence.'); }
        var vides = r.poteaux.filter(function (x) { return !x.tenu && r.heures.every(function (h) { return x.disponible[h] !== null && x.disponible[h] >= r.besoin; }); });
        if (vides.length) { l.push(A.enListe(vides.map(function (x) { return esc(x.id); })) + (vides.length > 1 ? ' ont' : ' a') + ' le débit demandé au début, mais l\'incendie fait baisser les réservoirs et le débit ne tient pas ' + r.duree + ' h.'); }
        return l.map(function (t) { return '<div class="alert alert-warning ao-change">' + t + '</div>'; }).join('');
    }
    function suppositions(r) {
        var l = ['Un seul incendie à la fois : chaque poteau est vérifié seul.', 'L\'incendie est placé quand le réseau consomme le plus, ' + periode(r) + '.',
            'Le débit est pris au point du modèle : les pertes du branchement et du poteau ne sont pas comptées. Une mesure au poteau reste nécessaire.',
            'L\'eau tirée ne fait jamais descendre la pression du point sous ' + A.seuil(r.reste) + '.', 'Sous ' + A.seuil(r.seuil) + ', les abonnés reçoivent moins d\'eau, comme dans la page « Arrêt d\'ouvrage ».',
            'Les sources gardent leur niveau pendant l\'incendie. Ce qui se passe après, quand les réservoirs se remplissent, n\'est pas compté.', 'Débit, durée et pression sont ceux que vous avez choisis : vérifiez-les auprès de votre protection civile.'];
        if (Math.abs((r.coefficient || 1) - 1) > 0.005) { l.push('La demande est calée sur vos relevés : coefficient ' + nb(r.coefficient, 2) + '.'); }
        return '<ul>' + l.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ul>';
    }
    function rapport(r, nom, figures) {
        var v = verdict(r), mauvais = r.parFaiblesse.filter(function (x) { return !x.tenu; });
        return '<article class="ao-feuille"><header><h2>Vérification des poteaux d\'incendie</h2><p class="mb-0">Réseau ' + esc(nom) + ', ' + rappel(r) + ' de pression. Établi le ' + new Date().toLocaleDateString('fr-FR') + '.</p></header>'
            + '<p class="ao-feuille__essentiel">' + v.titre + '</p><p>' + v.suite + '</p><h3>Poteaux, du plus faible au plus fort</h3>' + tableau(r, false) + figures
            + (mauvais.length ? '<h3>Quand le débit demandé est-il disponible ?</h3><ul>' + mauvais.map(function (x) { return '<li>' + quand(r, x) + '</li>'; }).join('') + '</ul>' : '')
            + '<h3>Ce que ce calcul suppose</h3>' + suppositions(r) + '<div class="ao-visa"><div>Établi par</div><div>Responsable de l\'exploitation</div><div>Date et signature</div></div></article>';
    }
    function csv(r) {
        var champ = function (t) { return /[;"\r\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : /^[=+\-@]/.test(t) ? '\'' + t : t; }, n = function (v) { return v === null ? '' : nb(v, 2); };
        return ['Poteau;Résultat;Débit demandé (m³/h);Débit disponible (m³/h);Heure la plus faible;Débit à cette heure (m³/h);Pression au sol sans incendie (m);Pression au sol pendant l\'incendie (m);Points mal desservis ajoutés;Eau non fournie aux abonnés (m³)'].concat(r.parFaiblesse.map(function (x) {
            return [champ(x.id), CLASSES[x.classe][1], n(r.besoin), n(x.valeur), x.faible < 0 ? '' : x.faible + ' h', x.faible < 0 ? '' : n(x.disponible[x.faible]), n(x.sans), n(x.pression_mini), x.effets.nouveaux_sec + x.effets.nouveaux_bas, n(Math.max(0, x.effets.sans - x.effets.avec))].join(';');
        })).join('\r\n');
    }

    window.HPIncendieTextes = {
        lire: lire, classe: classe, debit: debit, besoinLu: besoinLu, metres: metres, rappel: rappel, verdict: verdict, titreEffet: titreEffet, detailEffet: detailEffet, tableau: tableau,
        quand: quand, courbe: courbe, reserves: reserves, rapport: rapport, csv: csv
    };
}());
