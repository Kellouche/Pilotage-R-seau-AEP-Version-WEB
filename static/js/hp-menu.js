/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Menu latéral repliable (≥ 992 px) : bascule entre menu libellé et rail d'icônes.
 *         Préférence mémorisée par contexte (localStorage « hp.menu.gestion » / « hp.menu.poste ») ;
 *         l'état initial est posé sans clignotement par le script en ligne de layouts/app.html.
 */
(function () {
    'use strict';

    var bouton = document.getElementById('basculeMenu');
    if (!bouton) { return; }
    var racine = document.documentElement;
    var cle = 'hp.menu.' + (racine.dataset.hpMenu || 'gestion');

    function appliquer(replie) {
        racine.classList.toggle('hp-menu-replie', replie);
        bouton.setAttribute('aria-pressed', replie ? 'true' : 'false');
        var texte = replie ? 'Déplier le menu' : 'Réduire le menu';
        bouton.title = texte;
        bouton.querySelector('span').textContent = texte;
        bouton.querySelector('i').className = 'fas ' + (replie ? 'fa-angles-right' : 'fa-angles-left');
    }

    appliquer(racine.classList.contains('hp-menu-replie'));
    bouton.addEventListener('click', function () {
        var replie = !racine.classList.contains('hp-menu-replie');
        appliquer(replie);
        try { window.localStorage.setItem(cle, replie ? 'replie' : 'ouvert'); } catch (ignore) { /* navigation privée */ }
    });
}());
