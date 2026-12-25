/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Page « Qualité du modèle » : constats, plan du réseau coloré par classe (HPCarte, HPPlanOutils,
 *         HPPlans) et tableau des classes. Tout vient de /modele/<projet>/qualite et /network_data/<projet> ;
 *         aucune valeur n'est calculée ni jugée ici.
 */
(function () {
    'use strict';

    var racine = document.getElementById('qualite');
    if (!racine || !window.HPCarte || !window.HPPlans) { return; }
    var $ = function (id) { return document.getElementById(id); };
    var fr = window.HPCarte.fr, jeton = window.HPPlans.jeton;
    var projet = encodeURIComponent(racine.dataset.projet);
    var ICONES = { verifier: ['warn', 'fa-triangle-exclamation'], ok: ['ok', 'fa-circle-check'], info: ['info', 'fa-circle-info'] };
    // Ordre fixe : un matériau garde sa couleur d'un réseau à l'autre.
    var MATERIAUX = ['PVC', 'Fonte', 'PEHD', 'Acier', 'Amiante-ciment', 'PRV', 'Béton', 'Cuivre'];
    var analyse = null, reseau = null, theme = null, choisie = null, traits = {}, segments = [];

    function creer(nom, classe, texte) {
        var e = document.createElement(nom);
        if (classe) { e.className = classe; }
        if (texte !== undefined) { e.textContent = texte; }
        return e;
    }
    function km(m) { return m >= 1000 ? fr(m / 1000, m >= 100000 ? 0 : 1) + ' km' : fr(m, 0) + ' m'; }
    function part(p) {
        if (p === null || p === undefined) { return '—'; }
        return p > 0 && p < 0.01 ? '< 1 %' : p > 0.99 && p < 1 ? '> 99 %' : fr(p * 100, 0) + ' %';
    }
    function mesure(v, unite) {
        return Number(v).toLocaleString('fr-FR', { maximumFractionDigits: 3 }) + (unite ? ' ' + unite : '');
    }

    /* Une teinte du sombre au clair pour une grandeur, réparties sur toute la rampe ; teintes distinctes pour un matériau. */
    function couleur(t, rang) {
        var classe = t.classes[rang], n = t.classes.filter(function (c) { return !c.absent; }).length;
        if (classe.absent) { return jeton('--hp-carte-lien'); }
        if (t.cle === 'materiau') {
            var i = MATERIAUX.indexOf(classe.libelle);
            return i < 0 ? jeton('--hp-carte-texte') : jeton('--hp-carte-cat-' + (i + 1));
        }
        return jeton('--hp-carte-rampe-' + (n < 2 ? 4 : 1 + Math.round(rang * 6 / (n - 1))));
    }

    function afficherConstats() {
        analyse.constats.forEach(function (c) {
            var etat = ICONES[c.niveau] || ICONES.info, li = creer('li'), texte = creer('span', '', c.texte);
            li.dataset.etat = etat[0];
            var icone = creer('i', 'fas ' + etat[1]);
            icone.setAttribute('aria-hidden', 'true');
            texte.insertBefore(creer('b', '', c.titre), texte.firstChild);
            li.appendChild(icone);
            li.appendChild(texte);
            $('qualiteConstats').appendChild(li);
        });
        $('qualiteConstatsBloc').hidden = !analyse.constats.length;
    }

    function dessinerPlan() {
        var scene = $('qualiteScene'), svg = scene.querySelector('svg');
        if (!reseau || !Object.keys(reseau.coordinates || {}).length) {
            svg.remove();
            scene.querySelector('[data-role="barre"]').remove();
            scene.insertBefore(window.HPPlans.message(scene, 'Plan indisponible : le fichier ne donne pas de coordonnées lisibles.'), scene.querySelector('[data-role="legende"]'));
            return;
        }
        window.HPCarte.dessiner(svg, window.HPCarte.preparer(reseau, null), { mode: 'neutre', rayon: 2, epaisseur: 3, symboles: true });
        svg.querySelectorAll('line[data-id]').forEach(function (l) { traits[l.dataset.id] = l; });
        svg.querySelectorAll('circle[data-id]').forEach(function (c) { c.setAttribute('fill', jeton('--hp-carte-lien')); });
        window.HPPlanOutils.equiper(scene, svg, window.HPPlans.cadre(reseau),
            window.HPPlanOutils.unite(reseau.coordinates, reseau.links, segments, reseau.unites_us));
    }

    function valeur(c) {
        return [
            c.diametre_mm === null ? '' : mesure(c.diametre_mm, 'mm'), c.longueur_m === null ? '' : mesure(c.longueur_m, 'm'),
            c.rugosite === null ? '' : 'rugosité ' + mesure(c.rugosite), c.materiau || ''
        ].filter(Boolean).join(' · ');
    }

    function colorer() {
        analyse.conduites.forEach(function (c, i) {
            var trait = traits[c.id], rang = theme.rangs[i];
            if (!trait) { return; }
            trait.setAttribute('stroke', couleur(theme, rang));
            trait.setAttribute('stroke-opacity', choisie === null || choisie === rang ? 1 : 0.15);
        });
    }

    function legender() {
        var types = {};
        ((reseau || {}).nodes || []).concat((reseau || {}).links || []).forEach(function (e) { types[e.type] = true; });
        var items = theme.classes.map(function (c, i) { return { libelle: c.libelle, couleur: couleur(theme, i), forme: 'trait' }; });
        if (types.reservoir || types.tank) { items.push({ libelle: 'réservoir, bâche', couleur: jeton('--hp-carte-reservoir'), forme: 'carre' }); }
        if (types.pump) { items.push({ libelle: 'pompe', couleur: jeton('--hp-carte-pompe'), forme: 'triangle' }); }
        if (types.valve) { items.push({ libelle: 'vanne', couleur: jeton('--hp-carte-vanne'), forme: 'carre' }); }
        window.HPPlans.legende($('qualiteScene'), items);
    }

    function choisirClasse(rang) {
        choisie = choisie === rang ? null : rang;
        $('qualiteClasses').querySelectorAll('button').forEach(function (b, i) { b.setAttribute('aria-pressed', choisie === i ? 'true' : 'false'); });
        colorer();
    }

    function afficherTheme(t) {
        theme = t;
        choisie = null;
        $('qualiteThemes').querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.theme === t.cle ? 'true' : 'false'); });
        $('qualiteTitre').textContent = t.titre;
        $('qualiteScene').querySelector('.hp-res-scene__hud span').textContent = t.titre.toLowerCase() + ' des conduites';
        var e = t.etendue;
        $('qualiteEtendue').textContent = !e ? '' : e.distinctes === 1 ? 'Une seule valeur : ' + mesure(e.min, t.unite) + '.'
            : 'De ' + mesure(e.min) + ' à ' + mesure(e.max, t.unite) + ', médiane ' + mesure(e.mediane, t.unite) + ', ' + fr(e.distinctes) + ' valeurs différentes.';
        var corps = $('qualiteClasses');
        corps.textContent = '';
        t.classes.forEach(function (c, i) {
            var tr = creer('tr'), th = creer('th'), b = creer('button', 'hp-qualite__classe'), pastille = creer('span', 'hp-qualite__pastille'), trait = creer('i');
            th.scope = 'row';
            b.type = 'button';
            b.setAttribute('aria-pressed', 'false');
            trait.style.background = couleur(t, i);
            pastille.appendChild(trait);
            b.appendChild(pastille);
            b.appendChild(creer('span', '', c.libelle));
            b.addEventListener('click', function () { choisirClasse(i); });
            th.appendChild(b);
            tr.appendChild(th);
            [fr(c.nombre), part(c.part), km(c.lineaire_m), part(c.part_lineaire)].forEach(function (v) { tr.appendChild(creer('td', '', v)); });
            corps.appendChild(tr);
        });
        legender();
        colorer();
    }

    function lire(url) { return fetch(url).then(function (r) { return r.json().catch(function () { return {}; }); }); }

    Promise.all([lire('/modele/' + projet + '/qualite'), lire('/network_data/' + projet).catch(function () { return null; })]).then(function (r) {
        analyse = r[0];
        reseau = r[1] && r[1].success ? r[1] : null;
        if (!analyse.success) { $('qualiteResume').textContent = analyse.error || 'Analyse du modèle indisponible.'; return; }
        if (!analyse.nombre) { $('qualiteResume').textContent = 'Le modèle ne contient aucune conduite.'; return; }
        $('qualiteResume').textContent = fr(analyse.nombre) + (analyse.nombre > 1 ? ' conduites' : ' conduite') + ' · ' + km(analyse.lineaire_m)
            + ' · débits en ' + analyse.unite_debit + ' · pertes de charge selon ' + analyse.formule;
        segments = analyse.conduites.map(function (c) { return { pipe_id: c.id, length_m: c.longueur_m }; });
        afficherConstats();
        if (window.HPQualiteCorrection) { window.HPQualiteCorrection.afficher(analyse.correction); }
        $('qualiteThemesBloc').hidden = false;
        analyse.themes.forEach(function (t) {
            var b = creer('button', '', t.titre);
            b.type = 'button';
            b.dataset.theme = t.cle;
            b.addEventListener('click', function () { afficherTheme(t); });
            $('qualiteThemes').appendChild(b);
        });
        dessinerPlan();
        analyse.conduites.forEach(function (c) {
            var titre = traits[c.id] && traits[c.id].querySelector('title');
            if (titre) { titre.textContent = 'Conduite ' + c.id + ' · ' + valeur(c); }
        });
        afficherTheme(analyse.themes[0]);
    }).catch(function () { $('qualiteResume').textContent = 'Analyse du modèle indisponible : vérifiez votre connexion.'; });
}());
