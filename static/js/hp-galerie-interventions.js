/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-26
 * Objet : Carte des interventions de la galerie (window.HPInterventions) : où intervenir, quoi faire, pour quel défaut
 *         mesuré, dans quel ordre, et l'effet quand EPANET l'a calculé. Les actions, leurs codes et leur ordre sont ceux
 *         de la page de résultats (HPResultatsDonnees.deriver) ; les défauts viennent des séries du calcul ; l'effet,
 *         de la variante simulée. Sans intervention, la raison est écrite. Aucune valeur inventée, aucun calcul relancé.
 */
(function () {
    'use strict';

    var HORIZONS = {
        I: { libelle: 'Immédiat', delai: '0 à 24 h', couleur: '--hp-carte-crit' },
        C: { libelle: 'Court terme', delai: '1 à 7 jours', couleur: '--hp-carte-warn' },
        S: { libelle: 'Structurel', delai: 'au-delà de 7 jours', couleur: '--hp-carte-structurel' }
    };
    // Phrases d'agent qui constatent l'absence de défaut persistant : ce ne sont pas des interventions.
    var MAINTIEN = /pas de persistance majeure|^maintenir la (?:consigne|conduite actuelle)/i;
    var TRAVAIL = /^(\S+): (diamètre augmenté de .* \(calcul EPANET\)\.)$/;
    var NS = 'http://www.w3.org/2000/svg';

    function s(n) { return n > 1 ? 's' : ''; }
    function virgule(t) { return t.replace(/(\d)\.(\d)/g, '$1,$2'); }
    function majuscule(t) { return t.charAt(0).toUpperCase() + t.slice(1); }
    function phrase(t) { t = majuscule(t.trim()); return /[.!?]$/.test(t) ? t : t + '.'; }

    /* Ce qu'il y a à faire, sans le lieu ni le défaut (affichés à part). */
    function consigne(texte, elements, sansPompe) {
        var t = texte.replace(/^Agent [^:]+:\s*/, ''), deux = t.indexOf(':');
        if (deux > 0 && elements.some(function (e) { return t.slice(0, deux).indexOf(e) >= 0; })) { t = t.slice(deux + 1); }
        t = t.replace(/^\s*(?:déficit|excès|chute) [\d.,]+ m,\s*/i, '');
        // Consigne de vitesse d'une pompe proposée à un réseau qui n'en a pas (calculs antérieurs au 25/12/2026).
        if (sansPompe) { t = t.replace(/maintenir une consigne favorable \([^)]*\) et /i, ''); }
        t = t.replace(/\(H\+([\d.]+) -> H\+([\d.]+)\)/g, function (_, a, b) {
            return '(de ' + window.HPLecture.heure(Number(a)) + ' à ' + window.HPLecture.heure(Number(b)) + ')';
        });
        return phrase(virgule(t));
    }

    function defautPression(d, id, fr) {
        var n = d.noeuds.filter(function (x) { return x.id === id; })[0], lu = d.lecture ? window.HPLecture.pression(d.lecture, id) : null;
        if (!n || !lu) { return null; }
        var serie = (d.seriesP[id] || []).map(Number), heure = window.HPLecture.heure, r = lu.repere;
        var quand = function (v) { var i = serie.indexOf(v); return i < 0 || d.heures.length < 2 ? '' : ' à ' + heure(d.heures[i]); };
        var duree = function (h) { return isFinite(h) && h > 0 ? ' pendant ' + heure(h) : ''; };
        var min = Math.min.apply(null, serie), max = Math.max.apply(null, serie), textes = [];
        if (min < r.min) { textes.push('Pression minimale ' + fr(min, 1) + ' m' + quand(min) + ', sous ' + fr(r.min) + ' m' + duree(n.sous)); }
        if (max > r.max) { textes.push('Pression maximale ' + fr(max, 1) + ' m' + quand(max) + ', au-dessus de ' + fr(r.max) + ' m' + duree(n.dessus)); }
        if (textes.length) { return { hors: true, texte: textes.join(' ; ') + '.' }; }
        return { hors: false, texte: 'Pression de ' + fr(min, 1) + ' à ' + fr(max, 1) + ' m : ' + (n.abonne ? 'dans la plage du projet.' : 'aucun abonné en ce nœud, la plage de service ne s\'y applique pas.') };
    }

    function defautVitesse(d, conduites, fr) {
        if (!conduites.length) { return null; }
        var tri = conduites.slice().sort(function (a, b) { return b.max - a.max; }), plus = tri[0], v = fr(plus.max, plus.max < 0.01 ? 3 : 2) + ' m/s';
        var ou = tri.length > 1 ? 'dans les ' + tri.length + ' conduites raccordées' : 'dans la conduite ' + plus.id;
        if (plus.max < d.s.vmin) { return { hors: true, texte: 'Eau trop lente : ' + v + ' au plus ' + ou + ', pour ' + fr(d.s.vmin, 2) + ' m/s attendus en pointe.' }; }
        if (plus.max > d.s.vmax) { return { hors: true, texte: 'Vitesse de pointe ' + v + ' dans la conduite ' + plus.id + ', au-dessus de ' + fr(d.s.vmax, 2) + ' m/s.' }; }
        return { hors: false, texte: 'Vitesse de pointe ' + v + ' ' + ou + ' : dans la plage du projet en pointe.' };
    }

    /* Taux de temps hors plage de pression au nœud, avant et avec la variante ; null si le calcul ne l'a pas gardé. */
    function effetAuNoeud(d, id) {
        var futurs = d.dr.future_node_non_conformity;
        if (!futurs || futurs[id] === undefined) { return null; }
        var avant = (((d.dr.final_analysis || {}).node_non_conformity) || []).filter(function (x) { return String(x.node) === id; })[0];
        return avant ? { avant: Number(avant.rate_pct), apres: Number(futurs[id]) } : null;
    }

    /* Effet de la variante retenue, tel qu'EPANET l'a calculé. regles : nombre de règles du modèle simulé (null : inconnu). */
    function effetCalcule(d, regles) {
        var cf = (d.dr.kpis || {}).comparatif_futur || {}, taux = function (k, q) { return Number(((cf[k] || {})[q] || {}).mean_rate); };
        if (!cf.pressure || !cf.velocity || !isFinite(taux('pressure', 'future'))) { return null; }
        var contenu = [], ecartees = 0;
        (cf.future_actions || []).forEach(function (a) {
            var t = String(a), m = t.match(/multiplicateur global de demande réglé à ([\d.]+)/);
            if (/programmation horaire/.test(t) && !regles) { ecartees += 1; return; }
            contenu.push(m ? 'Demande de tout le réseau multipliée par ' + virgule(m[1]) + '.' : (/^\S+: /.test(t) ? virgule(t) : phrase(virgule(t))));   // un identifiant garde sa casse
        });
        return {
            nom: String(cf.selected_variant || '').replace(/^Variante \d+ - /, ''), contenu: contenu, ecartees: ecartees, verifie: regles === 0, gain: !!cf.has_gain,
            lignes: [
                { nom: 'Pression', avant: taux('pressure', 'current'), apres: taux('pressure', 'future') },
                { nom: 'Vitesse', avant: taux('velocity', 'current'), apres: taux('velocity', 'future') }
            ]
        };
    }

    /* Lieux classés, actions sans lieu, effet, et raison quand il n'y a aucun lieu où intervenir. */
    function analyser(d, reseau, regles) {
        var fr = window.HPAnalyse.fr, liens = (reseau || {}).links || [], bouts = {}, mesures = {}, noeuds = {};
        d.liens.forEach(function (l) { mesures[l.id] = l; });
        ((reseau || {}).nodes || []).forEach(function (n) { noeuds[n.id] = true; });
        liens.forEach(function (l) {
            [l.from, l.to].forEach(function (n) { if (mesures[l.id] && !mesures[l.id].ferme) { (bouts[n] = bouts[n] || []).push(mesures[l.id]); } });
        });
        var sansPompe = !liens.some(function (l) { return l.type === 'pump'; });
        var lieux = [], index = {}, generales = [], maintien = [];
        d.actions.forEach(function (g) {
            g.textes.forEach(function (texte) {
                var ids = d.gabarit(texte).elements, etape = { horizon: g.horizon, code: g.libelle, agent: g.agent, texte: consigne(texte, ids, sansPompe), source: texte };
                if (MAINTIEN.test(texte)) { maintien.push(etape); return; }
                if (!ids.length) { generales.push(etape); return; }
                var couloir = ids.length === 2 && texte.indexOf(ids[0] + '→' + ids[1]) >= 0;
                (couloir ? [ids] : ids.map(function (id) { return [id]; })).forEach(function (e) {
                    var cle = e.join('→');
                    if (!index[cle]) {
                        index[cle] = { cle: cle, ids: e, type: couloir ? 'couloir' : noeuds[e[0]] ? 'noeud' : 'lien', horizon: g.horizon, etapes: [] };
                        lieux.push(index[cle]);
                    }
                    if (!index[cle].etapes.some(function (x) { return x.texte === etape.texte; })) { index[cle].etapes.push(etape); }
                });
            });
        });
        // Travaux que l'agent a essayés dans EPANET (ADR 0036) : chacun est un lieu, avec son effet propre.
        (((d.dr.kpis || {}).comparatif_futur || {}).future_actions || []).forEach(function (a) {
            var m = String(a).match(TRAVAIL), lieu = m && index[m[1]];
            if (!m || noeuds[m[1]]) { return; }
            if (!lieu) { lieu = index[m[1]] = { cle: m[1], ids: [m[1]], type: 'lien', horizon: 'S', etapes: [] }; lieux.push(lieu); }
            lieu.calcule = true;
            lieu.etapes.push({ horizon: 'S', code: 'Travaux calculés', agent: 'Hydraulicien', texte: phrase(virgule(m[2])), source: String(a) });
        });
        lieux.forEach(function (l, i) {
            var tout = l.etapes.map(function (e) { return e.source; }).join(' '), id = l.ids[0];
            l.rang = i + 1;
            l.defauts = [];
            if (l.type === 'couloir') {
                var chute = tout.match(/chute ([\d.]+) m/);
                if (chute) { l.defauts.push({ hors: true, texte: 'Chute de pression de ' + virgule(chute[1]) + ' m entre ' + l.ids[0] + ' et ' + l.ids[1] + '.' }); }
            } else if (l.type === 'noeud') {
                if (/pression|déficit|excès/i.test(tout)) { l.defauts.push(defautPression(d, id, fr)); l.effet = effetAuNoeud(d, id); }
                if (/stagnation|rinçage|purge|vitesse/i.test(tout.replace(/\(vitesse [\d.]+\)/g, ''))) { l.defauts.push(defautVitesse(d, bouts[id] || [], fr)); }
            } else if (mesures[id]) { l.defauts.push(defautVitesse(d, [mesures[id]], fr)); }
            l.defauts = l.defauts.filter(Boolean);
        });
        var r = { lieux: lieux, generales: generales, maintien: maintien, effet: effetCalcule(d, regles), urgents: lieux.filter(function (l) { return l.horizon === 'I'; }).length, raison: '' };
        if (!lieux.length) { r.raison = raison(d, r, fr); }
        return r;
    }

    /* Pourquoi la carte ne montre aucun lieu : phrase tirée des mesures. */
    function raison(d, r, fr) {
        var nP = d.horsA.length, nV = d.horsV.length, plage = isFinite(d.s.min) && isFinite(d.s.max), bilan = [];
        if (!d.abonnes.length || !plage) { return 'Aucune intervention à montrer : ce calcul n\'a pas gardé les pressions par nœud ou les seuils du projet. Relancez la simulation.'; }
        if (nP) { bilan.push(fr(nP) + ' ' + (d.distinct ? 'nœud' + s(nP) + ' desservi' + s(nP) : 'jonction' + s(nP)) + ' sur ' + fr(d.abonnes.length) + ' hors de la plage ' + fr(d.s.min) + '-' + fr(d.s.max) + ' m'); }
        if (nV) { bilan.push(fr(nV) + ' conduite' + s(nV) + ' sur ' + fr(d.liens.length) + ' hors de la plage ' + fr(d.s.vmin, 2) + '-' + fr(d.s.vmax, 2) + ' m/s en pointe'); }
        if (r.generales.length) { return 'Aucun lieu précis : les agents proposent ' + (r.generales.length > 1 ? fr(r.generales.length) + ' actions' : 'une action') + ' d\'ensemble, sans nommer de nœud ni de conduite.' + (bilan.length ? ' Mesuré : ' + bilan.join(' ; ') + '.' : ''); }
        if (!bilan.length) {
            return 'Aucune intervention à prévoir : sur la période simulée, les ' + fr(d.abonnes.length) + ' ' + d.nomsP + ' restent entre ' + fr(d.s.min) + ' et ' + fr(d.s.max) + ' m et les '
                + fr(d.liens.length) + ' conduites entre ' + fr(d.s.vmin, 2) + ' et ' + fr(d.s.vmax, 2) + ' m/s en pointe.';
        }
        return (r.maintien.length ? 'Aucune intervention proposée : les agents n\'ont pas relevé de défaut persistant. ' : 'Aucune intervention enregistrée par ce calcul. ') + 'Mesuré pourtant : ' + bilan.join(' ; ')
            + '.' + (r.maintien.length ? '' : ' Relancez la simulation pour obtenir les actions.');
    }

    // ---------- Dessin ----------
    function el(nom, attrs, parent) {
        var e = document.createElementNS(NS, nom);
        Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
        return parent.appendChild(e);
    }

    /* Nœuds du couloir : trajet de l'eau à l'heure où l'arrivée est la plus basse ; vide si l'eau n'y passe pas. */
    function trajetCouloir(d, reseau, l, memo) {
        if (!window.HPTrajet || !d.heures.length || (d.unitesUs && !d.unitesConverties)) { return []; }
        memo.m = memo.m || window.HPTrajet.preparer(reseau, d.r, d.lecture);
        var serie = (d.seriesP[l.ids[1]] || []).map(Number);
        if (!serie.length || !memo.m.noeuds[l.ids[0]]) { return []; }
        var t = window.HPTrajet.trajet(memo.m, l.ids[0], l.ids[1], serie.indexOf(Math.min.apply(null, serie)));
        return t ? t.points.map(function (p) { return p.id; }) : [];
    }

    /* Repères numérotés sur le plan neutre déjà dessiné ; renvoie les entrées de légende. */
    function dessiner(svg, modele, I, d, reseau, jeton) {
        var cadre = svg.hpCadre, pos = {}, ends = {}, memo = {}, presents = {}, couloirs = false, travaux = false;
        if (!cadre) { return []; }
        modele.noeuds.forEach(function (n) { pos[n.id] = n; });
        modele.liens.forEach(function (l) { ends[l.id] = [l.a, l.b]; });
        var px = function (x) { return (x - cadre.minX) / cadre.etendueX * cadre.L; }, py = function (y) { return cadre.H - (y - cadre.minY) / cadre.etendueY * cadre.H; };
        var fond = jeton('--hp-carte-fond'), clair = jeton('--hp-carte-reservoir'), couche = el('g', { class: 'hp-interventions' }, svg);
        // Du dernier au premier : le lieu à traiter d'abord passe au-dessus. Étiquettes ensuite, dans l'ordre de priorité.
        var places = I.lieux.map(function (l) {
            var bouts = l.type === 'lien' ? (ends[l.ids[0]] || []) : [l.ids[l.ids.length - 1]], pts = bouts.map(function (id) { return pos[id]; }).filter(Boolean);
            if (!pts.length) { l.absent = true; return null; }
            return { x: pts.reduce(function (t, p) { return t + px(p.x); }, 0) / pts.length, y: pts.reduce(function (t, p) { return t + py(p.y); }, 0) / pts.length };
        });
        I.lieux.slice().reverse().sort(function (a, b) { return !!a.calcule - !!b.calcule; }).forEach(function (l) {   // travaux calculés par-dessus le couloir
            var p = places[l.rang - 1], couleur = jeton(HORIZONS[l.horizon].couleur);
            if (!p) { return; }
            presents[l.horizon] = true;
            var g = el('g', { class: 'hp-intervention', 'data-lieu': l.rang }, couche);
            if (l.type === 'couloir') {
                var pts = trajetCouloir(d, reseau, l, memo).map(function (id) { return pos[id]; }).filter(Boolean);
                if (pts.length > 1) {
                    couloirs = true;
                    el('polyline', { points: pts.map(function (q) { return px(q.x).toFixed(1) + ',' + py(q.y).toFixed(1); }).join(' '), fill: 'none', stroke: couleur, 'stroke-width': 3.4, 'stroke-opacity': 0.75, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, g);
                }
            }
            if (l.calcule && (ends[l.ids[0]] || []).every(function (id) { return pos[id]; })) {
                var e = ends[l.ids[0]].map(function (id) { return pos[id]; });
                travaux = true;
                el('polyline', { points: e.map(function (q) { return px(q.x).toFixed(1) + ',' + py(q.y).toFixed(1); }).join(' '), fill: 'none', stroke: couleur, 'stroke-width': 4.5, 'stroke-linecap': 'round' }, g);
            }
            el('circle', { class: 'hp-intervention__visee', cx: p.x, cy: p.y, r: 20, fill: 'none', stroke: clair, 'stroke-width': 2.5 }, g);
            el('circle', { cx: p.x, cy: p.y, r: 8, fill: couleur, stroke: fond, 'stroke-width': 2 }, g);
            el('title', {}, g).textContent = l.rang + '. ' + nomLieu(l) + ' · ' + HORIZONS[l.horizon].libelle.toLowerCase() + (l.defauts[0] ? '\n' + l.defauts[0].texte : '');
        });
        I.lieux.forEach(function (l) {
            var p = places[l.rang - 1];
            if (!p) { return; }
            el('text', { 'data-etiquette': '1', 'data-lieu': l.rang, 'data-tx': p.x, 'data-ty': p.y, 'font-weight': 700, fill: clair, stroke: fond, 'paint-order': 'stroke' }, couche).textContent = l.rang + ' · ' + l.cle;
        });
        return Object.keys(HORIZONS).filter(function (h) { return presents[h]; }).map(function (h) {
            return { libelle: HORIZONS[h].libelle + ' (' + HORIZONS[h].delai + ')', couleur: jeton(HORIZONS[h].couleur) };
        }).concat(couloirs ? [{ libelle: 'Couloir à traiter', couleur: jeton(HORIZONS.C.couleur), forme: 'trait' }] : [])
            .concat(travaux ? [{ libelle: 'Conduite à agrandir, effet calculé', couleur: jeton(HORIZONS.S.couleur), forme: 'trait' }] : []);
    }

    function nomLieu(l) { return l.type === 'couloir' ? 'Couloir ' + l.cle : (l.type === 'lien' ? 'Conduite ' : 'Nœud ') + l.cle; }

    /* Met un lieu en évidence sur le plan ; sans rang, retour à la vue de tous les lieux. */
    function designer(svg, rang) {
        svg.querySelectorAll('.hp-intervention, text[data-lieu]').forEach(function (e) {
            var choisi = !!rang && e.getAttribute('data-lieu') === String(rang);
            e.classList.toggle('is-choisi', choisi);
            e.classList.toggle('is-efface', !!rang && !choisi);
        });
    }

    /* Points d'un lieu sur le plan : le trajet du couloir s'il y en a un, puis le repère. */
    function etendue(svg, rang) {
        var g = svg.querySelector('.hp-intervention[data-lieu="' + rang + '"]'), trait = g && g.querySelector('polyline'), repere = g && g.querySelector('circle');
        var pts = trait ? trait.getAttribute('points').split(' ').map(function (p) { return p.split(',').map(Number); }) : [];
        return repere ? pts.concat([[+repere.getAttribute('cx'), +repere.getAttribute('cy')]]) : pts;
    }

    // ---------- Panneau de lecture ----------
    function resume(I) {
        if (!I.lieux.length) { return I.raison; }
        var n = I.lieux.length, p = I.lieux[0], fr = window.HPAnalyse.fr;
        return fr(n) + ' lieu' + (n > 1 ? 'x' : '') + ' où intervenir' + (I.urgents ? ', dont ' + (I.urgents === n && n > 1 ? 'tous' : fr(I.urgents)) + ' dans les 24\u00a0h' : '') + '. En premier : '
            + (p.type === 'couloir' ? 'le couloir ' : p.type === 'lien' ? 'la conduite ' : 'le nœud ') + p.cle + '.';
    }

    /* Seul chiffre utile en tête : l'effet mesuré. Le nombre de lieux est déjà dans le résumé. */
    function chiffres(I) {
        var fr = window.HPAnalyse.fr;
        return (I.effet ? I.effet.lignes : []).map(function (l) {
            return { valeur: fr(l.apres, 1), unite: '%', libelle: 'du temps hors plage de ' + l.nom.toLowerCase() + ' avec la variante simulée, ' + (Math.abs(l.apres - l.avant) < 0.05 ? 'comme aujourd\'hui' : 'au lieu de ' + fr(l.avant, 1) + '\u00a0%') };
        });
    }

    function points(a, b, fr) {
        var e = b - a;
        return Math.abs(e) < 0.05 ? 'inchangé' : (e < 0 ? '−' : '+') + fr(Math.abs(e), 1) + '\u00a0point' + s(Math.abs(e) >= 2 ? 2 : 1);
    }

    function effetHtml(I) {
        var esc = window.HPAnalyse.texte, fr = window.HPAnalyse.fr, e = I.effet;
        if (!e) { return '<p class="gal-effet__note">Aucun effet calculé : ce calcul ne contient pas de variante simulée par EPANET.</p>'; }
        return '<p class="gal-effet__nom">Variante « ' + esc(e.nom) + ' »</p>'
            + '<table class="gal-effet"><thead><tr><th scope="col">Temps hors plage, en moyenne</th><th scope="col">Actuel</th><th scope="col">Variante</th><th scope="col">Écart</th></tr></thead><tbody>'
            + e.lignes.map(function (l) {
                var mieux = l.apres < l.avant - 0.05, pire = l.apres > l.avant + 0.05;
                return '<tr><th scope="row">' + l.nom + '</th><td>' + fr(l.avant, 1) + '\u00a0%</td><td>' + fr(l.apres, 1) + '\u00a0%</td><td data-etat="' + (mieux ? 'ok' : pire ? 'crit' : 'neutre') + '">' + points(l.avant, l.apres, fr) + '</td></tr>';
            }).join('') + '</tbody></table>'
            + (e.contenu.length ? '<p class="gal-effet__note">Ce qui a été simulé : ' + e.contenu.map(function (t) { return esc(t); }).join(' ') + '</p>' : '')
            + (e.ecartees ? '<p class="gal-effet__note">Les manœuvres horaires annoncées avec cette variante ne sont pas reprises ici : ' + (e.verifie ? 'elles ne figurent pas dans le modèle simulé.' : 'le modèle simulé est introuvable, on ne peut pas vérifier qu\'elles y étaient.') + '</p>' : '')
            + (I.lieux.some(function (l) { return !l.calcule; }) ? '<p class="gal-effet__note">Les ' + (I.lieux.some(function (l) { return l.calcule; }) ? 'autres ' : '') + 'interventions de la liste n\'ont pas été simulées une par une : leur effet propre n\'est pas connu.</p>' : '');
    }

    function etapesHtml(etapes) {
        var esc = window.HPAnalyse.texte;
        return '<ol class="gal-interv__etapes">' + etapes.map(function (e) {
            return '<li><span class="gal-interv__code" data-horizon="' + e.horizon + '">' + esc(e.code) + '</span> ' + esc(e.texte) + '</li>';
        }).join('') + '</ol>';
    }

    /* Liste ordonnée des lieux ; un clic (liste ou plan) déplie le lieu et le désigne sur le plan. */
    function lister(zone, I, svg) {
        var esc = window.HPAnalyse.texte, fr = window.HPAnalyse.fr;
        zone.innerHTML = (I.lieux.length ? '<p class="gal-interv__ordre">Classés par urgence, puis dans l\'ordre donné par les agents. Un clic montre le lieu et toutes ses étapes.</p><ol class="gal-chemins">' + I.lieux.map(function (l) {
            var autres = l.etapes.length - 1;
            return '<li><button type="button" class="gal-chemin gal-interv" data-lieu="' + l.rang + '" aria-pressed="false" aria-expanded="false">'
                + '<span class="gal-interv__tete"><span class="gal-interv__rang" data-horizon="' + l.horizon + '">' + l.rang + '</span><span class="gal-chemin__cible">' + esc(nomLieu(l)) + '</span></span>'
                + '<span class="gal-chemin__detail">' + (l.defauts.map(function (x) { return esc(x.texte); }).join(' ') || 'Mesure absente des résultats de ce calcul.') + '</span>'
                + (l.effet ? '<span class="gal-chemin__detail">Avec la variante : ' + fr(l.effet.avant) + ' % → ' + fr(l.effet.apres) + ' % du temps hors plage de pression.</span>' : '')
                + (l.absent ? '<span class="gal-chemin__detail">Lieu absent du plan du modèle.</span>' : '')
                + '<span class="gal-interv__premiere"><strong>' + esc(l.etapes[0].code) + ' :</strong> ' + esc(l.etapes[0].texte) + '</span>'
                + (autres ? '<span class="gal-interv__suite">et ' + fr(autres) + ' autre' + s(autres) + ' étape' + s(autres) + '</span>' : '')
                + '</button><div class="gal-interv__detail" hidden>' + etapesHtml(l.etapes) + '</div></li>';
        }).join('') + '</ol>' : '')
            + (I.generales.length ? '<p class="gal-panneau__label">Sans lieu précis</p>' + etapesHtml(I.generales) : '')
            + (!I.lieux.length && I.maintien.length ? '<p class="gal-panneau__label">À maintenir</p>' + etapesHtml(I.maintien) : '');
        var choisi = null;
        function choisir(rang, montrer) {
            choisi = choisi === rang ? null : rang;
            zone.querySelectorAll('button[data-lieu]').forEach(function (b) {
                var actif = Number(b.dataset.lieu) === choisi;
                b.setAttribute('aria-pressed', String(actif));
                b.setAttribute('aria-expanded', String(actif));
                b.nextElementSibling.hidden = !actif;
                if (actif && montrer) { b.scrollIntoView({ block: 'nearest' }); }
            });
            designer(svg, choisi);
            if (choisi && svg.hpOutils) { svg.hpOutils.montrer(etendue(svg, choisi)); }
        }
        zone.querySelectorAll('button[data-lieu]').forEach(function (b) { b.addEventListener('click', function () { choisir(Number(b.dataset.lieu), false); }); });
        svg.addEventListener('click', function (ev) {
            var g = ev.target.closest('[data-lieu]');
            if (g) { choisir(Number(g.getAttribute('data-lieu')), true); }
        });
    }

    // ---------- Exports ----------
    function tableau(I, reseau) {
        if (!I.lieux.length && !I.generales.length) { return null; }
        var coord = (reseau || {}).coordinates || {}, lignes = [];
        var ligne = function (l, e) {
            var c = l && l.type !== 'lien' ? coord[l.ids[l.ids.length - 1]] || {} : {};
            lignes.push([l ? l.rang : null, l ? nomLieu(l) : 'Sans lieu précis', isFinite(c.x) ? Number(c.x) : null, isFinite(c.y) ? Number(c.y) : null, HORIZONS[e.horizon].libelle, HORIZONS[e.horizon].delai,
                l ? l.defauts.map(function (x) { return x.texte; }).join(' ') : null, e.code, e.texte, e.agent, l && l.effet ? l.effet.avant : null, l && l.effet ? l.effet.apres : null]);
        };
        I.lieux.forEach(function (l) { l.etapes.forEach(function (e) { ligne(l, e); }); });
        I.generales.forEach(function (e) { ligne(null, e); });
        return { entetes: ['Ordre', 'Lieu', 'x', 'y', 'Horizon', 'Délai', 'Défaut mesuré', 'Code', 'Action', 'Agent', 'Temps hors plage de pression actuel (%)', 'Temps hors plage de pression avec la variante (%)'], lignes: lignes };
    }

    /* Lignes imprimées sous l'image : la carte exportée se lit sans la page. */
    function mentions(I) {
        var fr = window.HPAnalyse.fr, e = I.effet, liste = [resume(I)];
        I.lieux.forEach(function (l) {
            liste.push(l.rang + '. ' + nomLieu(l) + ' — ' + l.defauts.map(function (x) { return x.texte; }).join(' ') + ' ' + l.etapes[0].code + ' : ' + l.etapes[0].texte);
        });
        liste.push(e ? 'Effet calculé par EPANET, variante « ' + e.nom + ' », temps hors plage en moyenne : ' + e.lignes.map(function (l) { return l.nom.toLowerCase() + ' ' + fr(l.avant, 1) + ' % → ' + fr(l.apres, 1) + ' %'; }).join(' ; ') + '.'
            + (I.lieux.some(function (l) { return !l.calcule; }) ? ' ' + (I.lieux.some(function (l) { return l.calcule; }) ? 'Autres interventions' : 'Interventions') + ' non simulées une par une.' : '') : 'Aucun effet calculé : pas de variante simulée par EPANET.');
        return liste;
    }

    window.HPInterventions = { analyser: analyser, dessiner: dessiner, lister: lister, designer: designer, resume: resume, chiffres: chiffres, effetHtml: effetHtml, tableau: tableau, mentions: mentions };
}());
