/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-18
 * Date de modification : 2026-12-25
 * Objet : Outils communs des plans interactifs de la galerie et de la note
 *         (window.HPPlans) : clonage du partiel de scène, légende fidèle,
 *         mise en évidence d'un chemin au survol ou au clic, message d'absence,
 *         cadre des coordonnées et unité du plan (règle partagée avec le serveur).
 *         Lecture seule : aucune valeur inventée, aucun calcul hydraulique.
 */
(function () {
    'use strict';

    var NS = 'http://www.w3.org/2000/svg';
    // Limite physique de l'eau (pression de vapeur) quand l'altitude du réseau est inconnue ; adopter() pose celle du projet.
    var SEUIL_PRESSION_VAPEUR_M = -10.0;
    var NOTE_DEPRESSION = 'Dépression : la demande n\'est pas servie en ce nœud ; risque d\'intrusion par les joints et les fuites.';
    var NOTE_DEMANDE_NON_SATISFAITE = 'Pression impossible en réalité (sous la pression de vapeur de l\'eau) : le calcul impose la demande, alors que le réseau ne peut pas la fournir dans ce scénario.';

    /* Un libellé peut porter un identifiant venu du modèle importé : il s'affiche comme du texte. */
    function texte(v) {
        return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; });
    }

    // Un formateur par nombre de décimales : toLocaleString en recrée un à chaque appel (des secondes sur un grand réseau).
    var formateurs = {};
    function formateur(n) {
        return formateurs[n] || (formateurs[n] = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: n, maximumFractionDigits: n }));
    }
    function fr(v, n) {
        if (v === null || v === undefined || !isFinite(v)) { return '-'; }
        return formateur(n || 0).format(Number(v)).replace('-', '\u2212');
    }

    /* Qualifie une pression négative : dépression ou demande non satisfaite. */
    function libellePression(valeur) {
        if (!isFinite(valeur)) { return ''; }
        if (valeur < window.HPPlans.SEUIL_PRESSION_VAPEUR_M) { return 'demande non satisfaite'; }
        if (valeur < 0) { return 'dépression ' + fr(valeur, 1) + ' m'; }
        return '';
    }

    function etiquettePression(cible, valeur) {
        var libelle = libellePression(valeur);
        return cible + ' · ' + (libelle || fr(valeur, 1) + ' m');
    }

    function notePression(valeur) {
        if (!isFinite(valeur)) { return ''; }
        if (valeur < window.HPPlans.SEUIL_PRESSION_VAPEUR_M) { return NOTE_DEMANDE_NON_SATISFAITE; }
        if (valeur < 0) { return NOTE_DEPRESSION; }
        return '';
    }

    function notesPression(valeurs) {
        var presentes = (valeurs || []).map(notePression);
        return [NOTE_DEPRESSION, NOTE_DEMANDE_NON_SATISFAITE].filter(function (note) {
            return presentes.indexOf(note) >= 0;
        });
    }

    /* Clone la scène du partiel Jinja (templates/partials/_plan_scene.html). */
    function scene(modeleId) {
        var modele = document.getElementById(modeleId || 'galPlanModele');
        if (!modele || !modele.content) { return null; }
        return modele.content.firstElementChild.cloneNode(true);
    }

    /* Message clair à la place d'une carte vide ou inventée. */
    function message(conteneur, texte) {
        var p = document.createElement('p');
        p.className = 'hp-plan-vide';
        p.textContent = texte;
        conteneur.appendChild(p);
        return p;
    }

    /* Légende fidèle : n'y figurent que les symboles réellement dessinés.
       items = [{ libelle, couleur, forme: 'trait' | 'point' | 'carre' | 'triangle', id }]. */
    function legende(scene, items) {
        var liste = scene.querySelector('[data-role="legende"]');
        if (!liste) { return; }
        liste.innerHTML = (items || []).map(function (item) {
            if (item.note) { return '<li class="hp-plan-note">' + texte(item.libelle) + '</li>'; }
            var style = 'background:' + item.couleur;
            var forme = item.forme || 'point';
            if (forme === 'trait') { style += ';width:18px;height:3px;border-radius:2px'; }
            else if (forme === 'carre') { style += ';border-radius:2px'; }
            else if (forme === 'triangle') { style += ';clip-path:polygon(50% 0,100% 100%,0 100%);border-radius:0'; }
            else { style += ';border-radius:50%'; }
            return '<li' + (item.id ? ' data-legende-id="' + texte(item.id) + '" tabindex="0"' : '') + '>'
                + '<span class="hp-res-pastille-carte" style="' + style + '"></span>' + texte(item.libelle) + '</li>';
        }).join('');
    }

    /* Survol, focus ou clic d'une entrée de légende : met en évidence le chemin du plan. */
    function brancherLegende(scene, svg) {
        var traces = function () { return svg.querySelectorAll('polyline[data-id]'); };
        // La légende peut être déplacée hors de la scène (panneau de lecture de la galerie),
        // et ses entrées sélectionnables rangées dans un autre bloc : garder la liste des
        // entrées pour que la sélection reste unique dans toute la légende.
        var liste = scene.querySelector('[data-role="legende"]');
        var entrees = Array.prototype.slice.call((liste || scene).querySelectorAll('[data-legende-id]'));
        function appliquer(id) {
            traces().forEach(function (trace) {
                var actif = trace.getAttribute('data-id') === id;
                trace.setAttribute('stroke-width', actif ? '5.5' : '3.4');
                trace.setAttribute('stroke-opacity', actif ? '1' : '0.18');
            });
        }
        function reposer() {
            traces().forEach(function (trace) {
                trace.setAttribute('stroke-width', '3.4');
                trace.removeAttribute('stroke-opacity');
            });
        }
        entrees.forEach(function (entree) {
            var id = entree.getAttribute('data-legende-id');
            entree.addEventListener('mouseenter', function () { appliquer(id); });
            entree.addEventListener('mouseleave', reposer);
            entree.addEventListener('focus', function () { appliquer(id); });
            entree.addEventListener('blur', reposer);
            entree.addEventListener('click', function () {
                if (entree.getAttribute('aria-pressed') === 'true') {
                    entree.removeAttribute('aria-pressed');
                    reposer();
                } else {
                    entrees.forEach(function (x) { x.removeAttribute('aria-pressed'); });
                    entree.setAttribute('aria-pressed', 'true');
                    appliquer(id);
                }
            });
        });
    }

    /* Cadre (étendue des coordonnées du .inp) d'un réseau. */
    function cadre(reseau) {
        var co = (reseau || {}).coordinates || {}, xs = [], ys = [];
        ((reseau || {}).nodes || []).forEach(function (n) {
            var p = co[n.id];
            if (p && isFinite(p.x) && isFinite(p.y)) { xs.push(+p.x); ys.push(+p.y); }
        });
        if (xs.length < 2) { return null; }
        return { minX: Math.min.apply(null, xs), maxX: Math.max.apply(null, xs), minY: Math.min.apply(null, ys), maxY: Math.max.apply(null, ys) };
    }

    /* Unité du plan : règle partagée HPPlanOutils.unite, à partir des segments réellement calculés. */
    function unite(reseau, segments) {
        if (!window.HPPlanOutils || !reseau) { return ''; }
        return window.HPPlanOutils.unite(reseau.coordinates || {}, reseau.links || [], segments || []);
    }

    /* Limite calculée par le serveur selon l'altitude du réseau (core/pression_vapeur.py, /network_data). */
    function adopter(reseau) {
        var limite = Number((reseau || {}).pression_vapeur_m);
        window.HPPlans.SEUIL_PRESSION_VAPEUR_M = limite < 0 ? limite : SEUIL_PRESSION_VAPEUR_M;
    }

    window.HPPlans = { fr: fr, adopter: adopter, SEUIL_PRESSION_VAPEUR_M: SEUIL_PRESSION_VAPEUR_M, NOTE_DEPRESSION: NOTE_DEPRESSION, NOTE_DEMANDE_NON_SATISFAITE: NOTE_DEMANDE_NON_SATISFAITE, libellePression: libellePression, etiquettePression: etiquettePression, notePression: notePression, notesPression: notesPression, jeton: function (nom) { return getComputedStyle(document.documentElement).getPropertyValue(nom).trim(); }, scene: scene, message: message, legende: legende, brancherLegende: brancherLegende, cadre: cadre, unite: unite };
}());
