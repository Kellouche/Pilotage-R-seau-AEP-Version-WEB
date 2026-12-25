/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Trajet de l'eau entre une source et un nœud, à une heure donnée (window.HPTrajet). Charges, vitesses et
 *         état des pompes sont ceux qu'EPANET a calculés : aucune grandeur hydraulique n'est recalculée. Le sens de
 *         l'eau est celui des charges décroissantes ; le trajet retenu est le plus rapide d'après les vitesses.
 *         Même règle que core/trajet_eau.py (figure de publication) ; décision : ADR 0018.
 */
(function () {
    'use strict';

    var EGAL_M = 0.01;            // en dessous, deux charges sont tenues pour égales : eau presque immobile
    var LENTE = 1e-4;             // m/s : vitesse plancher, pour ne passer par une eau immobile qu'en dernier recours
    var PARENTE = 0.5;            // part de conduites communes au-delà de laquelle deux trajets n'en font qu'un

    /* lecture : contexte de hp-lecture.js, seul à dire qui est desservi et quelle altitude est douteuse. */
    function preparer(reseau, resultats, lecture) {
        reseau = reseau || {}; resultats = resultats || {};
        var sim = resultats.simulation || {};
        var m = { lecture: lecture, heures: (sim.time_hours || []).map(Number), pressions: sim.node_pressure_ts || {}, vitesses: sim.link_velocity_ts || {}, noeuds: {}, liens: {}, voisins: {}, plages: {} };
        (reseau.nodes || []).forEach(function (n) {
            var cote = Number(n.type === 'reservoir' ? n.head : n.elevation);
            m.noeuds[n.id] = {
                id: n.id, type: n.type, x: n.x, y: n.y, cote: cote, douteux: Boolean(lecture.douteux[n.id]),
                desservi: n.type === 'junction' && Boolean((lecture.points[n.id] || {}).abonnes)
            };
            m.voisins[n.id] = [];
        });
        (reseau.links || []).forEach(function (l) {
            if (!m.noeuds[l.from] || !m.noeuds[l.to]) { return; }
            m.liens[l.id] = l;
            m.voisins[l.from].push([l.id, l.to]);
            m.voisins[l.to].push([l.id, l.from]);
        });
        ((resultats.ouvrages || {}).pompes || []).forEach(function (p) { m.plages[p.id] = p.plages || []; });
        return m;
    }

    /* Charge = cote + pression EPANET ; NaN si le calcul ne donne pas la pression du nœud. */
    function charge(m, id, i) { return m.noeuds[id].cote + Number((m.pressions[id] || [])[i]); }
    function vitesse(m, id, i) { return Math.abs(Number((m.vitesses[id] || [])[i]) || 0); }
    function source(n) { return n.type === 'reservoir' || n.type === 'tank'; }

    /* L'eau traverse-t-elle cet ouvrage ? Le diamètre d'une vanne est souvent fictif dans les modèles (1 000 pouces sur
       ky9) et celui d'une pompe n'existe pas : leur vitesse ne dit rien. On lit celle de la conduite unique qui
       prolonge l'ouvrage, d'un côté ou de l'autre. */
    function traverse(m, lien, i) {
        var serie = [lien.from, lien.to].map(function (bout) {
            var autres = m.voisins[bout].filter(function (v) { return v[0] !== lien.id; });
            return autres.length === 1 && m.liens[autres[0][0]].type === 'pipe' ? autres[0][0] : null;
        }).filter(Boolean)[0];
        return vitesse(m, serie || lien.id, i) >= LENTE;
    }

    /* Durée de passage de « amont » vers « aval » par ce lien, en secondes ; Infinity si l'eau n'y va pas. */
    function duree(m, lien, amont, aval, i) {
        var h = m.heures[i], chute = charge(m, amont, i) - charge(m, aval, i), v = vitesse(m, lien.id, i);
        if (!isFinite(chute)) { return Infinity; }
        if (lien.type === 'pump') {
            // Marche relevée par EPANET ; à défaut (un seul instant, calcul plus ancien), l'eau passe et sa charge monte.
            var plages = m.heures.length > 1 ? m.plages[lien.id] : null, fin = m.heures[m.heures.length - 1];
            var marche = plages ? plages.some(function (p) { return p[0] <= h && (h < p[1] || p[1] === fin); }) : chute < 0 && traverse(m, lien, i);
            return lien.from === amont && marche ? 0 : Infinity;
        }
        if (lien.type === 'valve') { return lien.from === amont && traverse(m, lien, i) ? 0 : Infinity; }
        if (chute < -EGAL_M || (v < LENTE && (lien.ferme || Math.abs(chute) > EGAL_M))) { return Infinity; }
        // Presque sans perte, le signe de la chute n'est plus sûr : passage permis, mais jamais préféré.
        return (Number(lien.length) || 0) / Math.max(v, LENTE) * (chute < 0 ? 10 : 1);
    }

    /* Plus courtes durées en remontant l'eau depuis le nœud d'arrivée (Dijkstra, tas binaire). */
    function remonter(m, cible, i) {
        var t = {}, suite = {}, fait = {}, tas = [[0, cible]];
        t[cible] = 0;
        var ajouter = function (e) {
            var k = tas.push(e) - 1;
            while (k) { var p = (k - 1) >> 1; if (tas[p][0] <= e[0]) { break; } tas[k] = tas[p]; k = p; }
            tas[k] = e;
        };
        var retirer = function () {
            var tete = tas[0], e = tas.pop(), n = tas.length, k = 0;
            if (n) {
                for (;;) {
                    var f = 2 * k + 1;
                    if (f >= n) { break; }
                    if (f + 1 < n && tas[f + 1][0] < tas[f][0]) { f += 1; }
                    if (tas[f][0] >= e[0]) { break; }
                    tas[k] = tas[f]; k = f;
                }
                tas[k] = e;
            }
            return tete;
        };
        while (tas.length) {
            var tete = retirer(), n = tete[1];
            if (fait[n]) { continue; }
            fait[n] = true;
            m.voisins[n].forEach(function (v) {
                if (fait[v[1]]) { return; }
                var d = t[n] + duree(m, m.liens[v[0]], v[1], n, i);
                if (d < (t[v[1]] === undefined ? Infinity : t[v[1]])) { t[v[1]] = d; suite[v[1]] = [v[0], n]; ajouter([d, v[1]]); }
            });
        }
        return { t: t, suite: suite };
    }

    /* Réservoirs et bâches dont l'eau parvient au nœud à cette heure, le plus rapide d'abord. */
    function sources(m, cible, i) {
        var r = remonter(m, cible, i);
        return Object.keys(r.t).filter(function (id) { return id !== cible && source(m.noeuds[id]); })
            .map(function (id) { return { id: id, type: m.noeuds[id].type, h: r.t[id] / 3600 }; })
            .sort(function (a, b) { return a.h - b.h; });
    }

    /* Le terrain n'est connu qu'aux jonctions : une bâche EPANET n'a que son niveau d'eau, un réservoir la cote de son radier.
       Trajet { source, cible, points, bilan } ; sans source imposée, la plus rapide. null si l'eau n'y parvient pas. */
    function trajet(m, depart, cible, i) {
        if (!m.noeuds[cible]) { return null; }
        var r = remonter(m, cible, i);
        if (!depart) {
            depart = Object.keys(r.t).filter(function (id) { return id !== cible && source(m.noeuds[id]); })
                .sort(function (a, b) { return r.t[a] - r.t[b]; })[0];
        }
        if (!depart || depart === cible || r.t[depart] === undefined) { return null; }
        var x = 0, points = [], bilan = { depart: charge(m, depart, i), pompes: 0, conduites: 0, vannes: 0 }, id = depart, lien = null;
        for (;;) {
            var n = m.noeuds[id], ch = charge(m, id, i), avant = points[points.length - 1], p = { id: id, type: n.type, desservi: n.desservi, douteux: n.douteux, cote: n.cote, terrain: n.type === 'junction' ? n.cote : null, charge: ch, pression: ch - n.cote, lien: null };
            if (lien) {
                var L = lien.type === 'pump' || lien.type === 'valve' ? 0 : Number(lien.length) || 0, perte = avant.charge - ch;
                x += L;
                p.lien = { id: lien.id, type: lien.type, longueur: L, diametre: Number(lien.diameter) || NaN, vitesse: vitesse(m, lien.id, i), perte: perte, unitaire: L ? perte / L * 1000 : NaN };
                if (lien.type === 'pump') { bilan.pompes -= perte; } else if (lien.type === 'valve') { bilan.vannes += perte; } else { bilan.conduites += perte; }
            }
            p.x = x;
            points.push(p);
            if (id === cible) { break; }
            lien = m.liens[r.suite[id][0]];
            id = r.suite[id][1];
        }
        bilan.altitude = m.noeuds[cible].cote;
        bilan.pression = points[points.length - 1].pression;
        return { source: depart, cible: cible, i: i, points: points, longueur: x, h: r.t[depart] / 3600, bilan: bilan };
    }

    /* Nœuds desservis, du plus bas au plus haut, chacun à sa plus mauvaise heure ; altitude douteuse écartée. */
    function classer(m) {
        return Object.keys(m.noeuds).filter(function (id) { return m.noeuds[id].desservi && !m.noeuds[id].douteux && (m.pressions[id] || []).length; }).map(function (id) {
            var serie = m.pressions[id].map(Number), min = Math.min.apply(null, serie);
            return { id: id, min: min, i: serie.indexOf(min) };
        }).sort(function (a, b) { return a.min - b.min; });
    }

    /* Points d'arrivée les plus défavorables : pression la plus basse des nœuds desservis, à leur plus mauvaise heure.
       Deux nœuds alimentés par presque le même trajet ne comptent qu'une fois ; les voisins sont cités. « depuis » : seulement les chemins critiques de
       cette source, c'est-à-dire ceux dont l'arrivée est sous la pression minimale. */
    function defavorables(m, combien, depuis) {
        var liste = classer(m), retenus = [];
        m.arrivees = m.arrivees || {};   // trajets déjà cherchés : la liste est relue une fois par source
        for (var k = 0; k < liste.length && k < 400; k++) {
            var e = liste[k];
            if (depuis && window.HPLecture.juger(m.lecture, e.id, e.min, e.min) !== 'crit') { return retenus; }
            if (m.arrivees[e.id] === undefined) {
                var t = trajet(m, null, e.id, e.i);
                m.arrivees[e.id] = t && { source: t.source, ids: t.points.filter(function (p) { return p.lien; }).map(function (p) { return p.lien.id; }) };
            }
            var tr = m.arrivees[e.id];
            if (!tr || (depuis && tr.source !== depuis)) { continue; }
            var ids = tr.ids;
            var parent = retenus.filter(function (r) {
                var communs = ids.filter(function (id) { return r.ids[id]; }).length;
                return communs >= PARENTE * Math.min(ids.length, r.n);
            })[0];
            if (parent) { parent.voisins.push(e.id); continue; }
            if (retenus.length === combien) { break; }
            var ens = {};
            ids.forEach(function (id) { ens[id] = true; });
            retenus.push({ id: e.id, min: e.min, i: e.i, source: tr.source, ids: ens, n: ids.length, voisins: [] });
        }
        retenus.partiel = liste.length > 400 && retenus.length < combien;   // recherche bornée : le dire plutôt que conclure « aucun »
        return retenus;
    }

    window.HPTrajet = { preparer: preparer, charge: charge, sources: sources, trajet: trajet, defavorables: defavorables };
}());
