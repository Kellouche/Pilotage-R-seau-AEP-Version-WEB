/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Page « Arrêt d'ouvrage » : listes déroulantes avec recherche, à choix multiple, une par genre d'ouvrage.
 *         Un ouvrage déjà à l'arrêt dans le modèle est montré mais ne se choisit pas.
 */
(function () {
    'use strict';

    var A = window.HPArret, esc = A.esc, nb = A.nb, VISIBLES = 60;
    var ORDRE = ['conduite', 'pompe', 'vanne', 'source', 'reservoir'];
    var INTITULES = { conduite: 'Choisir des conduites', pompe: 'Choisir des pompes', vanne: 'Choisir des vannes', source: 'Choisir des sources', reservoir: 'Choisir des réservoirs' };

    /* zone : élément à remplir ; ouvrages : inventaire ; genres : genres proposés ; choisis() : clés retenues ; basculer(cle) ;
       ouverte(genre) : une liste vient de s'ouvrir. */
    function construire(zone, ouvrages, genres, choisis, basculer, ouverte) {
        var parGenre = {};
        ouvrages.forEach(function (o) { (parGenre[o.genre] = parGenre[o.genre] || []).push(o); });
        var presents = ORDRE.filter(function (g) { return parGenre[g] && (!genres || genres.indexOf(g) >= 0); });
        zone.innerHTML = presents.map(function (g) {
            return '<div class="ao-liste" data-genre="' + g + '"><button type="button" class="form-select" aria-expanded="false" aria-haspopup="listbox">' + INTITULES[g] + ' (' + nb(parGenre[g].length) + ')</button><div class="ao-liste__panneau" hidden>'
                + '<input type="search" class="form-control form-control-sm" autocomplete="off" placeholder="Rechercher un identifiant" aria-label="Rechercher : ' + A.GENRES[g][1] + '"><ul class="ao-liste__options" role="listbox" aria-multiselectable="true" aria-label="' + INTITULES[g] + '"></ul></div></div>';
        }).join('') || '<p class="ao-aide">Ce réseau ne contient aucun ouvrage de ce genre.</p>';
        zone.querySelectorAll('.ao-liste').forEach(function (boite) { animer(boite, parGenre[boite.dataset.genre], choisis, basculer, ouverte); });
    }

    function fermerTout() {
        document.querySelectorAll('.ao-liste').forEach(function (b) {
            b.querySelector('.ao-liste__panneau').hidden = true;
            b.querySelector('button').setAttribute('aria-expanded', 'false');
        });
    }

    function animer(boite, liste, choisis, basculer, ouverte) {
        var bouton = boite.querySelector('button'), panneau = boite.querySelector('.ao-liste__panneau'), champ = boite.querySelector('input'), options = boite.querySelector('ul'), vise = 0;

        function remplir() {
            var t = champ.value.trim().toLowerCase(), retenus = choisis();
            var l = liste.filter(function (o) { return o.id.toLowerCase().indexOf(t) >= 0; });
            if (t) { l.sort(function (x, y) { return (y.id.toLowerCase() === t) - (x.id.toLowerCase() === t) || (y.id.toLowerCase().indexOf(t) === 0) - (x.id.toLowerCase().indexOf(t) === 0); }); }
            options.innerHTML = l.slice(0, VISIBLES).map(function (o, k) {
                var pris = retenus.indexOf(o.cle) >= 0;
                return '<li role="option" data-cle="' + esc(o.cle) + '" aria-selected="' + pris + '" aria-disabled="' + o.arrete + '"' + (k === vise ? ' class="vise"' : '') + '><i class="' + (pris ? 'fas fa-square-check' : 'far fa-square') + '" aria-hidden="true"></i><span>' + esc(o.id)
                    + '<small>' + (o.arrete ? 'Déjà à l\'arrêt dans le modèle' : esc(A.detail(o))) + '</small></span></li>';
            }).join('') || '<li aria-disabled="true"><span></span><span>Aucun ouvrage de ce nom</span></li>';
            if (l.length > VISIBLES) { options.innerHTML += '<li aria-disabled="true"><span></span><span>' + nb(l.length - VISIBLES) + ' autres : précisez la recherche</span></li>'; }
        }
        function choisir(cle) {
            var o = liste.find(function (x) { return x.cle === cle; });
            if (o && !o.arrete) { basculer(cle); remplir(); }
        }
        function ouvrir(ouvert) {
            fermerTout();
            panneau.hidden = !ouvert;
            bouton.setAttribute('aria-expanded', String(ouvert));
            if (ouvert) { champ.value = ''; vise = 0; remplir(); champ.focus(); ouverte(boite.dataset.genre); }
        }
        bouton.addEventListener('click', function () { ouvrir(panneau.hidden); });
        champ.addEventListener('input', function () { vise = 0; remplir(); });
        options.addEventListener('click', function (e) {
            var li = e.target.closest('li[data-cle]');
            if (li) { vise = Array.prototype.indexOf.call(options.children, li); choisir(li.dataset.cle); }
        });
        champ.addEventListener('keydown', function (e) {
            var l = options.querySelectorAll('li[data-cle]');
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                vise = Math.max(0, Math.min(l.length - 1, vise + (e.key === 'ArrowDown' ? 1 : -1)));
                l.forEach(function (x, k) { x.classList.toggle('vise', k === vise); });
                if (l[vise]) { l[vise].scrollIntoView({ block: 'nearest' }); }
            } else if (e.key === 'Enter') {
                e.preventDefault();
                if (l[vise]) { choisir(l[vise].dataset.cle); }
            } else if (e.key === 'Escape') { ouvrir(false); bouton.focus(); }
        });
    }

    document.addEventListener('click', function (e) {
        if (!e.composedPath().some(function (n) { return n.classList && n.classList.contains('ao-liste'); })) { fermerTout(); }
    });

    window.HPArretChoix = { construire: construire };
}());
