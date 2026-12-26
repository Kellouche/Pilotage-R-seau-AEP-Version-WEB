/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Page « Incendie » : choix des poteaux sur le plan, vérification, puis résultats par thèmes. Le calcul se fait au
 *         serveur (web_core/web_routes_incendie.py) ; rien n'est enregistré dans le projet. Les poteaux choisis sont
 *         seulement retenus par le navigateur, pour ne pas les choisir à chaque visite.
 */
(function () {
    'use strict';

    var racine = document.getElementById('incendie');
    if (!racine) { return; }
    var A = window.HPArret, F = window.HPArretFigures, C = window.HPIncendiePlan, T = window.HPIncendieTextes, nb = A.nb, esc = A.esc;
    var $ = function (id) { return document.getElementById(id); }, adresse = '/incendie/' + encodeURIComponent(racine.dataset.projet), MEMOIRE = 'hp-incendie:' + racine.dataset.projet;
    var appeler = window.HPReference.appeler;
    // poteaux : choix de l'utilisateur ; r : vérification affichée ; vu : poteau dont on lit l'effet ou les heures ('' : débit disponible).
    var S = { poteaux: [], r: null, onglet: 'carte', vu: '', calcul: false, perime: false, plie: false };
    var bulle = $('inBulle'), reseau = null, plan = null, carte = null, recherche = null, retour = '';
    var normale = window.HPReference.creer({ zone: $('inReference'), projet: racine.dataset.projet, adresse: adresse, verbe: 'vérifier', change: function () { dessinerChoix(); } });

    function poteauVu() { return S.r && S.r.poteaux.find(function (x) { return x.id === S.vu; }); }
    function retenir() { try { window.localStorage.setItem(MEMOIRE, JSON.stringify(S.poteaux)); } catch (_) { /* navigation privée : rien n'est retenu */ } }
    function retrouver(connus) {
        try { return JSON.parse(window.localStorage.getItem(MEMOIRE) || '[]').filter(function (id) { return connus.has(id); }).slice(0, reseau.poteaux_max); } catch (_) { return []; }
    }

    /* ---- Choix ---- */
    function basculer(id) {
        var k = S.poteaux.indexOf(id);
        if (k >= 0) { S.poteaux.splice(k, 1); } else if (S.poteaux.length < reseau.poteaux_max) { S.poteaux.push(id); } else { message('info', 'Choisissez au plus ' + reseau.poteaux_max + ' poteaux à la fois.'); return; }
        retenir();
        change();
    }
    /* « Heure de plus forte consommation » vaut null ; une saisie illisible vaut NaN et bloque le bouton. */
    function demande() {
        return { poteaux: S.poteaux.slice(), debit: $('inDebit').valueAsNumber, duree: +$('inDuree').value, pression: $('inPression').valueAsNumber, debut: $('inDebut').value === '' ? null : +$('inDebut').value };
    }
    function horsBornes(champ) { var v = champ.valueAsNumber; return !(v >= +champ.min && v <= +champ.max); }
    function dessinerChoix() {
        $('inRetenus').innerHTML = S.poteaux.map(function (id) { return '<li><span>' + esc(id) + '</span><button type="button" class="btn btn-ghost btn-sm" data-retirer="' + esc(id) + '" aria-label="Retirer ' + esc(id) + '"><i class="fas fa-xmark" aria-hidden="true"></i></button></li>'; }).join('');
        $('inVider').hidden = S.poteaux.length < 2;
        $('inAide').textContent = S.poteaux.length ? S.poteaux.length + ' sur ' + (reseau ? reseau.poteaux_max : '') + ' au plus.' : plan ? 'Cliquez sur le plan ou cherchez un point par son nom. Le modèle ne dit pas où sont vos poteaux.' : 'Cherchez un point par son nom.';
        if (normale.lu) { normale.dessiner(); }
        var d = $('inDebit'), p = $('inPression'), manque = !reseau ? 'Lecture du réseau…' : !S.poteaux.length ? 'Choisissez au moins un poteau.' : horsBornes(d) ? 'Le débit va de ' + d.min + ' à ' + d.max + ' m³/h.' : horsBornes(p) ? 'La pression à garder va de ' + p.min + ' à ' + p.max + ' m.' : normale.lu.etat !== 'valable' ? 'Il manque une simulation normale valable.' : '';
        $('inManque').textContent = S.calcul ? '' : manque;
        $('inVerifier').disabled = !!manque || S.calcul;
        $('inVerifier').textContent = S.calcul ? 'Calcul EPANET en cours…' : S.r ? 'Refaire la vérification' : 'Vérifier les poteaux';
    }
    function message(classe, texte) {
        var ancien = $('inMessage');
        if (ancien) { ancien.remove(); }
        if (texte) { $('inResultats').insertAdjacentHTML('afterbegin', '<div class="alert alert-' + classe + ' ao-change" id="inMessage" role="' + (classe === 'danger' ? 'alert' : 'status') + '">' + esc(texte) + '</div>'); }
    }
    function change() {
        dessinerChoix();
        S.perime = !!S.r;
        dessinerCadre();
        if (!S.r || S.onglet === 'plan') { peindreChoix(); }
        signalerPerime();
    }
    function signalerPerime() {
        $('inResultats').classList.toggle('est-perime', S.perime);
        if (S.perime) { message('info', 'Vos choix ont changé. Refaites la vérification pour mettre les résultats à jour.'); }
    }
    /* Après un calcul, le formulaire se range et les résultats prennent toute la largeur ; il reste ouvert tant qu'ils sont dépassés. */
    function dessinerCadre() {
        var plie = !!S.r && S.plie && !S.perime, b = $('inModifier');
        $('inPage').classList.toggle('est-plie', plie);
        b.hidden = !S.r || S.perime;
        b.setAttribute('aria-expanded', String(!plie));
        b.textContent = plie ? 'Modifier les choix' : 'Ranger les choix';
        $('inRappel').textContent = S.r ? T.rappel(S.r) + ' de pression' : $('inRappel').dataset.accueil;
    }

    async function verifier() {
        if (S.calcul) { return; }
        var d = demande();
        S.calcul = true;
        dessinerChoix();
        $('inResultats').classList.add('est-perime');
        message('info', 'Calcul EPANET en cours…');
        try {
            S.r = T.lire(await appeler(adresse + '/verifier', d), d);
            S.r.voir = !!plan;   // sans plan, il n'y a pas de carte de l'effet à montrer
            S.calcul = S.perime = false;
            S.plie = true;
            S.vu = S.r.poteaux.length === 1 && !S.r.carte ? S.r.poteaux[0].id : '';
            S.onglet = plan ? 'carte' : 'poteaux';
            dessinerChoix();
            dessinerResultats();
            window.scrollTo(0, 0);
        } catch (erreur) {
            S.calcul = false;
            if (erreur.lu && erreur.lu.reference) { normale.lu = erreur.lu.reference; }
            dessinerChoix();
            if (!S.r) { $('inResultats').classList.remove('est-perime'); }
            message('danger', erreur.message);
        }
    }

    /* ---- Plans ---- */
    var pastille = function (classe, rayon, texte, n) { return '<li><svg width="18" height="18" viewBox="-9 -9 18 18" aria-hidden="true"><circle class="' + classe + '" r="' + rayon + '"/></svg><span>' + texte + (n === undefined ? '' : ' : <strong>' + nb(n) + '</strong>') + '</span></li>'; };
    function reperes(classe) {
        return '<li><svg width="20" height="20" viewBox="-12 -12 24 24" aria-hidden="true">' + C.poteau(classe, false) + '</svg>Poteau</li><li><svg width="16" height="16" viewBox="-8 -8 16 16" aria-hidden="true"><rect class="in-source" x="-5" y="-5" width="10" height="10"/></svg>' + (reseau.reserves ? 'Source ou réservoir' : 'Source') + '</li>';
    }
    function etatChoix() { return { lots: [{ classe: 'in-choisir', rayon: 2.6, points: reseau.jonctions }], poteaux: S.poteaux.map(function (id) { return { id: id }; }) }; }
    function etatDispo(r) {
        var lots = { peu: [], rien: [], moitie: [], oui: [], inconnu: [] }, n = {}, seuls = new Set(r.poteaux.map(function (x) { return x.id; }));
        (r.carte ? r.points : []).forEach(function (id, i) { var c = T.classe(r.carte[i], r.besoin); lots[c].push(id); });
        Object.keys(lots).forEach(function (c) { n[c] = lots[c].length; lots[c] = lots[c].filter(function (id) { return !seuls.has(id); }); });
        return {
            n: n, lots: r.carte ? [['inconnu', 'in-libre', 3], ['peu', 'in-peu', 3.4], ['rien', 'in-rien', 3.2], ['moitie', 'in-moitie', 4], ['oui', 'in-oui', 4.6]].map(function (x) { return { classe: x[1], rayon: x[2], points: lots[x[0]] }; }) : [{ classe: 'in-libre', rayon: 2.6, points: r.points }],
            poteaux: r.poteaux.map(function (x) { return { id: x.id, classe: x.classe }; })
        };
    }
    function legendeDispo(r, n) {
        var b = nb(r.besoin, r.besoin % 1 ? 1 : 0), m = nb(r.besoin / 2, r.besoin / 2 % 1 ? 1 : 0);
        var l = r.carte ? [['oui', 4.6, 'Donne ' + b + ' m³/h ou plus'], ['moitie', 4.2, 'De ' + m + ' à ' + b + ' m³/h'], ['peu', 3.8, 'Moins de ' + m + ' m³/h'], ['rien', 3.6, 'Ne donne rien à cette pression']].filter(function (x) { return x[0] !== 'rien' || n.rien; }).map(function (x) { return pastille('in-' + x[0], x[1] + 1, x[2], n[x[0]]); }).join('') : '';
        return '<ul class="ao-legende in-legende">' + l + reperes() + '</ul>' + (r.carte ? '' : '<p class="ao-aide">Ce réseau est trop grand pour mesurer tous ses points : seuls vos poteaux sont calculés.</p>');
    }
    var AVANT = ['ok', 'bas', 'sec'];
    function effetDe(x, i) { var e = x.effet[i]; return e === 1 ? 'prive' : e ? 'touche' : AVANT[S.r.etatSans[i]]; }
    function etatEffet(r, x) {
        var lots = { ok: [], bas: [], sec: [], touche: [], prive: [] };
        r.points.forEach(function (id, i) { if (id !== x.id) { lots[effetDe(x, i)].push(id); } });
        return {
            n: lots, lots: [['ok', 2.6], ['bas', 3.8], ['sec', 4.4], ['touche', 4.2], ['prive', 5]].map(function (c) { return { classe: 'ao-c-' + c[0], rayon: c[1], points: lots[c[0]] }; }),
            poteaux: r.poteaux.map(function (y) { return { id: y.id, vise: y === x, classe: y === x ? y.classe : '' }; })
        };
    }
    function legendeEffet(r, x, n) {
        var e = x.effets, neufs = e.nouveaux_bas, deja = e.deja_bas, s = A.seuil(r.seuil), dont = neufs && deja ? ', dont ' + nb(neufs) + ' bien desservi' + (neufs > 1 ? 's' : '') + ' avant' : '';
        return '<ul class="ao-legende in-legende">' + pastille('ao-c-touche', 5, 'Moins bien desservi à cause de l\'incendie' + dont, n.touche.length) + pastille('ao-c-prive', 5.6, 'Sans eau à cause de l\'incendie', n.prive.length)
            + pastille('ao-c-ok', 3.4, 'Bien desservi (' + s + ' ou plus)', n.ok.length) + pastille('ao-c-bas', 4.6, 'Déjà mal desservi, inchangé', n.bas.length) + (n.sec.length ? pastille('ao-c-sec', 5, 'Déjà sans eau', n.sec.length) : '') + reperes() + '</ul>';
    }
    function decrire(id) {
        var r = S.r, choix = !r || S.onglet === 'plan', pris = S.poteaux.indexOf(id) >= 0;
        if (choix) { return id + '\n' + (pris ? 'Poteau choisi. Cliquez pour le retirer' : 'Cliquez pour y placer un poteau'); }
        var x = r.poteaux.find(function (y) { return y.id === id; }), i = r.points.indexOf(id), v = poteauVu();
        if (v) {
            if (x === v) { return 'Incendie à ' + id + '\nDébit pris : ' + T.debit(Math.min(x.debit_mini, r.besoin)) + '\nPression au sol pendant l\'incendie : ' + T.metres(x.pression_mini); }
            return id + (x ? ' (poteau)' : '') + (i < 0 ? '\nPoint sans demande' : '\nPression au sol la plus basse sans incendie : ' + T.metres(r.pSans[i] / 10) + '\nPression au sol la plus basse avec l\'incendie : ' + T.metres(v.p[i] / 10)) + (x ? '\nCliquez pour voir l\'effet d\'un incendie ici' : '');
        }
        if (x) { return 'Poteau ' + id + '\nDébit disponible : ' + T.debit(x.valeur) + '\nPression au sol sans incendie : ' + T.metres(x.sans) + '\nCliquez pour voir l\'effet d\'un incendie ici'; }
        return id + (i < 0 ? '\nPoint sans demande, non mesuré' : (r.carte ? '\nDébit disponible : ' + T.debit(r.carte[i]) : '') + '\nPression au sol la plus basse sans incendie : ' + T.metres(r.pSans[i] / 10));
    }
    function cliquer(id) {
        if (!S.r || S.onglet === 'plan') { basculer(id); return; }
        if (S.r.poteaux.some(function (x) { return x.id === id; }) && id !== S.vu) { S.vu = id; dessinerResultats(); }
    }
    function peindreChoix() { if (carte) { carte.peindre(etatChoix(), 'Plan du réseau. La recherche permet le même choix au clavier.'); } }
    function trouve(o) { basculer(o.id); if (carte && (!S.r || S.onglet === 'plan')) { carte.situer(o.id); } }

    /* ---- Résultats ---- */
    function selecteur(tous) {
        return '<div class="in-voir"><label class="form-label" for="inVoir">' + (tous ? 'Montrer' : 'Poteau') + '</label><select class="form-select form-select-sm" id="inVoir">' + (tous ? '<option value="">Débit disponible</option>' : '')
            + S.r.parFaiblesse.map(function (x) { return '<option value="' + esc(x.id) + '"' + (x.id === S.vu ? ' selected' : '') + '>' + (tous ? 'Effet d\'un incendie à ' : '') + esc(x.id) + '</option>'; }).join('') + '</select></div>';
    }
    function scene(zone, tete, etat, titre, legende) {
        zone.innerHTML = '<div class="in-tete">' + tete + '</div>';
        zone.firstChild.appendChild(carte.zoom);
        zone.appendChild(carte.element);
        zone.insertAdjacentHTML('beforeend', legende);
        carte.peindre(etat, titre);
    }
    var THEMES = {
        plan: function (zone) {
            scene(zone, '<h2>Choisissez vos poteaux sur le plan</h2>', etatChoix(), 'Plan du réseau. La recherche permet le même choix au clavier.', '<ul class="ao-legende">' + pastille('in-choisir', 3.4, 'Point du réseau') + reperes() + '</ul><p class="ao-aide">Cliquez sur un point pour y placer un poteau, cliquez encore pour le retirer. Ctrl + molette pour zoomer, puis faites glisser le plan.</p>');
            zone.firstChild.insertBefore(recherche.element, carte.zoom);
        },
        carte: function (zone, r) {
            var x = poteauVu();
            if (x) { var e = etatEffet(r, x); scene(zone, selecteur(true), e, T.titreEffet(r, x), legendeEffet(r, x, e.n)); zone.insertAdjacentHTML('afterbegin', '<h3>' + T.titreEffet(r, x) + '</h3><p class="ao-note mt-0 mb-3">' + T.detailEffet(r, x) + '</p>'); return; }
            var d = etatDispo(r);
            scene(zone, selecteur(true), d, 'Débit disponible ' + T.periode(r), legendeDispo(r, d.n));
            zone.insertAdjacentHTML('beforeend', '<p class="ao-aide">Débit le plus faible ' + T.periode(r) + ', en gardant ' + A.seuil(r.reste) + ' au point, un seul incendie à la fois. Cliquez sur un poteau pour voir l\'effet d\'un incendie.</p>');
        },
        poteaux: function (zone, r) { zone.innerHTML = '<div class="ao-outils"><button type="button" class="btn btn-outline-secondary btn-sm" id="inCsv"><i class="fas fa-download me-2" aria-hidden="true"></i>Tableau CSV</button></div>' + T.tableau(r, true); },
        heures: function (zone, r) {
            var x = poteauVu() || r.parFaiblesse[0];
            S.vu = x.id;
            zone.innerHTML = '<div class="in-tete"><h3>' + T.quand(r, x) + '</h3>' + selecteur(false) + '</div>' + T.courbe(r, x, zone.clientWidth - 48);
        },
        rapport: function (zone, r) {
            var x = poteauVu(), figure = function (titre, etat, legende) { return '<h3>' + titre + '</h3><figure class="in-carte">' + C.figure(plan, etat, titre) + legende + '</figure>'; }, s = '';
            if (plan) {
                var d = etatDispo(r);
                s = figure('Débit disponible ' + T.periode(r), d, legendeDispo(r, d.n));
                if (x) { var e = etatEffet(r, x); s += figure(T.titreEffet(r, x), e, '<p class="mb-0 mt-2">' + T.detailEffet(r, x) + '</p>' + legendeEffet(r, x, e.n)); }
            }
            zone.innerHTML = '<div class="ao-outils"><button type="button" class="btn btn-primary" id="inImprimer"><i class="fas fa-print me-2" aria-hidden="true"></i>Imprimer ou enregistrer en PDF</button>' + (plan ? '<div><label class="form-label" for="inVoir">Ajouter</label><select class="form-select" id="inVoir"><option value="">Aucun effet détaillé</option>' + r.parFaiblesse.map(function (y) { return '<option value="' + esc(y.id) + '"' + (y.id === S.vu ? ' selected' : '') + '>L\'effet d\'un incendie à ' + esc(y.id) + '</option>'; }).join('') + '</select></div>' : '') + '</div>' + T.rapport(r, racine.dataset.nom, s);
        }
    };
    function dessinerResultats() {
        var zone = $('inResultats'), r = S.r;
        zone.classList.remove('est-perime');
        dessinerCadre();
        bulle.hidden = true;
        if (!r) {
            zone.innerHTML = carte ? '<div class="hp-panel ao-choisir"></div>' : '<div class="hp-panel ao-attente"><h2>Aucun poteau vérifié</h2><p>Choisissez vos poteaux et le débit, puis lancez la vérification.</p></div>';
            if (carte) { THEMES.plan(zone.firstChild); }
            return;
        }
        var v = T.verdict(r), onglets = [['poteaux', 'Poteaux (' + r.poteaux.length + ')'], ['heures', 'Selon l\'heure'], ['rapport', 'Rapport']];
        if (carte) { onglets.unshift(['plan', 'Choix des poteaux'], ['carte', 'Carte']); }
        zone.innerHTML = '<div class="hp-panel ao-verdict"><h2>' + v.titre + '</h2><p>' + v.suite + '</p></div>' + T.reserves(r)
            + '<ul class="nav nav-tabs ao-onglets" role="tablist">' + onglets.map(function (o) { return '<li class="nav-item" role="presentation"><button type="button" class="nav-link' + (o[0] === S.onglet ? ' active' : '') + '" role="tab" aria-selected="' + (o[0] === S.onglet) + '" data-onglet="' + o[0] + '">' + o[1] + '</button></li>'; }).join('')
            + '</ul><div class="hp-panel ao-theme' + (S.onglet === 'plan' ? ' ao-theme--plan' : '') + '" role="tabpanel"></div>';
        THEMES[S.onglet](zone.lastChild, r);
        signalerPerime();
    }

    /* ---- Événements ---- */
    $('inForm').addEventListener('submit', function (e) { e.preventDefault(); if (!$('inVerifier').disabled) { verifier(); } });
    ['inDebit', 'inPression', 'inDuree', 'inDebut'].forEach(function (id) { $(id).addEventListener('change', change); });
    ['inDebit', 'inPression'].forEach(function (id) { $(id).addEventListener('input', dessinerChoix); });
    racine.addEventListener('click', function (e) {
        var c = function (s) { return e.target.closest(s); }, x = c('[data-retirer]');
        if (x) { basculer(x.dataset.retirer); }
        if (c('#inVider')) { S.poteaux = []; retenir(); change(); }
        if (c('#inModifier')) {
            S.plie = !S.plie;
            if (!S.plie && carte) { retour = S.onglet; S.onglet = 'plan'; } else if (S.plie && S.onglet === 'plan' && retour) { S.onglet = retour; }
            dessinerResultats();
        }
        if ((x = c('[data-onglet]'))) { S.onglet = x.dataset.onglet; dessinerResultats(); racine.querySelector('[data-onglet="' + S.onglet + '"]').focus(); }
        if ((x = c('[data-effet]'))) { S.vu = x.dataset.effet; S.onglet = 'carte'; dessinerResultats(); }
        if (c('#inImprimer')) { window.print(); }
        if (c('#inCsv')) {
            var lien = document.createElement('a');
            lien.href = URL.createObjectURL(new Blob(['\ufeff' + T.csv(S.r)], { type: 'text/csv' }));
            lien.download = 'incendie_poteaux_' + racine.dataset.projet + '.csv';
            lien.click();
            window.setTimeout(function () { URL.revokeObjectURL(lien.href); }, 1000);
        }
    });
    racine.addEventListener('change', function (e) { if (e.target.id === 'inVoir') { S.vu = e.target.value; dessinerResultats(); $('inVoir').focus(); } });
    function placerBulle(texte, x, y) {
        bulle.hidden = !texte;
        if (!texte) { return; }
        bulle.textContent = texte;
        var b = bulle.getBoundingClientRect();
        bulle.style.left = Math.max(8, Math.min(x + 14, window.innerWidth - b.width - 8)) + 'px';
        bulle.style.top = (y + 18 + b.height > window.innerHeight ? y - b.height - 12 : y + 18) + 'px';
    }
    racine.addEventListener('pointermove', function (e) {
        if (e.target.closest('.in-scene')) { return; }   // le plan gère sa propre bulle
        var cible = e.target.closest('[data-bulle]');
        placerBulle(cible ? cible.dataset.bulle : '', e.clientX, e.clientY);
    });
    racine.addEventListener('pointerleave', function () { bulle.hidden = true; });

    /* ---- Ouverture ---- */
    dessinerChoix();
    appeler(adresse + '/reseau').then(function (lu) {
        reseau = lu;
        normale.lu = lu.reference;
        S.poteaux = retrouver(new Set(lu.jonctions));
        plan = F.plan(lu);
        recherche = window.HPArretChoix.creer({
            ouvrages: lu.jonctions.map(function (id) { return { cle: id, id: id, genre: 'point' }; }), permis: function () { return null; }, choisis: function () { return S.poteaux; }, choisir: trouve,
            textes: { invite: 'Rechercher un point', nom: 'Rechercher un point où placer un poteau', liste: 'Points trouvés', rien: 'Aucun point de ce nom' }
        });
        if (plan) { carte = C.creer({ plan: plan, cibles: lu.jonctions, cliquer: cliquer, decrire: decrire, annoncer: placerBulle }); } else { $('inSansPlan').appendChild(recherche.element); }
        dessinerChoix();
        dessinerResultats();
        if (normale.lu.etat === 'en_cours') { normale.suivre(); }
    }).catch(function (erreur) { $('inManque').textContent = ''; message('danger', erreur.message); });
}());
