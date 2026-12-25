/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Présentation du créateur : fenêtre placée directement dans la page, hors du menu qui la rognerait.
 */
(function() {
    function moveCreatorModalToBody() {
        var modal = document.getElementById('aboutCreatorModal');
        if (modal && modal.parentElement !== document.body) {
            document.body.appendChild(modal);
        }
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', moveCreatorModalToBody);
    } else {
        moveCreatorModalToBody();
    }
})();
