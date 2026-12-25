/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-22
 * Date de modification : 2026-12-25
 * Objet : Écran « Données terrain » : saisie des relevés sur le plan (nœud : pression ; conduite :
 *         débit ; source : débit entrant), gros consommateurs, calage de la demande, profil horaire,
 *         import de fichier et comparaison avec EPANET. Règles et calculs côté serveur
 *         (/donnees_terrain/<projet>, ADR 0010) : aucune valeur n'est proposée ni complétée ici.
 */
(function () {
    'use strict';

    var volet = document.getElementById('voletDonnees');
    var poste = document.querySelector('.hp-poste');
    if (!volet || !poste || poste.dataset.vue === 'resultats' || !window.HPCarte || !window.HPTerrainGraphes) { return; }

    var $ = function (id) { return document.getElementById(id); };
    var url = '/donnees_terrain/' + encodeURIComponent(poste.dataset.projet);
    var NATURES = {
        pression: { nom: 'Nœud', grandeur: 'pression', unite: 'm', balise: 'circle' },
        debit: { nom: 'Conduite', grandeur: 'débit', unite: 'l/s', balise: 'line' },
        debit_entrant: { nom: 'Source', grandeur: 'débit entrant', unite: 'l/s', balise: 'rect' }
    };
    /* Courbe de modulation AEP indicative : 24 facteurs de moyenne 1,0 (support de formation
       « Dimensionnement d'un réseau d'AEP à l'aide d'EPANET »), à remplacer par des mesures. */
    var RESIDENTIEL = [0.366, 0.322, 0.293, 0.293, 0.366, 0.659, 1.170, 1.756, 1.243, 0.877, 0.805, 0.805,
        1.097, 1.170, 0.877, 0.805, 0.951, 1.390, 2.000, 2.000, 1.902, 1.390, 0.877, 0.586];

    var reseau = null, brut = null, dessine = false, outils = null;
    var elements = {};      // { 'pression:BD1339': { id, grandeur } }
    var releves = {};       // { clé: [{ date_heure: 'AAAA-MM-JJTHH:MM', valeur: 'texte' }] }
    var consommateurs = {}; // { nœud: { debit_ls: 'texte', repartition } }
    var profil = { origine: 'modele', valeurs: [] }, profilModele = { id: null, motifs: 0, valeurs: [] };
    var attendus = [];      // clés des éléments à relever (« Retour terrain » d'une action)
    var active = null, modifie = false, charge = false, comparaison = null, erreurs = [];

    var fr = function (v, n) { return window.HPCarte.fr(v, n); };
    var nombre = function (t) { var s = String(t).trim().replace(',', '.'); return s === '' ? NaN : Number(s); };
    var texteNombre = function (v) { return String(v).replace('.', ','); };
    var cle = function (grandeur, id) { return grandeur + ':' + id; };
    var remplis = function (k) { return (releves[k] || []).filter(function (l) { return String(l.valeur).trim() !== ''; }); };
    var pluriel = function (n, mot) { return n + ' ' + mot + (n > 1 ? 's' : ''); };

    function etat(texte, type) {
        $('terrainEtat').textContent = texte;
        $('terrainEtat').dataset.etat = type || '';
    }
    function resumer() {
        var n = Object.keys(releves).filter(function (k) { return remplis(k).length; }).length;
        $('resumeDonnees').textContent = modifie ? 'Modifications non enregistrées' : (n ? pluriel(n, 'élément') + (n > 1 ? ' mesurés' : ' mesuré') : 'Aucun relevé');
    }
    function changer() {
        modifie = true;
        erreurs = [];
        etat('Modifications non enregistrées', 'modifie');
        resumer();
        demanderApercu();
    }

    // ---------- Échanges avec le serveur ----------
    async function appeler(chemin, options) {
        var reponse = await fetch(url + chemin, options);
        var corps = await reponse.json().catch(function () { return {}; });
        if (!reponse.ok || !corps.success) {
            var e = new Error(corps.error || 'Le serveur ne répond pas. Réessayez.');
            e.erreurs = corps.erreurs || [];
            throw e;
        }
        return corps;
    }
    var json = function (corps) { return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) }; };

    function corpsSaisi(numeriques) {
        var mesures = [];
        Object.keys(releves).forEach(function (k) {
            remplis(k).forEach(function (l) {
                if (numeriques && !isFinite(nombre(l.valeur))) { return; }
                mesures.push({ element: elements[k].id, grandeur: elements[k].grandeur, date_heure: l.date_heure, valeur: l.valeur });
            });
        });
        return {
            mesures: mesures,
            consommateurs: Object.keys(consommateurs).map(function (n) { return Object.assign({ noeud: n }, consommateurs[n]); }),
            profil: profil.origine === 'modele' ? [] : profil.valeurs,
            caler: $('terrainCaler').checked
        };
    }

    /* Saisies non numériques, signalées dans la case sans interroger le serveur. */
    function erreursLocales() {
        var liste = [];
        Object.keys(releves).forEach(function (k) {
            remplis(k).forEach(function (l) {
                if (!isFinite(nombre(l.valeur))) {
                    liste.push({ element: elements[k].id, grandeur: elements[k].grandeur, date_heure: l.date_heure, message: elements[k].id + ' : valeur numérique attendue.' });
                }
            });
        });
        return liste;
    }

    function ajouterMesures(mesures) {
        mesures.forEach(function (m) {
            var k = cle(m.grandeur, m.element), quand = m.date_heure.replace(' ', 'T').slice(0, 16);
            if (!elements[k]) { return; }
            var lignes = releves[k] = releves[k] || [];
            var ligne = lignes.find(function (l) { return l.date_heure === quand; });
            if (!ligne) { ligne = { date_heure: quand }; lignes.push(ligne); }
            ligne.valeur = texteNombre(m.valeur);
            lignes.sort(function (a, b) { return a.date_heure < b.date_heure ? -1 : 1; });
        });
    }

    /* Éléments transmis par la page de résultats : #donnees=J-592,J-600. */
    function demandes() {
        var m = /^#donnees=(.+)$/.exec(window.location.hash);
        try { return m ? m[1].split(',').map(decodeURIComponent) : []; } catch (e) { return []; }
    }
    function cleDe(id) {
        return ['pression', 'debit_entrant', 'debit'].map(function (g) { return cle(g, id); }).find(function (c) { return elements[c]; });
    }

    async function charger() {
        try {
            var d = await appeler('');
            releves = {}; consommateurs = {};
            ajouterMesures(d.mesures);
            d.consommateurs.forEach(function (c) { consommateurs[c.noeud] = { debit_ls: texteNombre(c.debit_ls), repartition: c.repartition }; });
            $('terrainCaler').checked = d.caler;
            profilModele = d.profil_modele;
            profil = d.profil.length ? { origine: 'saisi', valeurs: d.profil } : { origine: 'modele', valeurs: profilModele.valeurs };
            $('terrainIgnorees').hidden = !d.ignorees.length;
            $('terrainIgnorees').textContent = pluriel(d.ignorees.length, 'ancienne ligne') .replace('ancienne lignes', 'anciennes lignes')
                + ' sans rapport avec l\'élément (débit entrant saisi à un nœud, par exemple) : le calcul les ignore et le prochain enregistrement les retire.';
            charge = true;
            etat('', '');
            attendus = demandes().map(cleDe).filter(Boolean);
            rendre();
            if (attendus.length) { ouvrir(attendus[0], true); } else { demanderApercu(); }
        } catch (e) {
            etat(e.message, 'erreur');
        }
    }

    var minuterie = null, requete = null;
    function demanderApercu() {
        window.clearTimeout(minuterie);
        if (!volet.classList.contains('show')) { return; }
        minuterie = window.setTimeout(apercevoir, 900);
    }
    async function apercevoir() {
        if (requete) { requete.abort(); requete = null; }
        var corps = corpsSaisi(true);
        if (active) { corps.repere = { element: elements[active].id, grandeur: elements[active].grandeur }; }
        if (!corps.mesures.length && !active) { comparaison = null; rendreComparaison(); return; }
        var controle = requete = new AbortController();
        rendreComparaison();
        try {
            comparaison = await appeler('/apercu', Object.assign(json(corps), { signal: controle.signal }));
            requete = null;
        } catch (e) {
            if (e.name === 'AbortError') { return; }
            requete = null;
            comparaison = null;
            erreurs = e.erreurs || [];
            etat(e.message, 'erreur');
            montrerErreurs();
        }
        rendreComparaison();
    }

    async function enregistrer() {
        var boutons = [$('terrainEnregistrer'), $('terrainLancer')];
        boutons.forEach(function (b) { b.disabled = true; });
        try {
            var locales = erreursLocales();
            if (locales.length) { throw Object.assign(new Error(locales[0].message), { erreurs: locales }); }
            var recu = await appeler('', json(corpsSaisi()));
            modifie = false;
            erreurs = [];
            $('terrainIgnorees').hidden = true;
            etat('Données enregistrées.', 'ok');
            resumer();
            montrerErreurs();
            if (recu.calage_refuse) {
                $('terrainCaler').checked = false;
                etat('Relevés enregistrés, calage non appliqué : voir « Calage de la demande ».', 'erreur');
                demanderApercu();
                return false;   // l'utilisateur corrige, ou lance le calcul sans calage
            }
            return true;
        } catch (e) {
            erreurs = e.erreurs || [];
            etat(e.message, 'erreur');
            var premiere = erreurs.find(function (x) { return elements[cle(x.grandeur || 'pression', x.element)]; });
            if (premiere) { ouvrir(cle(premiere.grandeur || 'pression', premiere.element)); }
            return false;
        } finally {
            boutons.forEach(function (b) { b.disabled = false; });
        }
    }

    // ---------- Plan ----------
    function centre(e) {
        var a = function (n) { return +e.getAttribute(n); };
        if (e.tagName === 'line') { return [(a('x1') + a('x2')) / 2, (a('y1') + a('y2')) / 2]; }
        if (e.tagName === 'rect') { return [a('x') + a('width') / 2, a('y') + a('height') / 2]; }
        return [a('cx'), a('cy')];
    }
    function reperer() {
        var svg = $('planTerrain');
        svg.querySelectorAll('.hp-terrain-marque').forEach(function (c) { c.remove(); });
        var cles = Object.keys(releves).filter(function (k) { return remplis(k).length; });
        Object.keys(consommateurs).forEach(function (n) { if (cles.indexOf(cle('pression', n)) < 0) { cles.push(cle('pression', n)); } });
        if (active && cles.indexOf(active) < 0) { cles.push(active); }
        cles.forEach(function (k) {
            var x = elements[k], e = x && svg.querySelector(NATURES[x.grandeur].balise + '[data-id="' + CSS.escape(x.id) + '"]');
            if (!e) { return; }
            var c = document.createElementNS('http://www.w3.org/2000/svg', 'circle'), p = centre(e);
            c.setAttribute('class', 'hp-terrain-marque' + (k === active ? ' hp-terrain-marque--active' : ''));
            c.setAttribute('cx', p[0]); c.setAttribute('cy', p[1]);
            c.setAttribute('r', k === active ? 16 : 11); c.setAttribute('stroke-width', k === active ? 3 : 2.5);
            svg.appendChild(c);
        });
        if (outils) { outils.rafraichir(); }
    }
    function dessiner() {
        if (dessine || !reseau || !volet.classList.contains('show')) { return; }
        var svg = $('planTerrain');
        window.HPCarte.dessiner(svg, window.HPCarte.preparer(reseau, null), { mode: 'neutre', rayon: 4, epaisseur: 2.2 });
        outils = window.HPPlanOutils ? window.HPPlanOutils.equiper($('terrainScene'), svg, brut, '') : null;
        dessine = true;
        reperer();
    }
    /* Élément sous le pointeur, sinon le plus proche à moins de 16 px (nœuds et sources d'abord). */
    function viser(x, y) {
        var direct = document.elementFromPoint(x, y);
        if (direct && direct.dataset.id && direct.closest('#planTerrain') && direct.tagName !== 'line') { return direct; }
        var meilleur = null, distance = 16;
        $('planTerrain').querySelectorAll('circle[data-id], rect[data-id]').forEach(function (e) {
            var r = e.getBoundingClientRect(), d = Math.hypot(r.left + r.width / 2 - x, r.top + r.height / 2 - y);
            if (d < distance) { distance = d; meilleur = e; }
        });
        if (direct && direct.tagName === 'line' && direct.dataset.id && distance > 7) { return direct; }
        if (meilleur) { return meilleur; }
        for (var i = 0; i < 16; i++) {
            var v = document.elementFromPoint(x + 7 * Math.cos(i * Math.PI / 8), y + 7 * Math.sin(i * Math.PI / 8));
            if (v && v.tagName === 'line' && v.dataset.id) { return v; }
        }
        return null;
    }
    var appui = null;
    $('planTerrain').addEventListener('pointerdown', function (ev) { appui = [ev.clientX, ev.clientY]; });
    $('planTerrain').addEventListener('click', function (ev) {
        if (appui && Math.hypot(ev.clientX - appui[0], ev.clientY - appui[1]) > 5) { return; }   // déplacement du plan
        var e = viser(ev.clientX, ev.clientY);
        if (!e) { return; }
        var grandeur = { circle: 'pression', rect: 'debit_entrant', line: 'debit' }[e.tagName];
        ouvrir(cle(grandeur, e.dataset.id), true);
    });

    // ---------- Fiche de saisie ----------
    function maintenant() {
        var d = new Date();
        return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 11) + '00:00';
    }
    /* Mêmes heures que l'autre source déjà relevée (exigé par le calage), sinon que le dernier élément saisi. */
    function lignesVides(k) {
        var source = elements[k].grandeur === 'debit_entrant' && Object.keys(releves).find(function (a) {
            return a !== k && elements[a].grandeur === 'debit_entrant' && remplis(a).length;
        });
        var modele = source ? remplis(source) : (active && remplis(active).length ? remplis(active) : null);
        return (modele || [{ date_heure: maintenant() }]).map(function (l) { return { date_heure: l.date_heure, valeur: '' }; });
    }
    function ouvrir(k, saisir) {
        if (!elements[k]) { return; }
        if (!releves[k] || !releves[k].length) { releves[k] = lignesVides(k); }
        active = k;
        rendreFiche();
        demanderApercu();
        rendreListe();
        reperer();
        var champ = saisir && $('ficheLignes').querySelector('[data-champ="valeur"]');
        if (champ) { champ.focus({ preventScroll: window.innerWidth >= 992 }); champ.select(); } else { $('ficheTitre').focus(); }
    }
    function fermer() {
        active = null;
        $('ficheTerrain').hidden = true;
        rendreListe();
        reperer();
    }

    function rendreFiche() {
        var x = active && elements[active];
        $('ficheTerrain').hidden = !x;
        if (!x) { return; }
        var n = NATURES[x.grandeur];
        $('ficheTitre').textContent = x.id;
        $('ficheNature').textContent = n.nom + ', ' + n.grandeur + ' en ' + n.unite;
        var corps = $('ficheLignes');
        corps.textContent = '';
        releves[active].forEach(function (l, i) {
            var tr = document.createElement('tr');
            tr.dataset.rang = i;
            tr.innerHTML = '<td><input type="datetime-local" class="form-control form-control-sm" data-champ="date_heure"></td>'
                + '<td><input type="text" inputmode="decimal" class="form-control form-control-sm" data-champ="valeur"></td>'
                + '<td data-role="calcule">—</td>'
                + '<td><button type="button" class="hp-terrain__oter" aria-label="Supprimer cette mesure"><i class="fas fa-xmark" aria-hidden="true"></i></button></td>';
            var champs = tr.querySelectorAll('input');
            champs[0].value = l.date_heure; champs[0].setAttribute('aria-label', 'Date et heure, mesure ' + (i + 1));
            champs[1].value = l.valeur; champs[1].setAttribute('aria-label', 'Valeur mesurée ' + (i + 1) + ', en ' + n.unite);
            corps.appendChild(tr);
        });
        $('ficheConso').hidden = x.grandeur !== 'pression';
        var c = consommateurs[x.id];
        $('consoActif').checked = !!c;
        $('consoChamps').hidden = !c;
        $('consoDebit').value = c ? c.debit_ls : '';
        $('consoRepartition').value = c ? c.repartition : 'constante';
        montrerErreurs();
        rendreComparaison();
    }

    function montrerErreurs() {
        var corps = $('ficheLignes'), x = active && elements[active];
        corps.querySelectorAll('.hp-terrain__erreur').forEach(function (e) { e.remove(); });
        corps.querySelectorAll('.is-invalid').forEach(function (e) { e.classList.remove('is-invalid'); });
        $('consoDebit').classList.remove('is-invalid');
        if (!x) { return; }
        erreurs.forEach(function (e) {
            if (e.element !== x.id) { return; }
            if (e.champ === 'consommateur') { $('consoDebit').classList.add('is-invalid'); return; }
            if (e.grandeur && e.grandeur !== x.grandeur) { return; }
            releves[active].forEach(function (l, i) {
                if (l.date_heure !== e.date_heure || corps.querySelector('[data-rang="' + i + '"] + .hp-terrain__erreur')) { return; }
                var ligne = corps.querySelector('[data-rang="' + i + '"]');
                ligne.querySelectorAll('input').forEach(function (c) { c.classList.add('is-invalid'); });
                var tr = document.createElement('tr'), td = document.createElement('td');
                tr.className = 'hp-terrain__erreur';
                td.colSpan = 4;
                td.textContent = e.message;
                tr.appendChild(td);
                ligne.insertAdjacentElement('afterend', tr);
            });
        });
    }

    $('ficheLignes').addEventListener('input', function (ev) {
        var tr = ev.target.closest('tr'), champ = ev.target.dataset.champ;
        if (!champ) { return; }
        releves[active][+tr.dataset.rang][champ] = ev.target.value;
        tr.querySelector('[data-role="calcule"]').textContent = '…';
        changer();
        montrerErreurs();
        rendreListe();
    });
    $('ficheLignes').addEventListener('click', function (ev) {
        var bouton = ev.target.closest('button');
        if (!bouton) { return; }
        releves[active].splice(+bouton.closest('tr').dataset.rang, 1);
        changer();
        if (!releves[active].length) { delete releves[active]; fermer(); return; }
        rendreFiche(); rendreListe(); reperer();
    });
    $('ficheLignes').addEventListener('keydown', function (ev) {
        if (ev.key !== 'Enter' || ev.target.dataset.champ !== 'valeur') { return; }
        ev.preventDefault();
        var suivant = $('ficheLignes').querySelector('[data-rang="' + (+ev.target.closest('tr').dataset.rang + 1) + '"] [data-champ="valeur"]');
        if (suivant) { suivant.focus(); suivant.select(); } else { $('ficheAjouter').click(); }
    });
    $('ficheAjouter').addEventListener('click', function () {
        var derniere = releves[active][releves[active].length - 1];
        var d = new Date((derniere.date_heure || maintenant()) + 'Z');
        d.setUTCHours(d.getUTCHours() + 1);
        releves[active].push({ date_heure: d.toISOString().slice(0, 16), valeur: '' });
        rendreFiche();
        $('ficheLignes').querySelector('tr:last-child [data-champ="valeur"]').focus();
    });
    $('ficheFermer').addEventListener('click', fermer);
    $('ficheConso').addEventListener('input', function () {
        var noeud = elements[active].id;
        $('consoChamps').hidden = !$('consoActif').checked;
        if ($('consoActif').checked) {
            consommateurs[noeud] = { debit_ls: $('consoDebit').value, repartition: $('consoRepartition').value };
        } else {
            delete consommateurs[noeud];
        }
        changer(); montrerErreurs(); rendreListe(); reperer();
    });

    // ---------- Colonne de synthèse ----------
    function rendreListe() {
        var liste = $('terrainListe');
        var cles = Object.keys(releves).filter(function (k) { return remplis(k).length; });
        Object.keys(consommateurs).forEach(function (n) { if (cles.indexOf(cle('pression', n)) < 0) { cles.push(cle('pression', n)); } });
        var mesures = cles.length;
        attendus.forEach(function (k) { if (cles.indexOf(k) < 0) { cles.push(k); } });
        cles.sort(function (a, b) { return elements[a].id.localeCompare(elements[b].id, 'fr', { numeric: true }); });
        liste.textContent = '';
        cles.forEach(function (k) {
            var x = elements[k], n = NATURES[x.grandeur], c = x.grandeur === 'pression' && consommateurs[x.id];
            var v = remplis(k).map(function (l) { return nombre(l.valeur); }).filter(isFinite);
            var li = document.createElement('li'), b = document.createElement('button'), nom = document.createElement('b'), detail = document.createElement('span');
            var textes = [];
            if (v.length) {
                var bas = Math.min.apply(null, v), haut = Math.max.apply(null, v);
                textes.push(pluriel(v.length, 'relevé') + ', ' + (bas === haut ? fr(bas, 1) : fr(bas, 1) + ' à ' + fr(haut, 1)) + ' ' + n.unite);
            }
            if (c) { textes.push('gros consommateur'); }
            if (!textes.length) { textes.push('à relever'); }
            b.type = 'button';
            nom.textContent = x.id;
            detail.textContent = textes.join(' · ');
            b.append(nom, detail);
            if (k === active) { b.setAttribute('aria-current', 'true'); }
            b.addEventListener('click', function () { ouvrir(k); });
            li.appendChild(b);
            liste.appendChild(li);
        });
        $('terrainVide').hidden = mesures > 0;
    }

    /* Ordre de grandeur : ce qu'EPANET calcule pour l'élément ouvert. Jamais recopié dans la saisie. */
    function rendreRepere(x, c) {
        var s = c && c.series[active], u = NATURES[x.grandeur].unite, debit = x.grandeur !== 'pression';
        $('ficheSensDebit').hidden = x.grandeur !== 'debit_entrant';
        $('ficheRepere').hidden = !s && !requete;
        if (!s) { $('ficheRepere').textContent = 'Ordre de grandeur : calcul EPANET en cours…'; return; }
        var v = debit && x.grandeur === 'debit' ? s.map(Math.abs) : s;
        var bas = Math.min.apply(null, v), haut = Math.max.apply(null, v);
        var plage = function (f, n) { return fr(bas * f, n) + ' à ' + fr(haut * f, n); };
        $('ficheRepere').textContent = 'Ordre de grandeur calculé par EPANET sur la journée : ' + plage(1, 1) + ' ' + u
            + (debit ? ' (' + plage(3.6, 0) + ' m³/h)' : ' (' + plage(0.0980665, 1) + ' bar)')
            + '. Saisissez la valeur lue ' + (debit ? 'au débitmètre' : 'au manomètre') + ', en ' + u + ', même si elle diffère.';
    }

    function rendreComparaison() {
        var c = comparaison, cal = c && c.calage;
        $('terrainConcordance').hidden = !c || !Object.keys(c.groupes).length;
        var zone = $('terrainVerdicts');
        zone.textContent = '';
        Object.keys(c ? c.groupes : {}).forEach(function (g) {
            var s = c.groupes[g], p = document.createElement('p'), titre = document.createElement('strong');
            p.className = 'hp-terrain__verdict';
            titre.dataset.etat = s.conforme ? 'ok' : 'warn';
            titre.textContent = (g === 'pression' ? 'Pressions' : 'Débits') + (s.conforme ? ' : dans les tolérances' : ' : hors tolérances');
            p.appendChild(titre);
            var ligne = function (t) { var e = document.createElement('span'); e.textContent = t; p.appendChild(e); };
            ligne(pluriel(s.n, 'relevé') + ', écart moyen ' + fr(s.erreur_absolue, 1) + (g === 'pression' ? ' m' : ' l/s'));
            s.paliers.forEach(function (x) {
                ligne((g === 'pression' ? 'à ± ' + fr(x.tolerance) + ' m : ' : 'à ± ' + fr(x.tolerance * 100) + ' % : ') + fr(x.part * 100) + ' % des relevés (' + fr(x.part_requise * 100) + ' % attendus)');
            });
            zone.appendChild(p);
        });
        var texte = 'Relevez le débit de chaque source, aux mêmes heures.';
        if (cal && cal.possible) {
            texte = 'Coefficient ' + fr(cal.coefficient, 2) + (cal.applique ? ', appliqué à la demande hors gros consommateurs.' : ' si vous activez le calage. Sans lui, le calcul garde la demande du modèle.');
        } else if (cal && corpsSaisi().mesures.some(function (m) { return m.grandeur === 'debit_entrant'; }) || cal && $('terrainCaler').checked) {
            texte = cal.raison;
        }
        $('terrainCalageEtat').textContent = texte;

        var x = active && elements[active];
        if (!x || $('ficheTerrain').hidden) { return; }
        rendreRepere(x, c);
        var points = [], decimales = x.grandeur === 'pression' ? 1 : 2;
        releves[active].forEach(function (l, i) {
            var r = c && c.lignes.find(function (m) { return m.element === x.id && m.grandeur === x.grandeur && m.date_heure.slice(0, 16).replace(' ', 'T') === l.date_heure; });
            $('ficheLignes').querySelector('[data-rang="' + i + '"] [data-role="calcule"]').textContent = r && r.calcule !== null ? fr(r.calcule, decimales) : '—';
            if (r) { points.push({ h: +l.date_heure.slice(11, 13) + l.date_heure.slice(14, 16) / 60, v: r.valeur }); }
        });
        window.HPTerrainGraphes.courbe($('ficheCourbe'), points, c ? c.heures : [], c && c.series[active] || [], NATURES[x.grandeur].unite);
        var alerte = c && x.grandeur === 'pression' && c.alertes.find(function (a) { return a.element === x.id; });
        $('ficheAlerte').hidden = !alerte;
        $('ficheAlerte').textContent = alerte ? 'Ce nœud ne peut pas dépasser ' + fr(alerte.maximum, 1) + ' m avec les sources du modèle. Vérifiez le relevé, l\'altitude du nœud ou la charge des sources.' : '';
    }

    // ---------- Profil horaire ----------
    var graphe = window.HPTerrainGraphes.profil($('terrainBarres'), function (valeurs) {
        profil = { origine: 'saisi', valeurs: valeurs };
        $('terrainProfil').value = 'saisi';
        $('terrainBarres').dataset.origine = 'saisi';
        changer();
    }, function (texte) { $('terrainProfilEtat').textContent = texte; });
    function rendreProfil() {
        $('terrainProfil').value = profil.origine;
        graphe.montrer(profil.valeurs, profil.origine);
        $('terrainProfilEtat').textContent = profil.origine === 'modele'
            ? (profilModele.id ? 'Pattern ' + profilModele.id + ' du modèle. Glissez une barre pour le modifier.' : profilModele.motifs > 1 ? 'Moyenne des ' + profilModele.motifs + ' profils du modèle. Glissez une barre pour imposer ce profil à tous les nœuds.' : 'Le modèle n\'a pas de profil : demande constante.')
            : 'Ce profil remplace ceux du modèle sur tout le réseau.';
    }
    $('terrainBarres').addEventListener('pointerleave', rendreProfil);
    $('terrainProfil').addEventListener('change', function () {
        var o = this.value;
        profil = { origine: o, valeurs: o === 'modele' ? profilModele.valeurs : (o === 'residentiel' ? RESIDENTIEL : profil.valeurs) };
        rendreProfil();
        changer();
    });

    function rendre() { rendreListe(); rendreProfil(); rendreFiche(); reperer(); resumer(); marquerAtelier(); }

    /* Plan de l'atelier : anneau autour des nœuds mesurés. */
    function marquerAtelier() {
        if (!$('planReseau')) { return; }
        window.HPCarte.marquer($('planReseau'), Object.keys(releves).filter(function (k) { return remplis(k).length; }).map(function (k) { return elements[k].id; }));
    }

    // ---------- Import, recherche, enregistrement ----------
    $('terrainFichier').addEventListener('change', async function () {
        var fichier = this.files[0];
        if (!fichier) { return; }
        var corps = new FormData();
        corps.append('fichier', fichier);
        this.value = '';
        etat('Lecture de ' + fichier.name + '…');
        try {
            var d = await appeler('/importer', { method: 'POST', body: corps });
            ajouterMesures(d.mesures);
            if (d.mesures.length) { changer(); rendre(); }
            var texte = pluriel(d.mesures.length, 'relevé') + (d.mesures.length > 1 ? ' importés' : ' importé') + ', à enregistrer.';
            if (d.erreurs.length) {
                texte = (d.mesures.length ? texte + ' ' : '') + pluriel(d.erreurs.length, 'ligne') + (d.erreurs.length > 1 ? ' refusées' : ' refusée')
                    + ' ; ligne ' + d.erreurs[0].ligne + ' : ' + d.erreurs[0].message;
            }
            etat(texte, d.erreurs.length ? 'erreur' : 'modifie');
        } catch (e) { etat(e.message, 'erreur'); }
    });
    $('terrainRecherche').addEventListener('submit', function (ev) {
        ev.preventDefault();
        var id = $('terrainElement').value.trim();
        var k = cleDe(id);
        if (k) { ouvrir(k, true); $('terrainElement').value = ''; } else { etat('« ' + id + ' » n\'existe pas dans le modèle.', 'erreur'); }
    });
    $('terrainCaler').addEventListener('change', changer);
    $('terrainEnregistrer').addEventListener('click', enregistrer);
    $('terrainLancer').addEventListener('click', async function () {
        if (!(await enregistrer())) { return; }
        window.clearTimeout(minuterie);
        if (requete) { requete.abort(); }
        bootstrap.Offcanvas.getOrCreateInstance(volet).hide();
        window.launchSimulation();
    });
    window.addEventListener('beforeunload', function (ev) { if (modifie) { ev.preventDefault(); } });
    volet.addEventListener('shown.bs.offcanvas', function () { dessiner(); demanderApercu(); });
    // Liens « Revoir mes relevés » et « Retour terrain » de la page de résultats.
    if (/^#donnees(=|$)/.test(window.location.hash)) { bootstrap.Offcanvas.getOrCreateInstance(volet).show(); }
    document.addEventListener('hp:plan', function () { if (charge) { marquerAtelier(); } });
    document.addEventListener('hp:reseau', function (ev) {
        reseau = ev.detail || { nodes: [], links: [] };
        var co = Object.values(reseau.coordinates || {}), liste = document.createDocumentFragment();
        if (co.length > 1) {
            var xs = co.map(function (p) { return +p.x; }), ys = co.map(function (p) { return +p.y; });
            brut = { minX: Math.min.apply(null, xs), maxX: Math.max.apply(null, xs), minY: Math.min.apply(null, ys), maxY: Math.max.apply(null, ys) };
        }
        var inscrire = function (id, grandeur) {
            elements[cle(grandeur, id)] = { id: String(id), grandeur: grandeur };
            var o = document.createElement('option');
            o.value = id;
            liste.appendChild(o);
        };
        (reseau.nodes || []).forEach(function (n) { inscrire(n.id, n.type === 'junction' ? 'pression' : 'debit_entrant'); });
        (reseau.links || []).forEach(function (l) { inscrire(l.id, 'debit'); });
        $('terrainElements').appendChild(liste);
        dessiner();
        if (Object.keys(elements).length) { charger(); }
    });
}());
