/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-24
 * Objet : Note de résultats (templates/report.html) — remplissage à partir des résultats réels :
 *         /get_project_results/<projet>, /network_data/<projet> et /galerie/<projet>/figures.
 *         Mêmes dérivations que la page de résultats (hp-resultats.js) : aucun chiffre saisi à la
 *         main. Figures : plan des pressions (version papier pour l'impression), enveloppe horaire du
 *         réseau, courbe du nœud le plus défavorable. Actions regroupées quand seul l'élément change.
 */
(function () {
    'use strict';
    var racine = document.getElementById('note');
    if (!racine || !window.HPAnalyse || !window.HPCarte) { return; }
    var A = window.HPAnalyse, C = window.HPCarte, fr = A.fr, num = A.nombre, esc = A.texte;
    var projet = racine.dataset.projet, P = encodeURIComponent(projet);
    var $ = function (id) { return document.getElementById(id); };
    var STATUT = { OK: ['ok', 'Conforme'], ALERTE: ['warn', 'Vigilance'], CRITIQUE: ['crit', 'Critique'] };
    var HORIZONS = [['immediat_0_24h', 'Immédiat', '0 à 24 h'], ['court_terme_1_7j', 'Court terme', '1 à 7 jours'], ['structurel_plus_7j', 'Structurel', 'au-delà de 7 jours']];
    var DONNEES = { releves_concordants: 'Accord entre relevés et calcul (tolérances CWMAG)', inp_model: 'Modèle EPANET (.inp)', pressure_timeseries_min_3_points: 'Série de pression mesurée', inlet_flow_timeseries: 'Série de débit entrant', hourly_demand_pattern: 'Profil horaire de demande' };
    var EFFICACITE = { efficace: 'efficace', partiellement_efficace: 'partiellement efficace', inefficace: 'inefficace' };
    var pluriel = function (n, m, mp) { return n > 1 ? (mp || m + 's') : m; };
    var statut = function (c) { return STATUT[String(c || '').toUpperCase()] || ['neutre', 'Non évalué']; };
    // Plusieurs propositions de même modèle : « sur 4 éléments » s'il n'y a qu'un élément par phrase,
    // sinon le premier cas en entier suivi du nombre de cas semblables.
    var resumer = function (modele, n, textes) {
        if ((modele.match(/\{\}/g) || []).length === 1) { return modele.replace('{}', fr(n) + ' éléments'); }
        var autres = textes.length - 1;
        return textes[0] + ' — et ' + fr(autres) + ' ' + pluriel(autres, 'cas semblable', 'cas semblables') + '.';
    };
    var L = window.HPLecture, heure = L.heure;
    var dateFr = function (ts) { ts = String(ts || ''); return ts.length >= 16 ? ts.slice(8, 10) + '/' + ts.slice(5, 7) + '/' + ts.slice(0, 4) + ' ' + ts.slice(11, 16) : ''; };
    var lire = function (url) { return fetch(url, { headers: { Accept: 'application/json' } }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); };

    document.querySelectorAll('[data-note="imprimer"]').forEach(function (b) { b.addEventListener('click', function () { window.print(); }); });
    brancherAudit();

    var SCENARIO = new URLSearchParams(window.location.search).get('scenario');
    var vide = 'sansResultats' in $('note').dataset && !SCENARIO;   // projet jamais calculé : rien à demander
    Promise.all([vide ? null : lire('/get_project_results/' + P + (SCENARIO ? '?scenario=' + encodeURIComponent(SCENARIO) : '')), lire('/network_data/' + P), lire('/galerie/' + P + '/figures')]).then(function (r) {
        var R = r[0] || {}, sim = R.simulation || {};
        if (!sim.node_pressure_stats || !(sim.time_hours || []).length) {
            $('noteEtat').textContent = 'Aucun résultat de calcul pour ce projet : lancez une simulation depuis l\'atelier, puis revenez à la note.';
            return;
        }
        remplir(R, r[1] || {}, r[2]);
        $('noteEtat').hidden = true;
        $('noteCorps').hidden = false;
        suivreSommaire();
        document.documentElement.dataset.notePrete = '1';
    });

    function remplir(R, RESEAU, GALERIE) {
        if (window.HPPlans) { window.HPPlans.adopter(RESEAU); }
        var noteUnites = !RESEAU.unites_us ? '' : ((R.simulation || {}).unites_converties
            ? ' Modèle en unités américaines, converti en unités métriques.'
            : ' Calcul ancien en unités américaines (pieds, psi), non converti : relancez le calcul.');
        var sim = R.simulation || {}, p = R.params_used || {}, dr = R.desktop_result || {}, di = R.decision_intelligence || {}, sum = R.summary || {};
        var s = { min: num(p.seuil, NaN), max: num(p.seuil_max, NaN), vmin: num(p.seuil_vitesse_min, NaN), vmax: num(p.seuil_vitesse_max, NaN) };
        var heures = (sim.time_hours || []).map(Number), totalH = heures.length ? heures[heures.length - 1] - heures[0] : 0;

        // ---------- Données dérivées : celles de la page de résultats (hp-resultats-donnees.js) ----------
        var D = window.HPResultatsDonnees.deriver(R, RESEAU, A, [['', 'I', '', '']]), lecture = D.lecture;
        var tp = D.seriesP, noeuds = D.noeuds, abonnes = D.abonnes, nomsP = D.nomsP, sousToujours = D.sousToujours;
        var pire = D.pire, heurePire = D.heurePire, liens = D.liens, surV = D.surV, sousV = D.sousV, rapide = D.rapide;
        var chemins = dr.critical_paths_analysis || sim.critical_paths_analysis || {};
        var trajets = window.HPChemins.preparer(D, RESEAU);   // mêmes points que la page de résultats (ADR 0018)
        var conf = di.confidence || {}, rd = dr.decision_data_readiness || {}, manque = rd.missing_inputs || [];
        var indicatif = conf.status_data === 'indicatif_uniquement';
        var st = statut(sum.overall_status);

        // Actions regroupées quand seul l'élément visé change.
        var groupes = {}, nbProp = 0;
        HORIZONS.forEach(function (h) {
            var liste = [], idx = {};
            ((di.actions_by_horizon || {})[h[0]] || []).forEach(function (a) {
                var t = String((a && a.action) || a || '').trim(); if (!t) { return; }
                nbProp += 1;
                var lu = D.gabarit(t), m = lu.modele, ag = (a && a.agent_source) || '', k = m + '|' + ag;
                if (!idx[k]) { idx[k] = { modele: m, elements: [], agent: ag, textes: [] }; liste.push(idx[k]); }
                idx[k].textes.push(t);
                lu.elements.forEach(function (e) { if (idx[k].elements.indexOf(e) < 0) { idx[k].elements.push(e); } });
            });
            groupes[h[0]] = liste;
        });
        var nbImmediat = groupes.immediat_0_24h.length;

        // ---------- En-tête ----------
        var info = R.project_info || {}, date = dateFr(info.timestamp);
        var scen = A.scenario(p.scenario_name || info.scenario) || '—';
        var niveau = { low: 'faible', medium: 'moyenne', high: 'élevée' }[conf.level] || '';
        $('noteSurtitre').textContent = 'Note de résultats' + (date ? ' · calcul du ' + date : '');
        $('noteTitre').innerHTML = 'Résultats de simulation <span>— ' + esc(info.name || projet) + '</span>';
        $('noteFiche').innerHTML = [
            ['Scénario', esc(scen) + ' · ' + fr(totalH) + ' h'],
            ['Critères', fr(s.min) + ' à ' + fr(s.max) + ' m · ' + fr(s.vmin, 1) + ' à ' + fr(s.vmax, 1) + ' m/s'],
            ['Mode', indicatif ? 'Indicatif' : 'Décisionnel', indicatif ? 'warn' : ''],
            ['Confiance', isFinite(num(conf.score, NaN)) ? fr(num(conf.score, NaN)) + ' / 100' + (niveau ? ' (' + niveau + ')' : '') : 'Non évaluée']
        ].map(function (x) { return '<div><dt>' + x[0] + '</dt><dd' + (x[2] ? ' data-etat="' + x[2] + '"' : '') + '>' + x[1] + '</dd></div>'; }).join('');
        $('voletOrigine').textContent = 'Générée à partir du calcul' + (date ? ' du ' + date : '') + ' (scénario ' + String(scen).toLowerCase() + '). Elle reprend les chiffres de la page de résultats.';
        $('notePied').textContent = (info.name || projet) + (date ? ' · calcul du ' + date : '');

        // ---------- 1. Conclusion ----------
        var phrases = [];
        if (pire && D.horsA.length) { phrases.push(fr(D.horsA.length) + ' ' + nomsP + ' sur ' + fr(abonnes.length) + ' sortent de la plage ' + fr(s.min) + ' à ' + fr(s.max) + ' m au moins une heure, dont ' + fr(sousToujours) + ' restent sous ' + fr(s.min) + ' m toute la période ; pression minimale ' + fr(pire.min, 1) + ' m (' + esc(pire.id) + (pire.abonne ? '' : ', ' + L.role(lecture, pire.id)) + ' à ' + heure(heurePire) + ').'); }
        else if (abonnes.length) { phrases.push('Les ' + fr(abonnes.length) + ' ' + nomsP + ' restent dans la plage ' + fr(s.min) + ' à ' + fr(s.max) + ' m sur toute la période.'); }
        if (sousV.length || surV.length) { phrases.push(fr(sousV.length) + ' conduites ne dépassent jamais ' + fr(s.vmin, 1) + ' m/s (stagnation) et ' + fr(surV.length) + ' dépassent ' + fr(s.vmax, 1) + ' m/s au moins une heure.'); }
        var debit = (R.simulation_metadata || {}).modification_debit;
        if (debit) { phrases.push('Débit modifié pour ce calcul : ' + esc(window.HPDebitBilan.resume(debit)) + '.'); }
        if (indicatif) { phrases.push('Conclusion indicative : ' + fr(manque.length) + ' ' + pluriel(manque.length, 'donnée terrain manque', 'données terrain manquent') + '.'); }
        $('noteConclusion').dataset.etat = st[0];
        $('noteConclusion').innerHTML = '<p class="note-conclusion__mot">' + st[1] + '</p><p class="note-conclusion__texte">' + phrases.join(' ') + '</p>'
            + '<p class="note-conclusion__chiffre"><strong>' + fr(nbImmediat) + '</strong><span>' + pluriel(nbImmediat, 'action immédiate', 'actions immédiates') + '</span></p>';
        var lim = R.limites_pression, AV = window.HPAvertissements;
        AV.remplirListe($('noteAvertissementsListe'), $('noteAvertissements'), L.trier(AV.messages(R).concat(L.reseau(lecture))));
        var decision = String((dr.agent_conference || {}).coordinator_decision || '').replace(/^\[[^\]]*\]\s*/, '');
        $('noteDecision').innerHTML = decision ? '« ' + esc(decision) + ' »<cite>Décision du coordinateur des agents</cite>' : '';
        $('noteDecision').hidden = !decision;

        // ---------- 2. Indicateurs ----------
        var ligne = function (lib, val, crit, etat, mot) {
            return '<tr><td>' + lib + '</td><td class="num">' + val + '</td><td class="num crit">' + crit + '</td><td class="num"><span class="note-statut" data-etat="' + etat + '">' + mot + '</span></td></tr>';
        };
        var etatN = function (n, e) { return n ? [e || 'crit', 'Hors critère'] : ['ok', 'Conforme']; };
        var groupe = function (titre, detail) { return '<tr class="note-table__groupe"><th colspan="4">' + titre + '<small>' + detail + '</small></th></tr>'; };
        var lignes = '';
        if (pire) {
            // Le minimum du réseau est jugé au repère de ce point ; celui des abonnés, au seuil du projet.
            var lp = L.pression(lecture, pire.id), rolePire = L.role(lecture, pire.id), bas = rolePire && lp ? lp.repere.min : s.min;
            var abonne = rolePire ? D.pireA : null;
            var e0 = etatN(abonne && abonne.min < s.min), e1 = etatN(pire.min < bas), e2 = etatN(D.maxP > s.max, 'warn'), e3 = etatN(D.horsA.length), e4 = etatN(sousToujours), e5 = etatN(D.surP, 'warn'), e8 = etatN(D.autresP.length);
            lignes += groupe('Pressions', fr(noeuds.length) + ' jonctions' + (D.distinct ? ', dont ' + fr(abonnes.length) + ' desservies' : ''))
                + ligne('Pression minimale · ' + esc(pire.id) + ' à ' + heure(heurePire) + (rolePire ? ' (' + rolePire + ', sans abonné)' : ''), fr(pire.min, 1) + ' m', '≥ ' + fr(bas) + ' m', e1[0], e1[1])
                + (abonne ? ligne('Pression minimale chez les abonnés · ' + esc(abonne.id), fr(abonne.min, 1) + ' m', '≥ ' + fr(s.min) + ' m', e0[0], e0[1]) : '')
                + (lim && lim.desservis_max ? '' : ligne('Pression maximale' + (D.distinct ? ' chez les abonnés' : ''), fr(D.maxP, 1) + ' m', '≤ ' + fr(s.max) + ' m', e2[0], e2[1]))
                + ligne((D.distinct ? 'Nœuds desservis' : 'Jonctions') + ' hors plage au moins une heure', fr(D.horsA.length) + ' / ' + fr(abonnes.length), '0', e3[0], e3[1])
                + ligne((D.distinct ? 'Nœuds desservis' : 'Jonctions') + ' sous ' + fr(s.min) + ' m toute la période', fr(sousToujours) + ' / ' + fr(abonnes.length), '0', e4[0], e4[1])
                + (D.distinct ? ligne('Points sans abonné en défaut (pression négative' + ((lim || {}).pn ? ' ou PN dépassée' : '') + ')', fr(D.autresP.length) + ' / ' + fr(noeuds.filter(function (x) { return !x.abonne; }).length), '0', e8[0], e8[1]) : '')
                + (lim && lim.desservis_max ? lignesLimites(lim, ligne, etatN) : ligne((D.distinct ? 'Nœuds desservis' : 'Jonctions') + ' en surpression', fr(D.surP) + ' / ' + fr(abonnes.length), '0', e5[0], e5[1]));
        }
        if (rapide) {
            var e6 = etatN(rapide.max > s.vmax), e7 = etatN(surV.length);
            lignes += groupe('Vitesses', fr(liens.length) + ' conduites')
                + ligne('Vitesse maximale · ' + esc(rapide.id), fr(rapide.max, 2) + ' m/s', '≤ ' + fr(s.vmax, 1) + ' m/s', e6[0], e6[1])
                + ligne('Conduites au-delà de ' + fr(s.vmax, 1) + ' m/s au moins une heure', fr(surV.length) + ' / ' + fr(liens.length), '0', e7[0], e7[1])
                + ligne('Conduites jamais au-dessus de ' + fr(s.vmin, 1) + ' m/s', fr(sousV.length) + ' / ' + fr(liens.length), '0', sousV.length ? 'warn' : 'ok', sousV.length ? 'Stagnation' : 'Conforme');
        }
        if (trajets) {
            lignes += groupe('Chemins critiques', 'points les plus défavorables, à leur plus mauvaise heure')
                + window.HPChemins.indicateurs(trajets, s).map(function (x) { return ligne(esc(x.libelle), x.valeur, x.critere, x.etat, x.mot); }).join('');
        }
        $('noteIndicateurs').innerHTML = lignes;
        $('noteIndicPied').textContent = 'calculés sur ' + fr(heures.length) + ' instants';

        // ---------- 3. Figures ----------
        var figs = $('noteFigures'), n = 0;
        var figure = function (classe, contenu, carte) {
            n += 1;
            var f = document.createElement('figure');
            f.className = 'note-figure' + (classe ? ' ' + classe : '');
            f.innerHTML = '<div class="note-figure__cadre' + (carte ? ' note-figure__cadre--carte' : '') + '">' + contenu + '</div><figcaption><b>Figure ' + n + '.</b> </figcaption>';
            figs.appendChild(f);
            return f;
        };
        var legende = function (f, texte) { f.querySelector('figcaption').insertAdjacentHTML('beforeend', texte); };
        var modele = C.preparer(RESEAU, R);
        var f1 = figure('note-figure--large', '', true);
        var cadreFigure = f1.querySelector('.note-figure__cadre');
        var scenePlan = window.HPPlans ? window.HPPlans.scene('notePlanModele') : null;
        var svgEcran, svgPapier;
        if (scenePlan) {
            cadreFigure.appendChild(scenePlan);
            svgEcran = scenePlan.querySelector('[data-role="plan"]');
        } else {
            svgEcran = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            svgEcran.setAttribute('class', 'note-figure__ecran');
            cadreFigure.appendChild(svgEcran);
        }
        svgPapier = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svgPapier.setAttribute('class', 'note-figure__papier');
        svgPapier.setAttribute('aria-hidden', 'true');
        cadreFigure.appendChild(svgPapier);
        C.dessiner(svgEcran, modele, { mode: 'pression', rayon: 3.5, epaisseur: 2 });
        C.dessiner(svgPapier, modele, { mode: 'pression', rayon: 3.5, epaisseur: 2, palette: '--hp-carte-papier-' });
        var segmentsPlan = [];
        Object.keys(chemins).forEach(function (k) { (chemins[k].segments || []).forEach(function (sg) { segmentsPlan.push(sg); }); });
        var unitePlan = window.HPPlans ? window.HPPlans.unite(RESEAU, segmentsPlan) : '';
        if (scenePlan && window.HPPlanOutils) {
            window.HPPlanOutils.equiper(scenePlan, svgEcran, window.HPPlans.cadre(RESEAU), unitePlan);
            window.HPPlanOutils.orner(svgPapier, unitePlan);
            var entreesLegende = [
                { libelle: 'Conforme', couleur: window.HPPlans.jeton('--hp-carte-ok') },
                { libelle: modele.seuils.bas, couleur: window.HPPlans.jeton('--hp-carte-crit') },
                { libelle: modele.seuils.haut, couleur: window.HPPlans.jeton('--hp-carte-warn') },
                { libelle: 'Réservoir, bâche', couleur: window.HPPlans.jeton('--hp-carte-reservoir'), forme: 'carre' }
            ];
            var notesPression = window.HPPlans && window.HPPlans.notesPression
                ? window.HPPlans.notesPression(noeuds.map(function (n) { return n.min; }))
                : [];
            notesPression.forEach(function (note) {
                entreesLegende.push({ libelle: note, note: true });
            });
            window.HPPlans.legende(scenePlan, entreesLegende);
        }
        legende(f1, 'Pression la plus défavorable de chaque nœud ' + (totalH > 0 ? 'sur ' + fr(totalH) + ' h' : "à l'instant simulé") + ' — rouge ' + modele.seuils.bas + ', orange ' + modele.seuils.haut + ', bleu : conforme ; carrés : réservoirs et bâches.'
            + (unitePlan !== 'm' ? ' Coordonnées sans unité vérifiée : échelle et orientation non garanties.' : ''));
        var f2 = figure('note-figure--large', '<svg role="img" aria-label="Enveloppe horaire des pressions du réseau"></svg>');
        var env = A.enveloppe(f2.querySelector('svg'), abonnes.map(function (x) { return tp[x.id]; }), heures, s.min, s.max, 'm');
        legende(f2, env ? (env.permanent
            ? 'Régime permanent (un seul instant simulé) : ' + fr(env.total) + ' ' + nomsP + ', minimum ' + fr(env.minCritique, 1) + ' m, médiane ' + fr(env.medianeCritique, 1) + ' m, maximum ' + fr(env.maxCritique, 1) + ' m ; ' + fr(env.horsCritique) + ' hors plage.'
            : 'Pression minimale (rouge), médiane et maximale des ' + fr(abonnes.length) + ' ' + nomsP + ' à chaque heure ; plage admise en vert. Heure la plus chargée : ' + heure(env.heureCritique) + ', ' + fr(env.horsCritique) + ' ' + nomsP + ' hors plage, médiane ' + fr(env.medianeCritique, 1) + ' m.') : 'Séries horaires indisponibles.');
        var fausses = ((R.limites_pression || {}).altitudes || {}).noeuds || [];
        f2.querySelector('figcaption').insertAdjacentHTML('beforeend', (fausses.length ? ' Non compris : ' + esc(fausses.slice(0, 3).join(', ')) + (fausses.length > 3 ? '…' : '') + ' (altitude à vérifier).' : '')
            + ' Source : calcul EPANET.' + noteUnites);
        function lireSous(fig, lu) {
            var bloc = document.createElement('div');
            bloc.className = 'hp-lecture hp-lecture--note';
            L.afficher(bloc, lu);
            fig.appendChild(bloc);
        }
        lireSous(f2, L.enveloppePression(lecture));
        if (pire) {
            var f3 = figure('note-figure--large', '<svg role="img" aria-label="Pression horaire du nœud le plus défavorable"></svg>');
            var l3 = L.pression(lecture, pire.id), r3 = l3 ? l3.repere : s;
            var m3 = A.courbe(f3.querySelector('svg'), tp[pire.id], heures, r3.min, r3.max, 'm', r3);
            legende(f3, m3 ? (m3.permanent
                ? 'Régime permanent : ' + fr(m3.min, 1) + ' m pour ' + esc(pire.id) + ' (un seul instant simulé).'
                : 'Pression horaire du nœud le plus défavorable, ' + esc(pire.id) + ' : ' + (fr(m3.min, 1) === fr(m3.max, 1) ? fr(m3.min, 1) + ' m toute la période' : 'de ' + fr(m3.min, 1) + ' m à ' + heure(m3.heureMin) + ' à ' + fr(m3.max, 1) + ' m à ' + heure(m3.heureMax)) + ' ; ' + (r3.libelleSeuilMin || 'seuil') + ' (' + fr(r3.min) + ' m) en pointillés.') : 'Série horaire indisponible.');
            f3.querySelector('figcaption').insertAdjacentHTML('beforeend', ' Source : calcul EPANET.' + noteUnites);
            lireSous(f3, l3);
        }
        if (noeuds.length && heures.length > 1) {
            var f4 = figure('note-figure--large', '', true);
            var cadre4 = f4.querySelector('.note-figure__cadre');
            var scene4 = window.HPPlans ? window.HPPlans.scene('notePlanModele') : null;
            if (scene4) {
                cadre4.appendChild(scene4);
                scene4.querySelector('.hp-res-scene__hud strong').textContent = 'Heures sous le seuil minimal par nœud';
                scene4.querySelector('.hp-res-scene__hud span').textContent = 'durée hors plage de chaque nœud';
                var svg4 = scene4.querySelector('[data-role="plan"]');
                var durees4 = {};
                noeuds.forEach(function (x) {
                    durees4[x.id] = { sous: x.sous, dessus: x.dessus, min: x.min, max: x.max };
                });
                var res4 = A.carteDurees(svg4, RESEAU, durees4, { min: s.min, max: s.max }, { total: totalH, unite: 'm' });
                window.HPPlans.legende(scene4, res4 ? res4.legende : []);
                if (window.HPPlanOutils) { window.HPPlanOutils.equiper(scene4, svg4, window.HPPlans.cadre(RESEAU), unitePlan); }
                legende(f4, 'Heures passées ' + modele.seuils.bas + ', par jonction ; anneau rouge : dépassement ' + modele.seuils.haut + '.'
                    + (unitePlan !== 'm' ? ' Coordonnées sans unité vérifiée : échelle et orientation non garanties.' : ''));
            } else {
                f4.remove();
            }
        }
        var nbGalerie = GALERIE && GALERIE.figures ? GALERIE.figures.length : null;
        if (nbGalerie !== null) {
            $('noteGalerieLien').textContent = 'Toutes les sorties graphiques (' + fr(nbGalerie) + ')';
            $('voletGalerie').innerHTML = '<i class="fas fa-images" aria-hidden="true"></i> Sorties graphiques (' + fr(nbGalerie) + ')';
        }

        // ---------- 4. Avis des agents ----------
        var theses = (dr.agent_theses || (dr.agent_conference || {}).theses || []).filter(function (t) { return t.agent !== 'Coordinateur'; });
        $('noteAgents').innerHTML = theses.map(function (t) {
            var prio = String(t.priorite || '').toLowerCase(), dl = function (k, v) { return v ? '<dt>' + k + '</dt><dd>' + esc(v) + '</dd>' : ''; };
            return '<div class="note-agent"><p class="note-agent__nom">' + esc(t.agent) + (prio ? '<span class="note-statut" data-etat="' + (prio === 'haute' ? 'crit' : 'warn') + '">Priorité ' + esc(prio) + '</span>' : '') + '</p>'
                + '<dl>' + dl('Constat', t.constat) + dl('Proposition', t.proposition) + dl('Impact', t.impact_attendu) + '</dl></div>';
        }).join('') || '<p class="note-p">Aucun avis d\'agent enregistré pour ce calcul.</p>';

        // ---------- 5. Actions ----------
        var tab = '';
        HORIZONS.forEach(function (h) {
            var g = groupes[h[0]], brut = ((di.actions_by_horizon || {})[h[0]] || []).length;
            tab += '<tr class="note-table__groupe"><th colspan="3">' + h[1] + '<small>' + h[2] + ' · ' + fr(brut) + ' ' + pluriel(brut, 'proposition') + (brut > g.length ? ' regroupées en ' + fr(g.length) : '') + '</small></th></tr>';
            tab += g.map(function (a) {
                // Une seule proposition : son texte d'origine ; plusieurs : le modèle commun, éléments à part.
                var t = a.textes.length === 1 ? a.textes[0] : resumer(a.modele, a.elements.length, a.textes);
                return '<tr><td>' + esc(t) + '</td><td><span class="note-elements">' + esc(a.elements.join(', ') || '—') + '</span></td><td>' + esc(a.agent.replace(/^Agent\s+/, '')) + '</td></tr>';
            }).join('') || '<tr><td colspan="3">Aucune action à cet horizon.</td></tr>';
        });
        $('noteActions').innerHTML = tab;
        $('noteActionsPied').textContent = fr(nbProp) + ' ' + pluriel(nbProp, 'proposition') + ' des agents';

        // ---------- 6. Fiabilité ----------
        var checks = rd.checks || {}, cles = Object.keys(checks);
        $('noteFiabPhrase').textContent = (isFinite(num(conf.score, NaN)) ? 'Indice de confiance ' + fr(num(conf.score, NaN)) + ' / 100' + (niveau ? ' (' + niveau + ')' : '') + '. ' + window.HPAnalyse.sensConfiance(conf) + ' ' : '')
            + (manque.length ? 'Le calcul repose sur le modèle et un profil de demande ; ' + fr(manque.length) + ' ' + pluriel(manque.length, 'série mesurée manque', 'séries mesurées manquent') + ' pour le passer en mode décisionnel.' : 'Toutes les données terrain attendues sont présentes.')
            + (num(conf.conflicts_count, 0) ? '' : ' Aucune contradiction entre agents.');
        $('noteDonnees').innerHTML = cles.map(function (k) {
            var ok = !!checks[k].ok;
            return '<li><i class="fas ' + (ok ? 'fa-circle-check' : 'fa-circle-exclamation') + '" aria-hidden="true"></i><span>' + esc(DONNEES[k] || k) + '</span><span>' + (ok ? 'présente' : 'manquante') + '</span></li>';
        }).join('') || '<li><span>Contrôle des données non disponible</span></li>';
        var meta = R.simulation_metadata || {}, pc = dr.pumping_context || {};
        $('noteHypotheses').innerHTML = [
            ['Pression admissible', fr(s.min) + ' à ' + fr(s.max) + ' m'],
            ['Pression nominale des conduites', AV.pn(R)],
            ['Vitesse admissible', fr(s.vmin, 1) + ' à ' + fr(s.vmax, 1) + ' m/s'],
            ['Pas de calcul', window.HPAnalyse.pasCalcul(p, meta, heures.length)],
            ['Scénario', scen + (meta.scenario && isFinite(meta.scenario.demand_factor) ? ' · demande ×' + fr(meta.scenario.demand_factor, 2) : '')],
            ['Profil de demande', meta.pattern && meta.pattern.label ? meta.pattern.label : (p.profile ? String(p.profile).toLowerCase() : null)],
            ['Débit modifié', meta.modification_debit ? window.HPDebitBilan.resume(meta.modification_debit) : null],
            ['Durée simulée', meta.pattern && meta.pattern.label && meta.time_variation ? meta.time_variation.label : null],
            ['Alimentation', pc.mode || null]
        ].filter(function (x) { return x[1]; }).map(function (x) { return '<li><span>' + x[0] + '</span><span>' + esc(x[1]) + '</span></li>'; }).join('');

        // ---------- 7. Retours terrain ----------
        var retours = [];
        try { retours = JSON.parse($('noteRetoursTerrain').textContent || '[]') || []; } catch (e) { retours = []; }
        var releves = (R.simulation_metadata || {}).releves_terrain || {}, lignesReleves = releves.lignes || [], nbReleves = releves.nombre || lignesReleves.length;
        var GRANDEURS = { pression: ['pression', 'm'], debit: ['débit', 'l/s'], debit_entrant: ['débit entrant', 'l/s'] };
        $('noteRetoursPied').textContent = nbReleves ? fr(nbReleves) + ' ' + pluriel(nbReleves, 'relevé') : '';
        $('noteRetours').innerHTML = (lignesReleves.length
            ? '<table class="note-table note-table--empile"><thead><tr><th scope="col">Élément</th><th scope="col">Relevé</th><th scope="col">Calculé</th></tr></thead><tbody>'
                + lignesReleves.map(function (l) {
                    var g = GRANDEURS[l.grandeur] || [l.grandeur, ''];
                    return '<tr><td>' + esc(l.element) + '<span class="note-elements">' + esc(g[0] + ', ' + dateFr(l.date_heure)) + '</span></td><td>' + fr(l.valeur, 1) + ' ' + g[1] + '</td><td>' + fr(l.calcule, 1) + ' ' + g[1] + '</td></tr>';
                }).join('') + '</tbody></table>'
                + (nbReleves > lignesReleves.length ? '<p class="note-p">Plus grands écarts, sur ' + fr(nbReleves) + ' relevés.</p>' : '')
            : '<p class="note-p">Aucun relevé terrain dans ce calcul. Les relevés saisis dans l\'écran « Données terrain » apparaissent ici au calcul suivant, face aux valeurs d\'EPANET.</p>')
            + (retours.length ? '<h3>Comptes rendus d\'intervention déjà enregistrés</h3>' + '<table class="note-table note-table--empile"><thead><tr><th scope="col">Action</th><th scope="col">Résultat observé</th><th scope="col">Efficacité</th></tr></thead><tbody>'
                + retours.slice().reverse().map(function (x) {
                    return '<tr><td>' + esc(x.action) + '<span class="note-elements">' + esc(dateFr(x.timestamp)) + (x.operator ? ' · ' + esc(x.operator) : '') + '</span></td><td>' + esc(x.observed_result || '—') + (x.notes ? '<span class="note-elements">' + esc(x.notes) + '</span>' : '') + '</td><td>' + esc(EFFICACITE[x.effectiveness] || 'non évaluée') + '</td></tr>';
                }).join('') + '</tbody></table>' : '');

        // ---------- Annexe ----------
        var trace = {}, ordre = [];
        (di.traceable_actions || []).forEach(function (t) {
            var lu = D.gabarit(String(t.action || '')), k = lu.modele + '|' + (t.expected_impact || '');
            if (!trace[k]) { trace[k] = { t: t, modele: lu.modele, elements: [], n: 0, textes: [] }; ordre.push(k); }
            trace[k].n += 1;
            trace[k].textes.push(String(t.action || ''));
            lu.elements.forEach(function (e) { if (trace[k].elements.indexOf(e) < 0) { trace[k].elements.push(e); } });
        });
        $('noteTrace').innerHTML = ordre.map(function (k) {
            var x = trace[k], t = x.t, txt = x.n === 1 ? String(t.action || '') : resumer(x.modele, x.elements.length, x.textes);
            return '<tr><td>' + esc(txt) + '<span class="note-elements">' + esc(t.agent_source || '') + (x.elements.length > 1 ? ' · ' + esc(x.elements.join(', ')) : '') + '</span></td><td>' + esc(t.expected_impact || '') + '</td><td>' + esc((t.evidence || []).join(' · ')) + '</td></tr>';
        }).join('') || '<tr><td colspan="3">Aucune action tracée.</td></tr>';
        var nbTrace = (di.traceable_actions || []).length;
        $('noteAnnexePied').textContent = fr(nbTrace) + ' ' + pluriel(nbTrace, 'action tracée', 'actions tracées') + (nbTrace > ordre.length ? ', regroupées en ' + fr(ordre.length) : '');
    }

    // Deux limites distinctes : service (abonnés) et pression nominale (conduites).
    function lignesLimites(lim, ligne, etatN) {
        var seuil = fr(lim.seuil_max_m) + ' m', a = etatN(lim.desservis_dessus, 'warn'), pn = lim.pn, c = pn ? etatN(pn.nb_dessus) : null;
        return ligne('Pression maximale chez les abonnés · ' + esc(lim.desservis_max.id), fr(lim.desservis_max.max_m, 1) + ' m', '≤ ' + seuil, a[0], a[1])
            + ligne('Nœuds desservis au-dessus de ' + seuil, fr(lim.desservis_dessus) + ' / ' + fr(lim.desservis), '0', a[0], a[1])
            + ligne('Points sans abonné au-dessus de ' + seuil + ' (sorties de pompe, amont des vannes…)', fr(lim.nb_sans_abonne), '—', 'neutre', 'Information')
            + (pn ? ligne('Conduites au-dessus de PN' + pn.bar + ' (' + fr(pn.limite_m) + ' m)', fr(pn.nb_dessus) + ' / ' + fr(pn.conduites), '0', c[0], c[1])
                : ligne('Conduites au-dessus de leur pression nominale', '—', 'PN non renseignée', 'neutre', 'Non vérifié'));
    }

    // ---------- Sommaire : section en cours de lecture ----------
    function suivreSommaire() {
        var liens = Array.prototype.slice.call(document.querySelectorAll('.volet-sommaire a'));
        var suivre = function () {
            var actif = liens[0];
            liens.forEach(function (a) { var c = document.querySelector(a.getAttribute('href')); if (c && c.getBoundingClientRect().top < 160) { actif = a; } });
            liens.forEach(function (a) { a.classList.toggle('is-actif', a === actif); });
        };
        window.addEventListener('scroll', suivre, { passive: true });
        suivre();
    }

    // ---------- Journal d'audit : téléchargement, ou message lisible s'il n'existe pas ----------
    function brancherAudit() {
        var bouton = $('exportAuditBtn'), message = $('exportAuditMessage');
        if (!bouton) { return; }
        bouton.addEventListener('click', function (e) {
            e.preventDefault();
            message.hidden = true;
            fetch(bouton.href).then(function (r) {
                if (!r.ok) { return r.text().then(function (t) { throw new Error(t || 'Journal indisponible'); }); }
                var nom = ((r.headers.get('Content-Disposition') || '').match(/filename="?([^";]+)"?/) || [])[1] || 'journal_audit_' + projet + '.txt';
                return r.blob().then(function (b) {
                    var a = document.createElement('a');
                    a.href = URL.createObjectURL(b); a.download = nom;
                    document.body.appendChild(a); a.click(); a.remove();
                    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
                });
            }).catch(function (err) {
                message.textContent = String(err.message || err).replace(/<[^>]*>/g, '').trim().slice(0, 240);
                message.hidden = false;
            });
        });
    }
}());
