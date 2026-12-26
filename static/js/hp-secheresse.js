/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Page « Sécheresse » : choix de la source, du manque d'eau et du nouvel apport, puis résultats par thèmes. Le calcul se
 *         fait au serveur (web_core/web_routes_secheresse.py) ; rien n'est enregistré dans le projet. Changer de réponse ne
 *         demande pas de nouveau calcul : elles sont toutes calculées ensemble.
 */
(function () {
    'use strict';

    var racine = document.getElementById('secheresse');
    if (!racine) { return; }
    var A = window.HPArret, F = window.HPArretFigures, C = window.HPIncendiePlan, T = window.HPSecheresseTextes, nb = A.nb, esc = A.esc, appeler = window.HPReference.appeler;
    var $ = function (id) { return document.getElementById(id); }, adresse = '/secheresse/' + encodeURIComponent(racine.dataset.projet);
    // lues : sources du réseau ; point, volume : nouvel apport (volume null : l'eau qui manque) ; r : résultats affichés.
    var S = { lues: null, sources: [], choix: 'rien', point: '', volume: null, r: null, onglet: 'eau', calcul: false, perime: false, lecture: false, erreur: '' };
    var bulle = $('seBulle'), reseau = null, plan = null, carte = null, ouvrages = [];
    var normale = window.HPReference.creer({ zone: $('seReference'), projet: racine.dataset.projet, adresse: adresse, verbe: 'calculer', change: function () { lireSources(); dessinerChoix(); } });
    var RAYONS = { assez: 4, moitie: 4.5, peu: 5 }, PARTS = { assez: '80 % et plus', moitie: '50 à 80 %', peu: 'Moins de 50 %' };
    var ANNEAU = '<li><svg width="20" height="20" viewBox="-12 -12 24 24" aria-hidden="true">' + C.poteau('', false) + '</svg><span>Nouvel apport</span></li>';

    /* ---- Choix ---- */
    function normal() { return S.lues.sources.reduce(function (t, s) { return t + (S.sources.indexOf(s.id) >= 0 ? s.volume : 0); }, 0); }
    function toutes() { return S.sources.length === S.lues.sources.length; }
    /* Par défaut, l'apport remplace exactement l'eau qui manque. */
    function volumePropose() { return Math.max(1, Math.round(normal() * $('seNiveau').value / 100)); }
    function demande() {
        return { sources: S.sources.slice(), manque: +$('seNiveau').value, plafond: !toutes() && $('seAutresChoix').value === 'normal', apport: S.point ? { point: S.point, volume: S.volume === null ? volumePropose() : S.volume } : null };
    }
    /* Les résultats restent valables tant que la même question donnerait le même calcul. */
    function comparerDemande() {
        var r = S.r, d = r && S.lues ? demande() : null;
        S.perime = !!d && JSON.stringify([d.sources.slice().sort(), d.manque, d.plafond, d.apport]) !== JSON.stringify([r.sources.slice().sort(), r.niveau, r.plafond, r.apport]);
    }

    async function lireSources() {
        if (S.lues || S.lecture || !reseau || normale.lu.etat !== 'valable') { return; }
        S.lecture = true;
        S.erreur = '';
        dessinerChoix();
        try {
            S.lues = await appeler(adresse + '/sources', {});
            S.sources = S.lues.sources.slice(0, 1).map(function (s) { return s.id; });
            dessinerSources();
        } catch (erreur) {
            S.erreur = erreur.message;
            if (erreur.lu && erreur.lu.reference) { normale.lu = erreur.lu.reference; }
        }
        S.lecture = false;
        dessinerChoix();
        dessinerResultats();
    }
    /* Le modèle a changé : ses sources seront relues dans la nouvelle simulation normale. */
    function oublierSources() { S.lues = null; S.sources = []; $('seSources').innerHTML = $('seReponses').innerHTML = $('seAideTour').textContent = ''; }
    function dessinerSources() {
        var l = S.lues;
        $('seSources').innerHTML = l.sources.map(function (s) { return '<label><input type="checkbox" name="source" value="' + esc(s.id) + '"><span>' + esc(s.id) + ' (' + T.m3(s.volume) + ' un jour normal)</span></label>'; }).join('');
        $('seReponses').innerHTML = T.ORDRE.map(function (c) { var non = c === 'tour' && !l.tour.possible; return '<label' + (non ? ' class="est-absent"' : '') + '><input type="radio" name="reponse" value="' + c + '"' + (non ? ' disabled' : '') + '><span>' + T.NOMS[c] + '</span></label>'; }).join('');
        $('seAideTour').textContent = l.tour.possible ? '' : T.sansTour(l.tour);
    }
    function dessinerConseils() {
        var l = [], mal = S.r && !S.perime ? S.r.mal : '', ajouter = function (id, dit) { if (id && id !== S.point && !l.some(function (x) { return x[0] === id; })) { l.push([id, dit]); } };
        S.lues.fermees.forEach(function (id) { ajouter(id, 'source fermée'); });
        if (S.r && S.r.cas.rien.pire < S.r.normal.pire) { ajouter(mal, 'le plus mal servi'); }
        ajouter(S.lues.relie, 'le mieux relié');
        $('seConseils').innerHTML = l.map(function (x) { return '<button type="button" class="btn btn-outline-secondary btn-sm" data-point="' + esc(x[0]) + '">' + esc(x[0]) + ' (' + x[1] + ')</button>'; }).join('');
    }
    function dessinerChoix() {
        var l = S.lues, pret = !!l && l.sources.length > 0, v = $('seVolume');
        if (normale.lu) { normale.dessiner(); }
        comparerDemande();
        $('seQuantites').hidden = !pret;
        $('seAideSources').textContent = l ? [pret ? '' : T.SANS_SOURCE, T.remplissage(l.remplit), T.entrees(l.arrivees)].filter(Boolean).join(' ') : S.erreur || (S.lecture ? 'Lecture des sources…' : normale.lu && normale.lu.etat !== 'valable' ? 'Elles seront lues dans la simulation normale.' : 'Lecture du réseau…');
        if (pret) {
            racine.querySelectorAll('[name="source"]').forEach(function (b) { b.checked = S.sources.indexOf(b.value) >= 0; });
            [].forEach.call($('seNiveau').options, function (o) { o.textContent = o.value + ' % de moins' + (S.sources.length ? ', soit ' + T.m3(normal() * (1 - o.value / 100)) : ''); });
            $('seAutres').hidden = toutes();
            racine.querySelectorAll('[name="reponse"]').forEach(function (b) { b.checked = b.value === S.choix; });
            $('sePoint').innerHTML = S.point ? '<li><span>' + esc(S.point) + '</span><button type="button" class="btn btn-ghost btn-sm" data-retirer aria-label="Retirer ' + esc(S.point) + '"><i class="fas fa-xmark" aria-hidden="true"></i></button></li>' : '';
            if (S.volume === null) { v.value = volumePropose(); }
            dessinerConseils();
        }
        $('seApport').hidden = !pret || S.choix !== 'apport';
        $('seAideReponse').textContent = pret ? T.aide(S.r && !S.perime ? S.r : null, S.choix) : l ? '' : 'Elles seront proposées une fois les sources lues.';
        var manque = !reseau || S.lecture ? 'Lecture du réseau…' : normale.lu.etat !== 'valable' ? 'Il manque une simulation normale valable.' : !pret ? (l ? 'Aucune source à étudier ce jour-là.' : S.erreur) : !S.sources.length ? 'Choisissez au moins une source.' : S.point && S.volume !== null && !(S.volume >= +v.min && S.volume <= +v.max) ? 'Le volume va de ' + nb(+v.min) + ' à ' + nb(+v.max) + ' m³ par jour.' : S.choix === 'apport' && !S.point ? 'Choisissez où le nouvel apport arrive.' : '';
        $('seManque').textContent = S.calcul ? '' : manque;
        $('seCalculer').disabled = !!manque || S.calcul;
        $('seCalculer').textContent = S.calcul ? 'Calcul EPANET en cours…' : S.r ? 'Refaire le calcul' : 'Calculer les réponses';
    }
    function message(classe, texte) {
        var ancien = $('seMessage');
        if (ancien) { ancien.remove(); }
        if (texte) { $('seResultats').insertAdjacentHTML('afterbegin', '<div class="alert alert-' + classe + ' ao-change" id="seMessage" role="' + (classe === 'danger' ? 'alert' : 'status') + '">' + esc(texte) + '</div>'); }
    }
    function signalerPerime() {
        $('seResultats').classList.toggle('est-perime', S.perime);
        message('info', S.perime ? 'Vos choix ont changé. Refaites le calcul pour mettre les résultats à jour.' : '');
    }
    function change() { dessinerChoix(); if (S.r) { signalerPerime(); } peindre(); }
    function choisirPoint(id) {
        S.point = id === S.point ? '' : id;
        change();
        if (S.point && carte && S.onglet === 'eau') { carte.situer(S.point); }
    }

    async function lancer() {
        if (S.calcul) { return; }
        S.calcul = true;
        dessinerChoix();
        $('seResultats').classList.toggle('est-perime', !!S.r);
        message('info', 'Calcul EPANET en cours…');
        try {
            S.r = T.lire(await appeler(adresse + '/calculer', demande()));
            S.calcul = false;
            if (!plan && S.onglet === 'eau') { S.onglet = 'comparer'; }
            dessinerChoix();
            dessinerResultats();
            if (window.matchMedia('(max-width: 991.98px)').matches) { $('seResultats').scrollIntoView(); }
        } catch (erreur) {
            S.calcul = false;
            if (erreur.lu && erreur.lu.reference) { normale.lu = erreur.lu.reference; oublierSources(); }
            dessinerChoix();
            if (S.r) { signalerPerime(); }
            message('danger', erreur.message);
        }
    }

    /* ---- Plans ---- */
    /* La réponse montrée : celle du formulaire si elle est calculée ; sinon l'effet de ne rien faire. */
    function montree() { return S.r && S.r.cas[S.choix] ? S.choix : 'rien'; }
    function etat(x, point) {
        var lots = { assez: [], moitie: [], peu: [] };
        if (x) { x.part.forEach(function (v, i) { lots[T.classe(v)].push(S.r.points[i]); }); }
        plan.reseau.ouvrages = ouvrages.filter(function (o) { return o.id !== point; });   // un nom, une seule fois
        return { lots: x ? Object.keys(RAYONS).map(function (c) { return { classe: 'se-' + c, rayon: RAYONS[c], points: lots[c] }; }) : [{ classe: 'in-choisir', rayon: 2.6, points: reseau.jonctions }], poteaux: point ? [{ id: point, vise: true }] : [] };
    }
    function legende(x, apport) {
        var n = x ? T.compter(x) : null;
        return '<ul class="ao-legende">' + Object.keys(PARTS).map(function (c) { return '<li><svg width="14" height="14" aria-hidden="true"><circle class="se-' + c + '" cx="7" cy="7" r="5"/></svg><span>' + PARTS[c] + (n ? ' : <strong>' + nb(n[c]) + '</strong>' : '') + '</span></li>'; }).join('') + (apport ? ANNEAU : '') + '</ul>';
    }
    function choisir() { return S.choix === 'apport' && !!S.lues; }
    function peindre() {
        var zone = racine.querySelector('.se-scene');
        if (!carte || !zone) { return; }
        zone.classList.toggle('se-choisir', choisir());
        var c = montree(), point = S.choix === 'apport' ? S.point : '';
        carte.peindre(etat(S.r && S.r.cas[c], point), S.r ? 'Eau reçue par chaque point. ' + T.NOMS[c] : 'Plan du réseau');
    }
    function decrire(id) {
        var r = S.r, i = r ? r.points.indexOf(id) : -1, c = montree(), t = id;
        if (i >= 0) { t += '\nReçoit ' + r.cas[c].part[i] + ' % de son eau' + (c === 'rien' ? '' : '\nSans rien faire : ' + r.cas.rien.part[i] + ' %') + '\nUn jour normal : ' + r.normal.part[i] + ' %'; }
        return t + (choisir() ? id === S.point ? '\nPoint d\'arrivée choisi. Cliquez pour le retirer' : '\nCliquez pour y faire arriver l\'apport' : '');
    }
    var THEMES = {
        eau: function (zone, r) {
            var c = montree(), x = r && r.cas[c];
            zone.innerHTML = '<div class="in-tete"><h3>' + (r ? 'Eau reçue en un jour' : 'Plan du réseau') + '</h3>' + (r ? legende(x, c === 'apport') : '') + '</div><div class="se-scene"></div>';
            zone.firstChild.appendChild(carte.zoom);
            zone.lastChild.appendChild(carte.element);
            peindre();
        },
        comparer: function (zone, r) {
            zone.innerHTML = '<div class="ao-outils"><button type="button" class="btn btn-outline-secondary btn-sm" id="seCsv"><i class="fas fa-download me-2" aria-hidden="true"></i>Tableau CSV</button></div><h3>' + T.rappel(r) + '</h3>' + T.tableau(r, montree()) + '<p class="ao-note">' + esc(T.conclusion(r)) + '</p>'
                + (r.cas.tour ? '<h3 class="se-plans">Secteurs du tour d\'eau</h3>' + T.secteurs(r) : '') + (plan ? cartes(r) : '');
        },
        references: function (zone, r) { zone.innerHTML = '<h3>D\'où viennent ces niveaux, ces réponses et ces chiffres</h3>' + T.references(r.seuil); },
        rapport: function (zone, r) {
            zone.innerHTML = '<div class="ao-outils"><button type="button" class="btn btn-primary" id="seImprimer"><i class="fas fa-print me-2" aria-hidden="true"></i>Imprimer ou enregistrer en PDF</button></div>' + T.rapport(r, montree(), racine.dataset.nom, plan ? cartes(r) : '');
        }
    };
    function cartes(r) {
        return '<div class="in-tete se-plans"><h3>Eau reçue en un jour</h3>' + legende(null, !!r.cas.apport) + '</div><div class="ao-cartes">' + r.reponses.map(function (c) {
            return '<figure class="ao-carte"><figcaption>' + T.NOMS[c] + '<span>' + T.sousMoitie(r.cas[c].moitie) + '</span></figcaption>' + C.figure(plan, etat(r.cas[c], c === 'apport' ? r.apport.point : ''), T.NOMS[c]) + '</figure>';
        }).join('') + '</div>';
    }

    /* ---- Résultats ---- */
    function dessinerResultats() {
        var zone = $('seResultats'), r = S.r;
        bulle.hidden = true;
        if (!r) {
            var vide = S.lues && !S.lues.sources.length;
            zone.innerHTML = '<div class="hp-panel ao-attente"><h2>' + (vide ? 'Rien à simuler sur ce réseau' : 'Aucun calcul pour l\'instant') + '</h2><p>' + (vide ? T.SANS_SOURCE : 'Choisissez la source qui manque d\'eau, puis lancez le calcul. Toutes les réponses sont calculées ensemble.') + '</p></div>' + (carte ? '<div class="hp-panel ao-choisir se-ouverture"></div>' : '');
            if (carte) { THEMES.eau(zone.lastChild, null); }
            return;
        }
        var onglets = [['comparer', 'Comparer les réponses'], ['references', 'Références'], ['rapport', 'Rapport']];
        if (carte) { onglets.unshift(['eau', 'Eau reçue']); }
        zone.innerHTML = '<div class="hp-panel ao-verdict" aria-live="polite">' + T.verdict(r, montree()) + '</div>'
            + '<ul class="nav nav-tabs ao-onglets" role="tablist">' + onglets.map(function (o) { return '<li class="nav-item" role="presentation"><button type="button" class="nav-link' + (o[0] === S.onglet ? ' active' : '') + '" role="tab" aria-selected="' + (o[0] === S.onglet) + '" data-onglet="' + o[0] + '">' + o[1] + '</button></li>'; }).join('')
            + '</ul><div class="hp-panel ao-theme" role="tabpanel"></div>';
        THEMES[S.onglet](zone.lastChild, r);
        signalerPerime();
    }

    /* ---- Événements ---- */
    $('seForm').addEventListener('submit', function (e) { e.preventDefault(); if (!$('seCalculer').disabled) { lancer(); } });
    $('seForm').addEventListener('change', function (e) {
        var c = e.target;
        if (c.name === 'source') { S.sources = [].filter.call(racine.querySelectorAll('[name="source"]'), function (b) { return b.checked; }).map(function (b) { return b.value; }); change(); }
        if (c.id === 'seNiveau' || c.id === 'seAutresChoix') { change(); }
        if (c.name === 'reponse') { S.choix = c.value; dessinerChoix(); dessinerResultats(); }
    });
    $('seVolume').addEventListener('input', function () { S.volume = this.value === '' && !this.validity.badInput ? null : this.valueAsNumber; comparerDemande(); var v = this.value; change(); this.value = v; });
    $('seVolume').addEventListener('change', function () { if (S.volume === null) { this.value = volumePropose(); } });
    racine.addEventListener('click', function (e) {
        var c = function (s) { return e.target.closest(s); }, x;
        if ((x = c('[data-point]'))) { choisirPoint(x.dataset.point); }
        if (c('[data-retirer]')) { choisirPoint(S.point); }
        if ((x = c('[data-onglet]'))) { S.onglet = x.dataset.onglet; dessinerResultats(); racine.querySelector('[data-onglet="' + S.onglet + '"]').focus(); }
        if (c('#seImprimer')) { window.print(); }
        if (c('#seCsv')) {
            var lien = document.createElement('a');
            lien.href = URL.createObjectURL(new Blob(['\ufeff' + T.csv(S.r)], { type: 'text/csv' }));
            lien.download = 'secheresse_' + racine.dataset.projet + '.csv';
            lien.click();
            window.setTimeout(function () { URL.revokeObjectURL(lien.href); }, 1000);
        }
    });
    function placerBulle(texte, x, y) {
        bulle.hidden = !texte;
        if (!texte) { return; }
        bulle.textContent = texte;
        var b = bulle.getBoundingClientRect();
        bulle.style.left = Math.max(8, Math.min(x + 14, window.innerWidth - b.width - 8)) + 'px';
        bulle.style.top = (y + 18 + b.height > window.innerHeight ? y - b.height - 12 : y + 18) + 'px';
    }

    /* ---- Ouverture ---- */
    dessinerChoix();
    appeler(adresse + '/reseau').then(function (lu) {
        reseau = lu;
        normale.lu = lu.reference;
        ouvrages = lu.ouvrages;
        plan = F.plan(lu);
        $('seRecherche').appendChild(window.HPArretChoix.creer({
            ouvrages: lu.jonctions.map(function (id) { return { cle: id, id: id, genre: 'point' }; }), permis: function () { return null; }, choisis: function () { return S.point ? [S.point] : []; }, choisir: function (o) { choisirPoint(o.id); },
            textes: { invite: plan ? 'Cherchez, ou cliquez sur le plan' : 'Rechercher un point', nom: 'Rechercher le point où l\'apport arrive', liste: 'Points trouvés', rien: 'Aucun point de ce nom' }
        }).element);
        if (plan) { carte = C.creer({ plan: plan, cibles: lu.jonctions, cliquer: function (id) { if (choisir()) { choisirPoint(id); } }, decrire: decrire, annoncer: placerBulle }); }
        dessinerResultats();
        if (normale.lu.etat === 'en_cours') { normale.suivre(); }
        lireSources();
        dessinerChoix();
    }).catch(function (erreur) { S.erreur = erreur.message; dessinerChoix(); $('seAideSources').textContent = ''; message('danger', erreur.message); });
}());
