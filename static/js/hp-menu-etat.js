/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : État initial du menu, posé avant l'affichage de la page pour éviter un clignotement ; bascule : hp-menu.js.
 */
/* État initial du menu avant affichage (évite le clignotement) — bascule : js/hp-menu.js */
(function () {
    var contexte = document.currentScript.dataset.contexte, valeur = null;
    try { valeur = window.localStorage.getItem('hp.menu.' + contexte); } catch (e) { valeur = null; }
    document.documentElement.dataset.hpMenu = contexte;
    if (valeur === null ? contexte === 'poste' : valeur === 'replie') {
        document.documentElement.classList.add('hp-menu-replie');
    }
}());
