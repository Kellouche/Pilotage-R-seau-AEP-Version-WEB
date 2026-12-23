/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-19
 * Date de modification : 2026-12-23
 * Objet : Cartes en plan de la galerie des sorties (js/hp-galerie.js) : reconnaissance du type de
 *         carte d'après le nom du fichier, dessin sur la scène partagée (HPCarte, HPPlans,
 *         HPPlanOutils) et chiffres clés mesurés de chaque carte. Mêmes calculs que la page de
 *         résultats (HPResultatsDonnees.deriver) ; aucune valeur ni aucun seuil par défaut.
 *         Chemins critiques : chaque carte reprend le scénario de son image (profils de
 *         scripts/visualize_branches_critiques.py) : « source X seule » = scénario source seule,
 *         « chute de pression — source X » = fonctionnement normal limité à X, « toutes les
 *         sources » = fonctionnement normal ; jamais les chemins du rapport texte.
 *         Scénarios source seule en demande dépendante de la pression (ADR 0009) : débit livré,
 *         déficit, jonctions non servies et nœuds sous la pression minimale dits « non servi ».
 */
(function () {
    'use strict';

    function nomFichier(c) { return String(c || '').split('/').pop().replace(/\.(png|jpe?g)$/i, ''); }
    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }
    function estNombre(v) { return v !== null && v !== undefined && v !== '' && isFinite(v); }

    function typePlan(f) {
        var nom = nomFichier(f && f.chemin);
        if (/^non_conformites/.test(nom)) { return 'non_conformites'; }
        if (/^recommandations/.test(nom)) { return 'recommandations'; }
        if (/^branches_critiques/.test(nom)) { return /_source_/.test(nom) ? 'branches_source' : 'branches'; }
        if (/^carte_profils_chute_pression_/.test(nom)) { return 'profils'; }
        if (/^carte_heures_sous_seuil/.test(nom)) { return 'durees'; }
        if (/^vitesses_carte_classes/.test(nom)) { return 'vitesses'; }
        return null;
    }

    function sourceDe(f) {
        var nom = nomFichier(f && f.chemin);
        var m = nom.match(/_source_(\w+)$/) || nom.match(/^carte_profils_chute_pression_(\w+)/);
        return m ? m[1] : null;
    }

    /* Scénario hydraulique montré par une carte de chemins (texte du panneau de lecture). */
    function scenario(f) {
        var type = typePlan(f), source = sourceDe(f);
        if (type === 'branches_source') { return 'Scénario : ' + source + ' seule en service, les autres sources fermées (EPANET relancé).'; }
        if (type === 'profils') { return 'Scénario : fonctionnement normal, toutes les sources ouvertes ; chemins alimentés par ' + source + '.'; }
        if (type === 'branches') { return 'Scénario : fonctionnement normal, toutes les sources ouvertes.'; }
        return '';
    }

    /* ctx.plans() : { reseau, resultats, plans } ; ctx.donnees() : données dérivées (ou null). */
    function creer(ctx) {
        var A = window.HPAnalyse, C = window.HPCarte, O = window.HPPlanOutils, PL = window.HPPlans;
        var fr = A.fr;

        function plans() { return ctx.plans() || {}; }
        function demandePDA(f) {
            var profil = window.HPGalerieProfil;
            if (typePlan(f) !== 'branches_source' || !profil || !profil.demandeScenario) { return null; }
            var d = profil.demandeScenario((plans().plans || {}).bilan_epanet, 'source_only:' + sourceDe(f));
            return d && d.mode === 'PDA' ? d : null;
        }
        function cheminsCritiques() {
            var r = plans().resultats || {};
            return ((r.desktop_result || {}).critical_paths_analysis || (r.simulation || {}).critical_paths_analysis || {});
        }
        function couleurEtat(pression) {
            var p = (plans().resultats || {}).params_used || {}, min = Number(p.seuil), max = Number(p.seuil_max);
            if (!isFinite(pression)) { return jeton('--hp-carte-noeud'); }
            if (isFinite(min) && pression < min) { return jeton('--hp-carte-crit'); }
            if (isFinite(max) && pression > max) { return jeton('--hp-carte-warn'); }
            return jeton('--hp-carte-ok');
        }
        function uniteProjet() {
            var segments = [], chemins = cheminsCritiques();
            Object.keys(chemins).forEach(function (k) { (chemins[k].segments || []).forEach(function (sg) { segments.push(sg); }); });
            return PL.unite(plans().reseau, segments);
        }

        /* Profils de chute de pression du scénario de l'image, regroupés par nœud d'arrivée. */
        function groupesProfils(f) {
            var type = typePlan(f), source = sourceDe(f), groupes = {};
            (plans().plans && plans().plans.profils_chute_pression || []).forEach(function (pr) {
                var seule = /^source_only:/.test(pr.scenario);
                if (type === 'branches_source' ? (!seule || pr.source !== source) : pr.scenario !== 'ensemble') { return; }
                if (type === 'profils' && pr.source !== source) { return; }
                (groupes[pr.cible] = groupes[pr.cible] || []).push.apply(groupes[pr.cible], pr.points);
            });
            return groupes;
        }

        function carteDurees(svg, d) {
            if (!isFinite(d.s.min) || !isFinite(d.s.max) || d.heures.length < 2) { return null; }
            var durees = {};
            d.noeuds.forEach(function (n) {
                durees[n.id] = {
                    sous: A.dureeHors(d.seriesP[n.id], d.heures, function (v) { return v < d.s.min; }),
                    dessus: A.dureeHors(d.seriesP[n.id], d.heures, function (v) { return v > d.s.max; }),
                    min: n.min, max: n.max
                };
            });
            return A.carteDurees(svg, plans().reseau, durees, { min: d.s.min, max: d.s.max }, { total: d.totalH, unite: 'm' });
        }

        function carteVitesses(svg, d) {
            if (!d.classesV.length || !d.liens.length) { return null; }
            return A.carteVitesses(svg, plans().reseau, d.liens.map(function (l) {
                return { id: l.id, classe: l.classe, couleur: l.couleur, libelle: l.libelle, pointe: l.max, longueur: l.longueur, diametre: l.diametre };
            }), { classes: d.classesV });
        }

        /* Dessine la carte f dans zone ; renvoie false si les données du plan manquent (image à la place). */
        function dessiner(zone, f, modeleId) {
            var P = plans();
            if (!f || !P.reseau || !C || !O || !PL) { return false; }
            var scene = PL.scene(modeleId);
            if (!scene) { return false; }
            zone.appendChild(scene);
            var svg = scene.querySelector('[data-role="plan"]');
            var modele = C.preparer(P.reseau, P.resultats || {});
            var type = typePlan(f), items = [], segments = [];
            var pda = demandePDA(f);
            var cadre = PL.cadre(P.reseau), unite = uniteProjet();
            var absent = function (texte) { PL.message(zone, texte); scene.remove(); return true; };
            if (!P.resultats && type !== 'recommandations') {
                return absent("Cette carte n'a pas été produite par le dernier calcul : résultats indisponibles.");
            }
            if (type === 'durees' || type === 'vitesses') {
                var d = ctx.donnees();
                var res = d ? (type === 'durees' ? carteDurees(svg, d) : carteVitesses(svg, d)) : null;
                if (!res) { return absent("Cette carte n'a pas été produite par le dernier calcul : séries ou seuils indisponibles."); }
                PL.legende(scene, res.legende);
                O.equiper(scene, svg, cadre, unite);
                return true;
            }
            if (type === 'non_conformites') {
                C.dessiner(svg, modele, { mode: 'pression', rayon: 3, epaisseur: 1.4 });
                items = [
                    { libelle: 'Conforme', couleur: jeton('--hp-carte-ok') },
                    { libelle: 'Sous le seuil', couleur: jeton('--hp-carte-crit') },
                    { libelle: 'Au-delà du seuil', couleur: jeton('--hp-carte-warn') },
                    { libelle: 'Réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }
                ];
            } else if (type === 'recommandations') {
                var futur = (P.plans || {}).reseau_futur;
                if (!futur) { return absent("Cette carte n'a pas été produite par le dernier calcul : réseau futur indisponible."); }
                var modeleFutur = {
                    noeuds: (futur.nodes || []).map(function (n) {
                        var c = (futur.coordinates || {})[n.id] || n;
                        return { id: String(n.id), x: Number(c.x) || 0, y: Number(c.y) || 0, t: n.type, p: null };
                    }),
                    liens: (futur.links || []).map(function (l) { return { id: String(l.id), a: String(l.from), b: String(l.to), t: l.type, v: null }; }),
                    seuils: modele.seuils, avecResultats: false
                };
                C.dessiner(svg, modeleFutur, { mode: 'neutre', rayon: 3, epaisseur: 1.4 });
                cadre = PL.cadre({ nodes: futur.nodes, coordinates: futur.coordinates });
                items = [
                    { libelle: 'Réseau futur proposé', couleur: jeton('--hp-carte-lien'), forme: 'trait' },
                    { libelle: 'Jonction', couleur: jeton('--hp-carte-jonction') },
                    { libelle: 'Réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }
                ];
                if (futur.variante && futur.variante.label) { items.push({ libelle: futur.variante.label, couleur: jeton('--hp-carte-ok'), forme: 'trait' }); }
            } else {
                C.dessiner(svg, modele, { mode: 'neutre', rayon: 2.4, epaisseur: 1.2 });
                var series = [], groupes = groupesProfils(f);
                Object.keys(groupes).forEach(function (cible) {
                    var points = groupes[cible], pression = Number(points[points.length - 1].pression_m);
                    var nonServi = !!pda && estNombre(pda.pmin) && pression <= Number(pda.pmin);
                    series.push({
                        id: cible, noeuds: points.map(function (pt) { return pt.noeud; }), valeur: pression,
                        etiquette: nonServi ? cible + ' · non servi' : PL.etiquettePression(cible, pression),
                        libelle: 'Vers ' + cible + ' · ' + (nonServi ? 'non servi' : (PL.libellePression(pression) || 'pression ' + PL.fr(pression, 1) + ' m')),
                        couleur: couleurEtat(pression), nonServi: nonServi
                    });
                    points.forEach(function (pt, i) {
                        if (i) { segments.push({ pipe_id: pt.segment, length_m: (pt.distance_km - points[i - 1].distance_km) * 1000 }); }
                    });
                });
                if (!series.length) { return absent("Cette carte n'a pas été produite par le dernier calcul."); }
                var legendes = C.superposer(svg, modele, series);
                unite = PL.unite(P.reseau, segments);
                items = [
                    { libelle: 'Conduite', couleur: jeton('--hp-carte-lien'), forme: 'trait' },
                    { libelle: 'Jonction', couleur: jeton('--hp-carte-jonction') },
                    { libelle: 'Réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }
                ].concat(legendes.map(function (l) { return { id: l.id, libelle: l.libelle, couleur: l.couleur, forme: 'trait' }; }));
                PL.notesPression(series.filter(function (serie) {
                    return pda ? (!serie.nonServi && estNombre(pda.pmin) && serie.valeur > Number(pda.pmin)) : true;
                }).map(function (serie) { return serie.valeur; })).forEach(function (note) {
                    items.push({ libelle: note, note: true });
                });
            }
            PL.legende(scene, items);
            O.equiper(scene, svg, cadre, unite);
            PL.brancherLegende(scene, svg);
            return true;
        }

        /* Chiffres clés d'une carte : uniquement des valeurs calculées à partir des résultats. */
        function chiffres(f) {
            var d = ctx.donnees(), type = typePlan(f), cles = [], pda = demandePDA(f);
            if (!d) { return cles; }
            if (pda) { cles = window.HPGalerieProfil.clesDemande(pda); }
            if (type === 'durees') {
                var durees = d.noeuds.map(function (n) {
                    return A.dureeHors(d.seriesP[n.id], d.heures, function (v) { return v < d.s.min; });
                }).filter(isFinite);
                var maxSous = durees.length ? Math.max.apply(null, durees) : NaN;
                cles.push({ valeur: fr(d.horsP.length), unite: '/ ' + fr(d.noeuds.length), libelle: 'Jonctions hors plage' });
                cles.push({ valeur: fr(d.sousToujours), unite: '', libelle: 'Sous le seuil toute la journée' });
                if (isFinite(maxSous)) { cles.push({ valeur: fr(maxSous), unite: 'h', libelle: 'Durée maximale sous le seuil' }); }
            } else if (type === 'non_conformites') {
                cles.push({ valeur: fr(d.horsP.length), unite: '/ ' + fr(d.noeuds.length), libelle: 'Jonctions hors plage' });
                cles.push({ valeur: fr(d.surP), unite: '', libelle: 'Au-dessus du seuil haut' });
                if (d.pire) { cles.push({ valeur: fr(d.pire.min, 1), unite: 'm', libelle: 'Pression minimale (' + d.pire.id + ')' }); }
            } else if (type === 'vitesses') {
                cles.push({ valeur: fr(d.sousV.length), unite: '/ ' + fr(d.liens.length), libelle: "Sous le seuil d'autocurage" });
                cles.push({ valeur: fr(d.surV.length), unite: '', libelle: 'Au-dessus du seuil haut' });
                if (d.rapide && isFinite(d.rapide.max)) { cles.push({ valeur: fr(d.rapide.max, 2), unite: 'm/s', libelle: 'Vitesse de pointe maximale (' + d.rapide.id + ')' }); }
            } else if (type === 'recommandations') {
                var futur = (plans().plans || {}).reseau_futur || {};
                cles.push({ valeur: fr((futur.nodes || []).length), unite: '', libelle: 'Nœuds du réseau futur' });
                cles.push({ valeur: fr((futur.links || []).length), unite: '', libelle: 'Conduites du réseau futur' });
            } else if (type) {
                var groupes = groupesProfils(f), n = Object.keys(groupes).length;
                var arrivees = Object.keys(groupes).map(function (c) { var pts = groupes[c]; return Number(pts[pts.length - 1].pression_m); });
                var pmin = pda && estNombre(pda.pmin) ? Number(pda.pmin) : NaN;
                var aPmin = isFinite(pmin);
                // Sous la pression de vapeur (DDA) ou sous la pression minimale (PDA), la valeur n'est pas une pression : comptée à part, jamais affichée.
                var nonSatisfaites = arrivees.filter(function (v) {
                    if (!isFinite(v)) { return false; }
                    return pda ? (aPmin ? v <= pmin : v < PL.SEUIL_PRESSION_VAPEUR_M) : v < PL.SEUIL_PRESSION_VAPEUR_M;
                }).length;
                var tri = arrivees.filter(function (v) {
                    if (!isFinite(v)) { return false; }
                    return pda ? (aPmin ? v > pmin : v >= PL.SEUIL_PRESSION_VAPEUR_M) : v >= PL.SEUIL_PRESSION_VAPEUR_M;
                }).sort(function (a, b) { return a - b; });
                cles.push({ valeur: fr(n), unite: '', libelle: 'Chemins tracés' });
                if (nonSatisfaites) {
                    cles.push({ valeur: fr(nonSatisfaites), unite: '/ ' + fr(n),
                        libelle: pda ? 'Arrivées non servies' : "Arrivées où la demande n'est pas satisfaite" });
                }
                if (tri.length) { cles.push({ valeur: fr(tri[0], 1), unite: 'm', libelle: "Pression la plus basse à l'arrivée" }); }
                if (tri.length > 1) { cles.push({ valeur: fr(tri[tri.length - 1], 1), unite: 'm', libelle: "Pression la plus haute à l'arrivée" }); }
            }
            return cles.slice(0, 4);
        }

        /* Valeurs portées par la carte (export CSV) ; null quand elle n'en trace pas (interventions). */
        function tableau(f) {
            var type = typePlan(f), d = ctx.donnees(), P = plans(), nb = function (v) { return estNombre(v) ? Number(v) : null; };
            if (!d || !P.reseau) { return null; }
            var lieu = function (id) { var c = (P.reseau.coordinates || {})[id] || {}; return [nb(c.x), nb(c.y)]; };
            var t = null;
            if (type === 'non_conformites') {
                t = {
                    entetes: ['Jonction', 'x', 'y', 'Pression minimale (m)', 'Pression maximale (m)', 'État'],
                    lignes: C.preparer(P.reseau, P.resultats || {}).noeuds.filter(function (n) { return n.p && n.t === 'junction'; }).map(function (n) {
                        var etat = n.p.min < d.s.min ? 'sous le seuil' : (n.p.max > d.s.max ? 'au-delà du seuil' : 'conforme');
                        return [n.id].concat(lieu(n.id), nb(n.p.min), nb(n.p.max), isFinite(d.s.min) || isFinite(d.s.max) ? etat : null);
                    })
                };
            } else if (type === 'durees') {
                t = {
                    entetes: ['Jonction', 'x', 'y', 'Durée sous le seuil (h)', 'Durée au-dessus du seuil (h)', 'Pression minimale (m)', 'Pression maximale (m)'],
                    lignes: d.noeuds.map(function (n) {
                        return [String(n.id)].concat(lieu(n.id),
                            A.dureeHors(d.seriesP[n.id], d.heures, function (v) { return v < d.s.min; }),
                            A.dureeHors(d.seriesP[n.id], d.heures, function (v) { return v > d.s.max; }), nb(n.min), nb(n.max));
                    })
                };
            } else if (type === 'vitesses') {
                t = {
                    entetes: ['Conduite', 'Longueur (m)', 'Diamètre (mm)', 'Vitesse de pointe (m/s)', 'Classe'],
                    lignes: d.liens.map(function (l) { return [String(l.id), nb(l.longueur), nb(l.diametre), nb(l.max), l.libelle]; })
                };
            } else if (type && type !== 'recommandations') {
                var groupes = groupesProfils(f), pda = demandePDA(f);
                var limite = pda && estNombre(pda.pmin) ? Number(pda.pmin) : NaN;
                t = { entetes: ['Arrivée du chemin', 'Rang', 'Nœud', 'x', 'y', 'Distance depuis la source (km)', 'Pression (m)', 'État'], lignes: [] };
                Object.keys(groupes).forEach(function (cible) {
                    groupes[cible].forEach(function (pt, i) {
                        // Non servi : la valeur d'EPANET n'est pas une pression réelle, elle n'est pas affichée non plus.
                        var p = nb(pt.pression_m), nonServi = p !== null && (isFinite(limite) ? p <= limite : p < PL.SEUIL_PRESSION_VAPEUR_M);
                        t.lignes.push([cible, i + 1, String(pt.noeud)].concat(lieu(pt.noeud), nb(pt.distance_km), nonServi ? null : p, nonServi ? 'non servi' : 'servi'));
                    });
                });
            }
            return t && t.lignes.length ? t : null;
        }

        return {
            typePlan: typePlan, dessiner: dessiner, chiffres: chiffres, tableau: tableau,
            scenario: function (f) {
                var type = typePlan(f), profil = window.HPGalerieProfil;
                var cle = type === 'branches_source' ? 'source_only:' + sourceDe(f) : 'ensemble';
                var bilan = (plans().plans || {}).bilan_epanet;
                var note = profil ? profil.noteEpanet(bilan, cle) : '';
                var base = scenario(f);
                if (!base) { return ''; }
                var d = type === 'branches_source' && profil && profil.demandeScenario
                    ? profil.demandeScenario(bilan, cle) : null;
                var extra = d && profil.texteDemande ? profil.texteDemande(d) : '';
                return base + (extra ? ' ' + extra : '') + note;
            }
        };
    }

    window.HPGaleriePlans = { typePlan: typePlan, creer: creer };
}());
