/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-19
 * Date de modification : 2026-12-19
 * Objet : Cartes en plan de la galerie des sorties (js/hp-galerie.js) : reconnaissance du type de
 *         carte d'après le nom du fichier, dessin sur la scène partagée (HPCarte, HPPlans,
 *         HPPlanOutils) et chiffres clés mesurés de chaque carte. Mêmes calculs que la page de
 *         résultats (HPResultatsDonnees.deriver) ; aucune valeur ni aucun seuil par défaut.
 */
(function () {
    'use strict';

    function nomFichier(c) { return String(c || '').split('/').pop().replace(/\.(png|jpe?g)$/i, ''); }
    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }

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

    /* ctx.plans() : { reseau, resultats, plans } ; ctx.donnees() : données dérivées (ou null). */
    function creer(ctx) {
        var A = window.HPAnalyse, C = window.HPCarte, O = window.HPPlanOutils, PL = window.HPPlans;
        var fr = A.fr;

        function plans() { return ctx.plans() || {}; }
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

        /* Profils de chute de pression regroupés par nœud d'arrivée, filtrés par source. */
        function groupesProfils(f) {
            var type = typePlan(f), source = sourceDe(f), groupes = {};
            (plans().plans && plans().plans.profils_chute_pression || []).forEach(function (pr) {
                if (source && pr.source !== source) { return; }
                if (!/^source_only:/.test(pr.scenario) && type === 'branches_source') { return; }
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
                    { libelle: 'Jonction', couleur: jeton('--hp-carte-noeud') },
                    { libelle: 'Réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }
                ];
                if (futur.variante && futur.variante.label) { items.push({ libelle: futur.variante.label, couleur: jeton('--hp-carte-ok'), forme: 'trait' }); }
            } else {
                C.dessiner(svg, modele, { mode: 'neutre', rayon: 2.4, epaisseur: 1.2 });
                var series = [];
                if (type === 'branches') {
                    var stats = ((P.resultats || {}).simulation || {}).node_pressure_stats || {};
                    Object.keys(cheminsCritiques()).forEach(function (cible) {
                        var noeuds = [];
                        (cheminsCritiques()[cible].segments || []).forEach(function (sg, i) {
                            if (!i) { noeuds.push(sg.node_from); }
                            noeuds.push(sg.node_to);
                            segments.push(sg);
                        });
                        var pression = stats[cible] ? Number(stats[cible].min) : NaN;
                        series.push({
                            id: cible, noeuds: noeuds, valeur: pression, etiquette: PL.etiquettePression(cible, pression),
                            libelle: 'Vers ' + cible + ' · pression min ' + PL.fr(pression, 1) + ' m', couleur: couleurEtat(pression)
                        });
                    });
                } else {
                    var groupes = groupesProfils(f);
                    Object.keys(groupes).forEach(function (cible) {
                        var points = groupes[cible], pression = Number(points[points.length - 1].pression_m);
                        series.push({
                            id: cible, noeuds: points.map(function (pt) { return pt.noeud; }), valeur: pression,
                            etiquette: PL.etiquettePression(cible, pression),
                            libelle: 'Vers ' + cible + ' · pression ' + PL.fr(pression, 1) + ' m', couleur: couleurEtat(pression)
                        });
                        points.forEach(function (pt, i) {
                            if (i) { segments.push({ pipe_id: pt.segment, length_m: (pt.distance_km - points[i - 1].distance_km) * 1000 }); }
                        });
                    });
                }
                if (!series.length) { return absent("Cette carte n'a pas été produite par le dernier calcul."); }
                var legendes = C.superposer(svg, modele, series);
                unite = PL.unite(P.reseau, segments);
                items = [
                    { libelle: 'Conduite', couleur: jeton('--hp-carte-lien'), forme: 'trait' },
                    { libelle: 'Jonction', couleur: jeton('--hp-carte-noeud') },
                    { libelle: 'Réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }
                ].concat(legendes.map(function (l) { return { id: l.id, libelle: l.libelle, couleur: l.couleur, forme: 'trait' }; }));
                PL.notesPression(series.map(function (serie) { return serie.valeur; })).forEach(function (note) {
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
            var d = ctx.donnees(), type = typePlan(f), cles = [];
            if (!d) { return cles; }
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
                var pressions = [], n = 0;
                if (type === 'branches') {
                    var stats = ((plans().resultats || {}).simulation || {}).node_pressure_stats || {};
                    var cibles = Object.keys(cheminsCritiques());
                    n = cibles.length;
                    pressions = cibles.map(function (c) { return stats[c] ? Number(stats[c].min) : NaN; });
                } else {
                    var groupes = groupesProfils(f);
                    n = Object.keys(groupes).length;
                    pressions = Object.keys(groupes).map(function (c) { var pts = groupes[c]; return Number(pts[pts.length - 1].pression_m); });
                }
                var tri = pressions.filter(isFinite).sort(function (a, b) { return a - b; });
                cles.push({ valeur: fr(n), unite: '', libelle: type === 'branches' ? 'Chemins critiques' : 'Chemins tracés' });
                if (tri.length) { cles.push({ valeur: fr(tri[0], 1), unite: 'm', libelle: "Pression la plus basse à l'arrivée" }); }
                if (tri.length > 1 && type !== 'branches') { cles.push({ valeur: fr(tri[tri.length - 1], 1), unite: 'm', libelle: "Pression la plus haute à l'arrivée" }); }
            }
            return cles;
        }

        return { typePlan: typePlan, dessiner: dessiner, chiffres: chiffres };
    }

    window.HPGaleriePlans = { typePlan: typePlan, creer: creer };
}());
