/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-26
 * Objet : Galerie des sorties graphiques (templates/outputs_viewer.html), présentation à onglets :
 *         rail des thèmes à gauche (classement, titres, doublons et figures écartées décidés côté
 *         serveur : core/galerie_sorties.py), une seule figure en grand au centre, panneau de lecture
 *         à droite (chiffres clés mesurés, légende, navigation, exports). Cartes : js/hp-galerie-plans.js ;
 *         courbes interactives redessinées à partir des résultats (HPResultatsDonnees.deriver) ;
 *         profils de perte de charge interactifs : js/hp-galerie-profil.js ;
 *         exports PNG et CSV de la figure affichée : js/hp-galerie-export.js ;
 *         bilan de demande des scénarios source seule en PDA (ADR 0009) ;
 *         carte des interventions : js/hp-galerie-interventions.js ; chemin du nœud le plus défavorable, classes en
 *         pourcentage, linéaire par vitesse, diamètre et matériau : js/hp-galerie-details.js ;
 *         images à lire à pleine résolution d'un clic. Aucun seuil ni aucune valeur par défaut.
 */
(function () {
    'use strict';
    var racine = document.getElementById('galerie');
    if (!racine || !window.HPAnalyse || !window.HPGaleriePlans || !window.HPGalerieExport) { return; }
    var A = window.HPAnalyse, fr = A.fr, esc = A.texte, vc = A._outils.valeurCourte;
    var projet = racine.dataset.projet, P = encodeURIComponent(projet);
    var $ = function (id) { return document.getElementById(id); };
    var nomFichier = function (c) { return String(c || '').split('/').pop(); };
    var HORIZONS = [['immediat_0_24h', 'I', 'Immédiat', '0 à 24 h'], ['court_terme_1_7j', 'C', 'Court terme', '1 à 7 jours'], ['structurel_plus_7j', 'S', 'Structurel', 'au-delà de 7 jours']];
    var NS = 'http://www.w3.org/2000/svg';

    var themes = [], ordre = [], courant = 0, dernierParTheme = {};
    var plansDonnees = null, derivees = null;
    var scene = $('galScene'), zone = $('galZone');
    var Export = window.HPGalerieExport, tableau = null;   // valeurs tracées par la figure affichée

    function donnees() {
        if (!derivees && plansDonnees && plansDonnees.resultats && window.HPResultatsDonnees) {
            derivees = window.HPResultatsDonnees.deriver(plansDonnees.resultats, plansDonnees.reseau || {}, A, HORIZONS);
        }
        return derivees;
    }
    var Profil = window.HPGalerieProfil, Details = window.HPGalerieDetails;
    var Plans = window.HPGaleriePlans.creer({ plans: function () { return plansDonnees; }, donnees: donnees });

    var lire = function (url) {
        return fetch(url, { headers: { Accept: 'application/json' } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .catch(function () { return null; });
    };
    Promise.all([
        lire('/galerie/' + P + '/figures'), lire('/network_data/' + P),
        'sansResultats' in racine.dataset ? null : lire('/get_project_results/' + P), lire('/galerie/' + P + '/plans')
    ]).then(function (r) {
        if (!r[0]) { $('galResume').textContent = 'Les figures de ce projet ne peuvent pas être lues pour le moment.'; return; }
        plansDonnees = { reseau: r[1], resultats: r[2], plans: r[3] };
        window.HPPlans.adopter(r[1]);
        initialiser(r[0]);
    });

    /* Les courbes horaires sont dessinées ici avec le dernier calcul : toujours proposées, une seule fois, à leur rang.
       Leurs images de publication, d'un calcul parfois plus ancien, ne sont montrées qu'en l'absence de séries. */
    function avecCourbes(figures, courbes) {
        var sim = ((plansDonnees || {}).resultats || {}).simulation || {};
        var dispo = courbes.filter(function (c) {
            if (Plans.typePlan(c)) { return !!(plansDonnees.reseau && plansDonnees.resultats); }   // carte dessinée par la page
            var series = /^vitesses/.test(c.chemin) ? [sim.link_velocity_ts] : /^ligne/.test(c.chemin) ? [sim.link_velocity_ts, sim.node_pressure_ts] : [sim.node_pressure_ts];
            return (sim.time_hours || []).length > 0 && series.every(function (x) { return Object.keys(x || {}).length > 0; });
        });
        var noms = dispo.map(function (c) { return c.chemin; });
        return figures.filter(function (f) { return noms.indexOf(nomFichier(f.chemin)) < 0; }).concat(dispo)
            .sort(function (a, b) { return (a.theme === 'annexes') - (b.theme === 'annexes') || a.rang - b.rang; });
    }

    // ---------- Rail : en-tête, thèmes, figures, documents ----------
    function initialiser(D) {
        var figures = D.figures || [], doublons = D.doublons || [], ecartees = D.ecartees || [], docs = D.documents || [];
        figures = avecCourbes(figures, D.courbes || []);
        themes = (D.libelles_themes || D.themes || []).filter(function (t) { return figures.some(function (f) { return f.theme === t.cle; }); });
        ordre = [];
        themes.forEach(function (t) { figures.forEach(function (f) { if (f.theme === t.cle) { ordre.push(f); } }); });
        $('galResume').textContent = figures.length
            ? fr(figures.length) + ' ' + (figures.length > 1 ? 'figures' : 'figure')
                + (doublons.length ? ' · ' + fr(doublons.length) + ' ' + (doublons.length > 1 ? 'doublons masqués' : 'doublon masqué') : '')
            : 'Aucune figure pour ce projet : lancez une simulation depuis l\'atelier.';
        var pu = (plansDonnees.resultats || {}).params_used || {}, seuils = [];
        if (isFinite(A.nombre(pu.seuil, NaN)) && isFinite(A.nombre(pu.seuil_max, NaN))) {
            seuils.push('pression ' + vc(A.nombre(pu.seuil, NaN)) + ' à ' + vc(A.nombre(pu.seuil_max, NaN)) + ' m');
        }
        if (isFinite(A.nombre(pu.seuil_vitesse_min, NaN)) && isFinite(A.nombre(pu.seuil_vitesse_max, NaN))) {
            seuils.push('vitesse ' + vc(A.nombre(pu.seuil_vitesse_min, NaN)) + ' à ' + vc(A.nombre(pu.seuil_vitesse_max, NaN)) + ' m/s');
        }
        var pn = window.HPAvertissements.pn(plansDonnees.resultats), avis = window.HPAvertissements.messages(plansDonnees.resultats, true);
        if (pn) { seuils.push('conduites : ' + (pn === 'non renseignée' ? 'PN non renseignée' : pn)); }
        $('galAvis').textContent = avis.map(function (m) { return m.titre; }).join(' ') + ' Détail dans la page de résultats.';
        $('galAvis').hidden = !avis.length;
        $('galSeuils').textContent = seuils.length ? 'Seuils du projet : ' + seuils.join(' · ') : 'Seuils non définis dans le projet';
        if (docs.length) {
            $('galDocsBloc').hidden = false;
            $('galDocs').innerHTML = docs.map(function (d) {
                var nom = nomFichier(d.chemin);
                return '<li><a href="' + esc(d.url) + '" target="_blank" rel="noopener">'
                    + (/chemins_critiques/.test(nom) ? 'Analyse des chemins critiques' : esc(nom.replace(/\.[^.]+$/, '').replace(/_/g, ' '))) + '</a></li>';
            }).join('');
        }
        if (ecartees.length) {
            $('galEcartees').hidden = false;
            $('galEcarteesTitre').textContent = fr(ecartees.length) + ' ' + (ecartees.length > 1 ? 'figures écartées' : 'figure écartée') + ' en attente de correction';
            $('galEcarteesListe').innerHTML = ecartees.map(function (e) { return '<li><strong>' + esc(e.titre) + '</strong> : ' + esc(e.raison) + '.</li>'; }).join('');
        }
        if (!ordre.length) { $('galPanneau').hidden = true; zone.hidden = true; document.documentElement.dataset.galeriePrete = '1'; return; }
        var demande = decodeURIComponent((location.hash.match(/^#figure=(.+)$/) || [])[1] || '');
        var trouve = ordre.findIndex(function (f) { return f.chemin === demande; });
        afficher(trouve >= 0 ? trouve : 0);
        document.documentElement.dataset.galeriePrete = '1';
    }

    function figuresDuTheme(cle) { return ordre.filter(function (f) { return f.theme === cle; }); }
    function libelleTheme(cle) { var t = themes.filter(function (x) { return x.cle === cle; })[0]; return t ? t.libelle : cle; }

    function construireRail() {
        var actif = ordre[courant].theme;
        $('galThemes').innerHTML = themes.map(function (t) {
            var items = figuresDuTheme(t.cle), ouvert = t.cle === actif;
            return '<div class="gal-theme"><button type="button" class="hp-res-nav__entree gal-theme__onglet' + (ouvert ? ' is-actif' : '') + '" data-theme="' + esc(t.cle) + '" aria-expanded="' + ouvert + '">'
                + '<span class="gal-theme__point" aria-hidden="true"></span><span>' + esc(t.libelle) + '</span><span class="hp-res-nav__chiffre">' + fr(items.length) + '</span></button>'
                + (ouvert ? '<ul class="gal-rail__liste">' + items.map(function (f) {
                    var k = ordre.indexOf(f), choisi = k === courant;
                    return '<li><button type="button" class="gal-rail__figure' + (choisi ? ' is-active' : '') + '" data-index="' + k + '"' + (choisi ? ' aria-current="true"' : '') + '>'
                        + '<span>' + esc(f.titre) + '</span><span class="gal-rail__figure-sous">' + esc(f.sous || '') + '</span></button></li>';
                }).join('') + '</ul>' : '') + '</div>';
        }).join('');
        $('galSelect').innerHTML = ordre.map(function (f, k) {
            return '<option value="' + k + '">' + esc(libelleTheme(f.theme) + ' · ' + f.titre + (f.sous ? ' — ' + f.sous : '')) + '</option>';
        }).join('');
        $('galSelect').value = String(courant);
    }

    $('galThemes').addEventListener('click', function (e) {
        var b = e.target.closest('button'); if (!b) { return; }
        if (b.dataset.index) { afficher(+b.dataset.index); return; }
        var cle = b.dataset.theme;
        if (!cle || ordre[courant].theme === cle) { return; }
        afficher(dernierParTheme[cle] !== undefined ? dernierParTheme[cle] : ordre.findIndex(function (f) { return f.theme === cle; }));
    });
    $('galSelect').addEventListener('change', function () { afficher(+this.value); });
    $('galPrec').addEventListener('click', function () { afficher(courant - 1); });
    $('galSuiv').addEventListener('click', function () { afficher(courant + 1); });
    document.addEventListener('keydown', function (e) {
        if (e.altKey || e.ctrlKey || e.metaKey || !ordre.length) { return; }
        var tag = (e.target.tagName || '').toLowerCase();
        if (tag === 'select' || tag === 'input' || tag === 'textarea') { return; }
        var cibles = { ArrowRight: courant + 1, ArrowLeft: courant - 1, Home: 0, End: ordre.length - 1 };
        if (e.key in cibles) { e.preventDefault(); afficher(cibles[e.key]); }
    });

    // ---------- Figure affichée et panneau de lecture ----------
    function afficher(k) {
        courant = Math.max(0, Math.min(ordre.length - 1, k));
        var f = ordre[courant], items = figuresDuTheme(f.theme);
        dernierParTheme[f.theme] = courant;
        construireRail();
        $('galTheme').textContent = libelleTheme(f.theme) + ' · ' + fr(items.indexOf(f) + 1) + ' sur ' + fr(items.length);
        $('galTitre').textContent = f.titre;
        $('galSous').textContent = f.sous || '';
        $('galRang').textContent = fr(courant + 1) + ' sur ' + fr(ordre.length);
        $('galPrec').disabled = courant === 0;
        $('galSuiv').disabled = courant === ordre.length - 1;
        $('galEtat').textContent = '';
        history.replaceState(null, '', '#figure=' + encodeURIComponent(f.chemin));
        construireFigure(f);
        $('galCsv').hidden = !tableau;
    }

    function construireFigure(f) {
        tableau = null;
        scene.innerHTML = '';
        scene.className = 'gal-scene';
        zone.classList.remove('is-zoome');
        $('galAide').hidden = true;
        $('galLegende').innerHTML = '';
        $('galListe').innerHTML = '';
        $('galNotes').innerHTML = '';
        $('galLegendeBloc').hidden = true;
        $('galListeBloc').hidden = true;
        $('galNotesBloc').hidden = true;
        $('galScenario').hidden = true;
        $('galLecture').hidden = true;
        $('galLectureAuto').hidden = true;
        $('galEffetBloc').hidden = true;
        $('galClassesBloc').hidden = true;
        $('galListeTitre').textContent = 'Chemins';
        var cles = [], plans = (plansDonnees || {}).plans || {};
        var profils = plans.profils_chute_pression, bilan = plans.bilan_epanet;
        if (Plans.typePlan(f) && Plans.dessiner(scene, f, 'galPlanModele')) {
            scene.classList.add('gal-scene--carte');
            cles = Plans.chiffres(f);
            tableau = scene.querySelector('svg[data-role="plan"]') ? Plans.tableau(f) : null;
            montrerClasses(f);
            $('galScenario').textContent = Plans.scenario(f);
            $('galScenario').hidden = !$('galScenario').textContent;
            var legende = scene.querySelector('[data-role="legende"]');
            if (legende && legende.children.length) {
                // Les entrées sélectionnables (un chemin chacune) vont dans la liste ;
                // la légende ne garde que la symbologie.
                var chemins = Array.prototype.slice.call(legende.querySelectorAll('[data-legende-id]'));
                if (chemins.length) {
                    var ulListe = document.createElement('ul');
                    ulListe.className = 'hp-res-scene__legende';
                    chemins.forEach(function (li) { ulListe.appendChild(li); });
                    $('galListe').appendChild(ulListe);
                }
                // Les remarques ne sont pas une légende : elles restent dans le panneau, sous les chiffres clés.
                Array.prototype.slice.call(legende.querySelectorAll('li.hp-plan-note')).forEach(function (li) {
                    $('galNotes').appendChild(li);
                });
                // La symbologie reste dans la scène : elle est superposée en bas de la carte
                // (même principe que la légende de /simulation/model).
            }
            montrerInterventions(f);
        } else if (Profil && Profil.estProfil(f) && Profil.chemins(f, profils, bilan).length) {
            scene.classList.add('gal-scene--courbe');
            var svgP = document.createElementNS(NS, 'svg');
            svgP.setAttribute('class', 'gal-courbe');
            svgP.setAttribute('role', 'img');
            scene.appendChild(svgP);
            var p = (donnees() || {}).p || {};
            $('galScenario').textContent = Profil.scenario(f, bilan);
            $('galScenario').hidden = false;
            // Légende visible avant le tracé : la hauteur du repère est mesurée sur la scène restante.
            $('galLegendeBloc').hidden = false;
            Profil.afficher(f, {
                svg: svgP, profils: profils, bilan: bilan, liste: $('galListe'), legende: $('galLegende'),
                lo: A.nombre(p.seuil, NaN), hi: A.nombre(p.seuil_max, NaN), hauteur: function () { return hauteurCourbe(720); },
                contexte: { largeur: function () { return scene.clientWidth; }, reseau: plansDonnees.reseau, demande: ((plansDonnees.resultats || {}).simulation_metadata || {}).demande },
                ajuster: function (fn) { ajuster(svgP, fn); },
                surChemin: function (lesCles, phrase, chemin) {
                    tableau = Export.profil(chemin);
                    $('galCsv').hidden = !tableau;
                    afficherChiffres(lesCles);
                    $('galLecture').textContent = phrase;
                    if (chemin.nonSatisfaite) { $('galLecture').insertAdjacentHTML('beforeend', (phrase ? ' ' : '') + '<a href="/arret/' + P + '">Ouvrir « Arrêt d\'ouvrage »</a>'); }
                    $('galLecture').hidden = !phrase && !chemin.nonSatisfaite;
                }
            });
            $('galListeBloc').hidden = !$('galListe').children.length;
            $('galLegendeBloc').hidden = !$('galLegende').children.length;
            return;
        } else if (plansDonnees.resultats && courbeConnue(f)) {
            scene.classList.add('gal-scene--courbe');
            var svg = document.createElementNS(NS, 'svg');
            svg.setAttribute('class', 'gal-courbe');
            svg.setAttribute('role', 'img');
            scene.appendChild(svg);
            cles = dessinerCourbe(f, svg);
            if (!cles) { return; }   // la ligne piézométrique remplit elle-même le panneau, à chaque choix
        } else {
            scene.classList.add('gal-scene--image');
            var img = document.createElement('img');
            img.src = f.url;
            img.alt = f.titre + (f.sous ? ', ' + f.sous : '');
            scene.appendChild(img);
            $('galAide').hidden = false;
            $('galAide').textContent = 'Cliquer pour lire à pleine résolution';
        }
        afficherChiffres(cles);
        $('galListeBloc').hidden = !$('galListe').children.length;
        $('galLegendeBloc').hidden = !$('galLegende').children.length;
        $('galNotesBloc').hidden = !$('galNotes').children.length;
    }

    /* Carte des durées : part des nœuds dans chaque classe de la légende. */
    var classes = [];
    function montrerClasses(f) {
        var d = donnees();
        classes = d && Plans.typePlan(f) === 'durees' ? Details.classesDurees(d) : [];
        $('galClassesTitre').textContent = d ? 'Part des ' + d.nomsP + ' selon le temps passé sous ' + fr(d.s.min) + ' m' : '';
        $('galClasses').innerHTML = Details.classesHtml(classes);
        $('galClassesBloc').hidden = !classes.length;
    }

    /* Carte des interventions : résumé, effet calculé et liste ordonnée des lieux. */
    function montrerInterventions(f) {
        var I = Plans.interventions(f), svg = scene.querySelector('svg[data-role="plan"]');
        if (!I || !svg) { return; }
        $('galLecture').textContent = window.HPInterventions.resume(I);
        $('galLecture').hidden = false;
        $('galEffet').innerHTML = window.HPInterventions.effetHtml(I);
        $('galEffetBloc').hidden = false;
        $('galListeTitre').textContent = 'Interventions';
        window.HPInterventions.lister($('galListe'), I, svg);
    }

    function afficherChiffres(cles) {
        $('galChiffres').innerHTML = cles.slice(0, 6).map(function (c) {
            return '<li class="gal-cle"><span class="gal-cle__valeur">' + esc(c.valeur) + (c.unite ? '<span class="gal-cle__unite">' + esc(c.unite) + '</span>' : '')
                + '</span><span class="gal-cle__libelle">' + esc(c.libelle) + '</span></li>';
        }).join('');
        $('galChiffresBloc').hidden = !cles.length;
    }

    /* Hauteur du repère au rapport de la zone (0,7 au plus) pour une largeur de repère donnée. */
    function hauteurCourbe(largeur) {
        var cadre = scene.getBoundingClientRect(), etroit = window.innerWidth < 1200;
        var rapport = cadre.width > 0 && cadre.height > 0 ? Math.min(0.7, (cadre.height - 8) / Math.max(cadre.width, etroit ? 720 : 0)) : 0;
        return Math.round(largeur * rapport);
    }

    scene.addEventListener('click', function () {
        if (!scene.classList.contains('gal-scene--image')) { return; }
        zone.classList.toggle('is-zoome');
        $('galAide').textContent = zone.classList.contains('is-zoome') ? 'Cliquer pour revenir à la vue entière' : 'Cliquer pour lire à pleine résolution';
    });

    // ---------- Courbes interactives ----------
    function courbeConnue(f) {
        return /^(pressions_enveloppe|pression_noeud_defavorable|vitesses_enveloppe|vitesses_lineaire_classes|ligne_piezometrique)/.test(nomFichier(f.chemin));
    }

    function messageCourbe(svg, texte) {
        svg.textContent = '';
        svg.dataset.message = '1';   // rien n'est tracé : l'export donne l'image du calcul
        svg.setAttribute('viewBox', '0 0 600 200');
        var t = document.createElementNS(NS, 'text');
        t.setAttribute('x', '300'); t.setAttribute('y', '100'); t.setAttribute('text-anchor', 'middle');
        t.setAttribute('font-size', '13'); t.textContent = texte;
        svg.appendChild(t);
    }

    /* Aucun seuil par défaut : sans seuil dans params_used, pas de ligne de seuil et une remarque
       dans le panneau, sous les chiffres clés (ce n'est pas un symbole de légende). */
    function noterSeuil() {
        var note = document.createElement('li');
        note.className = 'hp-plan-note';
        note.textContent = 'seuil non défini dans le projet';
        $('galNotes').appendChild(note);
    }

    /* Repère redessiné au rapport de la zone (0,7 au plus), puis textes rendus à 14 px au moins. */
    function ajuster(svg, dessiner) {
        dessiner();
        var vb = (svg.getAttribute('viewBox') || '').split(/\s+/).map(Number), rendu = svg.getBoundingClientRect();
        if (vb.length !== 4 || !vb[2] || !vb[3] || !rendu.width) { return; }
        var police = Math.max(11, 14 / Math.min(rendu.width / vb[2], rendu.height / vb[3]));
        svg.querySelectorAll('text').forEach(function (t) {
            if ((Number(t.getAttribute('font-size')) || 11) < police) { t.setAttribute('font-size', String(Math.round(police * 10) / 10)); }
        });
    }

    /* Même lecture que les résultats et la note (hp-lecture.js), à côté de la courbe. */
    function montrerLecture(lecture) { window.HPLecture.afficher($('galLectureAuto'), lecture); }

    function dessinerCourbe(f, svg) {
        var d = donnees(), cles = [], mesures = [];
        if (!d) { messageCourbe(svg, 'Résultats indisponibles'); return cles; }
        var reseau = plansDonnees.reseau || {}, nom = nomFichier(f.chemin);
        var s = {
            min: A.nombre(d.p.seuil, NaN), max: A.nombre(d.p.seuil_max, NaN),
            vmin: A.nombre(d.p.seuil_vitesse_min, NaN), vmax: A.nombre(d.p.seuil_vitesse_max, NaN)
        };
        var haut = hauteurCourbe;
        if (/^pressions_enveloppe/.test(nom)) {
            var serieNoeuds = d.abonnes.map(function (n) { return d.seriesP[n.id]; });
            ajuster(svg, function () { A.enveloppe(svg, serieNoeuds, d.heures, s.min, s.max, 'm', { hauteur: haut(720) }); });
            tableau = Export.enveloppe(serieNoeuds, d.heures, s.min, s.max, 'm');
            montrerLecture(window.HPLecture.enveloppePression(d.lecture));
            mesures.push(fr(d.abonnes.length) + ' ' + d.nomsP + ' · ' + fr(d.heures.length) + ' instants');
            cles.push({ valeur: fr(d.horsA.length), unite: '/ ' + fr(d.abonnes.length), libelle: (d.distinct ? 'Nœuds desservis' : 'Jonctions') + ' hors plage au moins une heure' });
            cles.push({ valeur: fr(d.heures.length), unite: '', libelle: 'Instants simulés' });
            if (!isFinite(s.min) || !isFinite(s.max)) { noterSeuil(); }
        } else if (/^pression_noeud_defavorable/.test(nom)) {
            if (d.pire) {
                var lu = window.HPLecture.pression(d.lecture, d.pire.id), rep = lu ? lu.repere : s;
                montrerLecture(lu);
                $('galTitre').textContent = f.titre + ' : ' + d.pire.id;
                montrerTrajet(d, reseau);
                ajuster(svg, function () { A.courbe(svg, d.seriesP[d.pire.id], d.heures, rep.min, rep.max, 'm', Object.assign({}, rep, { hauteur: haut(600), titre: d.pire.id + ' · pression au sol (m)' })); });
                tableau = Export.serie(d.heures, d.seriesP[d.pire.id], 'Pression de ' + d.pire.id + ' (m)');
                mesures.push('pression minimale ' + fr(d.pire.min, 1) + ' m · ' + d.pire.id
                    + (isFinite(d.heurePire) ? ' · ' + fr(d.heurePire) + ' h' : ''));
                cles.push({ valeur: fr(d.pire.min, 1), unite: 'm', libelle: 'Pression minimale (' + d.pire.id + ')' });
                if (isFinite(d.heurePire)) { cles.push({ valeur: fr(d.heurePire), unite: 'h', libelle: 'Heure du minimum' }); }
            } else {
                messageCourbe(svg, 'Aucune jonction avec série horaire de pression');
            }
            if (!isFinite(s.min) || !isFinite(s.max)) { noterSeuil(); }
        } else if (/^vitesses_enveloppe/.test(nom)) {
            var serieLiens = d.liens.map(function (l) { return d.seriesV[l.id].map(function (v) { return Math.abs(Number(v)); }); });
            var pointe = ((plansDonnees.plans || {}).pointe || {}).heure;
            ajuster(svg, function () { A.enveloppe(svg, serieLiens, d.heures, s.vmin, s.vmax, 'm/s', { pointe: pointe, hauteur: haut(720) }); });
            tableau = Export.enveloppe(serieLiens, d.heures, s.vmin, s.vmax, 'm/s');
            montrerLecture(window.HPLecture.enveloppeVitesse(d.lecture));
            mesures.push(fr(d.liens.length) + ' conduites · ' + fr(d.heures.length) + ' instants');
            if (isFinite(s.vmin) && isFinite(s.vmax)) {
                mesures.push("sous le seuil d'autocurage : " + fr(d.sousV.length) + ' · au-dessus du seuil haut : ' + fr(d.surV.length));
                cles.push({ valeur: fr(d.sousV.length), unite: '/ ' + fr(d.liens.length), libelle: "Conduites sous le seuil d'autocurage" });
                cles.push({ valeur: fr(d.surV.length), unite: '', libelle: 'Conduites au-dessus du seuil haut' });
            } else {
                noterSeuil();
            }
            if (isFinite(A.nombre(pointe, NaN))) { cles.push({ valeur: vc(A.nombre(pointe, NaN)), unite: 'h', libelle: 'Heure de pointe de la demande' }); }
        } else if (/^vitesses_lineaire_classes/.test(nom)) {
            var lin = Details.lineaire(d, reseau), avisLin = document.createElement('li');
            $('galTitre').textContent = f.titre + ' : ' + (/matériau/.test(lin.groupes[lin.groupes.length - 1].titre) ? 'vitesse, diamètre et matériau' : 'vitesse, diamètre et rugosité');
            $('galSous').textContent = 'Trois lectures du même linéaire : km, part et nombre de conduites';
            avisLin.textContent = lin.note;
            $('galNotes').appendChild(avisLin);
            svg.classList.add('gal-courbe--texte');
            svg.hpLargeur = Math.max(300, Math.min(720, scene.clientWidth));
            ajuster(svg, function () { A.repartitions(svg, lin.groupes, d.totalKm); });
            tableau = Export.repartition(lin.groupes, d.totalKm);
            mesures.push(fr(d.totalKm, 1) + ' km · ' + fr(d.liens.length) + ' conduites');
            cles.push({ valeur: fr(d.totalKm, 1), unite: 'km', libelle: 'Linéaire total' });
            cles.push({ valeur: fr(d.liens.length), unite: '', libelle: 'Conduites' });
            if (!isFinite(s.vmin) || !isFinite(s.vmax)) { noterSeuil(); }
        } else if (/^ligne_piezometrique/.test(nom) && window.HPChemins) {
            if (!isFinite(s.min) || !isFinite(s.max)) { noterSeuil(); }
            if (piezometrie(d, reseau, s, svg)) { return null; }
        }
        var lecture = mesures.join(' · ');
        svg.setAttribute('aria-label', lecture ? f.titre + ' : ' + lecture : f.titre);
        return cles;
    }

    /* Chemin de l'eau jusqu'au nœud le plus défavorable, à l'heure de son minimum : ses points, sa source, sa longueur. */
    var trajetPire = null;
    function montrerTrajet(d, reseau) {
        trajets = trajets || (window.HPChemins ? window.HPChemins.preparer(d, reseau) : null);
        var serie = (d.seriesP[d.pire.id] || []).map(Number), i = serie.indexOf(Math.min.apply(null, serie)), quand = window.HPLecture.heure(d.heures[i]);
        trajetPire = trajets ? window.HPTrajet.trajet(trajets, null, d.pire.id, i) : null;
        $('galListeTitre').textContent = 'Chemin de l\'eau à ' + quand;
        if (!trajetPire) {
            $('galSous').textContent = 'Pression horaire';
            $('galListe').innerHTML = '<p class="gal-trajet">' + (trajets ? 'À cette heure, aucune source n\'amène l\'eau jusqu\'à ce nœud.' : 'Chemin non déterminé : pressions et vitesses horaires indisponibles.') + '</p>';
            return;
        }
        var t = trajetPire, k = ordre.findIndex(function (x) { return /^ligne_piezometrique/.test(nomFichier(x.chemin)); });
        $('galSous').textContent = 'Alimenté par ' + t.source + ' · ' + fr(t.longueur / 1000, 1) + ' km · ' + fr(t.points.length - 1) + ' tronçon' + (t.points.length > 2 ? 's' : '');
        $('galListe').innerHTML = Details.cheminHtml(t);
        if (k < 0 || !trajets.top.some(function (e) { return e.id === t.cible; })) { return; }
        var bouton = document.createElement('button');
        bouton.type = 'button';
        bouton.className = 'btn btn-outline-secondary btn-sm';
        bouton.textContent = 'Voir la ligne piézométrique de ce chemin';
        bouton.addEventListener('click', function () { choixTrajet = { cible: t.cible, source: t.source, i: i }; afficher(k); });
        $('galListe').appendChild(bouton);
    }

    /* Ligne piézométrique : mêmes trajets, mêmes choix et même graphe que la page de résultats. */
    var trajets = null, choixTrajet = null, traceTrajet = null;
    function piezometrie(d, reseau, s, svg) {
        trajets = trajets || window.HPChemins.preparer(d, reseau);
        if (!trajets) { messageCourbe(svg, 'Ligne piézométrique non tracée : pressions et vitesses horaires indisponibles'); return false; }
        var P = window.HPAnalysePiezo, zoneListe = $('galListe'), bulle = document.createElement('div'), ul = document.createElement('ul');
        zoneListe.innerHTML = '<ol class="hp-chemins__top"></ol><div class="hp-chemins__choix"></div><div class="hp-chemins__instant"></div>';
        bulle.className = 'hp-piezo-bulle';
        bulle.hidden = true;
        scene.appendChild(bulle);
        ul.className = 'hp-res-scene__legende hp-piezo-legende';
        $('galLegende').appendChild(ul);
        // Légende et liste visibles avant le tracé : la place du graphe est mesurée sur la scène restante.
        $('galLegendeBloc').hidden = $('galListeBloc').hidden = false;
        svg.setAttribute('tabindex', '0');
        svg.classList.add('gal-courbe--ajustee');   // dessiné à la largeur de l'écran : pas de largeur minimale sur mobile
        var trace = null;
        dessinTrajet = function () {
            if (!trace || !svg.isConnected) { return; }
            var largeur = Math.max(300, scene.clientWidth), hauteur = window.innerWidth < 1200 ? Math.min(430, Math.max(320, largeur * 0.7)) : Math.min(scene.clientHeight - 8, largeur * 0.75);
            P.graphe(svg, trajets, trace, s, { largeur: largeur, hauteur: hauteur, police: largeur < 560 ? 11 : 13, bulle: bulle });
        };
        window.HPChemins.creer({
            m: trajets, top: zoneListe.children[0], choix: zoneListe.children[1], instant: zoneListe.children[2], depart: choixTrajet,
            surTrajet: function (t, choix, message) {
                choixTrajet = { cible: choix.cible, source: choix.source, i: choix.i };
                trace = traceTrajet = t;
                bulle.hidden = true;
                tableau = t ? P.tableau(t) : null;
                $('galCsv').hidden = !tableau;
                $('galLecture').textContent = t ? P.phrase(trajets, t, s).texte : message;
                $('galLecture').hidden = false;
                $('galSous').textContent = t ? 'De ' + t.source + ' à ' + t.cible + ' · ' + window.HPLecture.heure(trajets.heures[t.i]) + ' · ' + fr(t.longueur / 1000, 1) + ' km' : 'Vers ' + choix.cible;
                ul.innerHTML = t ? P.legendeHtml(trajets, t, s) : '';
                $('galLegendeBloc').hidden = !t;
                afficherChiffres(t ? P.bilan(t).map(function (c) { return { valeur: (c.signe && c.signe !== '=' ? c.signe + ' ' : '') + P.fr(c.valeur, 1), unite: 'm', libelle: c.libelle.charAt(0).toUpperCase() + c.libelle.slice(1) }; }) : []);
                if (t) { delete svg.dataset.message; dessinTrajet(); } else { messageCourbe(svg, message); }
            }
        });
        return true;
    }
    var dessinTrajet = null;
    if (window.ResizeObserver) { new ResizeObserver(function () { if (dessinTrajet) { dessinTrajet(); } }).observe(scene); }

    // ---------- Exports ----------
    function etat(texte) { $('galEtat').textContent = texte; }
    function nomExport(f, extension) {
        if (/^ligne_piezometrique/.test(nomFichier(f.chemin)) && traceTrajet) { return window.HPChemins.nomFichier(projet, trajets, traceTrajet, extension); }
        return (projet + '_' + nomFichier(f.chemin).replace(/\.(png|jpe?g)$/i, '')).replace(/[\\/:*?"<>|]+/g, '_') + extension;
    }
    function mentions() {
        var r = plansDonnees.resultats || {}, infos = r.project_info || {}, date = String(infos.timestamp || '').slice(0, 16).split('T');
        var origine = 'Projet ' + projet + (infos.scenario ? ' · ' + A.demande(r).phrase : '')
            + (date.length === 2 ? ' · calcul du ' + date[0].split('-').reverse().join('/') + ' à ' + date[1] : '') + ' · HydroPilot, EPANET';
        var notes = Array.prototype.map.call($('galNotes').children, function (li) { return li.textContent.trim(); });
        var lue = $('galLectureAuto').hidden ? null : $('galLectureAuto').querySelector('.hp-lecture__titre');
        var I = Plans.interventions(ordre[courant]);
        if (I) { return window.HPInterventions.mentions(I).concat($('galSeuils').textContent, origine); }
        var nomFigure = nomFichier(ordre[courant].chemin), phrase = /^ligne_piezometrique/.test(nomFigure) ? $('galLecture').textContent : '';
        if (/^pression_noeud_defavorable/.test(nomFigure) && trajetPire) { phrase = Details.cheminTexte(trajetPire); }
        if (!$('galClassesBloc').hidden) { phrase = $('galClassesTitre').textContent + '. ' + Details.classesTexte(classes) + '.'; }
        return [phrase, $('galScenario').hidden ? '' : $('galScenario').textContent, lue ? 'Lecture : ' + lue.textContent : ''].concat(notes, $('galSeuils').textContent, origine);
    }
    $('galPng').addEventListener('click', function () {
        var bouton = this, f = ordre[courant], plan = scene.querySelector('svg[data-role="plan"]'), svg = plan || scene.querySelector('svg.gal-courbe');
        if (!svg || svg.dataset.message) {
            // Figure montrée telle que le calcul l'a produite : son fichier d'origine.
            var lien = document.createElement('a');
            lien.href = f.url; lien.download = nomExport(f, '.png');
            document.body.appendChild(lien); lien.click(); lien.remove();
            return;
        }
        // Tous les lieux sont imprimés nets : la mise en évidence d'un lieu reste à l'écran.
        var choisi = Plans.interventions(f) ? $('galListe').querySelector('[data-lieu][aria-pressed="true"]') : null;
        if (choisi) { window.HPInterventions.designer(svg, null); }
        bouton.disabled = true;
        etat('Préparation de l\'image…');
        var image = Export.png({
            svg: svg, titre: $('galTitre').textContent, sous: $('galSous').textContent, mentions: mentions(),
            scene: plan ? plan.closest('.hp-res-scene') : null,
            legendes: [plan ? scene.querySelector('[data-role="legende"]') : null, $('galLegende'), plan && !Plans.interventions(f) ? $('galListe') : null]
        });
        if (choisi) { window.HPInterventions.designer(svg, choisi.dataset.lieu); }
        image.then(function (b) { Export.telecharger(b, nomExport(f, '.png')); etat('Image PNG téléchargée.'); })
            .catch(function (err) { etat('Export impossible : ' + (err.message || err) + '.'); })
            .then(function () { bouton.disabled = false; });
    });
    $('galCsv').addEventListener('click', function () {
        if (!tableau) { return; }
        Export.telecharger(new Blob([Export.csv(tableau)], { type: 'text/csv;charset=utf-8' }), nomExport(ordre[courant], '.csv'));
        etat('Données CSV téléchargées : ' + fr(tableau.lignes.length) + ' lignes.');
    });
}());
