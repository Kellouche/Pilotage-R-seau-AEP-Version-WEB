/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Lecture automatique des graphes horaires (window.HPLecture), commune aux résultats, à la note et à la galerie :
 *         un point, une enveloppe ou un même point dans plusieurs profils de demande.
 *         Règles fixes appliquées aux séries déjà calculées par EPANET, sans aucun nouveau calcul : rôle du
 *         point, repère qui s'y applique vraiment, anomalies constatées et contrôle à faire (ADR 0015).
 */
(function () {
    'use strict';

    var PRESSION = { unite: 'm', dec: 1, saut: 5 }, VITESSE = { unite: 'm/s', dec: 2, saut: 0.3 };
    var NEGATIF_M = -0.05;          // au-dessus, la page afficherait « 0,0 m »
    var VAPEUR_M = -10;             // en dessous, l'eau se vaporise ; sinon limite du réseau (core/pression_vapeur.py)
    var VITESSE_NULLE = 0.001;
    var VITESSE_INHABITUELLE = 5;   // m/s : au-delà, un diamètre faux est plus probable qu'un vrai écoulement
    var PART_AMPLITUDE = 0.15, FOIS_MEDIANE = 4, SAUTS_MAX = 4;
    var PART_CYCLE = 0.20;          // écart entre la fin et le début d'une journée, en part de l'amplitude
    var PART_CONSEIL = 0.10;        // même règle que la pression maximale (core/limites_pression.py)
    var RANG = { crit: 0, warn: 1, info: 2, ok: 3 };

    // Un formateur par nombre de décimales : toLocaleString en recrée un à chaque appel (des secondes sur un grand réseau).
    var formateurs = {};
    function formateur(n) {
        return formateurs[n] || (formateurs[n] = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: n, maximumFractionDigits: n }));
    }
    function fr(v, n) {
        var x = formateur(n || 0).format(Number(v));
        return /[1-9]/.test(x) ? x : x.replace('-', '');
    }
    function echapper(t) {
        return String(t === null || t === undefined ? '' : t).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function s(n) { return n > 1 ? 's' : ''; }
    function nt(n) { return n > 1 ? 'nt' : ''; }
    function court(v) { return fr(v, v % 1 ? (Math.abs(v * 10 - Math.round(v * 10)) < 1e-9 ? 1 : 2) : 0); }
    /* « 9 h 30 » */
    function heure(h) {
        if (!isFinite(h)) { return '—'; }
        var minutes = Math.round(h * 60), reste = minutes % 60;
        return Math.floor(minutes / 60) + ' h' + (reste ? ' ' + (reste < 10 ? '0' : '') + reste : '');
    }
    function enumerer(liste) { return liste.length > 1 ? liste.slice(0, -1).join(', ') + ' et ' + liste[liste.length - 1] : (liste[0] || ''); }

    /* Périodes où la série vérifie le test : chaque valeur vaut jusqu'à l'instant suivant. */
    function periodes(serie, heures, test) {
        var liste = [];
        for (var i = 0; i < heures.length; i++) {
            if (!test(serie[i])) { continue; }
            var fin = heures[Math.min(i + 1, heures.length - 1)], derniere = liste[liste.length - 1];
            if (derniere && derniere[1] === heures[i]) { derniere[1] = fin; } else { liste.push([heures[i], fin]); }
        }
        return liste;
    }
    function quand(liste, heures) {
        if (heures.length < 2) { return "à l'instant simulé"; }
        if (liste.length === 1 && liste[0][0] === heures[0] && liste[0][1] === heures[heures.length - 1]) { return 'toute la période'; }
        if (liste.length <= 2) {
            return enumerer(liste.map(function (p) { return p[0] === p[1] ? 'à ' + heure(p[0]) : 'de ' + heure(p[0]) + ' à ' + heure(p[1]); }));
        }
        return 'pendant ' + heure(liste.reduce(function (t, p) { return t + p[1] - p[0]; }, 0)) + ' au total, en ' + liste.length + ' fois';
    }

    /* Changements brusques : nets devant l'amplitude de la série et devant ses variations habituelles. */
    function sauts(serie, heures, plancher) {
        var ecarts = [], i;
        for (i = 1; i < heures.length; i++) { ecarts.push(serie[i] - serie[i - 1]); }
        var tailles = ecarts.map(Math.abs).filter(function (e) { return e > plancher / 1000; }).sort(function (a, b) { return a - b; });
        if (!tailles.length) { return []; }
        var amplitude = Math.max.apply(null, serie) - Math.min.apply(null, serie);
        var seuil = Math.max(plancher, PART_AMPLITUDE * amplitude);
        // Un seul écart dans toute la série : rien à quoi le comparer, il compte dès qu'il atteint le seuil.
        if (tailles.length > 2) { seuil = Math.max(seuil, FOIS_MEDIANE * tailles[tailles.length >> 1]); }
        var liste = [];
        ecarts.forEach(function (e, k) {
            if (Math.abs(e) < seuil) { return; }
            var d = liste[liste.length - 1];
            if (d && d.rang === k && d.ecart * e > 0) { d.ecart += e; d.rang = k + 1; d.fin = heures[k + 1]; return; }
            liste.push({ avant: heures[k], fin: heures[k + 1], ecart: e, rang: k + 1 });
        });
        return liste;
    }

    // ---------- Contexte du calcul ----------
    /* Pompes qui démarrent ou s'arrêtent, réservoirs qui se vident : relevés par core/ouvrages.py. */
    function evenements(ouvrages) {
        var liste = [], fin = (ouvrages || {}).duree_h;
        var ajouter = function (id, plages, debut, arret) {
            var suites = [];
            (plages || []).forEach(function (p) {
                var d = suites[suites.length - 1];
                if (d && Math.abs(d[1] - p[0]) < 1e-3) { d[1] = p[1]; } else { suites.push([p[0], p[1]]); }
            });
            suites.forEach(function (p) {
                if (p[0] > 0) { liste.push({ h: p[0], id: id, texte: debut + id }); }
                if (p[1] < fin - 1e-3) { liste.push({ h: p[1], id: id, texte: arret + id }); }
            });
        };
        ((ouvrages || {}).pompes || []).forEach(function (p) { ajouter(p.id, p.plages, 'démarrage de ', 'arrêt de '); });
        ((ouvrages || {}).reservoirs || []).forEach(function (r) { ajouter(r.id, r.plages, 'niveau minimal atteint dans ', 'remplissage de '); });
        return liste;
    }
    function preparer(reseau, resultats) {
        reseau = reseau || {}; resultats = resultats || {};
        var sim = resultats.simulation || {}, p = resultats.params_used || {}, lim = resultats.limites_pression || {};
        var c = {
            vapeur: reseau.pression_vapeur_m < 0 ? reseau.pression_vapeur_m : VAPEUR_M,
            heures: (sim.time_hours || []).map(Number), pressions: sim.node_pressure_ts || {}, vitesses: sim.link_velocity_ts || {},
            min: parseFloat(p.seuil), max: parseFloat(p.seuil_max), vmin: parseFloat(p.seuil_vitesse_min), vmax: parseFloat(p.seuil_vitesse_max),
            pn: lim.pn || null, douteux: {}, points: {}, conduites: {}, ouvrages: resultats.ouvrages || null
        };
        c.evenements = evenements(c.ouvrages);
        ((lim.altitudes || {}).noeuds || []).forEach(function (id) { c.douteux[id] = true; });
        // Demandes du calcul lui-même quand elles sont connues, sinon celles du modèle.
        var sans = null;
        if (lim.non_desservis) { sans = {}; lim.non_desservis.forEach(function (id) { sans[id] = true; }); }
        (reseau.nodes || []).forEach(function (n) {
            if (n.type !== 'junction') { return; }
            var connu = sans || n.desservi !== undefined;
            c.points[n.id] = { abonnes: sans ? !sans[n.id] : n.desservi !== false, connu: Boolean(connu), role: 'passage', ouvrage: '' };
        });
        var poser = function (id, role, ouvrage) {
            var pt = c.points[id], ordre = ['passage', 'aval_vanne', 'amont_vanne', 'refoulement', 'aspiration'];
            if (pt && ordre.indexOf(role) > ordre.indexOf(pt.role)) { pt.role = role; pt.ouvrage = ouvrage; }
        };
        // Aucune demande dans le modèle : tous les nœuds sont jugés, comme le fait l'agent Pression.
        var ids = Object.keys(c.points);
        if (!ids.some(function (id) { return c.points[id].abonnes; })) { ids.forEach(function (id) { c.points[id].abonnes = true; }); }
        c.distinct = ids.some(function (id) { return !c.points[id].abonnes; });
        (reseau.links || []).forEach(function (l) {
            if (l.type === 'pump') { poser(l.from, 'aspiration', l.id); poser(l.to, 'refoulement', l.id); }
            else if (l.type === 'valve') { poser(l.from, 'amont_vanne', l.id); poser(l.to, 'aval_vanne', l.id); }
            else { c.conduites[l.id] = { ferme: Boolean(l.ferme) }; }
        });
        return c;
    }

    var LIEUX = {
        aspiration: "à l'entrée de la pompe ", refoulement: 'à la sortie de la pompe ', amont_vanne: "à l'amont de la vanne ",
        aval_vanne: "à l'aval de la vanne ", passage: 'sur un nœud de passage'
    };
    var NOMS = { aspiration: 'entrée de pompe', refoulement: 'sortie de pompe', amont_vanne: 'amont de vanne', aval_vanne: 'aval de vanne', passage: 'nœud de passage' };
    function lieu(pt) { return LIEUX[pt.role] + (pt.role === 'passage' ? '' : pt.ouvrage); }
    /* Rôle d'un point sans abonné, pour les listes ; vide pour un point qui en dessert. */
    function role(c, id) { var pt = c.points[id]; return pt && !pt.abonnes ? NOMS[pt.role] : ''; }

    /* Repère qui a un sens à cet endroit : plage de service chez l'abonné ; ailleurs, pression positive et PN. */
    function reperePression(c, id) {
        var pt = c.points[id];
        if (!pt || pt.abonnes) { return { min: c.min, max: c.max, libelleSeuilMin: 'seuil min', libelleSeuilMax: 'seuil max' }; }
        return { min: 0, max: c.pn ? c.pn.limite_m : Infinity, libelleSeuilMin: 'pression nulle', libelleSeuilMax: c.pn ? 'PN' + c.pn.bar : '' };
    }

    /* Limites d'un point ; une aspiration à « -0,0 m » n'est pas un défaut. */
    function limites(c, id) {
        var pt = c.points[id];
        return !pt || pt.abonnes ? [c.min, c.max] : [NEGATIF_M, c.pn ? c.pn.limite_m : Infinity];
    }
    /* Seul jugement d'un nœud, repris par les compteurs, les plans et les listes : crit, warn, douteux ou ok. */
    function juger(c, id, min, max) {
        var l = limites(c, id);
        return c.douteux[id] ? 'douteux' : min < l[0] ? 'crit' : max > l[1] ? 'warn' : 'ok';
    }
    /* Heures sous et au-dessus des limites du point ; NaN pour un seul instant simulé. */
    function durees(c, id) {
        var l = limites(c, id), serie = c.pressions[id] || [], h = c.heures;
        var total = function (test) {
            return h.length < 2 || serie.length < 2 ? NaN : periodes(serie, h, test).reduce(function (t, p) { return t + p[1] - p[0]; }, 0);
        };
        return { sous: total(function (v) { return v < l[0]; }), dessus: total(function (v) { return v > l[1]; }) };
    }
    /* Légendes des plans : ce que veulent dire les couleurs pour un abonné et pour un autre point. */
    function legendes(c) {
        return {
            bas: '< ' + court(c.min) + ' m' + (c.distinct ? ' (sans abonné : < 0 m)' : ''),
            haut: '> ' + court(c.max) + ' m' + (c.distinct ? (c.pn ? ' (sans abonné : > PN' + c.pn.bar + ')' : ' (abonnés)') : '')
        };
    }

    // ---------- Règles communes aux deux grandeurs ----------
    function regleSauts(c, serie, g, constats, pompe) {
        var liste = sauts(serie, c.heures, g.saut);
        // Allers-retours : marches d'au moins la moitié de l'amplitude, ce que ne fait pas un profil de demande.
        var moitie = Math.max(g.saut, (Math.max.apply(null, serie) - Math.min.apply(null, serie)) / 2);
        var marches = serie.filter(function (v, i) { return i && Math.abs(v - serie[i - 1]) >= moitie; }).length;
        if (marches > SAUTS_MAX) {
            constats.push({ code: 'oscillation', etat: 'warn', texte: 'Variations brusques répétées (' + marches + ' fois) : une pompe ou une vanne change probablement d\'état trop souvent. Comparez avec « Pompes et réservoirs ».' });
            return;
        }
        if (!liste.length || liste.length > SAUTS_MAX) { return; }
        var trouves = 0;
        var parties = liste.map(function (x) {
            var causes = c.evenements.filter(function (e) { return e.h > x.avant - 0.02 && e.h <= x.fin + 0.02; })
                .sort(function (a, b) { return (b.id === pompe) - (a.id === pompe); }).map(function (e) { return e.texte; });
            trouves += causes.length ? 1 : 0;
            return heure(x.fin) + ' (' + (x.ecart > 0 ? '+' : '-') + fr(Math.abs(x.ecart), g.dec) + ' ' + g.unite
                + (causes.length ? ' ; au même moment : ' + enumerer(causes.slice(0, 2)) + (causes.length > 2 ? '…' : '') : '') + ')';
        });
        constats.push({
            code: 'saut', etat: 'info',
            texte: (liste.length > 1 ? 'Changements brusques à ' : 'Changement brusque à ') + enumerer(parties) + '.'
                + (trouves ? '' : c.ouvrages ? ' Aucune pompe ne change d\'état à ' + (liste.length > 1 ? 'ces heures' : 'cette heure') + ' : cherchez une vanne ou un réservoir plein ou vide.'
                    : ' Une pompe, une vanne ou un réservoir a probablement changé d\'état.')
        });
    }
    function regleCycle(c, serie, g, constats) {
        var n = c.heures.length, duree = n > 1 ? c.heures[n - 1] - c.heures[0] : 0;
        if (duree < 24 || Math.abs(duree / 24 - Math.round(duree / 24)) > 1e-6) { return; }
        var ecart = Math.abs(serie[n - 1] - serie[0]), amplitude = Math.max.apply(null, serie) - Math.min.apply(null, serie);
        if (ecart < Math.max(g.saut, PART_CYCLE * amplitude)) { return; }
        constats.push({
            code: 'cycle', etat: 'info',
            texte: 'La fin ne rejoint pas le début (' + fr(serie[n - 1], g.dec) + ' contre ' + fr(serie[0], g.dec) + ' ' + g.unite
                + ' à la même heure du jour) : le lendemain serait différent. Un calcul plus long le confirmerait.'
        });
    }
    function conclure(titre, constats, repere) {
        var etat = constats.reduce(function (e, x) { return RANG[x.etat] < RANG[e] ? x.etat : e; }, 'ok');
        return { titre: titre, etat: etat, constats: constats, repere: repere };
    }
    function serieDe(c, series, id) {
        var brute = series[id];
        if (!brute || !c.heures.length || brute.length < c.heures.length) { return null; }
        var valeurs = brute.slice(0, c.heures.length).map(Number);
        return valeurs.every(isFinite) ? valeurs : null;
    }
    function extremes(serie, heures) {
        var bas = Math.min.apply(null, serie), haut = Math.max.apply(null, serie);
        return { min: bas, max: haut, hMin: heures[serie.indexOf(bas)], hMax: heures[serie.indexOf(haut)] };
    }

    // ---------- Pression d'un nœud ----------
    function pression(c, id) {
        var serie = serieDe(c, c.pressions, id), pt = c.points[id], r = reperePression(c, id);
        if (!serie || !pt) { return null; }
        var x = extremes(serie, c.heures), constats = [], titre = '', un = c.heures.length < 2;
        var fixe = fr(x.min, 1) === fr(x.max, 1);
        var moment = function (h) { return un || fixe ? '' : ' à ' + heure(h); };
        var periode = function (test) { return quand(periodes(serie, c.heures, test), c.heures); };
        if (c.douteux[id]) {
            return conclure('Valeurs non fiables', [{ code: 'altitude', etat: 'warn', texte: 'Ce nœud est à 0 m dans le modèle, très en dessous du reste du réseau : sa pression est fausse. Corrigez son altitude dans le fichier EPANET.' }], r);
        }
        if (x.min < NEGATIF_M) {
            var pompe = pt.role === 'aspiration' ? ((c.ouvrages || {}).pompes || []).filter(function (p) { return p.id === pt.ouvrage; })[0] : null;
            var marche = pt.role === 'aspiration' && (!pompe || un || pompe.plages.some(function (p) { return p[0] <= x.hMin && x.hMin <= p[1]; }));
            var cause = marche ? 'la pompe ' + pt.ouvrage + ' aspire plus que le réseau ne lui apporte, avec un risque de cavitation. À vérifier : la conduite, la vanne ou le niveau en amont.'
                : pt.role === 'refoulement' ? 'la pompe ' + pt.ouvrage + ' ne relève pas assez l\'eau. À vérifier : sa puissance ou sa courbe, et son alimentation.'
                    : pt.abonnes ? 'l\'eau n\'arriverait pas aux abonnés. À vérifier : l\'alimentation de ce secteur, les pertes de charge et l\'altitude du nœud.'
                        : 'de l\'air peut entrer dans la conduite. À vérifier : les pertes de charge en amont et l\'altitude du nœud.';
            titre = marche ? 'Alimentation de la pompe insuffisante' : pt.abonnes ? 'Abonnés non alimentés' : 'Pression négative';
            constats.push({ code: 'negative', etat: 'crit', texte: 'Pression négative ' + periode(function (v) { return v < NEGATIF_M; }) + ' (minimum ' + fr(x.min, 1) + ' m' + moment(x.hMin) + ') : ' + cause });
            if (x.min < c.vapeur) {
                constats.push({ code: 'vapeur', etat: 'crit', texte: 'Sous ' + fr(c.vapeur, 1) + ' m, ce fonctionnement est impossible en réalité : EPANET montre que le modèle demande plus que le réseau ne peut fournir.' });
            }
        } else if (pt.abonnes && x.min < c.min) {
            titre = 'Pression insuffisante';
            constats.push({ code: 'sous_seuil', etat: 'crit', texte: 'Sous ' + court(c.min) + ' m ' + periode(function (v) { return v < c.min; }) + ' (minimum ' + fr(x.min, 1) + ' m' + moment(x.hMin) + ').' });
        }
        if (pt.abonnes && x.max > c.max) {
            titre = titre || 'Pression trop élevée';
            constats.push({ code: 'sur_seuil', etat: 'warn', texte: 'Au-dessus de ' + court(c.max) + ' m ' + periode(function (v) { return v > c.max; }) + ' (maximum ' + fr(x.max, 1) + ' m' + moment(x.hMax) + ') : risque de fuites et de dégâts chez l\'abonné.' });
        }
        if (c.pn && x.max > c.pn.limite_m) {
            titre = titre || 'Pression nominale dépassée';
            constats.push({ code: 'pn', etat: 'crit', texte: 'Au-dessus de PN' + c.pn.bar + ' (' + fr(c.pn.limite_m) + ' m) ' + periode(function (v) { return v > c.pn.limite_m; }) + ' : vérifiez la classe des conduites à cet endroit.' });
        }
        if (!pt.abonnes && (x.min < c.min || x.max > c.max)) {
            constats.push({
                code: 'seuil_non_applicable', etat: 'info',
                texte: 'Seuil non applicable : ce point est ' + lieu(pt) + ', sans abonné. La plage de ' + court(c.min) + ' à ' + court(c.max)
                    + ' m protège les abonnés ; ici, le repère est une pression positive' + (c.pn ? ', et PN' + c.pn.bar + ' pour les conduites.' : '. La tenue des conduites n\'est pas vérifiée, faute de pression nominale.')
            });
        }
        regleSauts(c, serie, PRESSION, constats, pt.ouvrage);
        regleCycle(c, serie, PRESSION, constats);
        if (!titre) { titre = pt.abonnes ? 'Pression conforme' : pt.role === 'aspiration' ? 'Pression positive à l\'entrée de la pompe' : 'Pression positive'; }
        return conclure(titre, constats, r);
    }

    // ---------- Vitesse d'une conduite ----------
    function vitesse(c, id) {
        var serie = serieDe(c, c.vitesses, id), infos = c.conduites[id];
        if (!serie || !infos) { return null; }
        var x = extremes(serie, c.heures), constats = [], titre = 'Vitesse conforme', un = c.heures.length < 2;
        var r = { min: c.vmin, max: c.vmax, libelleSeuilMin: 'seuil d\'autocurage', libelleSeuilMax: 'seuil haut' };
        if (x.max < VITESSE_NULLE) {
            if (infos.ferme) {
                r.min = 0;
                return conclure('Conduite fermée', [{ code: 'seuil_non_applicable', etat: 'info', texte: 'Seuil non applicable : cette conduite est fermée dans le modèle, sa vitesse nulle est normale. Vérifiez seulement que cette fermeture est voulue.' }], r);
            }
            return conclure('Aucun écoulement', [{ code: 'nulle', etat: 'warn', texte: 'L\'eau ne circule pas ' + (un ? 'à l\'instant simulé' : 'de toute la période') + ', alors que la conduite est ouverte dans le modèle. À vérifier : bout de réseau sans abonné, vanne ou clapet qui l\'isole.' }], r);
        }
        if (x.max > c.vmax) {
            titre = 'Vitesse trop élevée';
            constats.push({ code: 'rapide', etat: 'crit', texte: 'Au-dessus de ' + court(c.vmax) + ' m/s ' + quand(periodes(serie, c.heures, function (v) { return v > c.vmax; }), c.heures) + ' (pointe ' + fr(x.max, 2) + ' m/s' + (un ? '' : ' à ' + heure(x.hMax)) + ') : pertes de charge et usure. À vérifier : le diamètre et le débit transporté.' });
        } else if (x.max < c.vmin) {
            titre = 'Eau trop lente';
            constats.push({ code: 'lente', etat: 'warn', texte: 'La pointe (' + fr(x.max, fr(x.max, 2) === fr(c.vmin, 2) ? 3 : 2) + ' m/s) reste sous le seuil d\'autocurage de ' + court(c.vmin) + ' m/s : dépôts et eau qui vieillit. Fréquent sur une petite desserte ; prévoyez des purges.' });
        }
        if (x.max > VITESSE_INHABITUELLE) {
            constats.push({ code: 'inhabituelle', etat: 'warn', texte: 'Plus de ' + VITESSE_INHABITUELLE + ' m/s est inhabituel dans un réseau d\'eau potable : vérifiez d\'abord le diamètre saisi dans le modèle.' });
        }
        regleSauts(c, serie, VITESSE, constats, '');
        regleCycle(c, serie, VITESSE, constats);
        return conclure(titre, constats, r);
    }

    // ---------- Enveloppes : tous les nœuds desservis, ou toutes les conduites ----------
    function maxDe(serie) { return Math.max.apply(null, serie); }
    function minDe(serie) { return Math.min.apply(null, serie); }
    function medianes(series, heures) {
        return heures.map(function (h, i) {
            var v = series.map(function (x) { return x[i]; }).sort(function (a, b) { return a - b; }), m = v.length >> 1;
            return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
        });
    }
    /* Moment où le plus d'éléments sont en défaut ensemble ; vide si leur nombre ne varie pas. */
    function plusMauvais(liste, heures, test) {
        var compte = heures.map(function (h, i) { return liste.filter(function (x) { return test(x.serie[i]); }).length; }), n = maxDe(compte);
        return minDe(compte) === n || liste.length < 2 ? '' : ' Le plus mauvais moment : ' + heure(heures[compte.indexOf(n)]) + ', avec ' + fr(n) + ' en même temps.';
    }
    function elements(c, ids, series) {
        return ids.map(function (id) {
            var serie = serieDe(c, series, id);
            return serie && { id: id, serie: serie, min: minDe(serie), max: maxDe(serie) };
        }).filter(Boolean);
    }
    /* Changements brusques et fin de journée, lus sur la médiane : ils concernent alors tout le réseau. */
    function reglesMediane(c, med, g, constats, nom) {
        var lus = [];
        regleSauts(c, med, g, lus, '');
        regleCycle(c, med, g, lus);
        lus.forEach(function (x) { constats.push({ code: x.code, etat: x.etat, texte: nom + ' : ' + x.texte.charAt(0).toLowerCase() + x.texte.slice(1) }); });
    }
    /* Étendue d'un défaut, et titre qui cite les deux quand le bas et le haut sont en défaut. */
    function etendue(n, total, mots) { return mots[n <= PART_CONSEIL * total ? 0 : n <= total / 2 ? 1 : 2]; }
    var OU = ['en quelques points', 'dans une partie du réseau', 'dans la plus grande partie du réseau'];
    var CONDUITES = ['dans quelques conduites', 'dans une partie des conduites', 'dans la plupart des conduites'];
    function part(n, total, nom) { return fr(n) + ' ' + nom + s(n) + ' sur ' + fr(total); }

    function enveloppePression(c) {
        var liste = elements(c, Object.keys(c.points).filter(function (id) { return c.points[id].abonnes && !c.douteux[id]; }), c.pressions);
        if (!liste.length || !isFinite(c.min) || !isFinite(c.max)) { return null; }
        var med = medianes(liste.map(function (x) { return x.serie; }), c.heures), constats = [], titre = '';
        var compter = function (n) { return c.distinct ? fr(n) + ' nœud' + s(n) + ' desservi' + s(n) + ' sur ' + fr(liste.length) : part(n, liste.length, 'nœud'); };
        var bas = liste.filter(function (x) { return x.min < c.min; }), hauts = liste.filter(function (x) { return x.max > c.max; });
        var negatifs = bas.filter(function (x) { return x.min < NEGATIF_M; });
        if (negatifs.length) {
            var pire = negatifs.reduce(function (a, x) { return x.min < a.min ? x : a; });
            constats.push({ code: 'negative', etat: 'crit', texte: 'Pression négative : ' + compter(negatifs.length) + ', jusqu\'à ' + fr(pire.min, 1) + ' m (' + pire.id + '). L\'eau n\'y arriverait pas.' });
        }
        if (bas.length) {
            var general = minDe(med) < c.min;
            titre = 'Pression insuffisante ' + etendue(bas.length, liste.length, OU);
            constats.push({
                code: 'sous_seuil', etat: 'crit',
                texte: 'Sous ' + court(c.min) + ' m : ' + compter(bas.length) + '.' + plusMauvais(bas, c.heures, function (v) { return v < c.min; })
                    + (general ? ' La médiane passe aussi sous le seuil : le manque est général. À vérifier : le niveau des réservoirs, les pompes et les conduites principales.'
                        : ' La médiane reste au-dessus du seuil : le manque n\'est pas général. À vérifier : l\'altitude des nœuds en défaut et les conduites qui y mènent.')
            });
        }
        if (hauts.length) {
            var partout = maxDe(med) > c.max;
            titre = (titre ? titre + ', trop élevée ' : 'Pression trop élevée ') + etendue(hauts.length, liste.length, OU);
            constats.push({
                code: 'sur_seuil', etat: 'warn',
                texte: 'Au-dessus de ' + court(c.max) + ' m : ' + compter(hauts.length) + '.' + plusMauvais(hauts, c.heures, function (v) { return v > c.max; })
                    + ' Risque de fuites et de dégâts chez l\'abonné.' + (partout ? ' La médiane dépasse aussi le seuil : l\'excès est général.' : '')
            });
        }
        reglesMediane(c, med, PRESSION, constats, 'Pression médiane');
        return conclure(titre || 'Tous les nœuds ' + (c.distinct ? 'desservis ' : '') + 'restent entre ' + court(c.min) + ' et ' + court(c.max) + ' m', constats, null);
    }

    function enveloppeVitesse(c) {
        var absolues = {};
        Object.keys(c.conduites).forEach(function (id) { if (c.vitesses[id]) { absolues[id] = c.vitesses[id].map(function (v) { return Math.abs(Number(v)); }); } });
        var toutes = elements(c, Object.keys(absolues), absolues);
        var liste = toutes.filter(function (x) { return !(c.conduites[x.id].ferme && x.max < VITESSE_NULLE); }), fermees = toutes.length - liste.length;
        if (!liste.length || !isFinite(c.vmin) || !isFinite(c.vmax)) { return null; }
        var constats = [], titre = '', rapides = liste.filter(function (x) { return x.max > c.vmax; }), lentes = liste.filter(function (x) { return x.max < c.vmin; });
        if (rapides.length) {
            var pire = rapides.reduce(function (a, x) { return x.max > a.max ? x : a; });
            titre = 'Vitesse trop élevée ' + etendue(rapides.length, liste.length, CONDUITES);
            constats.push({
                code: 'rapide', etat: 'crit',
                texte: 'Au-dessus de ' + court(c.vmax) + ' m/s : ' + part(rapides.length, liste.length, 'conduite') + ', jusqu\'à ' + fr(pire.max, 2) + ' m/s (' + pire.id + ').'
                    + plusMauvais(rapides, c.heures, function (v) { return v > c.vmax; }) + ' Pertes de charge fortes : à examiner en premier.'
            });
            var folles = rapides.filter(function (x) { return x.max > VITESSE_INHABITUELLE; }).length;
            if (folles) {
                constats.push({ code: 'inhabituelle', etat: 'warn', texte: fr(folles) + ' conduite' + s(folles) + ' au-delà de ' + VITESSE_INHABITUELLE + ' m/s, ce qui est inhabituel : vérifiez d\'abord le diamètre saisi dans le modèle.' });
            }
        }
        if (lentes.length) {
            var nulles = lentes.filter(function (x) { return x.max < VITESSE_NULLE; }).length;
            titre = (titre ? titre + ', trop faible ' : 'Vitesse trop faible ') + etendue(lentes.length, liste.length, CONDUITES);
            constats.push({
                code: 'lente', etat: 'warn',
                texte: 'Jamais ' + court(c.vmin) + ' m/s, le seuil d\'autocurage : ' + part(lentes.length, liste.length, 'conduite') + '. Dépôts et eau qui vieillit : prévoyez des purges.'
                    + (nulles ? ' Dans ' + fr(nulles) + ' d\'entre elles, ouverte' + s(nulles) + ' dans le modèle, l\'eau ne circule pas du tout.' : '')
            });
        }
        if (fermees) {
            constats.push({ code: 'seuil_non_applicable', etat: 'info', texte: 'Seuil non applicable à ' + fr(fermees) + ' conduite' + s(fermees) + ' fermée' + s(fermees) + ' dans le modèle : non comptée' + s(fermees) + ' ici.' });
        }
        reglesMediane(c, medianes(liste.map(function (x) { return x.serie; }), c.heures), VITESSE, constats, 'Vitesse médiane');
        return conclure(titre || 'Toutes les conduites atteignent l\'autocurage sans dépasser ' + court(c.vmax) + ' m/s', constats, null);
    }

    // ---------- Un même point dans plusieurs scénarios ----------
    /* scenarios : { nom: { heures, pressions_serie, vitesses_serie } }. L'état des pompes n'y est pas connu :
       la lecture s'en tient à ce que montrent les courbes. */
    function comparer(c, scenarios, id, grandeur) {
        var enPression = grandeur === 'pression', g = enPression ? PRESSION : VITESSE, pt = c.points[id];
        var lus = Object.keys(scenarios || {}).map(function (nom) {
            var b = scenarios[nom] || {}, k = Object.assign({}, c, { heures: (b.heures || []).map(Number), pressions: b.pressions_serie || {}, vitesses: b.vitesses_serie || {}, ouvrages: null, evenements: [] });
            var lecture = enPression ? pression(k, id) : vitesse(k, id), serie = serieDe(k, enPression ? k.pressions : k.vitesses, id);
            return lecture && { nom: nom, heures: k.heures, serie: serie, lecture: lecture };
        }).filter(Boolean);
        if (!lus.length) { return null; }
        var premier = lus[0].lecture;
        if (lus.length < 2 || (enPression && c.douteux[id])) { return premier; }
        var constats = [], tous = ' avec les ' + lus.length + ' profils de demande';
        lus.forEach(function (x) {
            var negative = x.lecture.constats.some(function (k) { return k.code === 'negative'; });
            x.titre = negative && !pt.abonnes ? 'Pression négative' : x.lecture.titre;
            x.defaut = x.lecture.etat === 'crit' || x.lecture.etat === 'warn';
        });
        var mauvais = lus.filter(function (x) { return x.defaut; });
        mauvais.forEach(function (x) {
            // La valeur citée est celle du premier défaut : le minimum, ou le maximum pour un excès ; la pointe pour une vitesse.
            var e = extremes(x.serie, x.heures), defaut = x.lecture.constats.filter(function (k) { return k.etat === x.lecture.etat; })[0].code;
            var haut = !enPression || defaut === 'sur_seuil' || defaut === 'pn', v = haut ? e.max : e.min, h = haut ? e.hMax : e.hMin;
            constats.push({
                code: 'scenario', etat: x.lecture.etat,
                texte: x.nom + ' : ' + x.titre.charAt(0).toLowerCase() + x.titre.slice(1) + ', ' + (enPression ? (haut ? 'maximum ' : 'minimum ') : 'pointe ') + fr(v, g.dec) + ' ' + g.unite
                    + (x.heures.length < 2 || fr(e.min, g.dec) === fr(e.max, g.dec) ? '' : ' à ' + heure(h)) + '.'
            });
        });
        // Écart entre les courbes, si les scénarios partagent les mêmes heures.
        var n = lus[0].serie.length, invisible = 0.5 * Math.pow(10, -g.dec);
        if (lus.every(function (x) { return x.serie.length === n; })) {
            var plus = { ecart: -1 };
            lus[0].heures.forEach(function (h, i) {
                var tri = lus.slice().sort(function (a, b) { return a.serie[i] - b.serie[i]; }), a = tri[0], b = tri[tri.length - 1];
                if (b.serie[i] - a.serie[i] > plus.ecart) { plus = { ecart: b.serie[i] - a.serie[i], h: h, bas: a, haut: b, i: i }; }
            });
            if (plus.ecart < invisible) {
                constats.push({ code: 'confondues', etat: 'info', texte: 'Les courbes se confondent : à cet endroit, changer de profil de demande ne change rien.' });
            } else {
                constats.push({
                    code: 'ecart', etat: 'info',
                    texte: 'Plus grand écart entre profils : ' + fr(plus.ecart, g.dec) + ' ' + g.unite + (n > 1 ? ' à ' + heure(plus.h) : '')
                        + ' (' + plus.haut.nom + ' ' + fr(plus.haut.serie[plus.i], g.dec) + ', ' + plus.bas.nom + ' ' + fr(plus.bas.serie[plus.i], g.dec) + ').'
                });
                var caches = [], vus = {};
                lus.forEach(function (x, k) {
                    if (vus[x.nom]) { return; }
                    var groupe = lus.slice(k).filter(function (y) { return !vus[y.nom] && y.serie.every(function (v, i) { return Math.abs(v - x.serie[i]) < invisible; }); });
                    groupe.forEach(function (y) { vus[y.nom] = true; });
                    if (groupe.length > 1) { caches.push(enumerer(groupe.map(function (y) { return y.nom; }))); }
                });
                caches.forEach(function (noms) { constats.push({ code: 'confondues', etat: 'info', texte: noms + ' donnent la même courbe : une seule est visible.' }); });
            }
        }
        var regle = null;
        lus.forEach(function (x) { regle = regle || x.lecture.constats.filter(function (k) { return k.code === 'seuil_non_applicable'; })[0]; });
        if (regle) { constats.push(regle); }
        var identiques = lus.every(function (x) { return x.titre === lus[0].titre; });
        return conclure(identiques ? lus[0].titre + tous : mauvais.length ? 'Défaut ' + (mauvais.length === lus.length ? tous.slice(1) : 'avec ' + enumerer(mauvais.map(function (x) { return x.nom; }))) : 'Aucun défaut' + tous,
            constats, premier.repere);
    }

    // ---------- Anomalies de l'ensemble du réseau ----------
    function reseau(c) {
        var messages = [], n = { abonnes: 0, abonnesHors: 0, bas: 0, sans: 0, negatifs: 0, negAbonnes: 0, negPompes: 0 }, roles = {}, pire = null;
        Object.keys(c.points).forEach(function (id) {
            var serie = serieDe(c, c.pressions, id), pt = c.points[id];
            if (!serie || !pt.connu || c.douteux[id]) { return; }
            var bas = Math.min.apply(null, serie), hors = bas < c.min || Math.max.apply(null, serie) > c.max;
            if (pt.abonnes) { n.abonnes += 1; n.abonnesHors += hors ? 1 : 0; n.bas += bas < c.min ? 1 : 0; }
            else if (hors) { n.sans += 1; roles[pt.role] = (roles[pt.role] || 0) + 1; }
            if (bas < NEGATIF_M) {
                n.negatifs += 1; n.negAbonnes += pt.abonnes ? 1 : 0; n.negPompes += pt.role === 'aspiration' ? 1 : 0;
                if (!pire || bas < pire.min) { pire = { id: id, min: bas }; }
            }
        });
        if (n.negatifs) {
            var dont = [];
            if (n.negPompes === n.negatifs && n.negatifs > 1) { dont.push('tous à l\'entrée d\'une pompe'); n.negPompes = 0; }
            if (n.negAbonnes) { dont.push(fr(n.negAbonnes) + ' chez les abonnés'); }
            if (n.negPompes) { dont.push(fr(n.negPompes) + ' à l\'entrée d\'une pompe'); }
            messages.push({ code: 'negatives', etat: 'crit', titre: 'Pressions négatives.', texte: fr(n.negatifs) + ' point' + s(n.negatifs) + (dont.length ? ', ' + (dont[0].indexOf('tous') ? 'dont ' : '') + enumerer(dont) : '') + ', jusqu\'à ' + fr(pire.min, 1) + ' m (' + pire.id + ') : le modèle y demande plus d\'eau que le réseau ne peut en fournir.' });
        }
        if (n.bas && n.bas >= PART_CONSEIL * n.abonnes) {
            messages.push({ code: 'service_min', etat: 'warn', titre: 'Pression faible chez les abonnés.', texte: fr(n.bas) + ' nœuds desservis sur ' + fr(n.abonnes) + ' passent sous ' + court(c.min) + ' m. Si ce seuil est plus exigeant que nécessaire pour vos bâtiments, modifiez la pression minimale dans les paramètres ; sinon, le réseau manque de pression.' });
        }
        if (n.sans) {
            var pluriels = { aspiration: 'entrée', refoulement: 'sortie', amont_vanne: 'amont', aval_vanne: 'aval', passage: 'nœud' };
            var suites = { aspiration: ' de pompe', refoulement: ' de pompe', amont_vanne: ' de vanne', aval_vanne: ' de vanne', passage: ' de passage' };
            var detail = Object.keys(pluriels).filter(function (k) { return roles[k]; }).map(function (k) { return fr(roles[k]) + ' ' + pluriels[k] + s(roles[k]) + suites[k]; });
            messages.push({ code: 'seuil_non_applicable', etat: 'info', titre: 'Seuils de pression non applicables.', texte: fr(n.sans) + ' point' + s(n.sans) + ' hors de la plage ' + court(c.min) + ' à ' + court(c.max) + ' m ne desser' + (n.sans > 1 ? 'vent' : 't') + ' aucun abonné (' + enumerer(detail) + ') : ' + (n.sans > 1 ? 'ils ne sont pas comptés' : 'il n\'est pas compté') + ' hors plage. Leur repère est une pression positive' + (c.pn ? ', et PN' + c.pn.bar : '') + '. Chez les abonnés, ' + fr(n.abonnesHors) + ' nœud' + s(n.abonnesHors) + ' sur ' + fr(n.abonnes) + ' en sort' + (n.abonnesHors > 1 ? 'ent' : '') + '.' });
        }
        var folles = [], fermees = 0;
        Object.keys(c.conduites).forEach(function (id) {
            var serie = serieDe(c, c.vitesses, id);
            if (!serie) { return; }
            var pointe = Math.max.apply(null, serie);
            if (pointe > VITESSE_INHABITUELLE) { folles.push({ id: id, v: pointe }); }
            if (pointe < VITESSE_NULLE && c.conduites[id].ferme) { fermees += 1; }
        });
        if (folles.length) {
            folles.sort(function (a, b) { return b.v - a.v; });
            messages.push({ code: 'vitesse_inhabituelle', etat: 'warn', titre: 'Vitesses inhabituelles.', texte: fr(folles.length) + ' conduite' + s(folles.length) + ' dépasse' + nt(folles.length) + ' ' + VITESSE_INHABITUELLE + ' m/s, jusqu\'à ' + fr(folles[0].v, 1) + ' m/s (' + folles[0].id + ') : vérifiez d\'abord le diamètre dans le modèle.' });
        }
        if (fermees) {
            messages.push({ code: 'fermees', etat: 'info', titre: 'Conduites fermées.', texte: fr(fermees) + ' conduite' + s(fermees) + ' ' + (fermees > 1 ? 'sont fermées' : 'est fermée') + ' dans le modèle : le seuil d\'autocurage ne s\'y applique pas, ' + (fermees > 1 ? 'elles ne sont pas comptées' : 'elle n\'est pas comptée') + ' comme trop lente' + s(fermees) + '.' });
        }
        var demande = ((c.ouvrages || {}).demande_ls || []).map(Number);
        if (demande.length > 2) {
            var dMax = Math.max.apply(null, demande), dMin = Math.min.apply(null, demande);
            if (dMax > 0 && dMax - dMin <= 0.001 * dMax) {
                messages.push({ code: 'demande_constante', etat: 'warn', titre: 'Consommation constante.', texte: 'La demande ne varie pas de la période : ni pointe ni creux de nuit. Les pressions minimales et maximales réelles seront plus marquées ; ajoutez un profil horaire de demande.' });
            }
        }
        return messages;
    }

    /* Bloc affiché sous un graphe ; titre seul quand tout est normal. */
    var ICONES = { crit: 'fa-circle-exclamation', warn: 'fa-triangle-exclamation', ok: 'fa-circle-check', info: 'fa-circle-info' };
    function html(lecture) {
        if (!lecture) { return ''; }
        return '<p class="hp-lecture__titre"><i class="fas ' + ICONES[lecture.etat] + '" aria-hidden="true"></i><span>' + echapper(lecture.titre) + '</span></p>'
            + (lecture.constats.length ? '<ul>' + lecture.constats.map(function (x) { return '<li data-etat="' + x.etat + '">' + echapper(x.texte) + '</li>'; }).join('') + '</ul>' : '');
    }
    function afficher(zone, lecture) {
        zone.innerHTML = html(lecture);
        zone.dataset.etat = lecture ? lecture.etat : '';
        zone.hidden = !lecture;
    }
    function trier(messages) { return messages.slice().sort(function (a, b) { return RANG[a.etat] - RANG[b.etat]; }); }

    window.HPLecture = { preparer: preparer, juger: juger, durees: durees, legendes: legendes, pression: pression, vitesse: vitesse, enveloppePression: enveloppePression, enveloppeVitesse: enveloppeVitesse, comparer: comparer, reseau: reseau, role: role, afficher: afficher, trier: trier, heure: heure, sauts: sauts, periodes: periodes };
}());
