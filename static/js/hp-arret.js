/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-26
 * Objet : Page « Arrêt d'ouvrage » : préparation de l'arrêt, simulation normale exigée, puis résultats par thèmes.
 *         Le calcul se fait au serveur (web_core/web_routes_arret.py) ; rien n'est enregistré dans le projet.
 */
(function () {
    'use strict';

    var racine = document.getElementById('arret');
    if (!racine) { return; }
    var A = window.HPArret, F = window.HPArretFigures, T = window.HPArretTextes, nb = A.nb, pl = A.pl, hj = A.hj, esc = A.esc;
    var $ = function (id) { return document.getElementById(id); }, adresse = '/arret/' + encodeURIComponent(racine.dataset.projet);
    var TYPES = [['travaux', 'Travaux prévus'], ['entretien', 'Entretien'], ['panne', 'Panne ou casse'], ['source', 'Source indisponible'], ['etude', 'Étude']];
    var LIGNES = 15, SUIVI_MS = 2500;
    // type, cles, a (début), b (fin), inconnue : ce que l'utilisateur choisit ; r : comparaison affichée ; e : étude affichée ;
    // plie : formulaire rangé, les résultats prennent toute la largeur.
    var S = { type: '', cles: [], a: 6, b: 12, inconnue: false, r: null, e: null, onglet: 'comparaison', heure: 'periode', filtre: '', tout: false, calcul: false, perime: false, plie: false };
    var bulle = $('aoBulle'), reseau = null, plan = null, choixPlan = null, recherche = null, retour = '', reference = null, parCle = {}, suivi = null;

    function seuil() { return A.seuil((S.r || S.e || reference || { seuil: 20 }).seuil); }
    function effets() { return { sec: ['Sans eau', 'prive'], passe: ['Passe sous ' + seuil(), 'touche'], aggrave: ['Déjà mal desservi, aggravé', 'touche'] }; }
    function ouvrages(cles) { return cles.map(function (c) { return parCle[c]; }); }
    function finInconnuePossible() { return S.type === 'panne' || S.type === 'source'; }

    /* ---- Choix ---- */
    function genresPermis() { return S.type === 'source' ? ['source', 'reservoir'] : null; }
    /* Un ouvrage trouvé par la recherche : ajouté à l'arrêt, ou retiré s'il y était, puis montré sur le plan. */
    function choisirTrouve(o) {
        if (!o.arrete) { basculer(o.cle); }
        if (choixPlan) { choixPlan.situer(o); }
    }
    /* Le plan et sa recherche, où qu'ils soient : autre onglet, ou plus bas sur un petit écran. */
    function allerAuPlan() {
        if ((S.r || S.e) && S.onglet !== 'plan') { S.onglet = 'plan'; dessinerResultats(); }
        choixPlan.element.scrollIntoView({ block: 'start' });
        recherche.viser();
    }
    function basculer(cle) {
        var i = S.cles.indexOf(cle);
        if (i >= 0) { S.cles.splice(i, 1); } else if (S.cles.length < reseau.ouvrages_max) { S.cles.push(cle); }
        change();
    }
    function dessinerReference() {
        var etats = {
            valable: ['ok', 'Valable', 'Calculée le ' + (reference.date ? new Date(reference.date).toLocaleDateString('fr-FR') : '–') + '. Demande du modèle, paramètres ordinaires, rien de changé depuis.'],
            perimee: ['warn', 'Plus valable', esc(reference.raison) + ' Il faut une simulation du cas normal avant de comparer.'],
            absente: ['warn', 'Absente', 'Ce projet n\'a pas encore de simulation du cas normal. Il en faut une avant de comparer.'],
            en_cours: ['info', 'En cours', esc(reference.message || 'La simulation de ce projet est en cours.') + ' Vous pourrez comparer dès qu\'elle sera terminée.']
        }[reference.etat];
        var proposer = reference.etat === 'perimee' || reference.etat === 'absente', l = reference.lancement;
        $('aoReference').innerHTML = '<span class="hp-status hp-status--' + etats[0] + '">' + etats[1] + '</span><p>' + etats[2] + '</p>'
            + (!proposer ? '' : l ? '<p>Elle utilisera le profil du modèle et les paramètres ordinaires (pression minimale ' + A.seuil(l.pressure_min) + ').' + (reference.etat === 'perimee' ? ' Elle remplacera les résultats affichés du projet.' : '') + '</p><button type="button" class="btn btn-outline-primary btn-sm" id="aoLancer">Accepter et lancer la simulation normale</button>'
                : '<p>' + esc(reference.empechement) + '</p>')
            + (reference.erreur ? '<p class="ao-erreur" role="alert">' + esc(reference.erreur) + '</p>' : '');
    }
    function dessinerChoix() {
        $('aoRetenus').innerHTML = ouvrages(S.cles).map(function (o) {
            return '<li><span>' + esc(A.nom(o)) + '<small>' + esc(A.detail(o)) + '</small></span><button type="button" class="btn btn-ghost btn-sm" data-retirer="' + esc(o.cle) + '" aria-label="Retirer ' + esc(A.nom(o)) + '"><i class="fas fa-xmark" aria-hidden="true"></i></button></li>';
        }).join('');
        $('aoSansChoix').textContent = !reseau || S.cles.length ? '' : choixPlan ? 'Cliquez sur les ouvrages du plan, ou cherchez-les par leur nom.' : 'Le modèle n\'a pas de plan : cherchez les ouvrages par leur nom.';
        $('aoVersPlan').hidden = !choixPlan;
        $('aoEnsemble').textContent = S.cles.length < 2 ? '' : S.type === 'etude' ? 'Ces ouvrages sont arrêtés chacun à son tour.' : 'Ces ouvrages sont arrêtés ensemble.';
        var option = function (v, texte, choisi) { return '<option value="' + v + '"' + (choisi ? ' selected' : '') + '>' + texte + '</option>'; }, k, debut = '', fin = finInconnuePossible() ? option('inconnue', 'Inconnue', S.inconnue) : '';
        for (k = 0; k < 24; k++) { debut += option(k, k + ' h', k === S.a); fin += option(S.a + k + 1, hj(S.a + k + 1), !S.inconnue && S.a + k + 1 === S.b); }
        $('aoDebut').innerHTML = debut;
        $('aoFin').innerHTML = fin;
        if (reference) { dessinerReference(); }
        var manque = !reseau ? 'Lecture du réseau…' : !S.type ? 'Choisissez un type d\'arrêt.' : !S.cles.length ? 'Choisissez au moins un ouvrage.' : reference.etat !== 'valable' ? 'Il manque une simulation normale valable.' : '';
        $('aoComparer').disabled = !!manque || S.calcul;
        $('aoComparer').innerHTML = S.calcul ? '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Calcul en cours…' : S.type === 'etude' ? 'Comparer ces arrêts' : 'Comparer sans et avec l\'arrêt';
        $('aoManque').textContent = manque;
    }
    function message(classe, texte) {
        var ancien = $('aoMessage');
        if (ancien) { ancien.remove(); }
        if (texte) { $('aoResultats').insertAdjacentHTML('afterbegin', '<div class="alert alert-' + classe + ' ao-change" id="aoMessage" role="' + (classe === 'danger' ? 'alert' : 'status') + '">' + esc(texte) + '</div>'); }
    }
    /* Après un calcul, le formulaire se range : l'en-tête rappelle l'arrêt et le bouton rouvre les choix. Ils restent ouverts tant que
       les résultats ne leur correspondent plus, car c'est là que l'on relance. */
    function dessinerCadre() {
        var resultats = !!(S.r || S.e), plie = resultats && S.plie && !S.perime, b = $('aoModifier'), d = S.r ? S.r.demande : S.e;
        $('aoPage').classList.toggle('est-plie', plie);
        $('aoVersPlan').classList.toggle('est-utile', resultats && S.onglet !== 'plan');
        b.hidden = !resultats || S.perime;
        b.setAttribute('aria-expanded', String(!plie));
        b.textContent = plie ? 'Modifier l\'arrêt' : 'Ranger les choix';
        $('aoRappel').textContent = !resultats ? $('aoRappel').dataset.accueil : S.r ? T.rappel(d, ouvrages(d.cles), typeAffiche(d)) : T.rappel(d, S.e.lignes.map(function (x) { return x.ouvrage; }), 'Étude');
    }
    function typeAffiche(d) { return d.etude ? 'Étude' : TYPES.find(function (t) { return t[0] === d.type; })[1]; }
    function change() {
        dessinerChoix();
        if (choixPlan) { choixPlan.rafraichir(); }
        S.perime = !!(S.r || S.e);
        dessinerCadre();
        signalerPerime();
    }
    function signalerPerime() {
        $('aoResultats').classList.toggle('est-perime', S.perime);
        if (S.perime) { message('info', 'Vos choix ont changé. Relancez la comparaison pour mettre les résultats à jour.'); }
    }

    /* ---- Serveur ---- */
    async function appeler(url, corps) {
        var reponse = await fetch(url, corps ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) } : undefined);
        var lu = await reponse.json().catch(function () { return {}; });
        if (!reponse.ok) { var e = new Error(lu.error || 'Le serveur n\'a pas répondu correctement. Réessayez.'); e.lu = lu; throw e; }
        return lu;
    }
    function demande() { return { type: S.type, cles: S.cles.slice(), a: S.a, b: S.inconnue ? S.a + 24 : S.b, inconnue: S.inconnue }; }

    function corps(d) { return { type: d.type, ouvrages: d.cles, debut: d.a, duree: d.b - d.a }; }

    /* d : ce qui est demandé ; creneaux : les 24 heures de début déjà calculées pour le même arrêt, s'il y en a. */
    async function comparer(d, creneaux) {
        if (S.calcul) { return; }
        S.calcul = true;
        dessinerChoix();
        $('aoResultats').classList.add('est-perime');
        message('info', 'Calcul EPANET en cours…');
        try {
            var lu = await appeler(adresse + '/comparer', Object.assign(corps(d), creneaux ? {} : { creneaux: 'auto' }));
            if (d.type === 'etude') {
                S.r = null;
                S.e = { a: d.a, b: d.b, np: lu.nombre_points, seuil: lu.seuil, suites: lu.suites, pda: lu.pda, coefficient: lu.coefficient, lignes: lu.etude.map(function (x) { return Object.assign({ ouvrage: parCle[x.cle] }, x); }) };
                S.onglet = 'classement';
            } else {
                S.r = A.lire(lu, d);
                if (!d.etude) { S.e = null; }
                if (creneaux) { S.r.creneaux = creneaux; }
                S.heure = 'periode'; S.filtre = ''; S.tout = false;
                S.onglet = plan ? 'cartes' : 'comparaison';
            }
            S.calcul = S.perime = false;
            S.plie = true;
            dessinerChoix();
            dessinerResultats();
            window.scrollTo(0, 0);   // le formulaire rangé, les résultats commencent en haut de la page
        } catch (erreur) {
            S.calcul = false;
            if (erreur.lu && erreur.lu.reference) { reference = erreur.lu.reference; }
            dessinerChoix();
            if (!S.r && !S.e) { $('aoResultats').classList.remove('est-perime'); }
            message('danger', erreur.message);
        }
    }

    /* Les 24 heures de début, lot après lot : le serveur en calcule autant qu'il peut à chaque demande. « tour » : la recherche en
       cours, vide dès que l'utilisateur l'arrête ; un lot déjà parti au serveur est gardé et sert à la reprise. */
    async function chercherCreneaux() {
        var r = S.r, c = r.creneaux, tour = {}, t0 = Date.now(), avant = (c.faites || []).length;
        Object.assign(c, { tour: tour, erreur: '', faites: c.faites || [], reste_s: c.reste_s || c.estime_s });
        var montrer = function (fini) { if (S.r === r && (fini || S.onglet === 'creneau')) { dessinerResultats(); } };
        montrer();
        try {
            while (c.tour === tour && S.r === r && c.faites.length < 24) {
                c.lot = c.lot || lotDeCreneaux(r, c);
                await c.lot;
                if (c.tour === tour) { c.reste_s = (Date.now() - t0) / 1000 / (c.faites.length - avant) * (24 - c.faites.length); montrer(); }
            }
        } catch (erreur) { if (c.tour === tour) { c.erreur = erreur.message; } }
        if (c.tour !== tour) { return; }
        c.tour = null;
        if (c.faites.length === 24) { c.tous = c.faites.sort(function (x, y) { return x.debut - y.debut; }); }
        montrer(true);
    }
    async function lotDeCreneaux(r, c) {
        var reste = Array.from({ length: 24 }, function (_, h) { return h; }).filter(function (h) { return !c.faites.some(function (x) { return x.debut === h; }); });
        try { c.faites = c.faites.concat((await appeler(adresse + '/creneaux', Object.assign(corps(r.demande), { heures: reste }))).creneaux); } finally { c.lot = null; }
    }

    async function lancerNormale() {
        $('aoLancer').disabled = true;
        try {
            await appeler('/run_simulation', { project_id: racine.dataset.projet, config_overrides: reference.lancement });
            reference = Object.assign({}, reference, { etat: 'en_cours', message: '', erreur: '' });
            suivre();
        } catch (erreur) { reference = Object.assign({}, reference, { erreur: erreur.message }); }
        dessinerChoix();
    }
    function suivre() {
        window.clearTimeout(suivi);
        suivi = window.setTimeout(async function () {
            try {
                var etat = await appeler('/simulation_status/' + encodeURIComponent(racine.dataset.projet)), fini = ['running', 'queued', 'pending'].indexOf(String(etat.status).toLowerCase()) < 0;
                if (fini) {
                    reference = (await appeler(adresse + '/reference')).reference;
                    if (reference.etat === 'en_cours') { suivre(); }
                    if (reference.etat !== 'valable' && etat.status !== 'completed' && etat.message) { reference.erreur = 'La simulation normale n\'a pas abouti : ' + etat.message; }
                } else {
                    reference = Object.assign({}, reference, { etat: 'en_cours', message: 'Calcul à ' + Math.round(etat.progress || 0) + ' %.' });
                    suivre();
                }
                dessinerChoix();
            } catch (_) { suivre(); }   // coupure passagère : le suivi reprend
        }, SUIVI_MS);
    }

    /* ---- Résultats ---- */
    function largeurUtile() { return $('aoResultats').clientWidth - 48; }   // l'intérieur du panneau : un graphe large garde des textes à leur taille
    function carteEnBloc(cas) { return F.carte(plan, S.r, ouvrages(S.r.demande.cles), S.heure, cas); }
    var sansPlan = '<p>Le fichier du modèle ne contient pas de coordonnées : aucune carte ne peut être dessinée.</p>';
    var THEMES = {
        comparaison: function (r) { return T.tableau(r) + '<h3>Eau fournie, heure par heure</h3>' + F.debit(r, largeurUtile()) + T.methode(r); },
        cartes: function (r) {
            if (!plan) { return sansPlan; }
            var heures = '<option value="periode"' + (S.heure === 'periode' ? ' selected' : '') + '>Toute la période</option>', k;
            for (k = r.a; k < r.f; k++) { heures += '<option value="' + k + '"' + (k === S.heure ? ' selected' : '') + '>' + hj(k) + (k === r.pireH && r.t.perdu > 0.05 ? ' (il manque le plus d\'eau)' : k === r.b ? ' (remise en service)' : '') + '</option>'; }
            return '<div class="ao-outils"><div><label class="form-label" for="aoHeure">Période affichée</label><select class="form-select" id="aoHeure">' + heures + '</select></div></div><div class="ao-cartes">'
                + [0, 1].map(function (cas) {
                    var b = r.bilan(S.heure), compte = cas ? T.malDesservis(b.total, b.sec) : T.malDesservis(b.avant, b.secAvant), somme = cas && T.somme(b);
                    return '<figure class="ao-carte"><figcaption>' + (cas ? 'Avec l\'arrêt' : 'Cas normal, sans arrêt') + ' <span>' + compte + (somme ? '<small>' + somme + '</small>' : '') + '</span></figcaption>' + carteEnBloc(cas) + F.legende(r, reseau.reserves, S.heure, cas) + '</figure>';
                }).join('') + '</div><p class="ao-aide">' + (S.heure === 'periode' ? T.detailler(r, r.bilan('periode')) + ' Mal desservi : sous ' + seuil() + ' ou sans eau pendant au moins une heure de la période.'
                    : 'Ces nombres valent pour cette heure seulement. Avec l\'arrêt, sur toute la période : ' + T.malDesservis(r.bilan('periode').total, r.bilan('periode').sec).replace('Aucun', 'aucun') + '.') + '</p>';
        },
        points: function (r) {
            if (!r.touches.length) { return '<p>L\'arrêt ne prive aucun point d\'eau, n\'en fait passer aucun sous ' + seuil() + ' et n\'aggrave aucun point déjà mal desservi.</p>'; }
            var E = effets(), l = r.touches.filter(function (p) { return !S.filtre || p.effet === S.filtre; }), v = S.tout ? l : l.slice(0, LIGNES);
            return '<p>' + T.detailler(r, r.bilan('periode')) + '</p><div class="ao-outils"><div><label class="form-label" for="aoFiltre">Effet de l\'arrêt</label><select class="form-select" id="aoFiltre"><option value="">Tous (' + nb(r.touches.length) + ')</option>'
                + Object.keys(E).filter(function (c) { return r.t[c]; }).map(function (c) { return '<option value="' + c + '"' + (S.filtre === c ? ' selected' : '') + '>' + E[c][0] + ' (' + nb(r.t[c]) + ')</option>'; }).join('')
                + '</select></div><button type="button" class="btn btn-outline-secondary" id="aoCsv">Exporter en CSV</button></div><div class="ao-defile"><table class="ao-table"><thead><tr><th scope="col">Point</th><th scope="col">Effet</th><th scope="col" class="n">Heures touchées</th><th scope="col" class="n">Pression au sol la plus basse,<br>sans arrêt</th><th scope="col" class="n">avec<br>l\'arrêt</th><th scope="col" class="n">Eau non fournie</th></tr></thead><tbody>'
                + v.map(function (p) { return '<tr><th scope="row">' + esc(p.id) + '</th><td><span class="hp-status hp-status--' + E[p.effet][1] + '">' + E[p.effet][0] + '</span></td><td class="n">' + p.heures + '</td><td class="n">' + A.metres(p.min_sans) + '</td><td class="n">' + (p.sec ? 'sans eau' : A.metres(p.min_avec)) + '</td><td class="n">' + nb(p.perdu, 2) + ' m³</td></tr>'; }).join('')
                + '</tbody></table></div>' + (l.length > v.length ? '<button type="button" class="btn btn-ghost mt-3" id="aoTout">Afficher les ' + nb(l.length) + ' points</button>' : '');
        },
        creneau: function (r) {
            var c = r.creneaux, d = r.b - r.a, titre = '<h3>Quand arrêter ' + d + ' h en gênant le moins ?</h3>';
            if (!c.tous) {
                var n = (c.faites || []).length, avance = pl(n, 'heure de début calculée', 'heures de début calculées') + ' sur 24.';
                if (c.tour) { return titre + '<p role="status"><span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>' + avance + ' Il reste environ ' + dureeLisible(c.reste_s) + '. Vous pouvez consulter les autres onglets pendant ce temps.</p><progress class="ao-avance" max="24" value="' + n + '"></progress><button type="button" class="btn btn-outline-secondary" id="aoArreterRecherche">Arrêter la recherche</button>'; }
                return titre + (c.erreur ? '<p class="ao-erreur" role="alert">' + esc(c.erreur) + '</p>' : '')
                    + (n ? '<p>' + avance + '</p>' : '<p>Il faut calculer l\'arrêt à chacune des 24 heures de début : environ ' + dureeLisible(c.estime_s) + ' sur ce réseau.</p>')
                    + '<button type="button" class="btn btn-outline-primary" id="aoCreneaux">' + (n ? 'Continuer la recherche' : 'Chercher le meilleur créneau') + '</button>';
            }
            var x = c.tous[A.meilleur(c.tous)];
            return titre + '<p>' + (x.debut === r.a || identiques(c.tous[r.a], x) ? 'Votre créneau est déjà le moins gênant.' : 'De ' + x.debut + ' h à ' + hj(x.debut + d) + ' : ' + pl(x.sec, 'point', 'points') + ' sans eau, ' + pl(x.passe, 'autre point passe', 'autres points passent') + ' sous ' + seuil() + ' et ' + A.vol(Math.max(x.perdu, 0)) + ' non fournis.') + '</p>'
                + F.creneaux(r, c.tous, identiques(c.tous[r.a], x) ? r.a : x.debut, largeurUtile()) + (x.debut === r.a || identiques(c.tous[r.a], x) ? '' : '<button type="button" class="btn btn-outline-primary mt-3" data-debut="' + x.debut + '">Prendre ce créneau</button>');
        },
        duree: function (r) {
            return '<h3>Si l\'arrêt dure…</h3><div class="ao-defile"><table class="ao-table"><thead><tr><th scope="col">Durée</th><th scope="col">Remise en service</th><th scope="col" class="n">Points sans eau</th><th scope="col" class="n">Autres points passés sous ' + seuil() + '</th><th scope="col" class="n">Eau non fournie</th></tr></thead><tbody>'
                + r.durees.map(function (x) { return '<tr><th scope="row">' + x.duree + ' h</th><td>à ' + hj(r.a + x.duree) + '</td><td class="n">' + nb(x.sec) + '</td><td class="n">' + nb(x.passe) + '</td><td class="n">' + A.vol(Math.max(x.perdu, 0)) + '</td></tr>'; }).join('')
                + '</tbody></table></div><p class="ao-aide">' + (r.suites ? 'Effet pendant l\'arrêt seul, jusqu\'à la remise en service. Les heures suivantes, quand les réservoirs se remplissent, ne sont pas comptées dans ce tableau.' : 'Ce réseau n\'a pas de réservoir de stockage : le calcul montre un retour au fonctionnement normal dès la remise en service.') + '</p>';
        },
        rapport: function (r) {
            var o = ouvrages(r.demande.cles), carte = plan ? '<figure class="ao-carte">' + F.carte(plan, r, o, 'periode', 1) + F.legende(r, reseau.reserves, 'periode', 1) + '</figure>' : '';
            return imprimer + T.rapport(r, r.demande.etude ? 'etude' : r.demande.type, o, { nom: racine.dataset.nom }, carte);
        },
        classement: function () { return T.classement(S.e, true); },
        rapportEtude: function () { return imprimer + T.rapportEtude(S.e, { nom: racine.dataset.nom }); }
    };
    var imprimer = '<div class="ao-outils"><button type="button" class="btn btn-primary" id="aoImprimer">Imprimer ou enregistrer en PDF</button></div>';
    function dureeLisible(s) { return s < 90 ? nb(Math.max(1, Math.ceil(s / 10)) * 10) + ' secondes' : nb(Math.ceil(s / 60)) + ' minutes'; }
    function identiques(x, y) { return x.sec === y.sec && Math.abs(x.perdu - y.perdu) < 0.05; }

    function dessinerResultats() {
        var zone = $('aoResultats'), r = S.r, etude = S.e && !r;
        zone.classList.remove('est-perime');
        dessinerCadre();
        bulle.hidden = true;   // ce qu'elle décrivait n'est peut-être plus affiché
        if (!r && !etude && choixPlan) {
            zone.innerHTML = '<div class="hp-panel ao-choisir"></div>';
            zone.firstChild.appendChild(choixPlan.element);
            return;
        }
        if (!r && !etude) {
            zone.innerHTML = '<div class="hp-panel ao-attente"><h2>Aucun arrêt comparé</h2><p>Choisissez le type, les ouvrages et la période, puis lancez la comparaison.</p></div>';
            return;
        }
        var p = etude ? T.verdictEtude(S.e) : T.phrases(r), onglets, suite = '';
        if (etude) { onglets = [['classement', 'Classement'], ['rapportEtude', 'Rapport']]; } else {
            onglets = [['comparaison', 'Comparaison'], ['cartes', 'Cartes'], ['points', 'Points touchés (' + nb(r.touches.length) + ')'], r.durees ? ['duree', 'Selon la durée'] : ['creneau', 'Meilleur créneau'], ['rapport', 'Rapport']];
            var c = r.creneaux, x = c && c.tous && c.tous[A.meilleur(c.tous)];
            if (x && S.onglet !== 'creneau' && !identiques(c.tous[r.a], x)) {
                suite = '<div class="ao-verdict__suite"><span>De ' + x.debut + ' h à ' + hj(x.debut + r.b - r.a) + ', l\'arrêt gêne moins : ' + pl(x.sec, 'point', 'points') + ' sans eau, ' + A.vol(Math.max(x.perdu, 0)) + ' non fournis.</span><button type="button" class="btn btn-outline-primary btn-sm" data-debut="' + x.debut + '">Prendre ce créneau</button></div>';
            }
        }
        if (choixPlan) { onglets.unshift(['plan', 'Plan']); }
        if (!onglets.some(function (o) { return o[0] === S.onglet; })) { S.onglet = etude ? 'classement' : 'comparaison'; }
        zone.innerHTML = (r && S.e ? '<button type="button" class="btn btn-ghost btn-sm ao-retour" id="aoRetour"><i class="fas fa-arrow-left" aria-hidden="true"></i>&nbsp;Retour au classement</button>' : '')
            + '<div class="hp-panel ao-verdict"><h2>' + (r && S.e ? esc(A.nom(parCle[r.demande.cles[0]])) + ' : ' : '') + p.titre + '</h2><p>' + p.suite + '</p>' + suite + '</div>' + (r ? T.reserves(r, ouvrages(r.demande.cles)) : '')
            + '<ul class="nav nav-tabs ao-onglets" role="tablist">' + onglets.map(function (o) { return '<li class="nav-item" role="presentation"><button type="button" class="nav-link' + (o[0] === S.onglet ? ' active' : '') + '" role="tab" aria-selected="' + (o[0] === S.onglet) + '" data-onglet="' + o[0] + '">' + o[1] + '</button></li>'; }).join('')
            + '</ul><div class="hp-panel ao-theme' + (S.onglet === 'plan' ? ' ao-theme--plan' : '') + '" role="tabpanel">' + (S.onglet === 'plan' ? '' : THEMES[S.onglet](r)) + '</div>';
        if (S.onglet === 'plan') { zone.lastChild.appendChild(choixPlan.element); }
        signalerPerime();
    }

    function exporterCsv() {
        var E = effets(), champ = function (t) { return /[;"\r\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : /^[=+\-@]/.test(t) ? '\'' + t : t; };
        var lignes = ['Point;Effet;Heures touchées;Pression au sol la plus basse sans arrêt (m);Pression au sol la plus basse avec l\'arrêt (m);Eau non fournie (m³)'].concat(S.r.touches.map(function (p) {
            return [champ(p.id), E[p.effet][0], p.heures, nb(p.min_sans, 2), p.sec ? 'sans eau' : nb(p.min_avec, 2), nb(p.perdu, 2)].join(';');
        }));
        var lien = document.createElement('a');
        lien.href = URL.createObjectURL(new Blob(['\ufeff' + lignes.join('\r\n')], { type: 'text/csv' }));
        lien.download = 'arret_points_touches_' + racine.dataset.projet + '.csv';
        lien.click();
        window.setTimeout(function () { URL.revokeObjectURL(lien.href); }, 1000);
    }

    /* ---- Événements ---- */
    $('aoTypes').innerHTML = TYPES.map(function (t) { return '<label><input type="radio" name="aoType" value="' + t[0] + '">' + t[1] + '</label>'; }).join('');
    $('aoTypes').addEventListener('change', function (e) {
        S.type = e.target.value;
        S.inconnue = S.type === 'panne';
        if (S.type === 'source') { S.cles = S.cles.filter(function (c) { return /^(source|reservoir):/.test(c); }); }
        if (choixPlan) { choixPlan.limiter(genresPermis()); }
        change();
    });
    $('aoForm').addEventListener('submit', function (e) { e.preventDefault(); if (!$('aoComparer').disabled) { comparer(demande()); } });
    $('aoDebut').addEventListener('change', function (e) { var d = S.b - S.a; S.a = +e.target.value; S.b = S.a + d; change(); });
    $('aoFin').addEventListener('change', function (e) { S.inconnue = e.target.value === 'inconnue'; if (!S.inconnue) { S.b = +e.target.value; } change(); });
    racine.addEventListener('click', function (e) {
        var c = function (s) { return e.target.closest(s); }, x = c('[data-retirer]');
        if (x) { S.cles = S.cles.filter(function (i) { return i !== x.dataset.retirer; }); change(); }
        if (c('#aoLancer')) { lancerNormale(); }
        if (c('#aoModifier')) {
            S.plie = !S.plie;
            // Modifier l'arrêt se fait sur le plan ; ranger les choix ramène au thème que l'on lisait.
            if (!S.plie && choixPlan) { retour = S.onglet; S.onglet = 'plan'; } else if (S.plie && S.onglet === 'plan' && retour) { S.onglet = retour; }
            dessinerResultats();
            if (!S.plie) { ($('aoTypes').querySelector(':checked') || $('aoTypes').querySelector('input')).focus(); }
        }
        if (c('#aoVersPlan')) { allerAuPlan(); }
        if ((x = c('[data-onglet]'))) { S.onglet = x.dataset.onglet; dessinerResultats(); racine.querySelector('[data-onglet="' + S.onglet + '"]').focus(); }
        if ((x = c('[data-debut]')) && !S.calcul) {
            var d = Object.assign({}, S.r.demande), duree = d.b - d.a;
            d.a = +x.dataset.debut; d.b = d.a + duree;
            Object.assign(S, { a: d.a, b: d.b }, d.etude ? {} : { type: d.type, cles: d.cles.slice(), inconnue: false });
            if (!d.etude) { racine.querySelector('[name="aoType"][value="' + d.type + '"]').checked = true; }
            comparer(d, S.r.creneaux.tous ? S.r.creneaux : null);
        }
        if ((x = c('[data-detail]'))) { comparer({ type: 'travaux', etude: true, cles: [x.dataset.detail], a: S.e.a, b: S.e.b, inconnue: false }); }
        if (c('#aoRetour')) { S.r = null; S.onglet = 'classement'; dessinerResultats(); }
        if (c('#aoCreneaux')) { chercherCreneaux(); }
        if (c('#aoArreterRecherche')) { S.r.creneaux.tour = null; dessinerResultats(); }
        if (c('#aoTout')) { S.tout = true; dessinerResultats(); }
        if (c('#aoCsv')) { exporterCsv(); }
        if (c('#aoImprimer')) { window.print(); }
    });
    racine.addEventListener('change', function (e) {
        if (e.target.id === 'aoHeure') { S.heure = e.target.value === 'periode' ? 'periode' : +e.target.value; dessinerResultats(); $('aoHeure').focus(); }
        if (e.target.id === 'aoFiltre') { S.filtre = e.target.value; S.tout = false; dessinerResultats(); $('aoFiltre').focus(); }
    });

    function placerBulle(texte, x, y) {
        bulle.hidden = !texte;
        if (!texte) { return; }
        bulle.textContent = texte;
        var b = bulle.getBoundingClientRect();
        bulle.style.left = Math.max(8, Math.min(x + 14, window.innerWidth - b.width - 8)) + 'px';
        bulle.style.top = (y + 18 + b.height > window.innerHeight ? y - b.height - 12 : y + 18) + 'px';
    }
    function texteDuPoint(dessin, x, y) {
        var r = S.r, i = F.viser(plan, r, dessin, x, y), vise = dessin.querySelector('.ao-c-vise');
        if (i < 0) { vise.setAttribute('cx', -50); return ''; }
        var p = plan.noeud(r.points[i]), k = S.onglet === 'rapport' ? 'periode' : S.heure;
        vise.setAttribute('cx', p[0]); vise.setAttribute('cy', p[1]);
        if (k === 'periode') {
            var touche = r.touches.find(function (x) { return x.point === i; }), bas = function (cas) { return A.metres(r.plusBasse(cas, i)); };
            return r.points[i] + '\n' + (touche ? effets()[touche.effet][0] + ', ' + pl(touche.heures, 'heure touchée', 'heures touchées') : r.pire[i] ? 'Mal desservi dans le cas normal, l\'arrêt n\'aggrave rien' : 'Bien desservi, avec ou sans l\'arrêt')
                + '\nPression au sol la plus basse sans arrêt : ' + bas(0) + '\nPression au sol la plus basse avec l\'arrêt : ' + bas(1) + (touche ? '\nEau non fournie : ' + nb(touche.perdu, 2) + ' m³' : '');
        }
        var besoin = r.besoin(k, i), etat = function (cas) { return r.etat[cas](k, i) === 2 ? 'sans eau' : A.metres(r.pression[cas](k, i)) + ', ' + nb(besoin * r.recu[cas](k, i), 2) + ' m³/h reçus'; };
        return r.points[i] + ', à ' + hj(k) + '\nPression au sol sans arrêt : ' + etat(0) + '\nPression au sol avec l\'arrêt : ' + etat(1) + '\nDemande : ' + nb(besoin, 2) + ' m³/h';
    }
    racine.addEventListener('pointermove', function (e) {
        if (e.target.closest('.ao-plan')) { return; }   // le plan de choix gère sa propre bulle
        var cible = e.target.closest('[data-bulle]'), dessin = e.target.closest('[data-carte]');
        var texte = cible ? cible.dataset.bulle : dessin && S.r && plan ? texteDuPoint(dessin, e.clientX, e.clientY) : '';
        placerBulle(texte, e.clientX, e.clientY);
    });
    racine.addEventListener('pointerleave', function () { bulle.hidden = true; });

    /* ---- Ouverture ---- */
    dessinerChoix();
    dessinerResultats();
    appeler(adresse + '/ouvrages').then(function (lu) {
        reseau = lu;
        reference = lu.reference;
        lu.ouvrages.forEach(function (o) { parCle[o.cle] = o; });
        plan = F.plan(lu);
        recherche = window.HPArretChoix.creer({ ouvrages: lu.ouvrages, permis: genresPermis, choisis: function () { return S.cles; }, choisir: choisirTrouve });
        if (plan) { choixPlan = window.HPArretPlan.creer({ plan: plan, recherche: recherche.element, milieu: F.milieu, rond: F.rond, choisis: function () { return S.cles; }, basculer: basculer, annoncer: placerBulle }); choixPlan.limiter(genresPermis()); } else { $('aoSansPlan').appendChild(recherche.element); }
        dessinerChoix();
        dessinerResultats();
        if (reference.etat === 'en_cours') { suivre(); }
    }).catch(function (erreur) { $('aoManque').textContent = ''; message('danger', erreur.message); });
}());
