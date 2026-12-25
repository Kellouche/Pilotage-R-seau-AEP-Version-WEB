/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Rappel des points à vérifier du modèle (unités, valeurs nulles) hors de sa page : fenêtre des unités
 *         après un import (window.HPQualiteRappel.afficher) et ligne « Qualité du modèle » de l'atelier.
 *         Contenu : /modele/<projet>/qualite?constats=1. Sans point à vérifier, rien n'est ajouté.
 */
(function () {
    'use strict';

    function aVerifier(projet) {
        return fetch('/modele/' + encodeURIComponent(projet) + '/qualite?constats=1')
            .then(function (r) { return r.ok ? r.json() : { constats: [] }; })
            .then(function (d) { return (d.constats || []).filter(function (c) { return c.niveau === 'verifier'; }); })
            .catch(function () { return []; });
    }

    /* Fenêtre des unités : un paragraphe par point à vérifier, au-dessus des choix. */
    function afficher(bloc, projet) {
        if (!bloc) { return; }
        aVerifier(projet).then(function (points) {
            bloc.textContent = '';
            points.forEach(function (c) {
                var p = document.createElement('p'), titre = document.createElement('strong');
                titre.textContent = c.titre + '. ';
                p.appendChild(titre);
                p.appendChild(document.createTextNode(c.texte));
                bloc.appendChild(p);
            });
            bloc.hidden = !points.length;
        });
    }

    var ligne = document.querySelector('[data-qualite-resume]');
    if (ligne) {
        aVerifier(ligne.dataset.qualiteResume).then(function (points) {
            if (points.length) { ligne.textContent = points.length + (points.length > 1 ? ' points à vérifier' : ' point à vérifier'); }
        });
    }
    window.HPQualiteRappel = { afficher: afficher };
}());
