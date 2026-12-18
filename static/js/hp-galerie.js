/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-18
 * Objet : Galerie des sorties graphiques (templates/outputs_viewer.html). Lit /galerie/<projet>/figures
 *         (classement, titres, doublons et figures écartées décidés côté serveur :
 *         core/galerie_sorties.py) ; filtres par thème, recherche, documents, visionneuse plein
 *         écran (précédente, suivante, flèches, Échap) avec export haute définition et données CSV.
 */
(function () {
    'use strict';
    var racine = document.getElementById('galerie');
    if (!racine || !window.HPAnalyse) { return; }
    var fr = window.HPAnalyse.fr, esc = window.HPAnalyse.texte;
    var projet = racine.dataset.projet, P = encodeURIComponent(projet);
    var $ = function (id) { return document.getElementById(id); };
    var taille = function (o) { return !o ? '' : (o >= 1048576 ? fr(o / 1048576, 1) + ' Mo' : fr(Math.max(1, o / 1024)) + ' ko'); };
    var nomFichier = function (c) { return String(c || '').split('/').pop(); };
    var figures = [], themes = [], filtre = 'toutes', recherche = '', visibles = [];
    var C = window.HPCarte, O = window.HPPlanOutils, PL = window.HPPlans;
    var plansDonnees = null;

    fetch('/galerie/' + P + '/figures', { headers: { Accept: 'application/json' } })
        .then(function (r) { if (!r.ok) { throw new Error(r.status); } return r.json(); })
        .then(initialiser)
        .catch(function () { $('galResume').textContent = 'Les figures de ce projet ne peuvent pas être lues pour le moment.'; });

    function initialiser(D) {
        figures = D.figures || [];
        themes = D.themes || [];
        var doublons = D.doublons || [], ecartees = D.ecartees || [], docs = D.documents || [];
        $('galResume').textContent = figures.length
            ? fr(figures.length) + ' ' + (figures.length > 1 ? 'figures produites' : 'figure produite') + ' par le calcul'
                + (doublons.length ? ' · ' + fr(doublons.length) + ' ' + (doublons.length > 1 ? 'doublons masqués' : 'doublon masqué') : '')
                + (ecartees.length ? ' · ' + fr(ecartees.length) + ' ' + (ecartees.length > 1 ? 'figures écartées' : 'figure écartée') : '')
            : 'Aucune figure pour ce projet : lancez une simulation depuis l\'atelier.';

        if (figures.length) {
            $('galFiltres').hidden = false;
            $('galFiltres').innerHTML = '<button type="button" class="gal-puce" data-filtre="toutes" aria-pressed="true">Toutes <b>' + fr(figures.length) + '</b></button>'
                + themes.map(function (t) {
                    var n = figures.filter(function (f) { return f.theme === t.cle; }).length;
                    return '<button type="button" class="gal-puce" data-filtre="' + esc(t.cle) + '" aria-pressed="false">' + esc(t.libelle) + ' <b>' + fr(n) + '</b></button>';
                }).join('')
                + '<label class="gal-recherche"><i class="fas fa-magnifying-glass" aria-hidden="true"></i><input type="search" id="galRecherche" placeholder="Rechercher (ex. wNode_7, chute)" aria-label="Rechercher une figure"></label>';
            $('galFiltres').addEventListener('click', function (e) {
                var b = e.target.closest('[data-filtre]'); if (!b) { return; }
                filtre = b.dataset.filtre;
                this.querySelectorAll('[data-filtre]').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
                dessiner();
            });
            $('galRecherche').addEventListener('input', function () { recherche = this.value.trim(); dessiner(); });
        }
        dessiner();
        chargerPlans();

        if (docs.length) {
            $('galDocsBloc').hidden = false;
            $('galDocs').innerHTML = docs.map(function (d) {
                var nom = nomFichier(d.chemin);
                return '<a class="gal-doc" href="' + esc(d.url) + '" target="_blank" rel="noopener"><i class="fas fa-file-lines" aria-hidden="true"></i><span><strong>'
                    + (/chemins_critiques/.test(nom) ? 'Analyse des chemins critiques' : esc(nom.replace(/\.[^.]+$/, '').replace(/_/g, ' ')))
                    + '</strong><small>' + esc(nom) + (d.taille ? ' · ' + taille(d.taille) : '') + '</small></span></a>';
            }).join('');
            $('galDocsNb').textContent = fr(docs.length) + ' ' + (docs.length > 1 ? 'documents' : 'document');
        }

        var dim = figures[0] && figures[0].dimensions;
        var note = (dim ? 'Figures en haute définition (' + fr(dim[0]) + ' × ' + fr(dim[1]) + ' px), affichées en vignettes. ' : '')
            + doublons.map(function (d) { return nomFichier(d.chemin) + ' est identique à ' + nomFichier(d.identique_a) + '. '; }).join('')
            + (figures.length ? 'Les textes à l\'intérieur des figures sont ceux produits par le calcul.' : '');
        $('galNote').textContent = note;
        $('galNote').hidden = !note;
        if (ecartees.length) {
            $('galEcartees').hidden = false;
            $('galEcarteesTitre').textContent = fr(ecartees.length) + ' ' + (ecartees.length > 1 ? 'figures écartées' : 'figure écartée') + ' en attente de correction de leur méthode';
            $('galEcarteesListe').innerHTML = ecartees.map(function (e) {
                return '<li><strong>' + esc(e.titre) + '</strong> (' + esc(nomFichier(e.chemin)) + ') : ' + esc(e.raison) + '.</li>';
            }).join('');
        }
        document.documentElement.dataset.galeriePrete = '1';
    }

    function dessiner() {
        var q = recherche.toLowerCase();
        visibles = [];
        $('galGroupes').innerHTML = themes.map(function (t) {
            if (filtre !== 'toutes' && filtre !== t.cle) { return ''; }
            var liste = figures.filter(function (f) { return f.theme === t.cle && (!q || (f.titre + ' ' + f.sous + ' ' + f.chemin).toLowerCase().indexOf(q) >= 0); });
            if (!liste.length) { return ''; }
            return '<section class="gal-groupe" aria-label="' + esc(t.libelle) + '"><div class="gal-groupe__tete"><h2>' + esc(t.libelle) + '</h2><span>' + fr(liste.length) + ' ' + (liste.length > 1 ? 'figures' : 'figure') + '</span></div><div class="gal-grille">'
                + liste.map(function (f) {
                    var k = visibles.push(f) - 1, titre = f.titre + (f.sous ? ', ' + f.sous : '');
                    var media = typePlan(f)
                        ? '<div class="gal-carte__plan" data-plan="' + k + '"></div>'
                        : '<button type="button" class="gal-carte__ouvrir" data-ouvrir="' + k + '" aria-label="Agrandir : ' + esc(titre) + '"><img src="' + esc(f.vignette) + '" alt="" loading="lazy"></button>';
                    return '<article class="gal-carte' + (typePlan(f) ? ' gal-carte--plan' : '') + '">' + media
                        + '<div class="gal-carte__corps"><div class="gal-carte__texte"><p class="gal-carte__titre">' + esc(f.titre) + '</p><p class="gal-carte__sous">' + esc(f.sous) + (f.sous && f.taille ? ' · ' : '') + taille(f.taille) + '</p></div>'
                        + '<a class="gal-carte__dl" href="' + esc(f.url) + '" download title="Télécharger en haute définition" aria-label="Télécharger ' + esc(titre) + '"><i class="fas fa-download" aria-hidden="true"></i></a></div></article>';
                }).join('') + '</div></section>';
        }).join('') || (figures.length ? '<p class="gal-vide">Aucune figure ne correspond à la recherche.</p>' : '');
        observerPlans();
    }

    // ---------- Cartes en plan interactif ----------
    var observateur = ('IntersectionObserver' in window) ? new IntersectionObserver(function (entrees) {
        entrees.forEach(function (e) {
            if (e.isIntersecting && dessinerPlan(e.target)) { observateur.unobserve(e.target); }
        });
    }, { rootMargin: '200px' }) : null;

    function typePlan(f) {
        var nom = nomFichier(f.chemin).replace(/\.(png|jpe?g)$/i, '');
        if (/^non_conformites/.test(nom)) { return 'non_conformites'; }
        if (/^recommandations/.test(nom)) { return 'recommandations'; }
        if (/^branches_critiques/.test(nom)) { return /_source_/.test(nom) ? 'branches_source' : 'branches'; }
        if (/^carte_profils_chute_pression_/.test(nom)) { return 'profils'; }
        return null;
    }

    function sourceDe(f) {
        var nom = nomFichier(f.chemin).replace(/\.(png|jpe?g)$/i, '');
        var m = nom.match(/_source_(\w+)$/) || nom.match(/^carte_profils_chute_pression_(\w+)/);
        return m ? m[1] : null;
    }

    function jeton(nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }

    function chargerPlans() {
        if (!C || !O || !PL) { return; }
        var lire = function (url) {
            return fetch(url, { headers: { Accept: 'application/json' } })
                .then(function (r) { return r.ok ? r.json() : null; })
                .catch(function () { return null; });
        };
        Promise.all([
            lire('/network_data/' + P),
            lire('/get_project_results/' + P),
            lire('/galerie/' + P + '/plans')
        ]).then(function (r) {
            plansDonnees = { reseau: r[0], resultats: r[1], plans: r[2] };
            // Les cartes déjà rendues sans données sont reconstruites, puis observées.
            dessiner();
        });
    }

    function observerPlans() {
        document.querySelectorAll('[data-plan]').forEach(function (zone) {
            if (zone.dataset.dessine) { return; }
            if (observateur) { observateur.observe(zone); } else { dessinerPlan(zone); }
        });
    }

    function cheminsCritiques() {
        var r = (plansDonnees || {}).resultats || {};
        return ((r.desktop_result || {}).critical_paths_analysis || (r.simulation || {}).critical_paths_analysis || {});
    }

    function seuilsProjet() {
        var p = ((plansDonnees || {}).resultats || {}).params_used || {};
        return { min: Number(p.seuil), max: Number(p.seuil_max) };
    }

    function couleurEtat(pression) {
        var s = seuilsProjet();
        if (!isFinite(pression)) { return jeton('--hp-carte-noeud'); }
        if (isFinite(s.min) && pression < s.min) { return jeton('--hp-carte-crit'); }
        if (isFinite(s.max) && pression > s.max) { return jeton('--hp-carte-warn'); }
        return jeton('--hp-carte-ok');
    }

    function uniteProjet() {
        var segments = [];
        var chemins = cheminsCritiques();
        Object.keys(chemins).forEach(function (k) {
            (chemins[k].segments || []).forEach(function (sg) { segments.push(sg); });
        });
        return PL.unite(plansDonnees.reseau, segments);
    }

    function dessinerPlan(zone) {
        var f = visibles[+zone.dataset.plan];
        if (!f || !plansDonnees || !plansDonnees.reseau || !C) { return false; }
        var scene = PL.scene('galPlanModele');
        if (!scene) { return false; }
        zone.dataset.dessine = '1';
        zone.appendChild(scene);
        var svg = scene.querySelector('[data-role="plan"]');
        var modele = C.preparer(plansDonnees.reseau, plansDonnees.resultats || {});
        var type = typePlan(f), source = sourceDe(f), items = [], segments = [];
        var cadre = PL.cadre(plansDonnees.reseau), unite = uniteProjet();
        if (!plansDonnees.resultats && type !== 'recommandations') {
            PL.message(zone, "Cette carte n'a pas été produite par le dernier calcul : résultats indisponibles.");
            scene.remove();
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
            var futur = (plansDonnees.plans || {}).reseau_futur;
            if (!futur) {
                PL.message(zone, "Cette carte n'a pas été produite par le dernier calcul : réseau futur indisponible.");
                scene.remove();
                return true;
            }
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
                var stats = ((plansDonnees.resultats || {}).simulation || {}).node_pressure_stats || {};
                Object.keys(cheminsCritiques()).forEach(function (cible) {
                    var noeuds = [];
                    (cheminsCritiques()[cible].segments || []).forEach(function (sg, i) {
                        if (!i) { noeuds.push(sg.node_from); }
                        noeuds.push(sg.node_to);
                        segments.push(sg);
                    });
                    var pression = stats[cible] ? Number(stats[cible].min) : NaN;
                    var negative = isFinite(pression) && pression < 0;
                    series.push({
                        id: cible, noeuds: noeuds, valeur: pression,
                        etiquette: cible + (negative ? ' · pression négative' : ' · ' + PL.fr(pression, 1) + ' m'),
                        libelle: 'Vers ' + cible + ' · pression min ' + PL.fr(pression, 1) + ' m',
                        couleur: couleurEtat(pression)
                    });
                });
            } else {
                var groupes = {};
                ((plansDonnees.plans || {}).profils_chute_pression || []).forEach(function (pr) {
                    if (source && pr.source !== source) { return; }
                    if (!/^source_only:/.test(pr.scenario) && type === 'branches_source') { return; }
                    (groupes[pr.cible] = groupes[pr.cible] || []).push.apply(groupes[pr.cible], pr.points);
                });
                Object.keys(groupes).forEach(function (cible) {
                    var points = groupes[cible], pression = Number(points[points.length - 1].pression_m);
                    var negative = isFinite(pression) && pression < 0;
                    series.push({
                        id: cible, noeuds: points.map(function (pt) { return pt.noeud; }), valeur: pression,
                        etiquette: cible + (negative ? ' · pression négative' : ' · ' + PL.fr(pression, 1) + ' m'),
                        libelle: 'Vers ' + cible + ' · pression ' + PL.fr(pression, 1) + ' m',
                        couleur: couleurEtat(pression)
                    });
                    points.forEach(function (pt, i) {
                        if (i) { segments.push({ pipe_id: pt.segment, length_m: (pt.distance_km - points[i - 1].distance_km) * 1000 }); }
                    });
                });
            }
            if (!series.length) {
                PL.message(zone, "Cette carte n'a pas été produite par le dernier calcul.");
                scene.remove();
                return true;
            }
            var legendes = C.superposer(svg, modele, series);
            unite = PL.unite(plansDonnees.reseau, segments);
            items = [
                { libelle: 'Conduite', couleur: jeton('--hp-carte-lien'), forme: 'trait' },
                { libelle: 'Jonction', couleur: jeton('--hp-carte-noeud') },
                { libelle: 'Réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }
            ].concat(legendes.map(function (l) { return { id: l.id, libelle: l.libelle, couleur: l.couleur, forme: 'trait' }; }));
            if (series.some(function (serie) { return isFinite(serie.valeur) && serie.valeur < 0; })) {
                items.push({ libelle: PL.NOTE_PRESSION_NEGATIVE, note: true });
            }
        }

        PL.legende(scene, items);
        O.equiper(scene, svg, cadre, unite);
        PL.brancherLegende(scene, svg);
        return true;
    }

    // ---------- Visionneuse ----------
    var vis = $('galVis'), courant = 0;
    function montrer(k) {
        courant = (k + visibles.length) % visibles.length;
        var f = visibles[courant];
        $('galVisImg').src = f.url;
        $('galVisImg').alt = f.titre + (f.sous ? ', ' + f.sous : '');
        $('galVisTitre').textContent = f.titre;
        $('galVisSous').textContent = f.sous;
        $('galVisCompteur').textContent = fr(courant + 1) + ' / ' + fr(visibles.length);
        $('galVisDl').href = f.url;
        $('galVisPied').textContent = nomFichier(f.chemin) + (f.dimensions ? ' · ' + fr(f.dimensions[0]) + ' × ' + fr(f.dimensions[1]) + ' px' : '') + (f.taille ? ' · ' + taille(f.taille) : '');
        $('galVisCsv').hidden = !/^courbes\/|pdc|pression|vitesse/i.test(f.chemin);
        $('galVisEtat').textContent = '';
    }
    $('galGroupes').addEventListener('click', function (e) {
        var b = e.target.closest('[data-ouvrir]'); if (!b) { return; }
        montrer(+b.dataset.ouvrir);
        vis.showModal();
    });
    vis.addEventListener('click', function (e) {
        var b = e.target.closest('[data-vis]'); if (!b) { return; }
        var action = b.dataset.vis;
        if (action === 'fermer') { vis.close(); }
        else if (action === 'prec' || action === 'suiv') { montrer(courant + (action === 'suiv' ? 1 : -1)); }
        else if (action === 'exporter') { exporter(b); }
        else if (action === 'csv') { exporterCsv(b); }
    });
    vis.addEventListener('keydown', function (e) {
        if (e.target.tagName === 'SELECT') { return; }
        if (e.key === 'ArrowRight') { montrer(courant + 1); }
        if (e.key === 'ArrowLeft') { montrer(courant - 1); }
    });

    function poster(url, corps) {
        return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) });
    }
    function etat(texte) { $('galVisEtat').textContent = texte; }
    function exporter(bouton) {
        var f = visibles[courant], style = $('galVisStyle');
        bouton.disabled = true;
        etat('Génération de la figure (' + style.options[style.selectedIndex].text.toLowerCase() + ')…');
        poster('/generate_high_res/' + P, { file_path: f.chemin, style: style.value })
            .then(function (r) { return r.json(); })
            .then(function (d) {
                if (!d.success) { throw new Error(d.error || 'export impossible'); }
                window.open(d.download_url, '_blank', 'noopener');
                etat('Figure générée : elle s\'ouvre dans un nouvel onglet.');
            })
            .catch(function (err) { etat('Export impossible : ' + (err.message || err) + '.'); })
            .then(function () { bouton.disabled = false; });
    }
    function exporterCsv(bouton) {
        var f = visibles[courant];
        bouton.disabled = true;
        etat('Extraction des données…');
        poster('/export_csv/' + P, { file_path: 'graphiques_300_dpi/' + nomFichier(f.chemin) })
            .then(function (r) { if (!r.ok) { throw new Error('données indisponibles pour cette figure'); } return r.blob(); })
            .then(function (b) {
                var a = document.createElement('a');
                a.href = URL.createObjectURL(b); a.download = nomFichier(f.chemin).replace(/\.(png|jpe?g)$/i, '.csv');
                document.body.appendChild(a); a.click(); a.remove();
                setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
                etat('Données CSV téléchargées.');
            })
            .catch(function (err) { etat('Export CSV impossible : ' + (err.message || err) + '.'); })
            .then(function () { bouton.disabled = false; });
    }
}());
