/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-23
 * Objet : Données dérivées de la page de résultats (window.HPResultatsDonnees), séparées de
 *         hp-resultats.js (rendu) pour rester sous 600 lignes : lectures des résultats réels
 *         (pressions, vitesses, chemins, actions), aucune valeur inventée. Consommé par
 *         hp-resultats.js, chargé avant lui.
 */
(function () {
    'use strict';

    var NB_PERTES = 8;   // conduites montrées dans « Où l'eau perd sa charge », jamais la liste complète

    // ---------- Données dérivées (aucune valeur inventée) ----------
    function deriver(r, reseau, A, HORIZONS) {
        var num = A.nombre;
        var sim = r.simulation || {}, p = r.params_used || {}, dr = r.desktop_result || {}, di = r.decision_intelligence || {};
        var d = { r: r, sim: sim, p: p, dr: dr, di: di, summary: r.summary || {} };
        d.unites = (reseau || {}).unites_modele || sim.unites_modele || '';
        d.unitesUs = !!((reseau || {}).unites_us || sim.unites_us);
        d.unitesConverties = !!sim.unites_converties;
        // Seuils du projet uniquement (params_used) : aucune valeur par défaut inventée.
        d.s = { min: num(p.seuil, NaN), max: num(p.seuil_max, NaN), vmin: num(p.seuil_vitesse_min, NaN), vmax: num(p.seuil_vitesse_max, NaN) };
        d.heures = (sim.time_hours || []).map(Number);
        d.totalH = d.heures.length ? d.heures[d.heures.length - 1] - d.heures[0] : 0;
        var s = d.s, heures = d.heures;

        var jonctions = {};
        (reseau.nodes || []).forEach(function (n) { if (n.type === 'junction') { jonctions[String(n.id)] = true; } });
        var avecTypes = Object.keys(jonctions).length > 0;
        var statsP = sim.node_pressure_stats || {}, seriesP = sim.node_pressure_ts || {};
        d.seriesP = seriesP;
        // Chaque nœud est jugé au repère qui s'y applique (hp-lecture.js) : la plage du projet chez les abonnés
        // seulement, comme l'agent Pression ; ailleurs, une pression positive et la pression nominale.
        var L = window.HPLecture, lecture = d.lecture = L ? L.preparer(reseau, r) : null;
        d.noeuds = Object.keys(statsP).filter(function (id) { return (!avecTypes || jonctions[id]) && Array.isArray(seriesP[id]); }).map(function (id) {
            var min = num(statsP[id].min, NaN), max = num(statsP[id].max, NaN), t = lecture ? L.durees(lecture, id) : { sous: NaN, dessus: NaN };
            return {
                id: id, min: min, max: max, sous: t.sous, dessus: t.dessus, h: t.sous + t.dessus,
                etat: lecture ? L.juger(lecture, id, min, max) : 'ok', abonne: !lecture || !L.role(lecture, id)
            };
        }).filter(function (n) { return isFinite(n.min) && isFinite(n.max); });
        // Classement sur la valeur min/max : la durée peut être non mesurable (un seul instant).
        d.horsP = d.noeuds.filter(function (n) { return n.etat !== 'ok'; }).sort(function (a, b) {
            var ha = isFinite(a.h) ? a.h : -1, hb = isFinite(b.h) ? b.h : -1;
            return hb - ha || a.min - b.min;
        });
        // Compteurs de service : les abonnés, altitudes douteuses à part ; « autres » : points sans abonné en défaut.
        d.abonnes = d.noeuds.filter(function (n) { return n.abonne && n.etat !== 'douteux'; });
        d.distinct = d.noeuds.some(function (n) { return !n.abonne; });
        d.nomsP = d.distinct ? 'nœuds desservis' : 'jonctions';
        d.horsA = d.abonnes.filter(function (n) { return n.etat !== 'ok'; });
        d.autresP = d.horsP.filter(function (n) { return !n.abonne && n.etat !== 'douteux'; });
        d.sousA = d.abonnes.filter(function (n) { return n.min < s.min; }).length;
        d.sousToujours = d.abonnes.filter(function (n) { return n.max < s.min; }).length;
        d.surP = d.abonnes.filter(function (n) { return n.max > s.max; }).length;
        var parMin = function (a, b) { return a.min - b.min; };
        d.pireA = d.abonnes.slice().sort(parMin)[0] || null;
        // Le plus défavorable : le plus bas des abonnés et des points où la pression est négative.
        d.pire = d.abonnes.concat(d.autresP.filter(function (n) { return n.etat === 'crit'; })).sort(parMin)[0] || null;
        if (d.pire) { var sp = seriesP[d.pire.id]; d.heurePire = heures[sp.indexOf(Math.min.apply(null, sp))]; }
        d.maxP = d.abonnes.length ? Math.max.apply(null, d.abonnes.map(function (n) { return n.max; })) : NaN;

        var statsV = sim.link_velocity_stats || {}, seriesV = sim.link_velocity_ts || {};
        d.seriesV = seriesV;
        d.classesV = A.classesVitesse ? A.classesVitesse({ min: s.vmin, max: s.vmax }) : [];
        var infoL = {};
        (reseau.links || []).forEach(function (l) { infoL[String(l.id)] = l; });
        d.liens = Object.keys(statsV).filter(function (id) {
            var type = (infoL[id] || {}).type;
            return Array.isArray(seriesV[id]) && type !== 'pump' && type !== 'valve';
        }).map(function (id) {
            var pointe = num(statsV[id].max, NaN);
            var classe = d.classesV.length ? A.classeVitesse(pointe, d.classesV) : null;
            var infos = infoL[id] || {};
            return {
                id: id, max: pointe, moy: num(statsV[id].avg, NaN),
                sous: A.dureeHors(seriesV[id], heures, function (v) { return v < s.vmin; }),
                dessus: A.dureeHors(seriesV[id], heures, function (v) { return v > s.vmax; }),
                h: A.dureeHors(seriesV[id], heures, function (v) { return v > s.vmax; }),
                ferme: !!infos.ferme && pointe < 0.001,
                classe: classe ? classe.cle : '', libelle: classe ? classe.libelle : '', couleur: classe ? classe.couleur : '',
                longueur: num(infos.length, NaN), diametre: num(infos.diameter, NaN)
            };
        }).filter(function (l) { return isFinite(l.max); });
        d.surV = d.liens.filter(function (l) { return l.max > s.vmax; }).sort(function (a, b) { return b.h - a.h || b.max - a.max; });
        // Une conduite fermée dans le modèle n'est pas « trop lente ».
        d.sousV = d.liens.filter(function (l) { return l.max < s.vmin && !l.ferme; }).sort(function (a, b) { return a.max - b.max; });
        // Vitesse de pointe : une conduite est hors plage si sa pointe sort des seuils.
        d.horsV = d.surV.concat(d.sousV);
        d.rapide = d.liens.slice().sort(function (a, b) { return b.max - a.max; })[0] || null;
        d.repartitionV = d.classesV.map(function (cl) {
            var elements = d.liens.filter(function (l) { return l.classe === cl.cle; });
            return {
                libelle: cl.libelle, couleur: cl.couleur, n: elements.length,
                valeur: elements.reduce(function (t, l) { return t + (isFinite(l.longueur) ? l.longueur : 0); }, 0) / 1000
            };
        });
        d.totalKm = d.repartitionV.reduce(function (t, r) { return t + r.valeur; }, 0);

        d.chemins = dr.critical_paths_analysis || sim.critical_paths_analysis || {};
        d.goulots = {}; d.ordreG = [];
        Object.keys(d.chemins).forEach(function (cible) {
            var c = d.chemins[cible] || {}, cle = c.bottleneck_pipe || '—';
            if (!d.goulots[cle]) { d.goulots[cle] = { id: cle, raison: String(c.bottleneck_reason || ''), cibles: [], pire: cible, seg: null }; d.ordreG.push(cle); }
            var g = d.goulots[cle];
            g.cibles.push(cible);
            if (num(c.total_head_loss_m, 0) > num(d.chemins[g.pire].total_head_loss_m, 0)) { g.pire = cible; }
            (c.segments || []).forEach(function (sg) { if (sg.pipe_id === cle) { g.seg = sg; } });
        });
        d.ordreG.sort(function (a, b) { return d.goulots[b].cibles.length - d.goulots[a].cibles.length; });
        d.cheminMax = Object.keys(d.chemins).sort(function (a, b) { return num(d.chemins[b].total_head_loss_m, 0) - num(d.chemins[a].total_head_loss_m, 0); })[0];

        /* Conduites qui perdent le plus de charge : perte la plus forte relevée sur la conduite et nombre
           de chemins analysés qui la traversent. */
        var parConduite = {};
        Object.keys(d.chemins).forEach(function (cible) {
            var vues = {};
            ((d.chemins[cible] || {}).segments || []).forEach(function (sg) {
                var perte = num(sg.head_loss_m, NaN);
                if (!sg.pipe_id || !isFinite(perte)) { return; }
                var p = parConduite[sg.pipe_id] || (parConduite[sg.pipe_id] = { id: String(sg.pipe_id), perte: 0, chemins: 0, goulot: !!d.goulots[sg.pipe_id] });
                p.perte = Math.max(p.perte, perte);
                if (!vues[sg.pipe_id]) { vues[sg.pipe_id] = true; p.chemins += 1; }
            });
        });
        d.pertesConduites = Object.keys(parConduite).map(function (k) { return parConduite[k]; })
            .filter(function (p) { return p.perte > 0; })
            .sort(function (a, b) { return b.perte - a.perte || b.chemins - a.chemins; })
            .slice(0, NB_PERTES);
        // Part de la première conduite dans la perte du chemin le plus défavorable.
        d.pertePrincipale = null;
        var pire = d.chemins[d.cheminMax] || {}, totalPire = num(pire.total_head_loss_m, 0);
        (pire.segments || []).forEach(function (sg) {
            var perte = num(sg.head_loss_m, 0);
            if (perte > 0 && totalPire > 0 && (!d.pertePrincipale || perte > d.pertePrincipale.perte)) {
                d.pertePrincipale = { id: String(sg.pipe_id), perte: perte, total: totalPire, part: perte / totalPire };
            }
        });

        // Actions : regroupées quand seul l'élément visé change ; thème déduit du texte de l'agent.
        d.actions = []; d.parHorizon = {}; d.nbPropositions = 0;
        var connus = {};
        [].concat((reseau || {}).nodes || [], (reseau || {}).links || []).forEach(function (e) { connus['#' + e.id] = true; });
        d.gabarit = function (texte) { return gabarit(texte, connus); };
        HORIZONS.forEach(function (h) {
            var groupes = [], index = {};
            var liste = (di.actions_by_horizon || {})[h[0]] || [];
            d.nbPropositions += liste.length;
            liste.forEach(function (a) {
                var texte = String((a && a.action) || a || '').trim();
                if (!texte) { return; }
                var lu = d.gabarit(texte), modele = lu.modele, agent = (a && a.agent_source) || '';
                var cle = modele + '|' + agent;
                if (!index[cle]) { index[cle] = { modele: modele, elements: [], textes: [], agent: agent, theme: themeAction(texte, agent) }; groupes.push(index[cle]); }
                index[cle].textes.push(texte);
                lu.elements.forEach(function (e) { if (index[cle].elements.indexOf(e) < 0) { index[cle].elements.push(e); } });
            });
            groupes.forEach(function (g, i) {
                g.code = h[1] + (i + 1);
                g.libelle = h[2] + ' ' + (i + 1);
                g.horizon = h[1];
                var semblables = g.textes.length - 1, places = (g.modele.match(/\{\}/g) || []).length;
                g.texte = !semblables ? g.textes[0] : places === 1 ? g.modele.replace('{}', function () { return g.elements.join(', '); })
                    : g.textes[0] + ' — et ' + semblables + (semblables > 1 ? ' cas semblables.' : ' cas semblable.');
                d.actions.push(g);
            });
            d.parHorizon[h[1]] = groupes;
        });
        d.priorites = d.parHorizon.I.slice(0, 3);
        return d;
    }
    /* Phrase d'un agent : ses éléments du modèle, quelle que soit leur écriture (J-592, GD1097, 3_512), et le
       modèle de phrase où chacun est remplacé par {}. Un simple nombre ou un mot n'est retenu qu'à la place
       d'un identifiant (« sur 12: »). */
    function gabarit(texte, connus) {
        var elements = [], modele = texte.replace(/[^\s:,;→()«»]+/g, function (mot, debut) {
            var id = mot.replace(/\.$/, '');
            if (!connus['#' + id]) { return mot; }
            var franc = /\d/.test(id) && /[^\d.]/.test(id);
            var place = /(?:^|→|\bsur |\bcouloir (?:de )?)$/i.test(texte.slice(0, debut)) && /^(?::|→)/.test(texte.slice(debut + id.length));
            if (!franc && !place) { return mot; }
            if (elements.indexOf(id) < 0) { elements.push(id); }
            return '{}' + mot.slice(id.length);
        });
        return { modele: modele, elements: elements };
    }
    function themeAction(texte, agent) {
        if (/sous-pression|surpression|fuite|zone basse|pression\/énergie/i.test(texte)) { return 'pressions'; }
        if (/stagnation|purge|rinçage|vitesse/i.test(texte)) { return 'vitesses'; }
        if (/couloir|renforcement|diamètre/i.test(texte) || /hydraulicien/i.test(agent)) { return 'chemins'; }
        return 'pressions';
    }
    window.HPResultatsDonnees = { deriver: deriver };
}());
