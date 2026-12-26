/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-26
 * Objet : Page « Arrêt d'ouvrage » : verdict, tableau de comparaison, classement d'une étude et rapport A4 remis à
 *         l'exploitation. Toutes les valeurs viennent de la comparaison calculée par EPANET.
 */
(function () {
    'use strict';

    var A = window.HPArret, nb = A.nb, pl = A.pl, vol = A.vol, hj = A.hj, esc = A.esc, SENSIBLE = 0.05, MANQUE = 0.01;
    var TITRES = {
        travaux: 'Arrêt pour travaux prévus', entretien: 'Arrêt pour entretien', panne: 'Arrêt pour panne ou casse',
        source: 'Source indisponible', etude: 'Étude d\'arrêt'
    };

    /* L'arrêt affiché, en une ligne : « Travaux prévus : conduite GD379, de 6 h à 12 h ». */
    function rappel(d, ouvrages, type) {
        var noms = ouvrages.slice(0, 3).map(function (o) { return A.GENRES[o.genre][0].toLowerCase() + ' ' + o.id; });
        if (ouvrages.length > 3) { noms.push(A.pl(ouvrages.length - 3, 'autre ouvrage', 'autres ouvrages')); }
        return type + ' : ' + A.enListe(noms) + (d.inconnue ? ', à partir de ' + d.a + ' h, fin inconnue' : ', de ' + d.a + ' h à ' + A.hj(d.b));
    }
    function phrases(r) {
        var t = r.t, inconnue = r.demande.inconnue;
        var p = inconnue ? 'à partir de ' + r.a + ' h' : (r.suites ? 'pour un arrêt ' : '') + 'de ' + r.a + ' h à ' + hj(r.b);
        var b = r.bilan('periode'), titre = (b.total ? pl(b.total, 'point mal desservi', 'points mal desservis') + ' sur ' + nb(r.np) + (b.avant && b.nouveaux ? ',' : '') : 'Aucun point mal desservi')
            + (b.avant && b.nouveaux ? ' au lieu de ' + nb(b.avant) : b.total && !b.nouveaux ? ', autant que sans l\'arrêt' : '') + ', ' + p;
        var manque = t.perdu > SENSIBLE
            ? (inconnue ? 'Si l\'arrêt dure 24 heures, ' + vol(t.perdu) + ' ne sont pas fournis' : vol(t.perdu) + ' ne sont pas fournis à cause de l\'arrêt') + ', sur ' + vol(t.demande) + ' demandés.'
            : 'Au total, l\'eau fournie ne baisse pas (' + vol(t.avec) + ')' + (t.sec ? ' : d\'autres points en reçoivent davantage.' : '.');
        var suite = [detail(r, b), manque,
            r.suites ? 'Ces chiffres comptent l\'arrêt et les ' + r.suites + ' heures qui suivent' + (t.encore ? ' ; à la fin, ' + pl(t.encore, 'point reste', 'points restent') + ' sans eau.' : ', car les réservoirs prolongent ou retardent ses effets.') : ''];
        return { titre: titre, suite: suite.filter(Boolean).join(' ') };
    }

    /* Le même décompte partout : le total d'abord, cas normal compris, puis ce que l'arrêt ajoute et ce qu'il aggrave (r.bilan). */
    function malDesservis(total, sec) { return total ? pl(total, 'point mal desservi', 'points mal desservis') + (!sec ? '' : sec < total ? ', dont ' + nb(sec) + ' sans eau' : (total > 1 ? ', tous' : ',') + ' sans eau') : 'Aucun point mal desservi'; }
    function somme(b) { return !b.total ? '' : !b.nouveaux ? 'les mêmes que sans l\'arrêt' : !b.avant ? 'tous à cause de l\'arrêt' : nb(b.avant) + ' du cas normal + ' + nb(b.nouveaux) + ' à cause de l\'arrêt'; }
    function detail(r, b) {
        var s = A.seuil(r.seuil), tous = (b.nouveaux > 1 ? ', tous ' : ', ') + (b.nouveauxSec ? 'sans eau' : 'sous ' + s);
        var ajoute = b.nouveauxSec && b.nouveauxBas ? ' : ' + nb(b.nouveauxSec) + ' sans eau et ' + nb(b.nouveauxBas) + ' sous ' + s : tous;
        return (b.nouveaux ? 'L\'arrêt ajoute ' + pl(b.nouveaux, 'point mal desservi', 'points mal desservis') + ajoute + '.' : 'L\'arrêt n\'ajoute aucun point mal desservi.')
            + (b.aggraves ? ' Il aggrave aussi ' + pl(b.aggraves, 'point qui l\'était déjà', 'points qui l\'étaient déjà') + (b.dejaSec ? ', dont ' + nb(b.dejaSec) + ' qu\'il prive d\'eau' : '') + '.' : '');
    }

    function periode(r) { return 'De ' + r.a + ' h à ' + hj(r.f) + (r.suites ? '<br><small class="hp-text-secondary">arrêt et ' + r.suites + ' h suivantes</small>' : ''); }

    /* Choix de ce que montrent les cartes : l'arrêt entier, avec ses heures, ou une seule heure avec l'eau qu'il y retire. */
    function duree(r) { return 'De ' + r.a + ' h à ' + hj(r.f) + (r.suites ? ' (l\'arrêt et les ' + r.suites + ' h suivantes)' : ' (tout l\'arrêt)'); }
    function uneHeure(r, k) {
        var x = r.courbe.find(function (c) { return c.k === k; }), perdu = x ? x.sans - x.avec : 0;
        return 'De ' + hj(k) + ' à ' + hj(k + 1) + (k === r.b ? ', remise en service' : '') + (perdu > SENSIBLE ? ' : ' + vol(perdu) + ' non fournis' : '');
    }

    /* Chaque carte décrit son propre cas : à gauche l'état du point sans l'arrêt, à droite ce que l'arrêt lui fait. Mêmes mots que la légende. */
    function infobulle(r, cas, k, i) {
        var s = A.seuil(r.seuil), avant = r.sansArret(k, i), effet = r.effet(k, i), entier = k === 'periode', heures = [], sec = 0, bas = 0, besoin = 0, recu = 0, h;
        for (h = entier ? r.a : k; h < (entier ? r.f : k + 1); h++) { heures.push(h); }
        heures.forEach(function (x) {
            var e = r.etat[cas](x, i), d = r.besoin(x, i);
            sec += e === 2; bas += e === 1; besoin += d; recu += d * r.recu[cas](x, i);
        });
        var etat = ['Bien desservi (' + s + ' ou plus)', 'Mal desservi (sous ' + s + ')', 'Sans eau'][avant];
        if (cas) {
            etat = { sec: 'Sans eau à cause de l\'arrêt', passe: 'Moins bien desservi à cause de l\'arrêt :\nil passe sous ' + s, aggrave: 'Moins bien desservi à cause de l\'arrêt :\nil était déjà sous ' + s }[effet]
                || etat + ', comme sans l\'arrêt';
        }
        var sur = function (n) { return n + ' h sur ' + heures.length; };
        var l = [r.points[i] + (cas ? ', avec l\'arrêt' : ', sans arrêt') + (entier ? '' : ', à ' + hj(k)), etat];
        if (entier && sec) { l.push('Sans eau : ' + sur(sec)); }
        if (entier && bas) { l.push('Sous ' + s + ' : ' + sur(bas)); }
        if (!sec) { l.push('Pression au sol' + (entier ? ' la plus basse' : '') + ' : ' + A.metres(entier ? r.plusBasse(cas, i) : r.pression[cas](k, i))); }
        if (besoin > 0) { l.push('Eau reçue : ' + nb(recu, 2) + ' sur ' + nb(besoin, 2) + ' m³ demandés'); }
        return l.join('\n');
    }

    function tableau(r) {
        var t = r.t, s = A.seuil(r.seuil), signe = function (v, x) { return v > 0 ? '+' + x : v < 0 ? '−' + x : '0'; };
        var ligne = function (n, a, b, e) { return '<tr><th scope="row">' + n + '</th><td class="n">' + a + '</td><td class="n">' + b + '</td><td class="n ecart">' + e + '</td></tr>'; };
        var lieu = function (m) { return m ? A.metres(m.pression) + '<br><small class="hp-text-secondary">' + esc(m.point) + ', à ' + hj(r.a + m.heure) + '</small>' : '–'; };
        var points = function (n, a, b) { return ligne(n, nb(a), nb(b), signe(b - a, nb(Math.abs(b - a)))); };
        var perdu = Math.round(t.perdu * 10), b = r.bilan('periode'), ecart = t.min_sans && t.min_avec ? t.min_avec.pression - t.min_sans.pression : null;
        return '<div class="ao-defile"><table class="ao-table"><thead><tr><th scope="col">' + periode(r) + '</th><th scope="col" class="n">Sans arrêt</th><th scope="col" class="n">Avec l\'arrêt</th><th scope="col" class="n">Écart</th></tr></thead><tbody>'
            + ligne('Eau fournie', vol(t.sans), vol(t.avec), signe(-perdu, vol(Math.abs(t.perdu))))
            + ligne('Demande non servie', vol(t.demande - t.sans), vol(t.demande - t.avec), signe(perdu, vol(Math.abs(t.perdu))))
            + points('Points mal desservis<br><small class="hp-text-secondary">sous ' + s + ' ou sans eau au moins une heure</small>', b.avant, b.total)
            + points('dont sans eau au moins une heure', b.secAvant, b.sec)
            + ligne('Pression au sol la plus basse<br><small class="hp-text-secondary">hors points sans eau</small>', lieu(t.min_sans), lieu(t.min_avec), ecart === null ? '–' : signe(Math.round(ecart * 10), nb(Math.abs(ecart), 1) + ' m'))
            + '</tbody></table></div>'
            + (t.remonte ? '<p class="ao-note">' + pl(t.remonte, 'point mal desservi du cas normal ne passe plus', 'points mal desservis du cas normal ne passent plus') + ' sous ' + s + ' pendant l\'arrêt : la partie coupée consomme moins, le reste du réseau gagne en pression. ' + (t.remonte > 1 ? 'Ils restent comptés' : 'Il reste compté') + ' dans le total.</p>' : '');
    }

    function methode(r) {
        var n = r.methode, s = A.seuil(r.seuil), exemple = n.normale !== n.ici
            ? '<p>Exemple sans aucun arrêt, à ' + n.heure + ' h : ' + pl(n.normale, 'point', 'points') + ' sous ' + s + ' dans la simulation normale, ' + nb(n.ici) + ' ici.</p>' : '';
        return '<details class="ao-methode"><summary>Pourquoi ces chiffres peuvent différer de la page Résultats</summary><p>La simulation normale suppose que toute la demande est servie, même quand la pression manque. Ici, sous '
            + s + ', EPANET réduit l\'eau fournie. La même règle sert pour les deux colonnes, sans et avec l\'arrêt : l\'écart ne vient que de l\'arrêt.</p>' + exemple + '</details>';
    }

    /* Ce que l'utilisateur doit savoir avant de se fier aux chiffres. */
    function reserves(r, ouvrages) {
        var l = [], heures = function (h) { return A.enListe(h.slice(0, 6).map(function (x) { return x + ' h'; })) + (h.length > 6 ? ' (et ' + pl(h.length - 6, 'autre heure', 'autres heures') + ')' : ''); };
        if (r.desequilibre.length) {
            l.push('EPANET n\'a pas trouvé d\'équilibre à ' + heures(r.desequilibre) + ' : les valeurs ' + (r.desequilibre.length > 1 ? 'de ces heures' : 'de cette heure') + ' sont à prendre avec prudence.');
        }
        if (r.ecartees.length) {
            l.push('EPANET n\'a pas trouvé d\'équilibre à certains instants, à ' + heures(r.ecartees) + '. Ces instants ne sont pas comptés.');
        }
        if (r.manque && r.manque.lendemain > MANQUE && r.manque.lendemain > 2 * r.manque.premier) {
            l.push('Même sans l\'arrêt, ce modèle manque d\'eau le lendemain : ' + nb(100 * r.manque.lendemain, 1) + ' % de la demande n\'est pas fournie, contre ' + nb(100 * r.manque.premier, 1)
                + ' % le premier jour. Les effets comptés après la remise en service, et le meilleur créneau, sont à prendre avec prudence.');
        }
        ouvrages.forEach(function (o) {
            if (r.debits && r.debits[o.cle] < SENSIBLE) { l.push(esc(A.nom(o)) + ' ne transporte pas d\'eau à ces heures, même sans arrêt.'); }
        });
        return l.map(function (t) { return '<div class="alert alert-warning ao-change">' + t + '</div>'; }).join('');
    }

    function points(liste) {
        return '<ul class="ao-feuille__points">' + liste.map(function (p) { return p.id; }).sort(function (a, b) { return a.localeCompare(b, 'fr', { numeric: true }); })
            .map(function (id) { return '<li>' + esc(id) + '</li>'; }).join('') + '</ul>';
    }

    function suppositions(r, panne) {
        var s = A.seuil(r.seuil), l = ['Seuls les ouvrages listés sont fermés.'];
        if (panne) { l.push('L\'ouvrage est déjà isolé : l\'eau perdue par une fuite n\'est pas comptée.'); }
        l.push('Sous ' + s + ', EPANET réduit l\'eau fournie ; à ' + A.seuil(r.pda.pmin) + ', le point ne reçoit plus d\'eau.');
        l.push('Un point du modèle peut desservir plusieurs abonnés.');
        if (Math.abs((r.coefficient || 1) - 1) > 0.005) { l.push('La demande est calée sur vos relevés : coefficient ' + nb(r.coefficient, 2) + '.'); }
        return '<h3>Ce que ce calcul suppose</h3><ul>' + l.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ul>';
    }

    function feuille(type, reseau, quand, corps) {
        return '<article class="ao-feuille"><header><h2>' + TITRES[type] + '</h2><p class="mb-0">Réseau ' + esc(reseau.nom) + ', ' + quand + '. Établi le ' + new Date().toLocaleDateString('fr-FR') + '.</p></header>'
            + corps + '<div class="ao-visa"><div>Établi par</div><div>Responsable de l\'exploitation</div><div>Date et signature</div></div></article>';
    }

    function aFaire(r, type, ouvrages, sec) {
        var noms = function (genre) { return ouvrages.filter(function (o) { return genre.indexOf(o.genre) >= 0; }).map(function (o) { return esc(o.id); }); };
        var conduites = noms(['conduite', 'vanne']), pompes = noms(['pompe']), sources = noms(['source', 'reservoir']);
        return [
            conduites.length ? 'Repérer sur le terrain les vannes qui isolent ' + A.enListe(conduites) + '. Si les vannes les plus proches coupent d\'autres conduites, ajoutez-les et refaites la comparaison : le calcul ne ferme que les ouvrages listés.' : '',
            pompes.length ? 'Arrêter et condamner ' + A.enListe(pompes) + '.' : '', sources.length ? 'Fermer toutes les liaisons de ' + A.enListe(sources) + '.' : '',
            sec.length ? (type === 'panne' ? 'Informer' : 'Prévenir') + ' les abonnés ' + (sec.length > 1 ? 'des ' + nb(sec.length) + ' points sans eau listés plus bas.' : 'du point sans eau ' + esc(sec[0].id) + '.') : '',
            r.touches.length ? 'À la réouverture, contrôler la pression au point ' + esc(r.touches[0].id) + ', le plus touché.' : 'À la réouverture, contrôler la pression près des ouvrages arrêtés.'
        ].filter(Boolean);
    }

    function rapport(r, type, ouvrages, reseau, carte) {
        var sec = r.touches.filter(function (p) { return p.effet === 'sec'; }), passe = r.touches.filter(function (p) { return p.effet === 'passe'; }), aggrave = r.touches.filter(function (p) { return p.effet === 'aggrave'; });
        var ph = phrases(r), quand = r.demande.inconnue ? 'à partir de ' + r.a + ' h, fin inconnue (calcul sur 24 heures d\'arrêt)' : 'de ' + r.a + ' h à ' + hj(r.b);
        return feuille(type, reseau, quand, '<p class="ao-feuille__essentiel">' + ph.titre + '</p><p>' + ph.suite + '</p>'
            + '<h3>Ouvrages arrêtés</h3><table class="ao-table"><tbody>' + ouvrages.map(function (o) { return '<tr><th scope="row">' + esc(A.nom(o)) + '</th><td>' + esc(A.detail(o)) + '</td></tr>'; }).join('') + '</tbody></table>'
            + '<h3>Sans et avec l\'arrêt</h3>' + tableau(r) + '<h3>À faire</h3><ol>' + aFaire(r, type, ouvrages, sec).map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ol>'
            + (carte ? '<h3>Points touchés par l\'arrêt (' + nb(r.touches.length) + ')</h3>' + carte : '')
            + (sec.length ? '<h3>Points sans eau (' + nb(sec.length) + ')</h3>' + points(sec) : '')
            + (passe.length ? '<h3>Points qui passent sous ' + A.seuil(r.seuil) + ' à cause de l\'arrêt (' + nb(passe.length) + ')</h3>' + points(passe) : '')
            + (aggrave.length ? '<h3>Points déjà mal desservis dans le cas normal, aggravés par l\'arrêt (' + nb(aggrave.length) + ')</h3>' + points(aggrave) : '')
            + suppositions(r, type === 'panne'));
    }

    /* ---- Étude : chaque ouvrage arrêté seul, du plus gênant au moins gênant ---- */
    function verdictEtude(e) {
        var p = e.lignes[0], s = A.seuil(e.seuil), quand = 'de ' + e.a + ' h à ' + hj(e.b), effet = p.sec || p.passe || p.perdu > SENSIBLE;
        if (!effet) { return { titre: 'Aucun de ces arrêts ne gêne le service, ' + quand, suite: 'Arrêtés un par un, ces ouvrages ne privent aucun point d\'eau et ne réduisent pas l\'eau fournie.' }; }
        return {
            titre: (e.lignes.length > 1 ? 'Arrêt le plus gênant : ' : 'Arrêt de ') + esc(A.nom(p.ouvrage).charAt(0).toLowerCase() + A.nom(p.ouvrage).slice(1)) + ', ' + quand,
            suite: (p.sec ? pl(p.sec, 'point', 'points') + ' sur ' + nb(e.np) : 'Aucun point') + ' sans eau, ' + (p.passe ? pl(p.passe, p.sec ? 'autre passe' : 'point passe', p.sec ? 'autres passent' : 'points passent') + ' sous ' + s + ', ' : '') + vol(Math.max(p.perdu, 0)) + ' non fournis.'
                + (e.suites ? ' Chaque ligne compte l\'arrêt et les ' + e.suites + ' heures qui suivent.' : '')
        };
    }
    function classement(e, boutons) {
        return '<div class="ao-defile"><table class="ao-table"><thead><tr><th scope="col" class="n">Rang</th><th scope="col">Ouvrage arrêté seul</th><th scope="col" class="n">Points sans eau</th><th scope="col" class="n">Autres points passés sous ' + A.seuil(e.seuil) + '</th><th scope="col" class="n">Eau non fournie</th><th scope="col" class="n">Débit moyen<br>sans arrêt</th>' + (boutons ? '<th></th>' : '') + '</tr></thead><tbody>'
            + e.lignes.map(function (x, i) {
                return '<tr><td class="n">' + (i + 1) + '</td><th scope="row">' + esc(A.nom(x.ouvrage)) + '<br><small class="hp-text-secondary">' + esc(A.detail(x.ouvrage)) + '</small></th><td class="n">' + nb(x.sec) + '</td><td class="n">' + nb(x.passe) + '</td><td class="n">' + vol(Math.max(x.perdu, 0)) + '</td><td class="n">' + nb(x.debit, 1) + ' m³/h</td>'
                    + (boutons ? '<td class="n"><button type="button" class="btn btn-outline-primary btn-sm" data-detail="' + esc(x.cle) + '">Voir le détail</button></td>' : '') + '</tr>';
            }).join('') + '</tbody></table></div><p class="ao-aide">Classement : d\'abord le plus de points sans eau, puis le plus d\'eau non fournie.</p>';
    }
    function rapportEtude(e, reseau) {
        var v = verdictEtude(e);
        return feuille('etude', reseau, pl(e.lignes.length, 'ouvrage arrêté', 'ouvrages arrêtés chacun à son tour') + ', de ' + e.a + ' h à ' + hj(e.b),
            '<p class="ao-feuille__essentiel">' + v.titre + '</p><p>' + v.suite + '</p><h3>Classement</h3>' + classement(e, false) + suppositions(e, false));
    }

    window.HPArretTextes = {
        rappel: rappel, duree: duree, uneHeure: uneHeure, infobulle: infobulle, phrases: phrases, malDesservis: malDesservis, somme: somme, detailler: detail, tableau: tableau, methode: methode, reserves: reserves, rapport: rapport,
        verdictEtude: verdictEtude, classement: classement, rapportEtude: rapportEtude
    };
}());
