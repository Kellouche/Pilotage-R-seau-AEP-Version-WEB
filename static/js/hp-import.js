/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-25
 * Objet : Import d'un réseau EPANET depuis l'espace projets : dépôt ou sélection du fichier .inp,
 *         envoi à /upload avec progression MESURÉE (octets envoyés), puis phase d'analyse sans
 *         pourcentage ; erreurs (format, quota) affichées dans la fenêtre ; choix des unités
 *         (/get_units, /save_units) puis ouverture de l'atelier de simulation.
 *         Remplace static/js/upload.js pour cette page (upload.js reste lié à l'orpheline index.html).
 */
(function () {
    'use strict';

    var TAILLE_MAX = 16 * 1024 * 1024;
    var zone = document.getElementById('zoneDepot');
    if (!zone) { return; }

    var champ = document.getElementById('champFichier');
    var bloc = document.getElementById('fichierChoisi');
    var nomFichier = document.getElementById('fichierNom');
    var tailleFichier = document.getElementById('fichierTaille');
    var nomProjet = document.getElementById('nomProjet');
    var bouton = document.getElementById('boutonCreer');
    var progression = document.getElementById('progression');
    var barre = document.getElementById('progressionBarre');
    var texte = document.getElementById('progressionTexte');
    var pourcent = document.getElementById('progressionPourcent');
    var erreur = document.getElementById('erreurImport');
    var fichier = null;
    var nomPropose = '';
    var projetCree = null;

    function formaterTaille(octets) {
        if (octets < 1024) { return octets + ' o'; }
        if (octets < 1024 * 1024) { return (octets / 1024).toFixed(1).replace('.', ',') + ' Ko'; }
        return (octets / (1024 * 1024)).toFixed(1).replace('.', ',') + ' Mo';
    }

    function afficherErreur(titre, message, quota) {
        document.getElementById('erreurImportTitre').textContent = titre;
        document.getElementById('erreurImportTexte').textContent = message;
        document.getElementById('erreurImportOffres').classList.toggle('d-none', !quota);
        erreur.classList.remove('d-none');
    }

    function masquerErreur() { erreur.classList.add('d-none'); }

    function choisir(f) {
        masquerErreur();
        if (!f) { return; }
        if (!/\.inp$/i.test(f.name)) {
            afficherErreur('Format non pris en charge', 'Seuls les fichiers de modélisation EPANET (.inp) sont acceptés.', false);
            return;
        }
        if (f.size > TAILLE_MAX) {
            afficherErreur('Fichier trop volumineux', 'Le fichier dépasse 16 Mo (' + formaterTaille(f.size) + ').', false);
            return;
        }
        fichier = f;
        nomFichier.textContent = f.name;
        tailleFichier.textContent = formaterTaille(f.size);
        bloc.classList.remove('d-none');
        zone.classList.add('d-none');
        if (!nomProjet.value || nomProjet.value === nomPropose) {
            nomPropose = f.name.replace(/\.inp$/i, '');
            nomProjet.value = nomPropose;
        }
        bouton.disabled = false;
    }

    function retirer() {
        fichier = null;
        champ.value = '';
        bloc.classList.add('d-none');
        zone.classList.remove('d-none');
        progression.classList.add('d-none');
        if (nomProjet.value === nomPropose) { nomProjet.value = ''; }
        nomPropose = '';
        bouton.disabled = true;
        masquerErreur();
    }

    zone.addEventListener('click', function () { champ.click(); });
    zone.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); champ.click(); }
    });
    ['dragenter', 'dragover'].forEach(function (type) {
        zone.addEventListener(type, function (e) { e.preventDefault(); zone.classList.add('is-survol'); });
    });
    ['dragleave', 'drop'].forEach(function (type) {
        zone.addEventListener(type, function (e) { e.preventDefault(); zone.classList.remove('is-survol'); });
    });
    zone.addEventListener('drop', function (e) {
        if (e.dataTransfer && e.dataTransfer.files.length) { choisir(e.dataTransfer.files[0]); }
    });
    champ.addEventListener('change', function () { choisir(champ.files[0]); });
    document.getElementById('retirerFichier').addEventListener('click', retirer);

    function etape(libelle, valeur) {
        texte.textContent = libelle;
        if (valeur === null) {
            // Phase sans mesure : barre animée pleine, sans pourcentage affiché
            pourcent.textContent = '';
            barre.style.width = '100%';
            barre.classList.add('progress-bar-striped', 'progress-bar-animated');
            barre.parentElement.removeAttribute('aria-valuenow');
        } else {
            pourcent.textContent = valeur + ' %';
            barre.style.width = valeur + '%';
            barre.classList.remove('progress-bar-striped', 'progress-bar-animated');
            barre.parentElement.setAttribute('aria-valuenow', String(valeur));
        }
    }

    function verrouiller(actif) {
        bouton.disabled = actif;
        nomProjet.disabled = actif;
        document.getElementById('retirerFichier').disabled = actif;
    }

    bouton.addEventListener('click', function () {
        if (!fichier) { return; }
        masquerErreur();
        verrouiller(true);
        progression.classList.remove('d-none');
        etape('Envoi du fichier…', 0);

        var donnees = new FormData();
        donnees.append('file', fichier);
        donnees.append('project_name', nomProjet.value.trim());

        var requete = new XMLHttpRequest();
        requete.open('POST', '/upload');
        requete.upload.addEventListener('progress', function (e) {
            if (e.lengthComputable) { etape('Envoi du fichier…', Math.round(e.loaded / e.total * 100)); }
        });
        requete.upload.addEventListener('load', function () {
            etape('Analyse du modèle en cours…', null);
        });
        requete.addEventListener('load', function () {
            var reponse = {};
            try { reponse = JSON.parse(requete.responseText); } catch (ignore) { reponse = {}; }
            if (requete.status >= 200 && requete.status < 300 && reponse.project_id) {
                projetCree = reponse.project_id;
                etape('Projet « ' + (reponse.project_name || projetCree) + ' » créé.', 100);
                ouvrirUnites(projetCree);
                return;
            }
            progression.classList.add('d-none');
            verrouiller(false);
            var quota = Boolean(reponse.quota_exceeded);
            afficherErreur(quota ? 'Limite de votre formule atteinte' : 'Import impossible',
                reponse.error || 'Le serveur a refusé le fichier (code ' + requete.status + ').', quota);
        });
        requete.addEventListener('error', function () {
            progression.classList.add('d-none');
            verrouiller(false);
            afficherErreur('Connexion interrompue', 'Le serveur est injoignable. Vérifiez votre connexion puis réessayez.', false);
        });
        requete.send(donnees);
    });

    // Réinitialiser la fenêtre à sa fermeture (sauf après création : on part vers les unités)
    document.getElementById('modaleImport').addEventListener('hidden.bs.modal', function () {
        if (!projetCree) { retirer(); verrouiller(false); bouton.disabled = true; }
    });

    // ---------- Unités ----------
    function ouvrirAtelier() { window.location.href = '/simulation/' + encodeURIComponent(projetCree); }

    function remplirUnites(unites) {
        var epanet = unites.epanet || {};
        var travail = unites.working || {};
        document.getElementById('unit-flow-epanet').value = (epanet.flow || 'CMH').toUpperCase();
        document.getElementById('unit-flow-ui').value = (travail.flow_input || 'l/s').toLowerCase();
        document.getElementById('unit-pressure-epanet').value = (epanet.pressure || 'METERS').toUpperCase();
        document.getElementById('unit-pressure-ui').value = (travail.pressure_input || 'm').toLowerCase();
    }

    function ouvrirUnites(id) {
        fetch('/get_units/' + encodeURIComponent(id))
            .then(function (r) { return r.json(); })
            .then(function (d) {
                if (!d.success) { ouvrirAtelier(); return; }
                remplirUnites(d.units || {});
                if (window.HPQualiteRappel) { window.HPQualiteRappel.afficher(document.getElementById('qualiteRappel'), id); }
                bootstrap.Modal.getOrCreateInstance(document.getElementById('modaleImport')).hide();
                bootstrap.Modal.getOrCreateInstance(document.getElementById('unitsModal')).show();
            })
            .catch(ouvrirAtelier);
    }

    document.getElementById('units-cancel-btn').addEventListener('click', ouvrirAtelier);
    document.getElementById('units-confirm-btn').addEventListener('click', function () {
        var debitAffiche = document.getElementById('unit-flow-ui').value;
        var correspondanceInterne = { 'l/s': 'm3/h', 'm3/h': 'm3/h', 'gpm': 'gpm', 'mld': 'mld' };
        var pressionAffichee = document.getElementById('unit-pressure-ui').value;
        var charge = {
            epanet: {
                flow: document.getElementById('unit-flow-epanet').value,
                pressure: document.getElementById('unit-pressure-epanet').value
            },
            working: {
                flow_input: debitAffiche,
                flow_internal: correspondanceInterne[debitAffiche] || debitAffiche,
                pressure_input: pressionAffichee,
                pressure_internal: pressionAffichee
            }
        };
        this.disabled = true;
        fetch('/save_units/' + encodeURIComponent(projetCree), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(charge)
        }).then(ouvrirAtelier, ouvrirAtelier);
    });
}());
