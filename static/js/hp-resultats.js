/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-18
 * Objet : Vue résultats lue comme une décision (gabarit simulation_v2/_resultats.html) :
 *         barre latérale (pastille d'état et chiffre clé), 1. Décision, 2. Diagnostic (pressions,
 *         vitesses, chemins critiques : constat → preuve → détail → implications ; listes de choix
 *         des nœuds et conduites hors plage, courbe à l'échelle de l'élément), 3. Leviers
 *         (actions par horizon avec retour terrain, variantes, thèses), 4. Fiabilité.
 *         Lecture seule : résultats publiés par « hp:resultats » (loadResults), réseau par
 *         « hp:reseau » (hp-poste.js). Plans : hp-carte.js ; graphiques : hp-analyse.js ;
 *         retour terrain : hp-retour-terrain.js. Chaque chiffre est calculé à partir des résultats.
 */
(function () {
    'use strict';

    var racine = document.getElementById('resultats');
    var poste = document.querySelector('.hp-poste');
    if (!racine || !poste || !window.HPCarte || !window.HPAnalyse) { return; }
    var A = window.HPAnalyse, C = window.HPCarte, fr = A.fr, num = A.nombre, esc = A.texte;
    var $ = function (id) { return document.getElementById(id); };
    var resultats = null, reseau = null, rendu = false, derniers = null;

    var STATUT = { OK: ['ok', 'Conforme', 'fa-circle-check'], ALERTE: ['warn', 'Vigilance', 'fa-triangle-exclamation'], CRITIQUE: ['crit', 'Critique', 'fa-circle-xmark'] };
    function statut(code) { return STATUT[String(code || '').toUpperCase()] || ['neutre', 'Non évalué', 'fa-minus']; }
    var ETATS = { crit: 'critique', warn: 'vigilance', ok: 'conforme', neutre: 'information' };
    var HORIZONS = [['immediat_0_24h', 'I', 'Immédiat', '0 à 24 h'], ['court_terme_1_7j', 'C', 'Court terme', '1 à 7 jours'], ['structurel_plus_7j', 'S', 'Structurel', 'au-delà de 7 jours']];
    var THEMES = { pressions: 'Pressions', vitesses: 'Vitesses', chemins: 'Chemins critiques' };
    var DONNEES = { inp_model: 'Modèle EPANET (.inp)', pressure_timeseries_min_3_points: 'Série de pression mesurée (au moins 3 points)', inlet_flow_timeseries: 'Série de débit entrant', hourly_demand_pattern: 'Profil horaire de demande' };
    var ICONES = { 'Agent Pression': 'fa-gauge', 'Agent Énergie': 'fa-bolt', 'Agent Hydraulicien': 'fa-water', 'Coordinateur': 'fa-scale-balanced' };
    var RE_ELEMENT = /\b(?:BD|wLink_|wNode_|N|J|P)\d+\b/g;

    function nettoyer(t) { return String(t || '').replace(/^\[[^\]]*\]\s*/, '').trim(); }
    function pluriel(n, mot, motPl) { return n > 1 ? (motPl || mot + 's') : mot; }
    function majorite(part) { return part > 0.5 ? 'la majorité des' : (part > 0.1 ? 'une part notable des' : 'quelques'); }
    function chiffre(valeur, unite, libelle, etat) {
        return '<div class="hp-res-chiffre" data-etat="' + etat + '"><p class="hp-res-chiffre__valeur">' + valeur + (unite ? '<small>' + unite + '</small>' : '') + '</p><p class="hp-res-chiffre__libelle">' + libelle + '</p></div>';
    }
    function role(sec, nom) { return sec.querySelector('[data-role="' + nom + '"]'); }
    function legende(ul, items) {
        ul.innerHTML = items.map(function (it) { return '<li><i class="hp-res-pastille-carte" data-carte="' + it[0] + '"></i>' + it[1] + '</li>'; }).join('');
    }
    function nav(cible, etat, valeur) {
        var a = racine.querySelector('.hp-res-nav__entree[data-cible="' + cible + '"]');
        if (!a) { return; }
        var p = a.querySelector('.hp-res-pastille');
        p.dataset.etat = etat;
        p.setAttribute('aria-label', ETATS[etat] || ETATS.neutre);
        a.querySelector('.hp-res-nav__chiffre').innerHTML = valeur || '';
    }
    function etatTheme(sec, etat, libelle) { var e = role(sec, 'etat'); e.dataset.etat = etat; e.textContent = libelle; }

    // Geste principal d'une action immédiate, pour distinguer deux priorités sur le même problème.
    var GESTES = [[/recherche de fuite|contr[ôo]le fuite/i, 'recherche de fuite'], [/purge/i, 'purge'], [/rinçage/i, 'rinçage'],
        [/consigne/i, 'consigne'], [/sectorisation/i, 'sectorisation'], [/sollicitation/i, 'sollicitation'], [/renforcement/i, 'renforcement'], [/vannes?/i, 'vannes']];
    function geste(phrase) {
        for (var i = 0; i < GESTES.length; i++) { if (GESTES[i][0].test(phrase)) { return GESTES[i][1]; } }
        return '';
    }

    // ---------- Données dérivées (aucune valeur inventée) ----------
    function deriver(r) {
        var sim = r.simulation || {}, p = r.params_used || {}, dr = r.desktop_result || {}, di = r.decision_intelligence || {};
        var d = { r: r, sim: sim, p: p, dr: dr, di: di, summary: r.summary || {} };
        d.s = { min: num(p.seuil, 20), max: num(p.seuil_max, 70), vmin: num(p.seuil_vitesse_min, 0.3), vmax: num(p.seuil_vitesse_max, 2) };
        d.heures = (sim.time_hours || []).map(Number);
        d.totalH = d.heures.length ? d.heures[d.heures.length - 1] - d.heures[0] : 0;
        var s = d.s, heures = d.heures;

        var jonctions = {};
        (reseau.nodes || []).forEach(function (n) { if (n.type === 'junction') { jonctions[String(n.id)] = true; } });
        var avecTypes = Object.keys(jonctions).length > 0;
        var statsP = sim.node_pressure_stats || {}, seriesP = sim.node_pressure_ts || {};
        d.seriesP = seriesP;
        d.noeuds = Object.keys(statsP).filter(function (id) { return (!avecTypes || jonctions[id]) && Array.isArray(seriesP[id]); }).map(function (id) {
            return { id: id, min: num(statsP[id].min, NaN), max: num(statsP[id].max, NaN), h: A.dureeHors(seriesP[id], heures, function (v) { return v < s.min || v > s.max; }) };
        }).filter(function (n) { return isFinite(n.min) && isFinite(n.max); });
        d.horsP = d.noeuds.filter(function (n) { return n.h > 0; }).sort(function (a, b) { return b.h - a.h || a.min - b.min; });
        d.sousToujours = d.horsP.filter(function (n) { return n.h >= d.totalH && n.max < s.min; }).length;
        d.surP = d.noeuds.filter(function (n) { return n.max > s.max; }).length;
        d.pire = d.noeuds.slice().sort(function (a, b) { return a.min - b.min; })[0] || null;
        if (d.pire) { var sp = seriesP[d.pire.id]; d.heurePire = heures[sp.indexOf(Math.min.apply(null, sp))]; }
        d.maxP = d.noeuds.length ? Math.max.apply(null, d.noeuds.map(function (n) { return n.max; })) : NaN;

        var statsV = sim.link_velocity_stats || {}, seriesV = sim.link_velocity_ts || {};
        d.seriesV = seriesV;
        d.classesV = A.classesVitesse ? A.classesVitesse({ min: s.vmin, max: s.vmax }) : [];
        var infoL = {};
        (reseau.links || []).forEach(function (l) { infoL[String(l.id)] = l; });
        d.liens = Object.keys(statsV).filter(function (id) {
            var type = (infoL[id] || {}).type;
            return Array.isArray(seriesV[id]) && (!type || type === 'pipe');
        }).map(function (id) {
            var pointe = num(statsV[id].max, NaN);
            var classe = d.classesV.length ? A.classeVitesse(pointe, d.classesV) : null;
            var infos = infoL[id] || {};
            return {
                id: id, max: pointe, moy: num(statsV[id].avg, NaN),
                sous: A.dureeHors(seriesV[id], heures, function (v) { return v < s.vmin; }),
                dessus: A.dureeHors(seriesV[id], heures, function (v) { return v > s.vmax; }),
                h: A.dureeHors(seriesV[id], heures, function (v) { return v > s.vmax; }),
                classe: classe ? classe.cle : '', libelle: classe ? classe.libelle : '', couleur: classe ? classe.couleur : '',
                longueur: num(infos.length, NaN), diametre: num(infos.diameter, NaN)
            };
        }).filter(function (l) { return isFinite(l.max); });
        d.surV = d.liens.filter(function (l) { return l.max > s.vmax; }).sort(function (a, b) { return b.h - a.h || b.max - a.max; });
        d.sousV = d.liens.filter(function (l) { return l.max < s.vmin; }).sort(function (a, b) { return a.max - b.max; });
        d.horsV = d.liens.filter(function (l) { return l.sous > 0 || l.dessus > 0; })
            .sort(function (a, b) { return (b.dessus - a.dessus) || (b.sous - a.sous) || a.max - b.max; });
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

        // Actions : regroupées quand seul l'élément visé change ; thème déduit du texte de l'agent.
        d.actions = []; d.parHorizon = {}; d.nbPropositions = 0;
        HORIZONS.forEach(function (h) {
            var groupes = [], index = {};
            var liste = (di.actions_by_horizon || {})[h[0]] || [];
            d.nbPropositions += liste.length;
            liste.forEach(function (a) {
                var texte = String((a && a.action) || a || '').trim();
                if (!texte) { return; }
                var modele = texte.replace(RE_ELEMENT, '{}'), agent = (a && a.agent_source) || '';
                var cle = modele + '|' + agent;
                if (!index[cle]) { index[cle] = { modele: modele, elements: [], agent: agent, theme: themeAction(texte, agent) }; groupes.push(index[cle]); }
                (texte.match(RE_ELEMENT) || []).forEach(function (e) { if (index[cle].elements.indexOf(e) < 0) { index[cle].elements.push(e); } });
            });
            groupes.forEach(function (g, i) {
                g.code = h[1] + (i + 1);
                g.libelle = h[2] + ' ' + (i + 1);
                g.horizon = h[1];
                g.texte = g.elements.length > 1 ? g.modele.replace('{}', g.elements.join(', ')).replace(/\{\}/g, '…') : g.modele.replace(/\{\}/g, g.elements[0] || '…');
                d.actions.push(g);
            });
            d.parHorizon[h[1]] = groupes;
        });
        d.priorites = d.parHorizon.I.slice(0, 3);
        return d;
    }
    function themeAction(texte, agent) {
        if (/sous-pression|surpression|fuite|zone basse|pression\/énergie/i.test(texte)) { return 'pressions'; }
        if (/stagnation|purge|rinçage|vitesse/i.test(texte)) { return 'vitesses'; }
        if (/couloir|renforcement|diamètre/i.test(texte) || /hydraulicien/i.test(agent)) { return 'chemins'; }
        return 'pressions';
    }
    function boutonRetour(code) {
        return '<span class="hp-res-retour-etat" data-code="' + code + '">Aucun retour terrain</span><button type="button" class="btn btn-outline-secondary btn-sm" data-retour="' + code + '"><i class="fas fa-clipboard-check" aria-hidden="true"></i> Retour terrain</button>';
    }

    // ---------- 1. Décision ----------
    function rendreDecision(d) {
        var st = statut(d.summary.overall_status), di = d.di, dr = d.dr;
        $('resVerdict').dataset.etat = st[0];
        $('resVerdictIcone').className = 'fas ' + st[2];
        $('resVerdictMot').textContent = st[1];
        var touches = [];
        if (statut(d.summary.pressure_status)[0] !== 'ok') { touches.push('les pressions'); }
        if (statut(d.summary.velocity_status)[0] !== 'ok') { touches.push('les vitesses'); }
        var service = (dr.kpis || {}).service || {};
        var partout = service.steps_total && service.steps_non_ok === service.steps_total;
        $('resVerdictPhrase').textContent = touches.length
            ? 'Le réseau ne respecte pas les critères de service : ' + touches.join(' et ') + ' sortent des plages admissibles' + (partout ? ' à chaque pas de temps simulé.' : ' sur une partie de la période simulée.')
            : 'Le réseau respecte les critères de service sur toute la période simulée.';
        nav('resVerdict', st[0], st[1].toLowerCase());

        var conf = di.confidence || {}, score = num(conf.score, NaN);
        var niveau = { low: ['warn', 'faible'], medium: ['warn', 'moyenne'], high: ['ok', 'élevée'] }[conf.level] || ['neutre', ''];
        if (isFinite(score)) {
            A.jauge($('resJauge'), score);
            $('resScore').textContent = fr(score);
            $('resNiveau').textContent = (niveau[1] ? 'Confiance ' + niveau[1] : 'Confiance') + (conf.status_data === 'indicatif_uniquement' ? ' · résultat indicatif' : '');
            $('resConfiance').dataset.niveau = conf.level || '';
            $('resConfiance').hidden = false;
        }
        nav('resConfiance', niveau[0], niveau[1]);

        var ol = $('resPrioritesListe');
        ol.textContent = '';
        d.priorites.forEach(function (a, i) {
            var li = document.createElement('li');
            li.className = 'hp-res-priorite';
            li.id = 'action-' + a.code;
            var phrase = a.modele.replace(/^[^:]*\{\}[^:]*:\s*/, '').replace(/\{\}/g, '…');
            var titre = (a.modele.indexOf(':') > 0 ? a.modele.split(':')[0] : '').replace(/\s*(sur|de)?\s*\{\}\s*/g, '').trim() || THEMES[a.theme];
            var g = geste(phrase);
            li.innerHTML = '<div class="hp-res-priorite__tete"><span class="hp-res-priorite__rang" aria-label="Priorité ' + (i + 1) + '">' + (i + 1) + '</span><span class="hp-res-priorite__theme">' + esc(titre + (g ? ' · ' + g : '')) + '</span></div>'
                + '<p class="hp-res-priorite__texte">' + esc(phrase.charAt(0).toUpperCase() + phrase.slice(1)) + '</p>'
                + '<div class="hp-res-priorite__elements">' + a.elements.map(function (e) { return '<a class="hp-res-element" href="#theme-' + a.theme + '" data-viser="' + esc(e) + '" data-theme="' + a.theme + '">' + esc(e) + '</a>'; }).join('') + '</div>'
                + '<div class="hp-res-priorite__pied">' + boutonRetour(a.code) + '</div>';
            ol.appendChild(li);
        });
        $('resPrioritesVide').hidden = d.priorites.length > 0;
        nav('resPriorites', d.priorites.length ? st[0] : 'ok', fr(d.priorites.length));

        var decision = nettoyer((dr.agent_conference || {}).coordinator_decision);
        $('resCoordTexte').textContent = decision || 'Le coordinateur n\'a pas formulé de décision pour ce calcul.';
        nav('resCoordinateur', 'neutre', '');
    }

    // ---------- 2. Diagnostic ----------
    var plans = {};
    function implications(sec, d, id) {
        var liees = d.actions.filter(function (a) { return a.theme === id; });
        role(sec, 'implications').innerHTML = liees.length
            ? '<span class="hp-res-implications__lead">Actions liées</span>' + liees.map(function (a) {
                return '<a class="hp-res-lien-action" href="#action-' + a.code + '"><span class="hp-res-code" data-horizon="' + a.horizon + '">' + a.libelle + '</span><span>' + esc(a.texte) + '</span></a>';
            }).join('')
            : '<span class="hp-res-implications__lead">Aucune action des agents ne vise ce thème.</span>';
    }
    function preparerPlan(sec, id, modele, options) {
        var svg = role(sec, 'plan');
        C.dessiner(svg, modele, options);
        if (window.HPPlanOutils) { svg.hpOutils = window.HPPlanOutils.equiper(svg.closest('.hp-res-scene'), svg, cadre.brut, cadre.unite); }
        plans[id] = svg;
        return svg;
    }
    function rafraichir(svg) { if (svg && svg.hpOutils) { svg.hpOutils.rafraichir(); } }
    /* Cadre des plans : étendue des coordonnées du .inp ; unité « m » par la règle partagée
       (HPPlanOutils.unite, mêmes conditions que core.plot_layout.unite_plan). */
    var cadre = { brut: null, unite: '' };
    function preparerCadre(d) {
        var co = reseau.coordinates || {}, xs = [], ys = [];
        (reseau.nodes || []).forEach(function (n) { var p = co[n.id]; if (p && isFinite(p.x) && isFinite(p.y)) { xs.push(+p.x); ys.push(+p.y); } });
        cadre.brut = xs.length > 1 ? { minX: Math.min.apply(null, xs), maxX: Math.max.apply(null, xs), minY: Math.min.apply(null, ys), maxY: Math.max.apply(null, ys) } : null;
        var segments = [];
        Object.keys(d.chemins).forEach(function (k) {
            (d.chemins[k].segments || []).forEach(function (sg) { segments.push(sg); });
        });
        cadre.unite = window.HPPlanOutils ? window.HPPlanOutils.unite(co, reseau.links, segments) : '';
    }
    // Courbe de l'élément choisi, résumé (minimum, maximum) et séries identiques ; champs de choix alignés.
    var choix = {};
    function memeSerie(a, b) {
        if (!a || !b || a.length !== b.length) { return false; }
        for (var i = 0; i < a.length; i++) { if (a[i] !== b[i]) { return false; } }
        return true;
    }
    function heure(h) { return fr(h, h % 1 ? 2 : 0) + ' h'; }
    function montrerElement(sec, theme, e, series, liste, lo, hi, unite, svg, options) {
        var dec = unite === 'm' ? 1 : 2;
        role(sec, 'choisi').textContent = e.id;
        var m = A.courbe(role(sec, 'courbe'), series[e.id], derniers.heures, lo, hi, unite, options);
        var jumeaux = liste.filter(function (x) { return x !== e && memeSerie(series[x.id], series[e.id]); }).map(function (x) { return x.id; });
        role(sec, 'resume').innerHTML = m
            ? 'min <strong>' + fr(m.min, dec) + ' ' + unite + '</strong> à ' + heure(m.heureMin) + ' · max <strong>' + fr(m.max, dec) + ' ' + unite + '</strong> à ' + heure(m.heureMax)
              + (jumeaux.length ? '<span class="hp-res-courbe__jumeaux">Même série horaire que ' + esc(jumeaux.slice(0, 3).join(', ')) + (jumeaux.length > 3 ? ' et ' + fr(jumeaux.length - 3) + ' autres' : '') + '</span>' : '')
            : '';
        C.cibler(svg, e.id);
        rafraichir(svg);
        if (choix[theme]) { choix[theme].courant = e; }
        // Champ laissé vide : prérempli, il filtrerait la liste sur ce seul élément.
        racine.querySelectorAll('[data-choix="' + theme + '"]').forEach(function (champ) { champ.value = ''; champ.removeAttribute('aria-invalid'); });
        racine.querySelectorAll('[data-choix-courant="' + theme + '"]').forEach(function (x) { x.textContent = e.id; });
    }
    function brancherChoix(theme, liste, api, nom, detail) {
        choix[theme] = { liste: liste, api: api, courant: liste[0] || null };
        var dl = $('liste-' + theme);
        dl.innerHTML = liste.map(function (e) { return '<option value="' + esc(e.id) + '" label="' + esc(detail(e)) + '"></option>'; }).join('');
        racine.querySelectorAll('[data-choix="' + theme + '"]').forEach(function (champ) { champ.placeholder = 'Rechercher parmi ' + fr(liste.length) + ' ' + nom; });
        racine.querySelectorAll('[data-choix-bloc="' + theme + '"]').forEach(function (b) { b.hidden = !liste.length; });
    }
    function appliquerChoix(champ, enQuittant) {
        var c = choix[champ.dataset.choix], saisie = champ.value.trim().toLowerCase();
        if (!c || !saisie) { return; }
        var e = c.liste.filter(function (x) { return String(x.id).toLowerCase() === saisie; })[0];
        if (!e) { champ.setAttribute('aria-invalid', 'true'); return; }
        if (enQuittant && e === c.courant) { return; }
        c.api.choisir(e);
        if (champ.closest('.hp-res-nav')) {
            var bloc = role($('theme-' + champ.dataset.choix), 'courbe-bloc');
            bloc.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    }
    function vide(sec, message) {
        var v = role(sec, 'vide');
        v.textContent = message || '';
        v.hidden = !message;
        sec.querySelector('.hp-res-table').hidden = !!message;
        role(sec, 'courbe-bloc').hidden = !!message;
    }

    function themePressions(d, modele) {
        var sec = $('theme-pressions'), s = d.s, nb = d.noeuds.length;
        var etat = d.horsP.some(function (n) { return n.min < s.min; }) ? 'crit' : (d.surP ? 'warn' : 'ok');
        etatTheme(sec, etat, statut(d.summary.pressure_status)[1]);
        role(sec, 'phrase').textContent = d.horsP.length
            ? 'Sous-pression ' + (d.horsP.length / (nb || 1) > 0.5 ? 'étendue' : 'localisée') + ' : ' + majorite(d.horsP.length / (nb || 1)) + ' jonctions sortent de la plage ' + fr(s.min) + ' à ' + fr(s.max) + ' m au cours de la période' + (d.surP ? ', certaines par surpression.' : ' ; aucune ne dépasse ' + fr(s.max) + ' m.')
            : 'Toutes les jonctions restent entre ' + fr(s.min) + ' et ' + fr(s.max) + ' m sur toute la période.';
        role(sec, 'chiffres').innerHTML = d.pire
            ? chiffre(fr(d.pire.min, 1), ' m', 'pression minimale · ' + esc(d.pire.id) + (isFinite(d.heurePire) ? ' à ' + fr(d.heurePire) + ' h' : ''), d.pire.min < s.min ? 'crit' : 'ok')
              + chiffre(fr(d.sousToujours), '', 'jonctions sous ' + fr(s.min) + ' m pendant toute la période', d.sousToujours ? 'crit' : 'ok')
              + chiffre(fr(d.maxP, 1), ' m', d.surP ? 'pression maximale · ' + fr(d.surP) + ' en surpression' : 'pression maximale · aucune surpression', d.surP ? 'warn' : 'ok')
            : '';
        nav('theme-pressions', etat, fr(d.horsP.length) + '<small> / ' + fr(nb) + '</small>');
        var svg = preparerPlan(sec, 'pressions', modele, { mode: 'pression', rayon: 3.5, epaisseur: 2.2 });
        legende(role(sec, 'legende'), [['ok', 'Conforme'], ['crit', '< ' + fr(s.min) + ' m'], ['warn', '> ' + fr(s.max) + ' m'], ['reservoir', 'Réservoir, bâche']]);
        A.histogramme(role(sec, 'graphe'), d.noeuds.map(function (n) { return n.min < s.min ? n.min : n.max; }), 10,
            [[s.min, fr(s.min) + ' m'], [s.max, fr(s.max) + ' m']], 'm', function (a, b, c) { return b <= s.min ? c.sous : (a >= s.max ? c.sur : c.ok); });
        vide(sec, d.horsP.length ? '' : 'Toutes les jonctions restent dans la plage admissible sur toute la période.');
        var api = A.tableau(role(sec, 'lignes'), role(sec, 'plus'), d.horsP, function (n) {
            return '<td><strong>' + esc(n.id) + '</strong></td><td class="hp-col-num">' + fr(n.min, 1) + '</td><td class="hp-col-num">' + fr(n.max, 1) + '</td><td>' + A.barreDuree(n.h, d.totalH, n.min >= s.min ? 'warn' : 'crit') + '</td>';
        }, function (n) { montrerElement(sec, 'pressions', n, d.seriesP, d.horsP, s.min, s.max, 'm', svg); });
        brancherChoix('pressions', d.horsP, api, pluriel(d.horsP.length, 'nœud'), function (n) { return 'min ' + fr(n.min, 1) + ' m · ' + fr(n.h) + ' h hors plage'; });
        implications(sec, d, 'pressions');
    }

    function themeVitesses(d, modele) {
        var sec = $('theme-vitesses'), s = d.s, nb = d.liens.length;
        var etat = d.surV.length ? 'crit' : (d.sousV.length ? 'warn' : 'ok');
        etatTheme(sec, etat, statut(d.summary.velocity_status)[1]);
        role(sec, 'phrase').textContent = d.horsV.length
            ? (d.sousV.length ? 'Eau trop lente dans ' + majorite(d.sousV.length / (nb || 1)) + ' conduites : vitesse de pointe journalière sous le seuil d\'autocurage' : 'Vitesses suffisantes partout')
              + (d.surV.length ? ' ; ' + (d.sousV.length ? 'quelques' : 'des') + ' tronçons dépassent le seuil haut.' : '.')
            : 'Toutes les conduites restent entre ' + fr(s.vmin, 1) + ' et ' + fr(s.vmax, 1) + ' m/s.';
        role(sec, 'chiffres').innerHTML = d.rapide
            ? chiffre(fr(d.sousV.length), '', 'conduites avec une vitesse de pointe sous le seuil d\'autocurage (' + fr(s.vmin, 1) + ' m/s)', d.sousV.length ? 'warn' : 'ok')
              + chiffre(fr(d.surV.length), '', 'conduites au-dessus du seuil haut (' + fr(s.vmax, 1) + ' m/s) au moins une heure', d.surV.length ? 'crit' : 'ok')
              + chiffre(fr(d.rapide.max, 2), ' m/s', 'vitesse de pointe maximale · ' + esc(d.rapide.id), d.rapide.max > s.vmax ? 'crit' : 'ok')
            : '';
        nav('theme-vitesses', etat, fr(d.horsV.length) + '<small> / ' + fr(nb) + '</small>');
        var svg = preparerPlan(sec, 'vitesses', modele, { mode: 'neutre', rayon: 3, epaisseur: 2.4 });
        var api;
        var elements = d.liens.map(function (l) {
            return { id: l.id, classe: l.classe, couleur: l.couleur, libelle: l.libelle, pointe: l.max, longueur: l.longueur, diametre: l.diametre };
        });
        var carte = A.carteVitesses ? A.carteVitesses(svg, reseau, elements, {
            classes: d.classesV,
            selection: d.horsV.length ? d.horsV[0].id : null,
            choisir: function (id) {
                var l = d.liens.filter(function (x) { return x.id === id; })[0];
                if (l && api) { api.choisir(l); }
            }
        }) : null;
        role(sec, 'legende').innerHTML = carte ? carte.legende.map(function (it) {
            var style = 'background:' + it.couleur;
            if (it.forme === 'trait') { style += ';width:16px;height:3px;border-radius:2px'; }
            if (it.forme === 'carre') { style += ';border-radius:2px'; }
            return '<li><span class="hp-res-pastille-carte" style="' + style + '"></span>' + it.libelle + '</li>';
        }).join('') : '';
        A.repartition(role(sec, 'graphe'), d.repartitionV, d.totalKm);
        vide(sec, d.horsV.length ? '' : 'Aucune conduite ne sort de la plage de vitesse admissible.');
        api = A.tableau(role(sec, 'lignes'), role(sec, 'plus'), d.horsV, function (l) {
            var etatClasse = l.classe === 'haut' ? 'crit' : (l.classe === 'ok' ? 'ok' : (l.classe === 'nul' ? 'neutre' : 'warn'));
            return '<td><strong>' + esc(l.id) + '</strong></td><td class="hp-col-num">' + fr(l.max, 2) + '</td><td class="hp-col-num">' + fr(l.moy, 2) + '</td>'
                + '<td class="hp-col-num">' + (isFinite(l.longueur) ? fr(l.longueur, l.longueur % 1 ? 1 : 0) : '—') + '</td>'
                + '<td class="hp-col-num">' + (isFinite(l.diametre) ? fr(l.diametre, l.diametre % 1 ? 1 : 0) : '—') + '</td>'
                + '<td>' + A.barreDuree(l.sous, d.totalH, 'bas') + '</td><td>' + A.barreDuree(l.dessus, d.totalH, 'haut') + '</td>'
                + '<td><span class="hp-res-etat" data-etat="' + etatClasse + '">' + esc(l.libelle) + '</span></td>';
        }, function (l) {
            montrerElement(sec, 'vitesses', l, d.seriesV, d.horsV, s.vmin, s.vmax, 'm/s', svg,
                { critiqueAuDessus: true, libelleSeuilMin: "seuil d'autocurage", libelleSeuilMax: 'seuil haut' });
        });
        brancherChoix('vitesses', d.horsV, api, pluriel(d.horsV.length, 'conduite'), function (l) {
            return 'pointe ' + fr(l.max, 2) + ' m/s · ' + fr(l.sous) + ' h sous autocurage · ' + fr(l.dessus) + ' h au-dessus';
        });
        implications(sec, d, 'vitesses');
    }

    function themeChemins(d, modele) {
        var sec = $('theme-chemins'), ids = Object.keys(d.chemins), nb = ids.length, g1 = d.goulots[d.ordreG[0]];
        var dn = function (g) { return (g.raison.match(/DN\d+/) || [''])[0] || (g.seg ? 'DN' + fr(g.seg.diameter_mm) : ''); };
        etatTheme(sec, nb ? 'warn' : 'ok', nb ? 'Vigilance' : 'Conforme');
        role(sec, 'phrase').textContent = nb
            ? 'Quelques conduites goulots concentrent les pertes de charge des chemins critiques ; la plus pénalisante est ' + g1.id + (dn(g1) ? ' (' + dn(g1) + ')' : '') + '.'
            : 'Aucun chemin critique n\'a été produit par ce calcul.';
        role(sec, 'chiffres').innerHTML = nb
            ? chiffre(fr(nb), '', pluriel(nb, 'chemin analysé', 'chemins analysés') + ' depuis les sources', 'neutre')
              + chiffre(fr(d.chemins[d.cheminMax].total_head_loss_m, 1), ' m', 'perte de charge maximale · vers ' + esc(d.cheminMax), 'warn')
              + chiffre(fr(g1.cibles.length), '', pluriel(g1.cibles.length, 'chemin commandé', 'chemins commandés') + ' par ' + esc(g1.id), 'warn')
            : '';
        nav('theme-chemins', nb ? 'warn' : 'ok', fr(d.ordreG.length) + '<small> ' + pluriel(d.ordreG.length, 'goulot') + '</small>');
        var svg = preparerPlan(sec, 'chemins', modele, { mode: 'neutre', rayon: 2.6, epaisseur: 1.8 });
        legende(role(sec, 'legende'), [['warn', 'Chemin critique'], ['crit', 'Conduite goulot'], ['lien', 'Autres conduites']]);
        A.barres(role(sec, 'graphe'), ids.sort(function (a, b) { return num(d.chemins[b].total_head_loss_m, 0) - num(d.chemins[a].total_head_loss_m, 0); }).map(function (k) {
            return { libelle: k, valeur: num(d.chemins[k].total_head_loss_m, 0), groupe: d.chemins[k].bottleneck_pipe };
        }), d.ordreG, 'm');
        vide(sec, nb ? '' : 'Aucun chemin critique à détailler.');
        A.tableau(role(sec, 'lignes'), role(sec, 'plus'), d.ordreG.map(function (k) { return d.goulots[k]; }), function (g) {
            var causes = g.raison.replace(/Diamètre très faible \(DN\d+\)\s*\+?\s*/, '').split(' + ').filter(Boolean);
            return '<td><strong>' + esc(g.id) + '</strong></td><td>' + esc(dn(g) || '—') + '</td><td class="hp-col-num">' + fr(g.cibles.length) + '</td><td>' + esc(causes.join(' · ')) + '</td>';
        }, function (g) {
            role(sec, 'choisi').textContent = g.pire;
            A.profilCharge(role(sec, 'courbe'), (d.chemins[g.pire] || {}).segments, g.id);
            var etats = {}, actifs = {};
            ids.forEach(function (cible) {
                (d.chemins[cible].segments || []).forEach(function (sg) {
                    etats[sg.pipe_id] = d.goulots[sg.pipe_id] ? 'crit' : (etats[sg.pipe_id] || 'warn');
                    if (d.chemins[cible].bottleneck_pipe === g.id) { actifs[sg.pipe_id] = true; }
                });
            });
            C.surligner(svg, etats, actifs);
            C.cibler(svg, g.id);
            rafraichir(svg);
        });
        implications(sec, d, 'chemins');
    }

    // ---------- 3. Leviers ----------
    function rendreLeviers(d) {
        var zone = $('resHorizons');
        zone.textContent = '';
        HORIZONS.forEach(function (h) {
            var nbBrut = ((d.di.actions_by_horizon || {})[h[0]] || []).length;
            var col = document.createElement('section');
            col.className = 'hp-res-horizon';
            col.dataset.horizon = h[1];
            col.innerHTML = '<header class="hp-res-horizon__tete"><h4>' + h[2] + '</h4><small>' + h[3] + '</small><b>' + fr(nbBrut) + ' ' + pluriel(nbBrut, 'proposition') + '</b></header><ol class="hp-res-horizon__liste"></ol>';
            var ol = col.querySelector('ol');
            if (h[1] === 'I' && d.priorites.length) {
                var renvoi = document.createElement('li');
                renvoi.className = 'hp-res-horizon__renvoi';
                renvoi.innerHTML = (d.priorites.length > 1 ? 'Les ' + fr(d.priorites.length) + ' premières actions sont' : 'La première action est')
                    + ' en tête de page, dans les <a href="#resPriorites">priorités immédiates</a>.';
                ol.appendChild(renvoi);
            }
            d.parHorizon[h[1]].forEach(function (a) {
                if (d.priorites.indexOf(a) >= 0) { return; }
                var li = document.createElement('li');
                li.className = 'hp-res-action';
                li.id = 'action-' + a.code;
                li.innerHTML = '<div class="hp-res-action__tete"><span class="hp-res-code" data-horizon="' + a.horizon + '">' + a.libelle + '</span><span class="hp-res-action__agent">' + esc(a.agent) + '</span><a class="hp-res-action__theme" href="#theme-' + a.theme + '">' + THEMES[a.theme] + '</a></div>'
                    + '<p class="hp-res-action__texte">' + esc(a.texte) + '</p><div class="hp-res-action__pied">' + boutonRetour(a.code) + '</div>';
                ol.appendChild(li);
            });
            if (!ol.children.length) { ol.innerHTML = '<li class="hp-res-vide">Aucune action à cet horizon.</li>'; }
            zone.appendChild(col);
        });
        nav('resActions', d.nbPropositions ? 'warn' : 'ok', fr(d.nbPropositions));

        var r = d.r, cf = (d.dr.kpis || {}).comparatif_futur || {}, bloc = r.variants || {}, liste = bloc.variants || [];
        var corps = $('resVariantesCorps');
        if (!liste.length || !cf.pressure || !cf.velocity) {
            corps.innerHTML = '<p class="hp-res-vide">Aucune variante n\'a été simulée pour ce calcul.</p>';
        } else {
            var ligne = function (nom, k) {
                var a = num((cf[k].current || {}).mean_rate, NaN), b = num((cf[k].future || {}).mean_rate, NaN), mieux = b < a;
                return '<div class="hp-res-compare__ligne"><p class="hp-res-compare__nom">' + nom + '<small>non-conformité moyenne</small></p><svg data-avant="' + a + '" data-apres="' + b + '" role="img" aria-label="' + nom + ' : ' + fr(a, 1) + ' % actuellement, ' + fr(b, 1) + ' % avec la variante"></svg>'
                    + '<p class="hp-res-compare__effet"><span class="hp-res-etat" data-etat="' + (mieux ? 'ok' : (b > a ? 'crit' : 'neutre')) + '">' + (b === a ? 'inchangé' : (mieux ? '−' : '+') + fr(Math.abs(b - a), 1) + ' pts · ' + (mieux ? 'amélioration' : 'dégradation')) + '</span></p></div>';
            };
            var v = liste.filter(function (x) { return x.label === bloc.selected; })[0] || liste[0];
            var contenu = ((bloc.coordinator || {}).proposals || []).map(function (pr) { return pr.expected_effect; }).concat(cf.future_actions || []).filter(Boolean);
            corps.innerHTML = '<div class="hp-res-variantes"><div class="hp-res-compare">' + ligne('Pression', 'pressure') + ligne('Vitesse', 'velocity')
                + '<p class="hp-res-compare__legende"><span><i data-serie="avant"></i>situation actuelle</span><span><i data-serie="apres"></i>avec la variante</span></p></div>'
                + '<div class="hp-res-variante"><h4>' + esc(v.label || v.key) + (v.label === bloc.selected ? ' <span class="hp-res-etat" data-etat="ok">retenue</span>' : '') + '</h4>'
                + (contenu.length ? '<ul>' + contenu.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' : '')
                + '<p class="hp-res-variante__score">Score de la variante : ' + fr(v.score, 1) + ' · ' + fr(liste.length) + ' ' + pluriel(liste.length, 'variante simulée', 'variantes simulées') + '</p></div></div>';
            corps.querySelectorAll('svg[data-avant]').forEach(function (svg) { A.haltere(svg, num(svg.dataset.avant, 0), num(svg.dataset.apres, 0)); });
        }
        nav('resVariantes', liste.length ? (cf.has_gain ? 'ok' : 'warn') : 'neutre', fr(liste.length));

        var theses = d.dr.agent_theses || (d.dr.agent_conference || {}).theses || [];
        $('resThesesCorps').innerHTML = theses.map(function (t) {
            var prio = String(t.priorite || ''), coord = t.agent === 'Coordinateur';
            var lg = function (lib, val) { return val ? '<dt>' + lib + '</dt><dd>' + esc(val) + '</dd>' : ''; };
            return '<article class="hp-res-these"><header class="hp-res-these__tete"><span class="hp-res-these__icone"><i class="fas ' + (ICONES[t.agent] || 'fa-user-gear') + '" aria-hidden="true"></i></span><strong>' + esc(t.agent) + '</strong>'
                + (prio ? '<span class="hp-res-etat" data-etat="' + (prio.toLowerCase() === 'haute' ? 'crit' : 'warn') + '">Priorité ' + esc(prio.toLowerCase()) + '</span>' : '') + '</header><dl>'
                + lg('Constat', t.constat) + (coord ? '<dt>Décision</dt><dd><a href="#resCoordinateur">voir la décision du coordinateur</a></dd>' : lg('Proposition', t.proposition) + lg('Impact', t.impact_attendu))
                + lg('Preuves', (t.preuves || []).join(' · ')) + '</dl></article>';
        }).join('') || '<p class="hp-res-vide">Les agents n\'ont pas produit de thèse pour ce calcul.</p>';
        nav('resTheses', theses.some(function (t) { return /haute/i.test(t.priorite || ''); }) ? 'warn' : 'ok', fr(theses.length));
    }

    // ---------- 4. Fiabilité ----------
    function rendreFiabilite(d) {
        var rd = d.dr.decision_data_readiness || {}, verifs = rd.checks || {}, p = d.p;
        var cles = Object.keys(verifs), manque = rd.missing_inputs || [];
        $('resDonneesListe').innerHTML = cles.map(function (k) {
            var ok = !!verifs[k].ok;
            return '<li><i class="fas ' + (ok ? 'fa-circle-check' : 'fa-circle-exclamation') + '" aria-hidden="true"></i><span>' + esc(DONNEES[k] || k) + '</span><small>' + (ok ? 'présente' : 'manquante' + (verifs[k].detail ? ' · ' + esc(verifs[k].detail) : '')) + '</small></li>';
        }).join('') || '<li class="hp-res-vide">Contrôle des données non disponible.</li>';
        nav('resDonnees', manque.length ? 'warn' : (cles.length ? 'ok' : 'neutre'), cles.length ? fr(cles.length - manque.length) + '<small> / ' + fr(cles.length) + '</small>' : '');

        var pc = d.dr.pumping_context || {}, meta = d.r.simulation_metadata || {};
        var recurrence = [p.seuil_recurrence_pression, p.seuil_recurrence_energie, p.seuil_recurrence_vitesse].every(function (v) { return v !== undefined; })
            ? fr(p.seuil_recurrence_pression) + ' / ' + fr(p.seuil_recurrence_energie) + ' / ' + fr(p.seuil_recurrence_vitesse) + ' %' : null;
        var paires = [
            ['Pression admissible', fr(d.s.min) + ' à ' + fr(d.s.max) + ' m'],
            ['Vitesse admissible', fr(d.s.vmin, 1) + ' à ' + fr(d.s.vmax, 1) + ' m/s'],
            ['Récurrence P / E / V', recurrence],
            ['Pas de calcul', isFinite(num(p.time_step_s, NaN)) ? fr(num(p.time_step_s, 0) / 3600, 2) + ' h · ' + fr(d.heures.length) + ' instants' : null],
            ['Scénario', p.scenario_name ? esc(A.scenario(p.scenario_name)) + (meta.scenario && isFinite(meta.scenario.demand_factor) ? ' · demande ×' + fr(meta.scenario.demand_factor, 2) : '') : null],
            ['Profil de demande', p.profile ? esc(String(p.profile).toLowerCase()) : null],
            ['Alimentation', pc.mode ? esc(pc.mode) : null]
        ].filter(function (x) { return x[1]; });
        $('resHypothesesListe').innerHTML = paires.map(function (x) { return '<dt>' + x[0] + '</dt><dd>' + x[1] + '</dd>'; }).join('');
        nav('resHypotheses', 'neutre', '');

        var conf = d.di.confidence || {}, cr = d.di.curve_robustness || {};
        var etapes = manque.map(function (k) {
            return '<li>Fournir : ' + esc((DONNEES[k] || k).toLowerCase()) + (rd.minimum_calibration_window_h ? '<small>sur une fenêtre d\'au moins ' + fr(rd.minimum_calibration_window_h) + ' h, pour passer en mode décisionnel</small>' : '') + '</li>';
        });
        if (isFinite(num(cr.score_0_100, NaN))) {
            etapes.push('<li>Acquis : séries calculées ' + (cr.is_robust ? 'robustes' : 'à consolider') + '<small>robustesse ' + fr(cr.score_0_100) + ' / 100 · '
                + (num(conf.conflicts_count, 0) ? fr(conf.conflicts_count) + ' contradiction(s) entre agents' : 'aucune contradiction entre agents') + '</small></li>');
        }
        $('resAmeliorerListe').innerHTML = etapes.join('') || '<li>Aucune donnée manquante : le calcul est en mode décisionnel.</li>';
        nav('resAmeliorer', manque.length ? 'warn' : 'ok', manque.length ? fr(manque.length) + '<small> ' + pluriel(manque.length, 'étape') + '</small>' : '');
    }

    // ---------- En-tête (barre latérale et mobile) ----------
    function rendreEntete(d) {
        var info = d.r.project_info || {}, ts = String(info.timestamp || '');
        var morceaux = [];
        if (ts.length >= 16) { morceaux.push(ts.slice(8, 10) + '/' + ts.slice(5, 7) + '/' + ts.slice(0, 4) + ' ' + ts.slice(11, 16)); }
        if (d.p.scenario_name || info.scenario) { morceaux.push(A.scenario(d.p.scenario_name || info.scenario)); }
        if (d.totalH) { morceaux.push(fr(d.totalH) + ' h'); }
        var indicatif = (d.di.confidence || {}).status_data === 'indicatif_uniquement';
        $('resMeta').textContent = morceaux.join(' · ');
        $('resMode').hidden = !indicatif;
        $('resMetaMobile').textContent = morceaux.concat(indicatif ? ['mode indicatif'] : []).join(' · ');
    }

    // ---------- Assemblage ----------
    function rendre() {
        if (rendu || !resultats || !reseau) { return; }
        rendu = true;
        var d = deriver(resultats), modele = C.preparer(reseau, resultats);
        derniers = d;
        preparerCadre(d);
        rendreEntete(d);
        rendreDecision(d);
        themePressions(d, modele);
        themeVitesses(d, modele);
        themeChemins(d, modele);
        rendreLeviers(d);
        rendreFiabilite(d);
        $('resAttente').hidden = true;
        $('resContenu').hidden = false;
        suivre();
    }
    document.addEventListener('hp:resultats', function (e) { resultats = e.detail || null; rendre(); });
    document.addEventListener('hp:reseau', function (e) { reseau = e.detail || { nodes: [] }; rendre(); });

    // Sans résultat (projet jamais simulé), la page l'indique au lieu de rester en attente.
    fetch('/simulation_status/' + encodeURIComponent(poste.dataset.projet))
        .then(function (rep) { return rep.ok ? rep.json() : {}; })
        .then(function (etat) {
            if (!rendu && (etat.status === 'not_started' || etat.status === 'error')) {
                $('resAttente').textContent = 'Aucun résultat pour ce projet : lancez une simulation depuis l\'atelier.';
            }
        })
        .catch(function () { /* l'attente reste affichée */ });

    // ---------- Interactions : retour terrain, visée sur le plan, export SVG ----------
    racine.addEventListener('click', function (e) {
        var b = e.target.closest('[data-retour]');
        if (b && window.HPRetourTerrain) {
            var code = b.dataset.retour;
            var a = (derniers ? derniers.actions : []).filter(function (x) { return x.code === code; })[0];
            if (!a) { return; }
            window.HPRetourTerrain.ouvrir({ code: a.libelle, horizon: a.horizon, texte: a.texte }, function (donnees) {
                var libelle = { efficace: 'efficace', partiellement_efficace: 'partiellement efficace', inefficace: 'inefficace' }[donnees.effectiveness] || 'efficacité non évaluée';
                racine.querySelectorAll('.hp-res-retour-etat[data-code="' + code + '"]').forEach(function (x) { x.dataset.etat = 'ok'; x.textContent = 'Retour enregistré · ' + libelle; });
            });
            return;
        }
        var v = e.target.closest('[data-viser]');
        if (v && plans[v.dataset.theme]) { C.cibler(plans[v.dataset.theme], v.dataset.viser); rafraichir(plans[v.dataset.theme]); return; }
        var x = e.target.closest('[data-role="exporter"]');
        if (x) { exporter(x.closest('.hp-res-theme')); }
    });
    // Listes de choix : un choix dans la liste s'applique aussitôt ; une saisie, à Entrée ou en quittant le champ.
    racine.addEventListener('input', function (e) {
        var champ = e.target.closest('[data-choix]');
        if (champ && (!e.inputType || e.inputType === 'insertReplacementText')) { appliquerChoix(champ); }
        else if (champ) { champ.removeAttribute('aria-invalid'); }
    });
    racine.addEventListener('change', function (e) { var champ = e.target.closest('[data-choix]'); if (champ) { appliquerChoix(champ, true); } });
    function exporter(sec) {
        var plan = role(sec, 'plan'), copie = plan.cloneNode(true), boite = plan.getBoundingClientRect();
        copie.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
        copie.setAttribute('width', Math.round(boite.width));
        copie.setAttribute('height', Math.round(boite.height));
        var fond = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        (plan.getAttribute('viewBox') || '0 0 100 100').split(' ').forEach(function (v, i) { fond.setAttribute(['x', 'y', 'width', 'height'][i], v); });
        fond.setAttribute('fill', getComputedStyle(document.documentElement).getPropertyValue('--hp-carte-fond').trim());
        copie.insertBefore(fond, copie.firstChild);
        var lien = document.createElement('a');
        lien.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copie)], { type: 'image/svg+xml' }));
        lien.download = 'plan_' + poste.dataset.projet + '_' + sec.id.replace('theme-', '') + '.svg';
        document.body.appendChild(lien);
        lien.click();
        lien.remove();
        setTimeout(function () { URL.revokeObjectURL(lien.href); }, 1000);
    }

    // ---------- Sommaire : entrée active au défilement ----------
    var entrees = Array.prototype.slice.call(racine.querySelectorAll('.hp-res-nav__entree'));
    var mobile = window.matchMedia('(max-width: 991.98px)');
    function suivre() {
        if ($('resContenu').hidden) { return; }
        var actif = entrees[0];
        entrees.forEach(function (a) { var c = $(a.dataset.cible); if (c && c.getBoundingClientRect().top < 170) { actif = a; } });
        entrees.forEach(function (a) {
            a.classList.toggle('is-actif', a === actif);
            if (a === actif) { a.setAttribute('aria-current', 'true'); } else { a.removeAttribute('aria-current'); }
        });
        if (mobile.matches && actif) {
            var bande = actif.closest('.hp-res-nav');
            bande.scrollLeft = Math.max(0, actif.offsetLeft - 16);
        }
    }
    window.addEventListener('scroll', suivre, { passive: true });
}());
