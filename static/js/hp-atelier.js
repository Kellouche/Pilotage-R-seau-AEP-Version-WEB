/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-24
 * Objet : Atelier de simulation — interface et garde-fous, sans logique de calcul :
 *         - navigation : window.showMainTab (fin de calcul → page de résultats distincte) ;
 *         - écran figé pendant le calcul : window.setSimulationLocked (voile modal, reste de la
 *           page inerte, arrêt confirmé dans le voile, état d'échec à fermer explicitement) ;
 *         - contrôles de cohérence des réglages, résumés des sections repliées ;
 *         - autorisation de lancement (réglages valides, pas de calcul en cours, confirmation
 *           avant de remplacer des résultats) ;
 *         - fenêtres remplaçant alert() et prompt() du navigateur.
 *         Chargé AVANT le script de simulation_v2/_scripts.html, qui appelle ces fonctions.
 */
(function () {
    'use strict';

    var $ = function (id) { return document.getElementById(id); };
    var atelier = document.querySelector('.hp-atelier');
    if (!atelier) { return; }
    var projetId = atelier.dataset.projet || '';

    // ---------- Déplacement sous <body> (voile et fenêtres restent actifs quand la page est inerte) ----------
    ['voileCalcul', 'modaleRelance', 'modaleMessage', 'modaleReglages', 'modaleChoix'].forEach(function (id) {
        var el = $(id);
        if (el) { document.body.appendChild(el); }
    });

    var modale = function (id) { return bootstrap.Modal.getOrCreateInstance($(id)); };
    var nombreFr = function (valeur) { return String(valeur).replace('.', ','); };

    // ---------- Navigation : atelier et page de résultats distincts ----------
    // Le script historique appelle showMainTab('results') en fin de calcul : la page de
    // résultats prend le relais. 'donnees' ouvre le volet des données terrain.
    var vue = atelier.dataset.vue || 'atelier';

    function showMainTab(nom) {
        if (nom === 'results' && vue !== 'resultats' && atelier.dataset.urlResultats) {
            window.location.assign(atelier.dataset.urlResultats);
        } else if (nom === 'donnees' && $('voletDonnees')) {
            bootstrap.Offcanvas.getOrCreateInstance($('voletDonnees')).show();
        }
    }
    window.showMainTab = showMainTab;

    document.addEventListener('click', function (e) {
        var bouton = e.target.closest('[data-hp-masquer]');
        if (bouton) { $(bouton.dataset.hpMasquer).style.display = 'none'; }
    });

    // ---------- Écran figé pendant le calcul ----------
    var voile = $('voileCalcul');
    var blocCalcul = $('simRunningBlock');
    window.isSimulationRunning = false;

    function rendreInerte(actif) {
        document.querySelectorAll('body > .hp-shell, body > .hp-skip').forEach(function (el) {
            el.inert = actif;
        });
        document.body.classList.toggle('hp-atelier-verrouille', actif);
    }

    function presenterVoile(enErreur) {
        voile.classList.toggle('is-erreur', enErreur);
        $('voileTitre').textContent = enErreur ? "Le calcul n'a pas abouti" : 'Simulation en cours';
        $('voileAide').textContent = enErreur
            ? 'Le message ci-dessous indique la cause. Ajustez les réglages si besoin, puis relancez.'
            : "L'atelier est verrouillé jusqu'à la fin du calcul. Vous pouvez arrêter le calcul à tout moment.";
        $('voileIcone').className = enErreur ? 'fas fa-triangle-exclamation' : 'fas fa-gears';
        $('zoneArret').hidden = enErreur;
        $('confirmationArret').hidden = true;
        $('fermerVoile').hidden = !enErreur;
    }

    function liberer() {
        voile.hidden = true;
        rendreInerte(false);
        rafraichirBoutons();
    }

    // Démarrage : entre l'autorisation et la réponse du serveur, les boutons sont figés.
    var demarrage = null;
    var libelleLancement = $('launchSimBtn').innerHTML;

    function demarrer() {
        demarrage = window.setTimeout(finDemarrage, 30000);
        $('launchSimBtn').disabled = true;
        $('autoWorkflowBtn').disabled = true;
        $('launchSimBtn').innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Démarrage…';
        atelier.setAttribute('aria-busy', 'true');
    }

    function finDemarrage() {
        if (demarrage === null) { return; }
        window.clearTimeout(demarrage);
        demarrage = null;
        $('launchSimBtn').innerHTML = libelleLancement;
        atelier.removeAttribute('aria-busy');
        rafraichirBoutons();
    }

    window.setSimulationLocked = function (verrouiller) {
        window.isSimulationRunning = !!verrouiller;
        if (verrouiller) {
            finDemarrage();
            presenterVoile(false);
            var barre = $('simProgressBar');
            barre.classList.remove('progress-bar-striped', 'progress-bar-animated');
            voile.hidden = false;
            rendreInerte(true);
            $('launchSimBtn').disabled = true;
            $('autoWorkflowBtn').disabled = true;
            window.setTimeout(function () { $('stopSimBtn').focus(); }, 50);
            return;
        }
        // Le script masque le bloc de calcul juste après le déverrouillage (fin, arrêt) ;
        // s'il reste affiché, c'est un échec : le voile reste ouvert avec le message.
        window.setTimeout(function () {
            if (window.isSimulationRunning) { return; }
            if (blocCalcul.style.display !== 'none' && !voile.hidden) {
                presenterVoile(true);
                $('fermerVoile').focus();
            } else {
                liberer();
            }
        }, 60);
    };

    $('fermerVoile').addEventListener('click', function () {
        blocCalcul.style.display = 'none';
        $('simIdleBlock').style.display = 'block';
        liberer();
    });

    function progressionIndeterminee(texte) {
        var barre = $('simProgressBar');
        barre.style.width = '100%';
        barre.textContent = '';
        barre.classList.add('progress-bar-striped', 'progress-bar-animated');
        if (texte) { $('simStatusText').textContent = texte; }
    }

    /* Barre déterminée : pourcentage réel publié par le serveur. */
    function progression(pct, texte) {
        var barre = $('simProgressBar');
        var v = Math.max(0, Math.min(100, Number(pct) || 0));
        barre.classList.remove('progress-bar-striped', 'progress-bar-animated');
        barre.style.width = v + '%';
        barre.textContent = Math.round(v) + '%';
        if (texte) { $('simStatusText').textContent = texte; }
    }

    function confirmerArret() {
        return new Promise(function (resoudre) {
            var zone = $('confirmationArret');
            $('zoneArret').hidden = true;
            zone.hidden = false;
            $('poursuivreCalcul').focus();
            var conclure = function (valeur) {
                zone.hidden = true;
                $('zoneArret').hidden = false;
                $('confirmerArret').removeEventListener('click', oui);
                $('poursuivreCalcul').removeEventListener('click', non);
                resoudre(valeur);
            };
            var oui = function () { conclure(true); };
            var non = function () { conclure(false); $('stopSimBtn').focus(); };
            $('confirmerArret').addEventListener('click', oui);
            $('poursuivreCalcul').addEventListener('click', non);
        });
    }

    // ---------- Messages (remplace alert()) ----------
    function afficherMessage(texte, options) {
        options = options || {};
        finDemarrage();
        var corps = $('modaleMessageTexte');
        var fenetre = $('modaleMessage');
        var dejaOuverte = fenetre.classList.contains('show');
        if (!dejaOuverte) {
            corps.textContent = '';
            $('modaleMessageTitre').textContent = options.titre || 'Information';
            $('modaleMessageOffres').hidden = !options.offres;
        }
        var paragraphe = document.createElement('p');
        paragraphe.className = 'mb-2';
        paragraphe.textContent = String(texte == null ? '' : texte);
        corps.appendChild(paragraphe);
        if (!dejaOuverte) { modale('modaleMessage').show(); }
    }
    window.alert = function (texte) { afficherMessage(texte); };

    function erreurLancement(donnees, statut) {
        donnees = donnees || {};
        var titre = 'Lancement impossible';
        if (donnees.deja_en_cours || statut === 409) { titre = 'Simulation déjà en cours'; }
        else if (donnees.quota_exceeded) { titre = 'Limite de votre formule atteinte'; }
        afficherMessage(donnees.error || 'Le serveur a refusé le lancement (code ' + statut + ').', {
            titre: titre,
            offres: Boolean(donnees.quota_exceeded)
        });
    }

    // ---------- Contrôles de cohérence ----------
    var valeur = function (id) { return parseFloat($(id).value); };
    var REGLES = [
        { id: 'pressureMin', repli: 'repliCriteres', test: function (v) { return v >= 0; }, message: 'Valeur positive attendue.' },
        { id: 'pressureMax', repli: 'repliCriteres', test: function (v) { return v > valeur('pressureMin'); }, message: 'Doit être supérieure à la pression min.' },
        { id: 'velocityMin', repli: 'repliCriteres', test: function (v) { return v >= 0; }, message: 'Valeur positive attendue.' },
        { id: 'velocityMax', repli: 'repliCriteres', test: function (v) { return v > valeur('velocityMin'); }, message: 'Doit être supérieure à la vitesse min.' },
        { id: 'startSetpoint', repli: 'repliPompes', test: function (v) { return v > 0; }, message: 'Valeur strictement positive attendue.' },
        { id: 'maxIterations', repli: 'repliPompes', test: function (v) { return v >= 1 && Math.floor(v) === v; }, message: 'Nombre entier, au moins 1.' }
    ];
    ['thresholdPressure', 'thresholdEnergy', 'thresholdVelocity', 'thresholdNonConformity'].forEach(function (id) {
        REGLES.push({ id: id, repli: 'repliSeuils', test: function (v) { return v >= 0 && v <= 100; }, message: 'Pourcentage entre 0 et 100.' });
    });

    function controler() {
        var erreurs = [];
        REGLES.forEach(function (regle) {
            var champ = $(regle.id);
            var v = parseFloat(champ.value);
            var ok = champ.value.trim() !== '' && isFinite(v) && regle.test(v);
            champ.classList.toggle('is-invalid', !ok);
            champ.setAttribute('aria-invalid', ok ? 'false' : 'true');
            var aide = document.querySelector('[data-erreur="' + regle.id + '"]');
            if (aide) {
                aide.id = aide.id || 'erreur-' + regle.id;
                aide.textContent = ok ? '' : (champ.value.trim() === '' ? 'Valeur requise.' : regle.message);
                if (ok) { champ.removeAttribute('aria-describedby'); } else { champ.setAttribute('aria-describedby', aide.id); }
            }
            if (!ok) { erreurs.push(regle); }
        });
        // Modification de débit : champs et messages tenus par hp-debit.js.
        var debit = window.HPDebit && window.HPDebit.erreur();
        if (debit) { erreurs.push(debit); }
        ['repliCriteres', 'repliPompes', 'repliSeuils'].forEach(function (id) {
            $(id).classList.toggle('is-invalide', erreurs.some(function (r) { return r.repli === id; }));
        });
        return erreurs;
    }

    // ---------- Résumés des sections repliées ----------
    var texteOption = function (id) { var s = $(id); return s.selectedOptions[0] ? s.selectedOptions[0].text : ''; };

    function resumer(erreurs) {
        var resumes = {
            criteres: 'Pression ' + nombreFr($('pressureMin').value) + '–' + nombreFr($('pressureMax').value) + ' m · ' + ($('pressionNominale').value ? 'PN' + $('pressionNominale').value : 'PN inconnue') + ' · Vitesse '
                + nombreFr($('velocityMin').value) + '–' + nombreFr($('velocityMax').value) + ' m/s',
            pompes: texteOption('pumpMode') + ' · consigne ' + nombreFr($('startSetpoint').value) + ' · '
                + $('maxIterations').value + ' tours · pas ' + texteOption('timeStep'),
            seuils: 'Pression ' + $('thresholdPressure').value + ' % · Énergie ' + $('thresholdEnergy').value + ' % · Vitesse '
                + $('thresholdVelocity').value + ' % · Non-conformités ' + $('thresholdNonConformity').value + ' %',
            options: [texteOption('comparativeScope'),
                $('sourcesSeules').checked ? 'chaque source seule' : '',
                $('ignoreCurves').checked ? 'sans courbes' : '',
                $('ignoreHydraulicAudit').checked ? "sans audit" : '',
                $('skipPdfReports').checked ? 'sans PDF' : 'avec PDF'].filter(Boolean).join(' · ')
        };
        var nombreErreurs = { criteres: 0, pompes: 0, seuils: 0 };
        var correspondance = { repliCriteres: 'criteres', repliPompes: 'pompes', repliSeuils: 'seuils' };
        erreurs.forEach(function (r) { if (correspondance[r.repli]) { nombreErreurs[correspondance[r.repli]] += 1; } });
        Object.keys(resumes).forEach(function (cle) {
            var zone = document.querySelector('[data-resume="' + cle + '"]');
            if (!zone) { return; }
            var n = nombreErreurs[cle] || 0;
            zone.textContent = n ? n + ' valeur' + (n > 1 ? 's' : '') + ' à corriger' : resumes[cle];
        });
    }

    // ---------- État de la barre de lancement ----------
    var preparation = null;

    function ecrireEtat(etat, icone, texte) {
        var zone = $('etatLancement');
        zone.dataset.etat = etat;
        zone.querySelector('i').className = 'fas ' + icone;
        $('etatLancementTexte').textContent = texte;
    }

    function rafraichirBoutons() {
        var erreurs = controler();
        resumer(erreurs);
        var bloque = erreurs.length > 0 || window.isSimulationRunning || demarrage !== null;
        $('launchSimBtn').disabled = bloque;
        $('autoWorkflowBtn').disabled = bloque;
        if (erreurs.length) {
            ecrireEtat('invalide', 'fa-circle-exclamation', erreurs.length + ' réglage' + (erreurs.length > 1 ? 's' : '') + ' à corriger avant de lancer.');
        } else if (preparation && preparation.manquantes > 0) {
            ecrireEtat('indicatif', 'fa-triangle-exclamation', 'Prêt — mode indicatif : ' + preparation.manquantes + ' donnée'
                + (preparation.manquantes > 1 ? 's' : '') + ' terrain manquante' + (preparation.manquantes > 1 ? 's' : '') + '.');
        } else if (preparation) {
            ecrireEtat('pret', 'fa-circle-check', 'Prêt — données complètes lors de la dernière simulation.');
        } else {
            ecrireEtat('pret', 'fa-circle-check', 'Réglages prêts.');
        }
    }

    $('configPane').addEventListener('input', rafraichirBoutons);
    $('configPane').addEventListener('change', rafraichirBoutons);

    // État des données terrain, publié par checkReadiness() (_scripts.html)
    var LIBELLES = {
        inp_model: 'Modèle INP du réseau',
        pressure_timeseries_min_3_points: 'Série temporelle de pression avec au moins 3 points',
        inlet_flow_timeseries: 'Série temporelle de débit entrant',
        hourly_demand_pattern: 'Profil horaire de demande',
        releves_concordants: 'Accord entre relevés et calcul'
    };
    document.addEventListener('hp:preparation', function (e) {
        var portail = e.detail || {};
        var manquantes = (portail.missing_inputs || []).map(function (cle) { return LIBELLES[cle] || cle; });
        document.querySelectorAll('[data-exigences] li').forEach(function (li) {
            // L'accord n'est évalué que si toutes les données sont présentes.
            var manque = manquantes.indexOf(li.dataset.libelle) !== -1 || (manquantes.length > 0 && li.dataset.libelle === LIBELLES.releves_concordants);
            li.classList.toggle('is-manquant', manque);
            li.classList.toggle('is-present', !manque);
            li.querySelector('i').className = manque ? 'fas fa-triangle-exclamation' : 'fas fa-circle-check';
        });
        if ($('exigencesEtat')) { $('exigencesEtat').textContent = 'État relevé lors de la dernière simulation.'; }
        var pastille = $('pastilleDonnees');
        pastille.hidden = manquantes.length === 0;
        pastille.textContent = manquantes.length + ' manquante' + (manquantes.length > 1 ? 's' : '');
        preparation = { manquantes: manquantes.length };
        rafraichirBoutons();
    });

    // ---------- Autorisation de lancement ----------
    var verificationEnCours = false;

    function confirmerRelance() {
        return new Promise(function (resoudre) {
            var fenetre = $('modaleRelance');
            var accepte = false;
            var oui = function () { accepte = true; modale('modaleRelance').hide(); };
            $('confirmerRelance').addEventListener('click', oui, { once: true });
            fenetre.addEventListener('hidden.bs.modal', function () {
                $('confirmerRelance').removeEventListener('click', oui);
                resoudre(accepte);
            }, { once: true });
            modale('modaleRelance').show();
        });
    }

    async function autoriserLancement(nature) {
        if (verificationEnCours || window.isSimulationRunning) { return false; }
        if (atelier.dataset.lecture) {
            afficherMessage(atelier.dataset.lecture === 'demonstration'
                ? 'Ce réseau de démonstration est en lecture seule. Copiez-le dans votre organisation pour lancer un calcul.'
                : 'Vous consultez ce projet en lecture seule : le rôle ingénieur est nécessaire pour lancer un calcul.', { titre: 'Lecture seule' });
            return false;
        }
        var erreurs = controler();
        if (erreurs.length) {
            rafraichirBoutons();
            var repli = $(erreurs[0].repli);
            if (repli.tagName === 'DETAILS') { repli.open = true; }
            $(erreurs[0].id).focus();
            return false;
        }
        verificationEnCours = true;
        try {
            var etat = {};
            try {
                var reponse = await fetch('/simulation_status/' + encodeURIComponent(projetId));
                etat = reponse.ok ? await reponse.json() : {};
            } catch (ignore) { etat = {}; }
            if (etat.status === 'running') {
                erreurLancement({ deja_en_cours: true, error: 'Une simulation est déjà en cours pour ce projet (peut-être depuis un autre onglet). Attendez la fin du calcul avant d\'en lancer une autre.' }, 409);
                return false;
            }
            var accord = true;
            if (etat.status === 'completed' && nature !== 'comparaison') {
                accord = await confirmerRelance();
            }
            if (accord) { demarrer(); }
            return accord;
        } finally {
            verificationEnCours = false;
        }
    }

    $('launchSimBtn').addEventListener('click', function () { window.launchSimulation(); });
    $('autoWorkflowBtn').addEventListener('click', function () { window.runAutoWorkflow(); });

    // ---------- Réglages enregistrés et choix (remplace prompt()) ----------
    function demanderReglages() {
        return new Promise(function (resoudre) {
            var formulaire = $('formReglages');
            var resultat = null;
            formulaire.classList.remove('was-validated');
            formulaire.reset();
            var soumettre = function (e) {
                e.preventDefault();
                if (!formulaire.checkValidity() || !$('reglagesNom').value.trim()) {
                    formulaire.classList.add('was-validated');
                    return;
                }
                resultat = { nom: $('reglagesNom').value.trim(), description: $('reglagesDescription').value.trim() };
                modale('modaleReglages').hide();
            };
            formulaire.addEventListener('submit', soumettre);
            $('modaleReglages').addEventListener('shown.bs.modal', function () { $('reglagesNom').focus(); }, { once: true });
            $('modaleReglages').addEventListener('hidden.bs.modal', function () {
                formulaire.removeEventListener('submit', soumettre);
                resoudre(resultat);
            }, { once: true });
            modale('modaleReglages').show();
        });
    }

    function choisir(parametres) {
        return new Promise(function (resoudre) {
            var liste = $('modaleChoixListe');
            var formulaire = $('formChoix');
            var valider = $('modaleChoixValider');
            var resultat = null;
            $('modaleChoixTitre').textContent = parametres.titre;
            $('modaleChoixLegende').textContent = parametres.titre;
            $('modaleChoixAide').hidden = !parametres.aide;
            $('modaleChoixAide').textContent = parametres.aide || '';
            valider.textContent = parametres.valider || 'Valider';
            valider.disabled = true;
            liste.textContent = '';
            parametres.options.forEach(function (option, indice) {
                var etiquette = document.createElement('label');
                etiquette.className = 'list-group-item d-flex gap-3 align-items-start';
                var radio = document.createElement('input');
                radio.type = 'radio';
                radio.name = 'choixAtelier';
                radio.className = 'form-check-input flex-shrink-0 mt-1';
                radio.value = String(indice);
                radio.addEventListener('change', function () { valider.disabled = false; });
                var texte = document.createElement('span');
                var titre = document.createElement('strong');
                titre.className = 'd-block';
                titre.textContent = option.libelle;
                texte.appendChild(titre);
                if (option.detail) {
                    var detail = document.createElement('small');
                    detail.className = 'hp-text-secondary';
                    detail.textContent = option.detail;
                    texte.appendChild(detail);
                }
                etiquette.appendChild(radio);
                etiquette.appendChild(texte);
                liste.appendChild(etiquette);
            });
            var soumettre = function (e) {
                e.preventDefault();
                var coche = liste.querySelector('input:checked');
                if (!coche) { return; }
                resultat = parametres.options[parseInt(coche.value, 10)].valeur;
                modale('modaleChoix').hide();
            };
            formulaire.addEventListener('submit', soumettre);
            $('modaleChoix').addEventListener('hidden.bs.modal', function () {
                formulaire.removeEventListener('submit', soumettre);
                resoudre(resultat);
            }, { once: true });
            modale('modaleChoix').show();
        });
    }

    // ---------- Pression requise écrite dans le fichier EPANET ----------
    // Elle suit le profil « Celui du modèle » ; une valeur saisie ou chargée par l'utilisateur n'est jamais remplacée.
    var requise = null, avant = null, choisie = false;

    function suivrePressionModele() {
        if (!requise) { return; }
        var champ = $('pressureMin');
        if ($('demandProfile').value === 'MODELE') {
            if (avant === null && !choisie) { avant = champ.value; champ.value = requise.metres; }
        } else if (avant !== null) {
            if (!choisie) { champ.value = avant; }
            avant = null;
        }
        expliquerPressionModele();
        rafraichirBoutons();
    }
    function expliquerPressionModele() {
        var aide = $('pressionModele'), reprise = requise && parseFloat($('pressureMin').value) === requise.metres;
        aide.hidden = !requise;
        aide.textContent = !requise ? '' : reprise
            ? 'Minimum repris du fichier EPANET : pression requise de ' + requise.texte + '.'
            : 'Le fichier EPANET indique une pression requise de ' + requise.texte + '.';
    }
    document.addEventListener('hp:modele', function (e) {
        requise = (e.detail || {}).pression_requise || null;
        suivrePressionModele();
    });
    document.addEventListener('hp:reglages', function () { choisie = true; expliquerPressionModele(); });
    $('demandProfile').addEventListener('change', suivrePressionModele);
    $('pressureMin').addEventListener('input', function () { choisie = true; expliquerPressionModele(); });

    window.hpAtelier = {
        autoriserLancement: autoriserLancement,
        confirmerArret: confirmerArret,
        progressionIndeterminee: progressionIndeterminee,
        progression: progression,
        erreurLancement: erreurLancement,
        afficherMessage: afficherMessage,
        demanderReglages: demanderReglages,
        choisir: choisir,
        rafraichir: rafraichirBoutons
    };

    rafraichirBoutons();
}());
