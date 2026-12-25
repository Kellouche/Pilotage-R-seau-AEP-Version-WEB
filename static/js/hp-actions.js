/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Actions des boutons, champs et formulaires, sans script dans la page (la politique de contenu les refuse).
 *         data-action, data-action-choix, data-action-saisie : nom d'une action déclarée par la page, au clic, au
 *         changement, à la frappe. data-args : ses arguments en JSON. data-confirmer : question posée avant l'envoi d'un
 *         formulaire. data-patienter : texte du bouton pendant l'envoi. data-masquer-si-choisi : bloc caché quand la liste
 *         a une valeur. Seules les actions déclarées s'exécutent, jamais un texte de la page.
 */
(function () {
    'use strict';
    var actions = Object.create(null);

    function executer(element, attribut, evenement) {
        var action = actions[element.getAttribute(attribut)];
        if (!action) { console.error('Action non déclarée : ' + element.getAttribute(attribut)); return; }
        if (element.tagName === 'A') { evenement.preventDefault(); }
        action.apply(element, JSON.parse(element.dataset.args || '[]'));
    }
    [['click', 'data-action'], ['change', 'data-action-choix'], ['input', 'data-action-saisie']].forEach(function (x) {
        document.addEventListener(x[0], function (e) {
            var cible = e.target.closest ? e.target.closest('[' + x[1] + ']') : null;
            if (cible && !cible.disabled) { executer(cible, x[1], e); }
        });
    });
    document.addEventListener('change', function (e) {
        var bloc = e.target.dataset && e.target.dataset.masquerSiChoisi && document.getElementById(e.target.dataset.masquerSiChoisi);
        if (bloc) { bloc.style.display = e.target.value ? 'none' : 'block'; }
    });
    document.addEventListener('submit', function (e) {
        var question = e.target.dataset.confirmer, attente = e.target.dataset.patienter;
        if (question && !window.confirm(question)) { e.preventDefault(); return; }
        var bouton = attente && (e.submitter || e.target.querySelector('[type="submit"]'));
        if (!bouton) { return; }
        // Après l'envoi : un bouton désactivé trop tôt empêcherait le formulaire de partir.
        window.setTimeout(function () {
            var roue = document.createElement('span');
            roue.className = 'spinner-border spinner-border-sm me-1';
            bouton.disabled = true;
            bouton.replaceChildren(roue, ' ' + attente);
        }, 10);
    });

    window.HPActions = { declarer: function (table) { Object.assign(actions, table); } };
}());
