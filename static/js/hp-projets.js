/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Espace projets : recherche, filtre par statut, tri (date, nom), bascule cartes /
 *         tableau mémorisée dans le navigateur, suppression confirmée dans une fenêtre
 *         (DELETE /delete_project/<id>). Aucune donnée insérée en HTML : textContent uniquement.
 */
(function () {
    'use strict';

    var CLE_VUE = 'hp.projets.vue';
    var cartes = document.getElementById('vueCartes');
    var tableau = document.getElementById('vueTableau');

    function annoncer(message, type) {
        var zone = document.getElementById('annonces');
        if (!zone) { return; }
        var alerte = document.createElement('div');
        alerte.className = 'alert alert-' + (type || 'success') + ' alert-dismissible fade show';
        alerte.setAttribute('role', 'status');
        alerte.textContent = message;
        var fermer = document.createElement('button');
        fermer.type = 'button';
        fermer.className = 'btn-close';
        fermer.setAttribute('data-bs-dismiss', 'alert');
        fermer.setAttribute('aria-label', 'Fermer');
        alerte.appendChild(fermer);
        zone.appendChild(alerte);
    }

    // ---------- Recherche, filtre, tri, vue ----------
    if (cartes && tableau) {
        var recherche = document.getElementById('rechercheProjet');
        var filtre = document.getElementById('filtreStatut');
        var tri = document.getElementById('triProjets');
        var compte = document.getElementById('compteProjets');
        var vide = document.getElementById('aucunResultat');
        var corpsTableau = tableau.querySelector('tbody');

        var normaliser = function (s) {
            return (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
        };

        var appliquer = function () {
            var terme = normaliser(recherche.value.trim());
            var statut = filtre.value;
            var ordre = tri.value.split('-');
            var cle = ordre[0];
            var sens = ordre[1] === 'asc' ? 1 : -1;
            var comparer = function (a, b) {
                var va = cle === 'nom' ? normaliser(a.dataset.nom) : (a.dataset.date || '');
                var vb = cle === 'nom' ? normaliser(b.dataset.nom) : (b.dataset.date || '');
                return va < vb ? -sens : va > vb ? sens : 0;
            };
            var visibles = 0;
            [cartes, corpsTableau].forEach(function (conteneur, indice) {
                var elements = Array.prototype.slice.call(conteneur.querySelectorAll('[data-projet]'));
                elements.sort(comparer).forEach(function (el) {
                    var texte = normaliser(el.dataset.nom + ' ' + el.dataset.projet);
                    var ok = (!terme || texte.indexOf(terme) !== -1) && (!statut || el.dataset.statut === statut);
                    el.classList.toggle('d-none', !ok);
                    conteneur.appendChild(el);
                    if (ok && indice === 0) { visibles += 1; }
                });
            });
            var total = cartes.querySelectorAll('[data-projet]').length;
            compte.textContent = visibles === total
                ? total + ' projet' + (total > 1 ? 's' : '')
                : visibles + ' sur ' + total + ' projet' + (total > 1 ? 's' : '');
            vide.classList.toggle('d-none', visibles !== 0);
            document.querySelectorAll('.hp-tri').forEach(function (b) {
                if (b.dataset.tri === cle) { b.setAttribute('aria-sort', sens === 1 ? 'ascending' : 'descending'); }
                else { b.removeAttribute('aria-sort'); }
            });
        };

        var choisirVue = function (vue) {
            var enTableau = vue === 'tableau';
            cartes.classList.toggle('d-none', enTableau);
            tableau.classList.toggle('d-none', !enTableau);
            document.querySelectorAll('[data-vue]').forEach(function (b) {
                var actif = b.dataset.vue === vue;
                b.setAttribute('aria-pressed', actif ? 'true' : 'false');
                b.classList.toggle('active', actif);
            });
            try { localStorage.setItem(CLE_VUE, vue); } catch (ignore) { /* stockage indisponible */ }
        };

        recherche.addEventListener('input', appliquer);
        filtre.addEventListener('change', appliquer);
        tri.addEventListener('change', appliquer);
        document.querySelectorAll('.hp-tri').forEach(function (b) {
            b.addEventListener('click', function () {
                var actuel = tri.value.split('-');
                var sens = actuel[0] === b.dataset.tri && actuel[1] === 'desc' ? 'asc' : 'desc';
                if (b.dataset.tri === 'nom' && actuel[0] !== 'nom') { sens = 'asc'; }
                tri.value = b.dataset.tri + '-' + sens;
                appliquer();
            });
        });
        document.querySelectorAll('[data-vue]').forEach(function (b) {
            b.addEventListener('click', function () { choisirVue(b.dataset.vue); });
        });

        var vueMemorisee = 'cartes';
        try { vueMemorisee = localStorage.getItem(CLE_VUE) || 'cartes'; } catch (ignore) { /* stockage indisponible */ }
        choisirVue(vueMemorisee === 'tableau' ? 'tableau' : 'cartes');
        appliquer();
    }

    // ---------- Suppression ----------
    var modale = document.getElementById('modaleSuppression');
    if (!modale) { return; }
    var cible = null;
    var erreur = document.getElementById('suppressionErreur');
    var confirmer = document.getElementById('confirmerSuppression');

    document.addEventListener('click', function (e) {
        var bouton = e.target.closest('[data-supprimer]');
        if (!bouton) { return; }
        cible = { id: bouton.dataset.supprimer, nom: bouton.dataset.nom };
        document.getElementById('suppressionNom').textContent = cible.nom;
        erreur.classList.add('d-none');
        confirmer.disabled = false;
        bootstrap.Modal.getOrCreateInstance(modale).show();
    });

    confirmer.addEventListener('click', function () {
        if (!cible) { return; }
        confirmer.disabled = true;
        fetch('/delete_project/' + encodeURIComponent(cible.id), {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' }
        })
            .then(function (r) { return r.json().catch(function () { return {}; }); })
            .then(function (d) {
                if (!d.success) { throw new Error(d.error || 'Suppression refusée par le serveur.'); }
                bootstrap.Modal.getOrCreateInstance(modale).hide();
                document.querySelectorAll('[data-projet]').forEach(function (el) {
                    if (el.dataset.projet === cible.id) { el.remove(); }
                });
                if (!document.querySelector('[data-projet]')) { window.location.reload(); return; }
                annoncer('Le projet « ' + cible.nom + ' » a été supprimé.', 'success');
                if (recherche) { recherche.dispatchEvent(new Event('input')); }
            })
            .catch(function (err) {
                erreur.textContent = err.message || 'Suppression impossible.';
                erreur.classList.remove('d-none');
                confirmer.disabled = false;
            });
    });
}());
