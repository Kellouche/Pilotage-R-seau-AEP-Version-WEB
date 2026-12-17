/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Comportements des pages de connexion et d'inscription : affichage du mot de passe,
 *         contrôles de saisie à côté des champs (le serveur garde ses propres contrôles),
 *         rappel non bloquant pour les adresses de messagerie grand public (offre académique),
 *         libellés adaptés au type d'organisme (version démo), confirmation d'annulation.
 */
(function () {
    'use strict';

    // Affichage du mot de passe : <button data-hp-oeil="idDuChamp">
    document.querySelectorAll('[data-hp-oeil]').forEach(function (bouton) {
        var champ = document.getElementById(bouton.getAttribute('data-hp-oeil'));
        if (!champ) { return; }
        bouton.addEventListener('click', function () {
            var visible = champ.type === 'password';
            champ.type = visible ? 'text' : 'password';
            bouton.setAttribute('aria-pressed', visible ? 'true' : 'false');
            bouton.setAttribute('aria-label', visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe');
            var icone = bouton.querySelector('i');
            if (icone) { icone.className = visible ? 'fas fa-eye-slash' : 'fas fa-eye'; }
        });
    });

    // Contrôles de saisie : formulaires marqués data-hp-valider
    document.querySelectorAll('form[data-hp-valider]').forEach(function (formulaire) {
        formulaire.noValidate = true;
        var motDePasse = formulaire.querySelector('#password');
        var confirmation = formulaire.querySelector('#password_confirm');

        function verifierConfirmation() {
            if (!motDePasse || !confirmation) { return; }
            var differents = confirmation.value !== '' && confirmation.value !== motDePasse.value;
            confirmation.setCustomValidity(differents ? 'Les deux mots de passe ne correspondent pas.' : '');
        }
        if (confirmation) {
            confirmation.addEventListener('input', verifierConfirmation);
            motDePasse.addEventListener('input', verifierConfirmation);
        }

        formulaire.addEventListener('submit', function (evenement) {
            verifierConfirmation();
            if (!formulaire.checkValidity()) {
                evenement.preventDefault();
                evenement.stopPropagation();
                var premier = formulaire.querySelector(':invalid');
                if (premier) { premier.focus(); }
            }
            formulaire.classList.add('was-validated');
        });
    });

    // Rappel non bloquant : messagerie grand public pour l'offre académique (le serveur décide)
    var DOMAINES_GRAND_PUBLIC = [
        'gmail.com', 'yahoo.com', 'yahoo.fr', 'hotmail.com', 'hotmail.fr', 'outlook.com',
        'outlook.fr', 'live.com', 'live.fr', 'icloud.com', 'proton.me', 'protonmail.com'
    ];
    document.querySelectorAll('[data-hp-email-academique]').forEach(function (champ) {
        var rappel = document.getElementById(champ.getAttribute('data-hp-email-academique'));
        if (!rappel) { return; }
        champ.addEventListener('input', function () {
            var morceaux = champ.value.trim().toLowerCase().split('@');
            var domaine = morceaux.length === 2 ? morceaux[1] : '';
            rappel.classList.toggle('is-visible', DOMAINES_GRAND_PUBLIC.indexOf(domaine) !== -1);
        });
    });

    // Version démo : libellés selon le type d'organisme
    var LIBELLES = {
        education: {
            structure: 'Université ou laboratoire',
            exempleStructure: 'Ex : Université, école nationale, laboratoire…',
            email: 'Adresse email universitaire',
            exempleEmail: 'prenom.nom@univ-exemple.dz',
            aide: 'Adresse institutionnelle académique recommandée.'
        },
        exploitation: {
            structure: 'Entreprise de gestion des eaux ou régie',
            exempleStructure: 'Ex : Régie autonome des eaux…',
            email: 'Adresse email de service',
            exempleEmail: 'direction.technique@regie-eaux.dz',
            aide: "Accès d'évaluation pour les équipes d'exploitation et de distribution."
        },
        bet: {
            structure: "Raison sociale du bureau d'études",
            exempleStructure: 'Ex : BET Hydraulique…',
            email: 'Adresse email professionnelle',
            exempleEmail: 'contact@bet-conseil.dz',
            aide: "Accès d'évaluation pour ingénieurs-conseils et concepteurs."
        }
    };
    var typeOrganisme = document.getElementById('org_type');
    if (typeOrganisme && typeOrganisme.tagName === 'SELECT') {
        typeOrganisme.addEventListener('change', function () {
            var l = LIBELLES[typeOrganisme.value] || LIBELLES.bet;
            var cibles = {
                label_org_name: ['textContent', l.structure],
                org_name: ['placeholder', l.exempleStructure],
                label_email: ['textContent', l.email],
                email: ['placeholder', l.exempleEmail],
                hint_email: ['textContent', l.aide]
            };
            Object.keys(cibles).forEach(function (id) {
                var el = document.getElementById(id);
                if (el) { el[cibles[id][0]] = cibles[id][1]; }
            });
        });
    }

    // Confirmation avant une action irréversible : <form data-hp-confirmer="message">
    document.querySelectorAll('form[data-hp-confirmer]').forEach(function (formulaire) {
        formulaire.addEventListener('submit', function (evenement) {
            if (!window.confirm(formulaire.getAttribute('data-hp-confirmer'))) {
                evenement.preventDefault();
            }
        });
    });
}());
