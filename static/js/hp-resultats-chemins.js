/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-25
 * Objet : Thème « Chemins critiques » de la page de résultats (window.HPResultatsChemins, gabarit
 *         simulation_v2/_chemins.html) : un seul trajet à la fois, sa ligne piézométrique, son tracé sur le plan et les
 *         conduites où il perd sa charge. Choix du trajet : hp-chemins.js ; graphe : hp-analyse-piezometrie.js.
 *         Les conduites goulots relevées par les agents restent disponibles dans un volet replié.
 */
(function () {
    'use strict';

    var NB_PERTES = 8, MOTS = { crit: 'Critique', warn: 'Vigilance', ok: 'Conforme' };

    /* o : { nav, etatTheme, preparerPlan, rafraichir, implications, legende, modele, reseau, projet, origine } (hp-resultats.js) */
    function rendre(sec, d, o) {
        var A = window.HPAnalyse, C = window.HPCarte, P = window.HPAnalysePiezo, fr = A.fr, esc = A.texte;
        var role = function (nom) { return sec.querySelector('[data-role="' + nom + '"]'); };
        var svg = o.preparerPlan(sec, 'chemins', o.modele, { mode: 'neutre', rayon: 2.6, epaisseur: 1.8 });
        o.legende(role('legende'), [['warn', 'Trajet affiché'], ['reservoir', 'Réservoir, bâche'], ['lien', 'Autres conduites']]);
        o.implications(sec, d, 'chemins');
        goulots(d, role, svg, o);

        var m = window.HPChemins.preparer(d, o.reseau);
        role('contenu').hidden = !m;
        role('sans-trajet').hidden = Boolean(m);
        if (!m) {
            role('sans-trajet').textContent = d.unitesUs && !d.unitesConverties
                ? 'Calcul ancien en unités américaines, non converti : relancez le calcul pour tracer la ligne piézométrique.'
                : 'Aucun trajet à tracer : ce calcul ne donne pas les pressions et les vitesses heure par heure.';
            o.etatTheme(sec, 'neutre', 'Non évalué');
            o.nav('theme-chemins', 'neutre', '');
            return;
        }
        var pire = m.top[0], etat = window.HPLecture.juger(m.lecture, pire.id, pire.min, pire.min);
        o.etatTheme(sec, etat, MOTS[etat] || 'Vigilance');
        o.nav('theme-chemins', etat, fr(pire.min, 1) + '<small> m</small>');

        var seuils = { min: d.s.min, max: d.s.max }, courant = null, cadre = role('cadre'), graphe = role('piezo');
        function tracer() {
            if (!courant || !cadre.clientWidth) { return; }
            P.graphe(graphe, m, courant, seuils, { largeur: cadre.clientWidth, hauteur: cadre.clientWidth < 560 ? 340 : 430, bulle: role('bulle') });
        }
        function surTrajet(t, choix, message) {
            courant = t;
            role('titre').textContent = t ? 'De ' + t.source + ' à ' + t.cible : 'Vers ' + choix.cible;
            role('longueur').textContent = t ? fr(t.longueur / 1000, 1) + ' km' : '';
            role('phrase-bloc').hidden = role('bilan').hidden = cadre.hidden = role('cles').hidden = role('valeurs').hidden = !t;
            role('message').hidden = Boolean(t);
            role('image').hidden = !t;
            role('image-etat').textContent = '';
            role('image-etat').className = 'visually-hidden';
            role('message').textContent = message;
            role('bulle').hidden = true;
            surPlan(t, choix);
            if (!t) { role('graphe').textContent = ''; return; }
            var lu = P.phrase(m, t, seuils);
            role('phrase-point').dataset.etat = lu.etat;
            role('phrase').textContent = lu.texte;
            role('bilan').innerHTML = P.bilan(t).map(function (c) {
                return '<div><b>' + (c.signe ? '<i>' + c.signe + '</i> ' : '') + P.fr(c.valeur, 1) + ' m</b><span>' + c.libelle + '</span></div>';
            }).join('');
            role('cles').innerHTML = P.legendeHtml(m, t, seuils);
            tracer();
            var tab = P.tableau(t);
            role('table').innerHTML = '<thead><tr>' + tab.entetes.map(function (x, k) { return '<th scope="col"' + (k > 1 ? ' class="hp-col-num"' : '') + '>' + x + '</th>'; }).join('') + '</tr></thead><tbody>'
                + tab.lignes.map(function (l) {
                    return '<tr>' + l.map(function (x, k) { return k < 2 ? '<td>' + esc(x) + '</td>' : '<td class="hp-col-num">' + (x === null || !isFinite(x) ? '' : P.fr(x, tab.decimales[k])) + '</td>'; }).join('') + '</tr>';
                }).join('') + '</tbody>';
            var plus = P.pertes(t, NB_PERTES);
            var pertes = role('graphe'), lignes = plus.map(function (l, k) {
                return { id: l.id, perte: l.perte, detail: isFinite(l.diametre) ? 'DN ' + fr(l.diametre) : '', description: fr(l.longueur / 1000, 2) + ' km', forte: !k };
            });
            A.ajuster(pertes, function () {
                A.barres(pertes, lignes, 'm', function (x) {
                    C.cibler(svg, x.id);
                    o.rafraichir(svg);
                    svg.closest('.hp-res-scene').scrollIntoView({ block: 'nearest' });
                });
            });
        }
        /* Seul le trajet affiché est en couleur ; ses deux bouts sont nommés. */
        function surPlan(t, choix) {
            var ancien = svg.querySelector('.hp-carte-chemins');
            if (ancien) { ancien.remove(); }
            C.cibler(svg, null);
            if (t) {
                var noeuds = t.points.map(function (p) { return p.id; }), couleur = getComputedStyle(document.documentElement).getPropertyValue('--hp-carte-warn').trim();
                C.superposer(svg, o.modele, [
                    { id: 'trajet', noeuds: noeuds, couleur: couleur, etiquette: t.cible + ' (arrivée)', libelle: 'De ' + t.source + ' à ' + t.cible },
                    { id: 'trajet-retour', noeuds: noeuds.slice().reverse(), couleur: couleur, etiquette: t.source + ' (source)', libelle: '' }
                ], { epaisseur: 5 });
                svg.querySelector('.hp-carte-chemins').setAttribute('pointer-events', 'none');
            } else { C.cibler(svg, choix.cible); }
            o.rafraichir(svg);
        }

        var commandes = window.HPChemins.creer({ m: m, top: role('top'), choix: role('choix'), instant: role('instant'), surTrajet: surTrajet });

        role('image').addEventListener('click', function () {
            var bouton = this, t = courant, etatImage = role('image-etat');
            // Lu par les lecteurs d'écran ; à l'écran, seul un échec s'affiche : la page ne bouge pas à chaque image.
            var dire = function (texte, echec) { etatImage.textContent = texte; etatImage.className = echec ? 'hp-chemins__message' : 'visually-hidden'; };
            if (!t) { return; }
            bouton.disabled = true;
            dire('Préparation de l\'image…');
            window.HPChemins.image({ m: m, t: t, seuils: seuils, origine: o.origine }).then(function (b) {
                window.HPGalerieExport.telecharger(b, window.HPChemins.nomFichier(o.projet, m, t, '.png'));
                dire('Image PNG téléchargée.');
            }).catch(function (err) { dire('Export impossible : ' + (err.message || err) + '.', true); }).then(function () { bouton.disabled = false; });
        });

        // Le graphe et les étiquettes du plan suivent la largeur de la page ; la section est dessinée avant d'être visible.
        var largeur = 0;
        if (window.ResizeObserver) {
            new ResizeObserver(function () { if (cadre.clientWidth !== largeur) { largeur = cadre.clientWidth; tracer(); surPlan(courant, commandes.etat()); } }).observe(cadre);
        }
    }

    /* Conduites goulots des agents : c'est à elles que renvoient les actions proposées. */
    function goulots(d, role, svg, o) {
        var A = window.HPAnalyse, fr = A.fr, esc = A.texte, bloc = role('goulots');
        bloc.hidden = !d.ordreG.length;
        if (!d.ordreG.length) { return; }
        role('goulots-titre').textContent = 'Conduites goulots relevées par les agents (' + fr(d.ordreG.length) + ')';
        var pret = false;
        A.tableau(role('lignes'), role('plus'), d.ordreG.map(function (k) { return d.goulots[k]; }), function (g) {
            var causes = g.raison.replace(/Diamètre très faible \(DN\d+\)\s*\+?\s*/, '').split(' + ').filter(Boolean);
            var dn = (g.raison.match(/DN\d+/) || [''])[0] || (g.seg ? 'DN' + fr(g.seg.diameter_mm) : '');
            return '<td><strong>' + esc(g.id) + '</strong></td><td>' + esc(dn || '—') + '</td><td class="hp-col-num">' + fr(g.cibles.length) + '</td><td>' + esc(causes.join(' · ')) + '</td>';
        }, function (g) {
            if (!pret) { return; }   // la première ligne est choisie d'office : elle ne doit pas viser le plan
            window.HPCarte.cibler(svg, g.id);
            o.rafraichir(svg);
        });
        pret = true;
    }

    window.HPResultatsChemins = { rendre: rendre };
}());
