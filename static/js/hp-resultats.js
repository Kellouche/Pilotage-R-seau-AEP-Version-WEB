/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-24
 * Objet : Vue résultats lue comme une décision (gabarit simulation_v2/_resultats.html) :
 *         barre latérale (pastille d'état et chiffre clé), 1. Décision, 2. Diagnostic (pressions,
 *         vitesses, chemins critiques : constat → preuve → détail → implications ; listes de choix
 *         des nœuds et conduites hors plage, courbe à l'échelle de l'élément), 3. Leviers
 *         (actions par horizon avec retour terrain, variantes, thèses), 4. Fiabilité.
 *         Lecture seule : résultats publiés par « hp:resultats » (loadResults), réseau par
 *         « hp:reseau » (hp-poste.js). Données dérivées : hp-resultats-donnees.js ; plans :
 *         hp-carte.js ; graphiques : hp-analyse.js ; retour terrain : écran « Données terrain »
 *         de l'atelier (hp-terrain.js), ouvert sur les éléments de l'action.
 *         Chaque chiffre est calculé à partir des résultats.
 */
(function () {
    'use strict';

    var racine = document.getElementById('resultats');
    var poste = document.querySelector('.hp-poste');
    if (!racine || !poste || !window.HPCarte || !window.HPAnalyse) { return; }
    var A = window.HPAnalyse, O = A._outils, C = window.HPCarte, fr = A.fr, num = A.nombre, esc = A.texte;
    var $ = function (id) { return document.getElementById(id); };
    var resultats = null, reseau = null, rendu = false, derniers = null;

    var STATUT = { OK: ['ok', 'Conforme', 'fa-circle-check'], ALERTE: ['warn', 'Vigilance', 'fa-triangle-exclamation'], CRITIQUE: ['crit', 'Critique', 'fa-circle-xmark'] };
    function statut(code) { return STATUT[String(code || '').toUpperCase()] || ['neutre', 'Non évalué', 'fa-minus']; }
    var ETATS = { crit: 'critique', warn: 'vigilance', ok: 'conforme', neutre: 'information' };
    var HORIZONS = [['immediat_0_24h', 'I', 'Immédiat', '0 à 24 h'], ['court_terme_1_7j', 'C', 'Court terme', '1 à 7 jours'], ['structurel_plus_7j', 'S', 'Structurel', 'au-delà de 7 jours']];
    var THEMES = { pressions: 'Pressions', vitesses: 'Vitesses', chemins: 'Chemins critiques' };
    var DONNEES = { releves_concordants: 'Accord entre relevés et calcul (tolérances CWMAG)', inp_model: 'Modèle EPANET (.inp)', pressure_timeseries_min_3_points: 'Série de pression mesurée (au moins 3 points)', inlet_flow_timeseries: 'Série de débit entrant', hourly_demand_pattern: 'Profil horaire de demande' };
    var ICONES = { 'Agent Pression': 'fa-gauge', 'Agent Énergie': 'fa-bolt', 'Agent Hydraulicien': 'fa-water', 'Coordinateur': 'fa-scale-balanced' };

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
    /* Statut du calcul, couleur et mot ensemble ; « Vigilance » s'il est conforme mais qu'un élément est en défaut. */
    function etatCalcul(code, defauts) {
        var st = statut(code);
        return defauts && st[0] === 'ok' ? STATUT.ALERTE : st;
    }
    function etatTheme(sec, etat, libelle) { var e = role(sec, 'etat'); e.dataset.etat = etat; e.textContent = libelle; }

    // Geste principal d'une action immédiate, pour distinguer deux priorités sur le même problème.
    var GESTES = [[/recherche de fuite|contr[ôo]le fuite/i, 'recherche de fuite'], [/purge/i, 'purge'], [/rinçage/i, 'rinçage'],
        [/consigne/i, 'consigne'], [/sectorisation/i, 'sectorisation'], [/sollicitation/i, 'sollicitation'], [/renforcement/i, 'renforcement'], [/vannes?/i, 'vannes']];
    function geste(phrase) {
        for (var i = 0; i < GESTES.length; i++) { if (GESTES[i][0].test(phrase)) { return GESTES[i][1]; } }
        return '';
    }

    var lectureSeule = Boolean((document.querySelector('.hp-poste') || { dataset: {} }).dataset.lecture);
    /* Un seul écran de saisie : « Données terrain » de l'atelier, ouvert sur les éléments de l'action. */
    function boutonRetour(a) {
        var etat = '<span class="hp-res-retour-etat" data-code="' + a.code + '"></span>';
        return lectureSeule ? etat : etat + '<a class="btn btn-outline-secondary btn-sm" data-retour="' + a.code + '" href="' + esc(poste.dataset.urlAtelier + '#donnees'
            + (a.elements.length ? '=' + a.elements.map(encodeURIComponent).join(',') : '')) + '"><i class="fas fa-clipboard-check" aria-hidden="true"></i> Retour terrain</a>';
    }
    /* Relevés enregistrés pour les éléments de chaque action. */
    function lireReleves() {
        fetch('/donnees_terrain/' + encodeURIComponent(poste.dataset.projet)).then(function (r) { return r.ok ? r.json() : null; }).then(function (recu) {
            if (!recu || !recu.success || !derniers) { return; }
            derniers.actions.forEach(function (a) {
                var n = recu.mesures.filter(function (m) { return a.elements.indexOf(String(m.element)) >= 0; }).length;
                racine.querySelectorAll('.hp-res-retour-etat[data-code="' + a.code + '"]').forEach(function (x) {
                    x.dataset.etat = n ? 'ok' : '';
                    x.textContent = n ? fr(n) + ' ' + pluriel(n, 'relevé enregistré', 'relevés enregistrés') : (a.elements.length ? 'Aucun relevé' : '');
                });
            });
        }).catch(function () { /* l'état des relevés reste vide ; le bouton fonctionne */ });
    }
    window.addEventListener('pageshow', function (e) { if (e.persisted) { lireReleves(); } });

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
        var instant = d.heures.length === 1;
        $('resInstant').hidden = !instant;
        var pas = A.messagePas((d.r.simulation_metadata || {}).pas_calcul);
        $('resPas').hidden = !pas;
        if (pas) {
            $('resPas').dataset.etat = pas.etat;
            $('resPasTexte').innerHTML = '<strong>' + esc(pas.titre) + '</strong> ' + esc(pas.texte);
        }
        var partout = !instant && service.steps_total && service.steps_non_ok === service.steps_total;
        $('resVerdictPhrase').textContent = touches.length
            ? 'Le réseau ne respecte pas les critères de service : ' + touches.join(' et ') + ' sortent des plages admissibles' + (instant ? " à l'instant simulé." : partout ? ' à chaque pas de temps simulé.' : ' sur une partie de la période simulée.')
            : 'Le réseau respecte les critères de service ' + (instant ? "à l'instant simulé." : 'sur toute la période simulée.');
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
                + '<div class="hp-res-priorite__pied">' + boutonRetour(a) + '</div>';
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
    var heure = window.HPLecture.heure;
    /* Unité du modèle : conversion toujours annoncée ; un calcul antérieur à la conversion est à relancer. */
    function noteUnites(d) {
        if (!d || !d.unitesUs) { return ''; }
        return d.unitesConverties ? '. Modèle en unités américaines, converti en unités métriques.'
            : '. Calcul ancien en unités américaines (pieds, psi), non converti : relancez le calcul.';
    }
    function dureeTexte(v) { return isFinite(v) ? fr(v) + ' h' : 'régime permanent'; }
    function montrerElement(sec, theme, e, series, liste, lo, hi, unite, svg, options) {
        var dec = unite === 'm' ? 1 : 2, L = window.HPLecture;
        role(sec, 'choisi').textContent = e.id;
        // Repère applicable à cet élément : le seuil des abonnés ne vaut pas partout (hp-lecture.js).
        var lecture = theme === 'pressions' ? L.pression(derniers.lecture, e.id) : L.vitesse(derniers.lecture, e.id);
        if (lecture) { lo = lecture.repere.min; hi = lecture.repere.max; options = Object.assign({}, options, { libelleSeuilMin: lecture.repere.libelleSeuilMin, libelleSeuilMax: lecture.repere.libelleSeuilMax }); }
        L.afficher(role(sec, 'lecture'), lecture);
        var m = A.courbe(role(sec, 'courbe'), series[e.id], derniers.heures, lo, hi, unite, options);
        var jumeaux = liste.filter(function (x) { return x !== e && memeSerie(series[x.id], series[e.id]); }).map(function (x) { return x.id; });
        role(sec, 'resume').innerHTML = m
            ? (m.permanent
                ? 'régime permanent : <strong>' + fr(m.min, dec) + ' ' + unite + '</strong> (un seul instant simulé)'
                : fr(m.min, dec) === fr(m.max, dec) ? 'constante : <strong>' + fr(m.min, dec) + ' ' + unite + '</strong> toute la période'
                : 'min <strong>' + fr(m.min, dec) + ' ' + unite + '</strong> à ' + heure(m.heureMin) + ' · max <strong>' + fr(m.max, dec) + ' ' + unite + '</strong> à ' + heure(m.heureMax))
              + (options && options.note ? options.note : '')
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
        var sec = $('theme-pressions'), s = d.s, nb = d.noeuds.length, lim = d.r.limites_pression;
        var st = etatCalcul(d.summary.pressure_status, d.horsP.length), etat = st[0];
        nb = d.abonnes.length;
        var periode = d.totalH > 0 ? 'au cours de la période' : "à l'instant simulé";
        var pendant = d.totalH > 0 ? 'pendant toute la période' : "à l'instant simulé";
        etatTheme(sec, etat, st[1]);
        var part = d.horsA.length / (nb || 1), k = d.autresP.length, negatifs = d.autresP.filter(function (n) { return n.etat === 'crit'; }).length;
        role(sec, 'phrase').textContent = (d.horsA.length
            ? (d.surP > d.sousA ? 'Surpression ' : 'Sous-pression ') + (part > 0.5 ? 'étendue' : 'localisée') + ' : ' + majorite(part) + ' ' + d.nomsP + ' sortent de la plage ' + fr(s.min) + ' à ' + fr(s.max) + ' m ' + periode + ' (' + fr(d.sousA) + ' en dessous, ' + fr(d.surP) + ' au-dessus).'
            : 'Les ' + d.nomsP + ' restent entre ' + fr(s.min) + ' et ' + fr(s.max) + ' m ' + periode + '.')
            + (k ? ' ' + fr(k) + ' ' + pluriel(k, 'point') + ' sans abonné ' + pluriel(k, 'est', 'sont') + ' aussi en défaut' + (negatifs ? ', dont ' + fr(negatifs) + ' en pression négative.' : '.') : '');
        role(sec, 'chiffres').innerHTML = d.pire
            ? chiffre(fr(d.pire.min, 1), ' m', 'pression minimale · ' + esc(d.pire.id) + (d.pire.abonne ? '' : ' (' + window.HPLecture.role(d.lecture, d.pire.id) + ')') + (isFinite(d.heurePire) ? ' à ' + heure(d.heurePire) : ''), d.pire.etat === 'crit' ? 'crit' : 'ok')
              + chiffre(fr(d.sousToujours), '', d.nomsP + ' sous ' + fr(s.min) + ' m ' + pendant, d.sousToujours ? 'crit' : 'ok')
              + (lim && lim.desservis_max ? chiffre(fr(lim.desservis_max.max_m, 1), ' m', 'pression maximale chez les abonnés · ' + esc(lim.desservis_max.id) + (lim.desservis_dessus ? ' · ' + fr(lim.desservis_dessus) + ' au-dessus de ' + fr(s.max) + ' m' : ''), lim.desservis_dessus ? 'warn' : 'ok')
                : chiffre(fr(d.maxP, 1), ' m', d.surP ? 'pression maximale · ' + fr(d.surP) + ' en surpression' : 'pression maximale · aucune surpression', d.surP ? 'warn' : 'ok'))
            : '';
        nav('theme-pressions', etat, fr(d.horsA.length) + '<small> / ' + fr(nb) + '</small>');
        var svg = preparerPlan(sec, 'pressions', modele, { mode: 'pression', rayon: 3.5, epaisseur: 2.2 });
        legende(role(sec, 'legende'), [['ok', 'Conforme'], ['crit', modele.seuils.bas], ['warn', modele.seuils.haut], ['reservoir', 'Réservoir, bâche']]);
        A.histogramme(role(sec, 'graphe'), d.abonnes.map(function (n) { return n.min < s.min ? n.min : n.max; }), 10,
            [[s.min, fr(s.min) + ' m'], [s.max, fr(s.max) + ' m']], 'm', function (a, b, c) { return b <= s.min ? c.sous : (a >= s.max ? c.sur : c.ok); });
        vide(sec, d.horsP.length ? '' : 'Aucun nœud ne sort de ses limites de pression ' + periode + '.');
        var api = A.tableau(role(sec, 'lignes'), role(sec, 'plus'), d.horsP, function (n) {
            var r = n.etat === 'douteux' ? 'altitude à vérifier' : window.HPLecture.role(d.lecture, n.id);
            return '<td><strong>' + esc(n.id) + '</strong>' + (r ? '<small class="hp-lecture__role">' + r + '</small>' : '') + '</td><td class="hp-col-num">' + fr(n.min, 1) + '</td><td class="hp-col-num">' + fr(n.max, 1) + '</td><td>' + A.barreDuree(n.h, d.totalH, n.etat === 'crit' ? 'crit' : 'warn') + '</td>';
        }, function (n) { montrerElement(sec, 'pressions', n, d.seriesP, d.horsP, s.min, s.max, 'm', svg, { note: noteUnites(d) }); });
        brancherChoix('pressions', d.horsP, api, pluriel(d.horsP.length, 'nœud'), function (n) { return 'min ' + fr(n.min, 1) + ' m · ' + (isFinite(n.h) ? fr(n.h) + ' h hors plage' : "hors plage à l'instant simulé"); });
        implications(sec, d, 'pressions');
    }

    function themeVitesses(d, modele) {
        var sec = $('theme-vitesses'), s = d.s, nb = d.liens.length;
        var st = etatCalcul(d.summary.velocity_status, d.horsV.length), etat = st[0];
        etatTheme(sec, etat, st[1]);
        role(sec, 'phrase').textContent = d.horsV.length
            ? (d.sousV.length ? 'Eau trop lente dans ' + majorite(d.sousV.length / (nb || 1)) + ' conduites : vitesse de pointe journalière sous le seuil d\'autocurage' : 'Vitesses suffisantes partout')
              + (d.surV.length ? ' ; ' + (d.surV.length / (nb || 1) > 0.1 ? 'des' : 'quelques') + ' tronçons dépassent le seuil haut.' : '.')
            : 'Toutes les conduites restent entre ' + fr(s.vmin, 1) + ' et ' + fr(s.vmax, 1) + ' m/s.';
        role(sec, 'chiffres').innerHTML = d.rapide
            ? chiffre(fr(d.sousV.length), '', 'conduites avec une vitesse de pointe sous le seuil d\'autocurage (' + fr(s.vmin, 1) + ' m/s)', d.sousV.length ? 'warn' : 'ok')
              + chiffre(fr(d.surV.length), '', 'conduites au-dessus du seuil haut (' + fr(s.vmax, 1) + ' m/s) au moins une heure', d.surV.length ? 'crit' : 'ok')
              + chiffre(fr(d.rapide.max, 2), ' m/s', 'vitesse de pointe maximale · ' + esc(d.rapide.id), d.rapide.max > s.vmax ? 'crit' : 'ok')
            : '';
        nav('theme-vitesses', etat, fr(d.sousV.length + d.surV.length) + '<small> / ' + fr(nb) + '</small>');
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
                { critiqueAuDessus: true, libelleSeuilMin: "seuil d'autocurage", libelleSeuilMax: 'seuil haut', note: noteUnites(d) });
        });
        brancherChoix('vitesses', d.horsV, api, pluriel(d.horsV.length, 'conduite'), function (l) {
            return 'pointe ' + fr(l.max, 2) + ' m/s · ' + dureeTexte(l.sous) + ' sous autocurage · ' + dureeTexte(l.dessus) + ' au-dessus';
        });
        implications(sec, d, 'vitesses');
    }

    function themeChemins(d, modele) {
        var sec = $('theme-chemins'), ids = Object.keys(d.chemins), nb = ids.length, g1 = d.goulots[d.ordreG[0]], s = d.s;
        var dn = function (g) { return (g.raison.match(/DN\d+/) || [''])[0] || (g.seg ? 'DN' + fr(g.seg.diameter_mm) : ''); };
        etatTheme(sec, nb ? 'warn' : 'ok', nb ? 'Vigilance' : 'Conforme');
        var pp = d.pertePrincipale;
        var conclusion = pp ? ' Vers ' + d.cheminMax + ', le chemin le plus défavorable, la conduite ' + pp.id + ' prend à elle seule '
            + fr(pp.perte, 1) + ' m des ' + fr(pp.total, 1) + ' m perdus (' + fr(pp.part * 100) + ' %).' : '';
        role(sec, 'phrase').textContent = nb
            ? 'Quelques conduites goulots concentrent les pertes de charge des chemins critiques ; la plus pénalisante est ' + g1.id + (dn(g1) ? ' (' + dn(g1) + ')' : '') + '.' + conclusion
            : 'Aucun chemin critique n\'a été produit par ce calcul.';
        role(sec, 'chiffres').innerHTML = nb
            ? chiffre(fr(nb), '', pluriel(nb, 'chemin analysé', 'chemins analysés') + ' depuis les sources', 'neutre')
              + chiffre(fr(d.chemins[d.cheminMax].total_head_loss_m, 1), ' m', 'perte de charge maximale · vers ' + esc(d.cheminMax), 'warn')
              + chiffre(fr(g1.cibles.length), '', pluriel(g1.cibles.length, 'chemin') + ' sur ' + fr(nb) + ' ' + pluriel(g1.cibles.length, 'a', 'ont') + ' ' + esc(g1.id) + ' pour goulot', 'warn')
            : '';
        nav('theme-chemins', nb ? 'warn' : 'ok', fr(d.ordreG.length) + '<small> ' + pluriel(d.ordreG.length, 'goulot') + '</small>');
        var svg = preparerPlan(sec, 'chemins', modele, { mode: 'neutre', rayon: 2.6, epaisseur: 1.8 });
        legende(role(sec, 'legende'), [['warn', 'Chemin critique'], ['crit', 'Conduite goulot'], ['lien', 'Autres conduites']]);
        ids.sort(function (a, b) { return num(d.chemins[b].total_head_loss_m, 0) - num(d.chemins[a].total_head_loss_m, 0); });
        /* Plan : tous les chemins en couleur, ceux que retient le filtre au premier plan, visée sur la conduite. */
        function montrerConduite(id, retenir) {
            var etats = {}, actifs = {};
            ids.forEach(function (cible) {
                var retenu = retenir(d.chemins[cible]);
                (d.chemins[cible].segments || []).forEach(function (sg) {
                    etats[sg.pipe_id] = d.goulots[sg.pipe_id] ? 'crit' : 'warn';
                    if (retenu) { actifs[sg.pipe_id] = true; }
                });
            });
            C.surligner(svg, etats, actifs);
            C.cibler(svg, id);
            rafraichir(svg);
        }
        var pertes = A.barres(role(sec, 'graphe'), d.pertesConduites, 'm', function (p) {
            montrerConduite(p.id, function (c) { return (c.segments || []).some(function (sg) { return sg.pipe_id === p.id; }); });
            svg.closest('.hp-res-scene').scrollIntoView({ block: 'nearest' });
        });
        vide(sec, nb ? '' : 'Aucun chemin critique à détailler.');
        // Ligne piézométrique du chemin choisi, pleine largeur sous le tableau des goulots.
        var detail = sec.querySelector('.hp-res-detail');
        var ancienBloc = role(sec, 'courbe-bloc');
        if (ancienBloc) { ancienBloc.remove(); }
        if (detail) { detail.classList.add('hp-res-detail--pleine'); }
        var bloc = document.createElement('div');
        bloc.className = 'hp-res-piezo';
        bloc.innerHTML = '<p class="hp-res-courbe__tete">Ligne piézométrique du chemin <span data-role="piezo-choix"></span></p>'
            + '<p class="hp-res-courbe__sous">charge et cote du terrain le long du chemin · seuil de pression traduit en charge</p>'
            + '<div class="hp-res-piezo__choix"><label for="piezo-chemin">Chemin</label>'
            + '<select id="piezo-chemin" class="form-select form-select-sm"></select></div>'
            + '<svg data-role="piezo" role="img" aria-label="Ligne piézométrique du chemin critique"></svg>'
            + '<ul class="hp-res-scene__legende" data-role="piezo-legende"></ul>'
            + '<p class="hp-res-courbe__resume" data-role="piezo-source"></p>';
        if (detail) { detail.appendChild(bloc); }
        var selectPiezo = bloc.querySelector('select');
        var noeudsParId = {};
        (reseau.nodes || []).forEach(function (n) { noeudsParId[String(n.id)] = n; });
        var elevations = {}, charges = {};
        Object.keys(noeudsParId).forEach(function (id) {
            var noeud = noeudsParId[id], elevation = num(noeud.elevation, NaN), tete = num(noeud.head, NaN);
            elevations[id] = isFinite(elevation) ? elevation : tete;
            charges[id] = isFinite(tete) ? tete : elevation;
        });
        var trouveHeure = String(d.dr.critical_hour || '').match(/H\+([0-9.]+)/);
        var instant = trouveHeure ? num(trouveHeure[1], NaN) : NaN;
        selectPiezo.innerHTML = ids.map(function (k) {
            return '<option value="' + esc(k) + '">' + esc((d.chemins[k] || {}).source || '?') + ' vers ' + esc((d.chemins[k] || {}).target || k) + '</option>';
        }).join('');
        function dessinerPiezo(cle) {
            var chemin = d.chemins[cle] || {}, sourceId = String(chemin.source);
            var charge = num(charges[sourceId], NaN);
            var svgP = role(sec, 'piezo'), resumeP = role(sec, 'piezo-source'), listeP = role(sec, 'piezo-legende');
            role(sec, 'piezo-choix').textContent = (chemin.source || '?') + ' → ' + (chemin.target || '?');
            svgP.textContent = '';
            listeP.innerHTML = '';
            if (!isFinite(charge) || !window.HPAnalysePiezo) {
                resumeP.textContent = "Charge du réservoir d'origine indisponible pour ce chemin : ligne piézométrique non tracée.";
                return;
            }
            var donnees = window.HPAnalysePiezo.points(chemin, elevations, charge, s.min);
            window.HPAnalysePiezo.profil(svgP, donnees, { chargeSource: charge, instant: isFinite(instant) ? heure(instant) : '' });
            listeP.innerHTML = window.HPAnalysePiezo.legende(donnees, { min: s.min, max: s.max }).map(function (it) {
                return '<li><span class="hp-res-pastille-carte" style="background:' + it.couleur + '"></span>' + it.libelle + '</li>';
            }).join('');
            resumeP.textContent = 'Source : calcul analysé' + (isFinite(instant) ? ', ' + heure(instant) : '') + '.'
                + (donnees.notes.length ? ' ' + donnees.notes.join(' ') : '') + noteUnites(d);
        }
        selectPiezo.addEventListener('change', function () { dessinerPiezo(selectPiezo.value); });
        var cleDefaut = (window.HPAnalysePiezo && window.HPAnalysePiezo.choisirChemin(d.chemins, elevations, charges, s.min)) || ids[0];
        A.tableau(role(sec, 'lignes'), role(sec, 'plus'), d.ordreG.map(function (k) { return d.goulots[k]; }), function (g) {
            var causes = g.raison.replace(/Diamètre très faible \(DN\d+\)\s*\+?\s*/, '').split(' + ').filter(Boolean);
            return '<td><strong>' + esc(g.id) + '</strong></td><td>' + esc(dn(g) || '—') + '</td><td class="hp-col-num">' + fr(g.cibles.length) + '</td><td>' + esc(causes.join(' · ')) + '</td>';
        }, function (g) {
            dessinerPiezo(g.pire);
            selectPiezo.value = g.pire;
            pertes.deselectionner();
            montrerConduite(g.id, function (c) { return c.bottleneck_pipe === g.id; });
        });
        // Le chemin par défaut est le plus défavorable, comme en publication (le tableau a
        // d'abord sélectionné son premier goulot).
        dessinerPiezo(cleDefaut);
        selectPiezo.value = cleDefaut;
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
                    + '<p class="hp-res-action__texte">' + esc(a.texte) + '</p><div class="hp-res-action__pied">' + boutonRetour(a) + '</div>';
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
            return '<li><i class="fas ' + (ok ? 'fa-circle-check' : 'fa-circle-exclamation') + '" aria-hidden="true"></i><span>' + esc(DONNEES[k] || k) + '</span><small>' + (ok ? 'présente' : verifs[k].non_verifie ? esc(verifs[k].detail) : 'manquante' + (verifs[k].detail ? ' · ' + esc(verifs[k].detail) : '')) + '</small></li>';
        }).join('') || '<li class="hp-res-vide">Contrôle des données non disponible.</li>';
        nav('resDonnees', manque.length ? 'warn' : (cles.length ? 'ok' : 'neutre'), cles.length ? fr(cles.length - manque.length) + '<small> / ' + fr(cles.length) + '</small>' : '');

        var pc = d.dr.pumping_context || {}, meta = d.r.simulation_metadata || {};
        var recurrence = [p.seuil_recurrence_pression, p.seuil_recurrence_energie, p.seuil_recurrence_vitesse].every(function (v) { return v !== undefined; })
            ? fr(p.seuil_recurrence_pression) + ' / ' + fr(p.seuil_recurrence_energie) + ' / ' + fr(p.seuil_recurrence_vitesse) + ' %' : null;
        var paires = [
            ['Pression admissible', fr(d.s.min) + ' à ' + fr(d.s.max) + ' m'],
            ['Pression nominale des conduites', window.HPAvertissements.pn(d.r)],
            ['Vitesse admissible', fr(d.s.vmin, 1) + ' à ' + fr(d.s.vmax, 1) + ' m/s'],
            ['Récurrence P / E / V', recurrence],
            ['Pas de calcul', A.pasCalcul(p, meta, d.heures.length)],
            ['Scénario', p.scenario_name ? esc(A.scenario(p.scenario_name)) + (meta.scenario && isFinite(meta.scenario.demand_factor) ? ' · demande ×' + fr(meta.scenario.demand_factor, 2) : '') : null],
            ['Profil de demande', meta.pattern && meta.pattern.label ? esc(meta.pattern.label) : (p.profile ? esc(String(p.profile).toLowerCase()) : null)],
            ['Débit modifié', meta.modification_debit ? esc(window.HPDebitBilan.resume(meta.modification_debit)) : null],
            ['Durée simulée', meta.pattern && meta.pattern.label && meta.time_variation ? esc(meta.time_variation.label) : null],
            ['Alimentation', pc.mode ? esc(pc.mode) : null]
        ].filter(function (x) { return x[1]; });
        $('resHypothesesListe').innerHTML = paires.map(function (x) { return '<dt>' + x[0] + '</dt><dd>' + x[1] + '</dd>'; }).join('');
        nav('resHypotheses', 'neutre', '');

        var conf = d.di.confidence || {}, cr = d.di.curve_robustness || {};
        var etapes = manque.map(function (k) {
            if (k === 'releves_concordants' && (verifs[k] || {}).non_verifie) {
                return '<li>Relancer ce calcul<small>il date d\'avant le contrôle de l\'accord entre relevés et calcul</small></li>';
            }
            if (k === 'releves_concordants') {
                return '<li>Vérifier les relevés ou le modèle : ils ne concordent pas<small>tolérances CWMAG, détail dans « Données terrain »</small></li>';
            }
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
    function dateHeure(ts) { return ts.slice(8, 10) + '/' + ts.slice(5, 7) + '/' + ts.slice(0, 4) + ' ' + ts.slice(11, 16); }

    function rendreEntete(d) {
        var info = d.r.project_info || {}, ts = String(info.timestamp || '');
        var morceaux = [];
        if (ts.length >= 16) { morceaux.push(dateHeure(ts)); }
        // Comparaison plus ancienne : un simple lien, pour ne pas la mêler au calcul affiché.
        var autre = d.r.comparaison_enregistree, dernier = d.r.dernier_calcul;
        racine.querySelectorAll('[data-role="autre-resultat"]').forEach(function (lien) {
            lien.hidden = !autre && !dernier;
            if (autre) {
                lien.href = '?scenario=' + encodeURIComponent(autre.scenario);
                lien.textContent = 'Voir la comparaison du ' + dateHeure(autre.date);
            } else if (dernier) {
                lien.href = window.location.pathname;
                lien.textContent = 'Revenir au dernier calcul' + (dernier.date ? ' (' + dateHeure(String(dernier.date)) + ')' : '');
            }
        });
        if (d.p.scenario_name || info.scenario) { morceaux.push(A.scenario(d.p.scenario_name || info.scenario)); }
        if (d.totalH) { morceaux.push(fr(d.totalH) + ' h'); }
        var indicatif = (d.di.confidence || {}).status_data === 'indicatif_uniquement';
        $('resMeta').textContent = morceaux.join(' · ');
        $('resMode').hidden = !indicatif;
        $('resMetaMobile').textContent = morceaux.concat(indicatif ? ['mode indicatif'] : []).join(' · ');
    }

    // ---------- Comparaison des 4 scénarios (workflow auto) ----------
    var COULEURS_SCENARIOS = ['--hp-series-1', '--hp-series-2', '--hp-series-3', '--hp-series-4'];

    function remplirChoix(sel, ids) {
        if (!sel) { return; }
        sel.innerHTML = '';
        ids.sort().forEach(function (id) {
            var o = document.createElement('option');
            o.value = id;
            o.textContent = id;
            sel.appendChild(o);
        });
        sel.disabled = !ids.length;
    }

    function comparerCourbes(svg, series, heures, unite, lo, hi, noms) {
        if (!svg) { return; }
        svg.textContent = '';
        var W = 640, H = 230, g = 48, d = 12, t = 12, b = 28, n = 0;
        series.forEach(function (s) { n = Math.max(n, (s.valeurs || []).length); });
        if (!n) { return; }
        svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
        var hx = (heures && heures.length >= n) ? heures.slice(0, n) : Array.from({ length: n }, function (_, i) { return i; });
        var vals = [];
        series.forEach(function (s) { (s.valeurs || []).forEach(function (v) { if (isFinite(v)) { vals.push(v); } }); });
        if (isFinite(lo)) { vals.push(lo); }
        if (isFinite(hi)) { vals.push(hi); }
        if (!vals.length) { return; }
        var vmin = Math.min.apply(null, vals), vmax = Math.max.apply(null, vals);
        var marge = Math.max((vmax - vmin) * 0.08, 0.5);
        vmin -= marge; vmax += marge;
        var etendue = vmax - vmin, p = Math.pow(10, Math.floor(Math.log10(etendue))), r = etendue / p;
        var pas = (r <= 2 ? 0.5 : r <= 5 ? 1 : 2) * p;
        var X = function (i) { return g + i / Math.max(n - 1, 1) * (W - g - d); };
        var Y = function (v) { return t + (1 - (v - vmin) / (vmax - vmin || 1)) * (H - t - b); };
        var c = O.couleurs();
        for (var v0 = Math.ceil(vmin / pas) * pas; v0 <= vmax; v0 += pas) {
            O.el('line', { x1: g, x2: W - d, y1: Y(v0), y2: Y(v0), stroke: c.grille }, svg);
            O.etiquette(svg, g - 6, Y(v0) + 4, fr(Math.abs(v0) < pas / 1e6 ? 0 : v0, pas >= 1 ? 0 : (pas >= 0.1 ? 1 : 2)), 'end');
        }
        [0, 6, 12, 18, 23].forEach(function (i) {
            if (i >= n) { return; }
            O.etiquette(svg, X(i), H - b + 16, fr(hx[i], hx[i] % 1 ? 1 : 0) + ' h', 'middle');
        });
        O.el('line', { x1: g, x2: W - d, y1: H - b, y2: H - b, stroke: c.encre }, svg);
        [[lo, noms[0]], [hi, noms[1]]].forEach(function (s) {
            if (!isFinite(s[0]) || s[0] < vmin || s[0] > vmax) { return; }
            O.el('line', { x1: g, x2: W - d, y1: Y(s[0]), y2: Y(s[0]), stroke: c.encre, 'stroke-dasharray': '5 4' }, svg);
            O.etiquette(svg, W - d - 4, Y(s[0]) - 5, s[1] + ' ' + fr(s[0], 1) + ' ' + unite, 'end', c.encre);
        });
        series.forEach(function (s) {
            var pts = (s.valeurs || []).slice(0, n).map(function (v, i) {
                return isFinite(v) ? X(i).toFixed(1) + ',' + Y(v).toFixed(1) : null;
            }).filter(Boolean).join(' ');
            if (pts) { O.el('polyline', { points: pts, fill: 'none', stroke: s.couleur, 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg); }
        });
    }

    function rendreComparaison(d) {
        var bloc = $('resComparaison');
        if (!bloc) { return; }
        var workflow = (d.r || {}).workflow_auto || {};
        var comparaison = workflow.comparaison || {}, noms = Object.keys(comparaison);
        bloc.hidden = !noms.length;
        racine.querySelector('.hp-res-nav__entree[data-cible="resComparaison"]').hidden = !noms.length;
        if (!noms.length) { return; }
        var classement = {};
        (workflow.screening_summary || []).forEach(function (x) { classement[x.scenario] = x; });
        var legende = $('compareLegende'), couleurs = {};
        legende.innerHTML = '';
        noms.forEach(function (nom, i) {
            couleurs[nom] = O.jeton(COULEURS_SCENARIOS[i % COULEURS_SCENARIOS.length]);
            var info = classement[nom] || {}, ind = info.indicateurs || {}, li = document.createElement('li'), past = document.createElement('i');
            past.style.background = couleurs[nom];
            li.appendChild(past);
            li.appendChild(document.createTextNode(nom + (info.overall_status ? ' · ' + info.overall_status : '')
                + (isFinite(info.score) ? ' · gravité ' + fr(info.score, 1) + '/100' : '')
                + (isFinite(ind.service_pct) ? ' · service ' + fr(ind.service_pct, 1) + ' %' : '')));
            legende.appendChild(li);
        });
        var noeuds = {}, conduites = {};
        noms.forEach(function (nom) {
            Object.keys(comparaison[nom].pressions_serie || {}).forEach(function (id) { noeuds[id] = true; });
            Object.keys(comparaison[nom].vitesses_serie || {}).forEach(function (id) { conduites[id] = true; });
        });
        remplirChoix($('compareNoeud'), Object.keys(noeuds));
        remplirChoix($('compareConduite'), Object.keys(conduites));
        var heures = comparaison[noms[0]].heures || [];
        function dessiner() {
            var noeud = $('compareNoeud').value, conduite = $('compareConduite').value;
            // Repères et lecture propres au point choisi, comme sur les autres graphes (hp-lecture.js).
            var tracer = function (id, cle, grandeur, element, unite, lo, hi) {
                var lu = window.HPLecture.comparer(d.lecture, comparaison, element, grandeur), rep = lu ? lu.repere : { min: lo, max: hi };
                comparerCourbes($(id), noms.map(function (nom) {
                    return { nom: nom, couleur: couleurs[nom], valeurs: (comparaison[nom][cle] || {})[element] || [] };
                }), heures, unite, rep.min, rep.max, [rep.libelleSeuilMin || 'seuil min', rep.libelleSeuilMax || 'seuil max']);
                window.HPLecture.afficher($(id + 'Lecture'), lu);
            };
            tracer('comparePression', 'pressions_serie', 'pression', noeud, 'm', d.s.min, d.s.max);
            tracer('compareVitesse', 'vitesses_serie', 'vitesse', conduite, 'm/s', d.s.vmin, d.s.vmax);
        }
        $('compareNoeud').onchange = dessiner;
        $('compareConduite').onchange = dessiner;
        dessiner();
    }

    function scenarioAffiche(d) {
        var w = (d.r || {}).workflow_auto || {};
        var dispo = w.scenarios_disponibles || Object.keys(w.comparaison || {});
        var choisi = new URLSearchParams(window.location.search).get('scenario');
        if (choisi && dispo.indexOf(choisi) >= 0) { return choisi; }
        // Un calcul seul n'affiche que son propre scénario (en-tête), sans pastille de comparaison.
        return w.phase === 'screening_completed' ? (w.worst_scenario || '') : '';
    }

    function etiqueterScenario(nom) {
        document.querySelectorAll('.hp-res-theme__tete, .hp-res-horizon__tete').forEach(function (tete) {
            var ancien = tete.querySelector('.hp-res-scenario-chip');
            if (ancien) { ancien.remove(); }
            if (!nom) { return; }
            var chip = document.createElement('span');
            chip.className = 'hp-res-scenario-chip';
            chip.textContent = nom;
            tete.appendChild(chip);
        });
    }

    // ---------- Bandeau des résultats issus d'une comparaison de scénarios ----------
    function rendreScreening(d) {
        var zone = $('resScreening');
        if (!zone) { return; }
        var w = (d.r || {}).workflow_auto || {};
        if (w.phase !== 'screening_completed') { zone.hidden = true; return; }
        var pire = w.worst_scenario || '', ex = w.worst_scenarios_ex_aequo || [];
        var affiche = scenarioAffiche(d), dispo = w.scenarios_disponibles || Object.keys(w.comparaison || {});
        var liste = (w.screening_summary || []).map(function (x) {
            var ind = x.indicateurs || {};
            return '<li><b>' + esc(x.scenario) + '</b> · ' + esc(x.overall_status || '')
                + (isFinite(x.score) ? ' · gravité ' + fr(x.score, 1) + '/100' : '')
                + (isFinite(ind.service_pct) ? ' · service ' + fr(ind.service_pct, 1) + ' %' : '') + '</li>';
        }).join('');
        var nav = dispo.length > 1 ? '<nav class="hp-res-scenarios-nav" aria-label="Changer de scénario">'
            + dispo.map(function (x) {
                return '<a href="?scenario=' + encodeURIComponent(x) + '#resScreening"' + (x === affiche ? ' class="is-actif" aria-current="page"' : '') + '>' + esc(x) + '</a>';
            }).join('') + '</nav>' : '';
        var texteScenario = affiche
            ? 'Scénario affiché : <b>' + esc(affiche) + '</b>'
                + (affiche === pire ? ' · le plus défavorable' : ' · le plus défavorable est <b>' + esc(pire) + '</b>')
                + (ex.length > 1 && affiche === pire ? ' (ex æquo : ' + esc(ex.join(', ')) + ')' : '')
                + '. Les sections ci-dessous le détaillent.'
            : 'Comparaison des 4 scénarios disponible. Choisissez un scénario pour en voir le détail.';
        zone.innerHTML = '<div class="hp-res-screening__tete"><i class="fas fa-layer-group" aria-hidden="true"></i><div>'
            + '<p class="hp-res-screening__titre">Comparaison des 4 scénarios</p>'
            + '<p class="hp-res-screening__texte">' + texteScenario + '</p>'
            + '<p class="hp-res-screening__note">Indice de gravité : 0 = conforme, 100 = très dégradé (déficit de pression, service, vitesses, surpression).</p></div></div>'
            + '<ul class="hp-res-screening__liste">' + liste + '</ul>'
            + nav
            + '<a class="hp-res-screening__lien" href="#resComparaison">Voir les courbes comparées des 4 scénarios <i class="fas fa-arrow-right" aria-hidden="true"></i></a>';
        zone.hidden = false;
    }

    // ---------- Assemblage ----------
    function rendre() {
        if (rendu || !resultats || !reseau) { return; }
        rendu = true;
        var d = window.HPResultatsDonnees.deriver(resultats, reseau, A, HORIZONS), modele = C.preparer(reseau, resultats);
        derniers = d;
        lireReleves();   // réponse traitée après le rendu des actions
        preparerCadre(d);
        rendreEntete(d);
        rendreScreening(d);
        rendreDecision(d);
        window.HPDebitBilan.rendre($('resDebit'), (d.r.simulation_metadata || {}).modification_debit);
        window.HPResultatsReleves.rendre($('resReleves'), (d.r.simulation_metadata || {}).releves_terrain);
        window.HPAvertissements.rendreResultats(d.r, window.HPLecture.reseau(d.lecture));
        themePressions(d, modele);
        themeVitesses(d, modele);
        themeChemins(d, modele);
        if (window.HPOuvrages) {
            window.HPOuvrages.rendre($('theme-ouvrages'), d.r.ouvrages, {
                nav: nav, entree: racine.querySelector('.hp-res-nav__entree[data-cible="theme-ouvrages"]'),
                attendu: (reseau.nodes || []).some(function (n) { return n.type === 'tank'; }) || (reseau.links || []).some(function (l) { return l.type === 'pump'; })
            });
        }
        rendreComparaison(d);
        etiqueterScenario(scenarioAffiche(d));
        rendreLeviers(d);
        rendreFiabilite(d);
        $('resAttente').hidden = true;
        $('resContenu').hidden = false;
        suivre();
    }
    document.addEventListener('hp:resultats', function (e) { resultats = e.detail || null; rendre(); });
    document.addEventListener('hp:reseau', function (e) { reseau = e.detail || { nodes: [] }; rendre(); });

    // État du calcul (_scripts.html) : message exact sans résultat, avis discret quand les résultats sont antérieurs.
    var SANS_RESULTATS = {
        absent: 'Aucun résultat pour ce projet : lancez une simulation depuis l\'atelier.',
        scenario: 'Aucun résultat enregistré pour ce scénario.',
        erreur: 'Les résultats n\'ont pas pu être chargés : rechargez la page.'
    };
    document.addEventListener('hp:sans-resultats', function (e) {
        if (rendu) { return; }
        var enCours = e.detail.raison === 'absent' && e.detail.etat.status === 'running';
        $('resAttente').textContent = enCours
            ? 'Calcul en cours, aucun résultat encore enregistré : rechargez cette page quand il sera terminé.'
            : SANS_RESULTATS[e.detail.raison];
    });
    document.addEventListener('hp:etat-calcul', function (e) {
        var etat = e.detail || {}, avis = '';
        if (etat.status === 'running') {
            avis = 'Un nouveau calcul est en cours. Les résultats affichés sont ceux du calcul précédent.';
        } else if (etat.resultats_anterieurs) {
            avis = (etat.status === 'cancelled' ? 'Le dernier calcul a été arrêté.'
                : (etat.status === 'interrupted' ? 'Le dernier calcul a été interrompu.' : 'Le dernier calcul a échoué.'))
                + ' Les résultats affichés sont ceux du dernier calcul terminé.';
        }
        $('resAvis').textContent = avis;
        $('resAvis').hidden = !avis;
    });

    // ---------- Interactions : visée sur le plan, export SVG ----------
    racine.addEventListener('click', function (e) {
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
