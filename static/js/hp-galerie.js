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
                    return '<article class="gal-carte"><button type="button" class="gal-carte__ouvrir" data-ouvrir="' + k + '" aria-label="Agrandir : ' + esc(titre) + '"><img src="' + esc(f.vignette) + '" alt="" loading="lazy"></button>'
                        + '<div class="gal-carte__corps"><div class="gal-carte__texte"><p class="gal-carte__titre">' + esc(f.titre) + '</p><p class="gal-carte__sous">' + esc(f.sous) + (f.sous && f.taille ? ' · ' : '') + taille(f.taille) + '</p></div>'
                        + '<a class="gal-carte__dl" href="' + esc(f.url) + '" download title="Télécharger en haute définition" aria-label="Télécharger ' + esc(titre) + '"><i class="fas fa-download" aria-hidden="true"></i></a></div></article>';
                }).join('') + '</div></section>';
        }).join('') || (figures.length ? '<p class="gal-vide">Aucune figure ne correspond à la recherche.</p>' : '');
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
