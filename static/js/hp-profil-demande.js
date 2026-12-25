/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Profil de demande de l'atelier (window.HPDemande, ADR 0031) : multiplicateur et courbe de 24 coefficients,
 *         appliqués comme dans EPANET ; profils enregistrés sous un nom, rechargés, renommés, supprimés ; choix des
 *         profils à comparer. Les valeurs affichées servent au calcul même sans être enregistrées. Le serveur contrôle
 *         tout de nouveau (core/profils_demande.py). Profils de référence (ADR 0032) : courbes publiées, à choisir,
 *         jamais modifiées sur place ni appliquées d'office.
 */
(function () {
    'use strict';

    var $ = function (id) { return document.getElementById(id); };
    var bloc = $('blocDemande');
    if (!bloc) { return; }
    function esc(t) { return String(t).replace(/[&<>"']/g, function (x) { return '&#' + x.charCodeAt(0) + ';'; }); }
    var lecture = Boolean(document.querySelector('.hp-atelier').dataset.lecture);
    var MULTI_MAX = 10, COEF_MAX = 20, NOM_MAX = 60, COMPARES_MAX = 4;
    var NOM_MODELE = 'Celui du modèle', SANS_NOM = 'Demande modifiée', MENTION = ' (profil de référence)';
    // Demande de référence : base × courbe(h) × multiplicateur + fixe(h) (gros consommateurs mesurés, jamais multipliés).
    var M = { nom: NOM_MODELE, base_m3h: 0, courbe: Array(24).fill(1), fixe_m3h: Array(24).fill(0), motifs: 1, calage: false }, connu = false;
    var profils = [], references = [], choisi = '', courbe = M.courbe.slice(), multi = 1, fautes = {}, zone = null, nomCharge = '', cochesFaites = null, variait = null, posee = false;

    // ---------- Nombres et comparaisons ----------
    function nombre(v, d) { return v.toLocaleString('fr-FR', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); }
    function saisi(v) { return String(Math.round(v * 1000) / 1000).replace('.', ','); }
    function lireNombre(t) { t = t.trim().replace(',', '.'); return /^(\d+\.?\d*|\.\d+)$/.test(t) ? parseFloat(t) : NaN; }
    function differe(a, b) { return a.some(function (x, h) { return Math.abs(x - b[h]) > 6e-4; }); }
    function trouve(id) { return profils.concat(references).filter(function (p) { return p.id === id; })[0]; }
    function deReference(p) { return references.indexOf(p) >= 0; }
    function plate(c) { return Math.max.apply(null, c) - Math.min.apply(null, c) < 1e-9; }
    function reference() { var p = trouve(choisi); return { courbe: (p && p.courbe) || M.courbe, multiplicateur: p ? p.multiplicateur : 1 }; }
    function modifie() { var r = reference(); return Math.abs(r.multiplicateur - multi) > 1e-9 || differe(courbe, r.courbe); }
    function change() { return Math.abs(multi - 1) > 1e-9 || differe(courbe, M.courbe); }
    function fautif() { return Object.keys(fautes).length > 0; }
    function valeurs() { return { multiplicateur: multi, courbe: differe(courbe, M.courbe) ? courbe.slice() : null }; }

    // ---------- Ce que lit le reste de l'atelier ----------
    function nom() {
        var p = trouve(choisi);
        if (nomCharge) { return nomCharge; }
        if (!modifie()) { return p ? p.nom : NOM_MODELE; }
        return p ? p.nom.replace(MENTION, '').slice(0, NOM_MAX - 11) + ' (modifié)' : SANS_NOM;
    }
    /* Demande à envoyer avec les réglages ; null pour celle du modèle telle quelle. */
    function lire() { return change() ? Object.assign({ nom: nom() }, valeurs()) : null; }

    /* Repose une demande enregistrée avec des réglages : le profil du même nom s'il a les mêmes valeurs, sinon ses valeurs. */
    function poser(demande) {
        var d = demande || { multiplicateur: 1, courbe: null };
        var voulue = d.courbe || M.courbe, p = profils.concat(references).filter(function (x) {
            return demande && x.nom === d.nom && Math.abs(x.multiplicateur - d.multiplicateur) < 1e-9 && !differe(x.courbe || M.courbe, voulue);
        })[0];
        posee = true;   // des réglages rechargés gardent leur propre durée
        choisir(p ? p.id : '');
        if (demande && !p) { multi = d.multiplicateur; courbe = voulue.slice(); nomCharge = d.nom === SANS_NOM ? '' : d.nom || ''; champs(); actualiser(); }
        posee = false;
    }
    /* Première erreur, au format des règles de hp-atelier.js. */
    function erreur() {
        if (fautes.multi) { return { id: 'demandeMultiplicateur', repli: 'blocDemande', message: fautes.multi }; }
        var h = Object.keys(fautes)[0];
        return h ? { id: h, repli: 'repliCourbe', message: fautes[h] } : null;
    }

    // ---------- Petit graphe : demande de chaque heure, en marches comme un profil EPANET ----------
    function debits(c, m) { return c.map(function (x, h) { return x * M.base_m3h * m + M.fixe_m3h[h]; }); }
    function tracer() {
        $('demandeFigure').hidden = !connu;
        if (!connu) { return; }
        var L = Math.max(240, $('demandeGraphe').clientWidth), H = 150, b = 20, q0 = debits(M.courbe, 1), q1 = debits(courbe, multi), autre = change();
        var haut = Math.max.apply(null, q0.concat(q1)) || 1, p10 = Math.pow(10, Math.floor(Math.log10(haut / 4)));
        var pas = [1, 2, 5, 10].map(function (k) { return k * p10; }).filter(function (p) { return haut / p <= 4.001; })[0], max = Math.ceil(haut / pas - 1e-9) * pas, dec = pas < 1 ? Math.ceil(-Math.log10(pas)) : 0, g = Math.max(38, 10 + 6.5 * nombre(max, dec).length);
        var x = function (h) { return g + h / 24 * (L - g - 6); }, y = function (v) { return H - b - v / max * (H - b - 26); }, s = '';
        for (var i = 0; i * pas <= max + 1e-9; i += 1) {
            var v = i * pas;
            s += '<line class="hp-demande__grille" x1="' + g + '" x2="' + (L - 6) + '" y1="' + y(v) + '" y2="' + y(v) + '"/><text x="' + (g - 5) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + nombre(v, dec) + '</text>';
        }
        [0, 6, 12, 18, 24].forEach(function (h) { s += '<text x="' + x(h) + '" y="' + (H - 5) + '" text-anchor="' + (h === 24 ? 'end' : 'middle') + '">' + h + ' h</text>'; });
        var marches = function (q) { return q.map(function (d, h) { return (h ? 'L' : 'M') + x(h).toFixed(1) + ' ' + y(d).toFixed(1) + 'L' + x(h + 1).toFixed(1) + ' ' + y(d).toFixed(1); }).join(''); };
        s += (autre ? '<path class="hp-demande__modele" d="' + marches(q0) + '"/>' : '') + '<path class="hp-demande__choisie" d="' + marches(q1) + '"/><text x="2" y="12">m³/h</text>';
        if (autre) {
            s += '<path class="hp-demande__modele" d="M' + (L - 178) + ' 8h18"/><text x="' + (L - 156) + '" y="12">modèle</text>'
                + '<path class="hp-demande__choisie" d="M' + (L - 102) + ' 8h18"/><text x="' + (L - 80) + '" y="12">ce profil</text>';
        }
        $('demandeGraphe').innerHTML = '<svg viewBox="0 0 ' + L + ' ' + H + '" height="' + H + '" role="img" aria-label="Demande du réseau, heure par heure">' + s + '</svg>';
        var somme = function (q) { return q.reduce(function (a, d) { return a + d; }, 0); }, pic = q1.indexOf(Math.max.apply(null, q1)), petit = function (d) { return nombre(d, d < 10 ? 1 : 0); };
        var jour = petit(somme(q1)), avant = petit(somme(q0));
        $('demandeBilan').innerHTML = '<strong>' + jour + ' m³ par jour</strong>' + (!autre ? '' : jour === avant ? ', comme le modèle' : ', au lieu de ' + avant) + (plate(q1) ? ', soit ' + petit(q1[0]) + '\u00a0m³/h à toute heure.' : '. Pointe : ' + petit(q1[pic]) + '\u00a0m³/h à ' + pic + '\u00a0h.')
            + (M.calage ? ' Avant calage sur les débits relevés.' : '');
    }

    // ---------- Champs ----------
    function champs() {
        fautes = {};
        $('demandeMultiplicateur').value = saisi(multi);
        $('demandeHeures').innerHTML = courbe.map(function (x, h) {
            return '<div><label for="demandeH' + h + '">' + h + ' h</label><input class="form-control" type="text" inputmode="decimal" autocomplete="off" id="demandeH' + h + '" data-heure="' + h + '" aria-describedby="demandeCourbeErreur" value="' + saisi(x) + '"></div>';
        }).join('');
        marquer();
    }
    function marquer() {
        var texte = '';
        Array.prototype.forEach.call(bloc.querySelectorAll('#demandeMultiplicateur, [data-heure]'), function (champ) {
            var f = fautes[champ.dataset.heure === undefined ? 'multi' : champ.id];
            champ.classList.toggle('is-invalid', Boolean(f)); champ.setAttribute('aria-invalid', f ? 'true' : 'false');
            if (f && champ.dataset.heure !== undefined) { texte = f; }
        });
        $('demandeMultiplicateurErreur').textContent = fautes.multi || '';
        $('demandeCourbeErreur').textContent = texte || fautes.nulle || '';
    }
    function lister() {
        var select = $('demandProfile');
        select.replaceChildren(new Option(M.nom, ''));
        if (profils.length) {
            var groupe = document.createElement('optgroup');
            groupe.label = 'Vos profils';
            profils.forEach(function (p) { groupe.append(new Option(p.nom, p.id)); });
            select.append(groupe);
        }
        if (references.length) {
            var publies = document.createElement('optgroup');
            publies.label = 'Profils de référence';
            references.forEach(function (p) { publies.append(new Option(p.nom.replace(MENTION, ''), p.id)); });
            select.append(publies);
        }
        select.value = choisi;
        var p = trouve(choisi), publie = deReference(p);
        $('demandeLiens').hidden = lecture || !choisi || publie;
        $('demandeSource').hidden = !publie;
        $('demandeSource').innerHTML = publie ? '<strong>Profil de référence.</strong> ' + esc(p.description) + ' Source : <a href="' + esc(p.lien) + '" target="_blank" rel="noopener noreferrer" title="' + esc(p.source) + '">' + esc(p.citation) + '</a>.' : '';
    }

    // ---------- Bandeau : garder, renommer, supprimer ----------
    function bouton(fait, texte, style, bloque) { return '<button type="button" class="btn btn-sm ' + style + '" data-demande="' + fait + '"' + (bloque ? ' disabled' : '') + '>' + texte + '</button>'; }
    function bandeau() {
        var z = $('demandeGarder'), p = trouve(choisi);
        z.hidden = lecture || !(zone || modifie());
        if (z.hidden) { z.replaceChildren(); return; }
        if (zone === 'supprimer') {
            z.innerHTML = '<p><strong>Supprimer le profil « ' + esc(p.nom) + ' » ?</strong> Les calculs déjà faits ne changent pas.</p><div class="hp-demande__actions">'
                + bouton('supprimerVraiment', 'Supprimer', 'btn-danger') + bouton('renoncer', 'Annuler', 'btn-ghost') + '</div>';
            return;
        }
        if (zone) {
            var renomme = zone === 'renommer';
            z.innerHTML = '<form id="demandeForm" novalidate><label for="demandeNom" class="form-label">' + (renomme ? 'Nouveau nom du profil' : 'Nom du profil') + '</label>'
                + '<input class="form-control" id="demandeNom" maxlength="' + NOM_MAX + '" autocomplete="off" aria-describedby="demandeNomErreur" value="' + esc(renomme ? p.nom : nomCharge) + '">'
                + '<div class="invalid-feedback d-block" id="demandeNomErreur" role="alert"></div><div class="hp-demande__actions"><button class="btn btn-primary btn-sm" type="submit">' + (renomme ? 'Renommer' : 'Enregistrer') + '</button>'
                + bouton('renoncer', 'Annuler', 'btn-ghost') + '</div></form>';
            $('demandeNom').focus();
            return;
        }
        z.innerHTML = '<p><strong>' + (p ? 'Profil « ' + esc(p.nom.replace(MENTION, '')) + ' » modifié' : 'Demande modifiée') + '.</strong> Le calcul en tiendra compte. Enregistrez ces valeurs pour les retrouver plus tard.</p><div class="hp-demande__actions">'
            + (p && !deReference(p) ? bouton('mettreAJour', 'Mettre à jour', 'btn-primary', fautif()) + bouton('nommer', 'Enregistrer sous un autre nom', 'btn-outline-secondary', fautif()) : bouton('nommer', 'Enregistrer ce profil', 'btn-primary', fautif()))
            + bouton('annuler', 'Annuler', 'btn-ghost') + '</div>';
    }
    /* Le résultat d'un modèle à un seul instant dépend de la seule demande de 0 h : 24 h dès que la demande varie. */
    function varie() { return !plate(debits(courbe, multi)); }
    function annoncer(v) { document.dispatchEvent(new CustomEvent('hp:demande', { detail: { varie: v } })); }
    function proposerDuree() {
        var v = varie();
        if (v !== variait && !posee) { annoncer(v); }
        variait = v;
    }
    function actualiser() {
        var affiche = trouve(choisi);
        $('demandeCourbeResume').textContent = deReference(affiche) && !differe(courbe, affiche.courbe) ? 'publiée' : differe(courbe, M.courbe) ? 'modifiée' : M.nom === NOM_MODELE ? 'du modèle' : 'mesurée';
        if (!fautif()) { tracer(); }
        $('demandeAvis').hidden = !connu || varie();
        proposerDuree(); bandeau(); choixComparaison(); window.hpAtelier.rafraichir();
    }
    function dire(texte) { $('demandeMessage').textContent = texte || ''; }
    function choisir(id) {
        choisi = trouve(id) ? id : ''; zone = null; nomCharge = '';
        var r = reference(); courbe = r.courbe.slice(); multi = r.multiplicateur;
        lister(); champs(); actualiser();
    }

    // ---------- Enregistrement sur le serveur ----------
    async function appeler(methode, suite, corps) {
        var reponse, recu;
        try {
            reponse = await fetch(bloc.dataset.url + suite, { method: methode, headers: { 'Content-Type': 'application/json' }, body: corps ? JSON.stringify(corps) : undefined });
            recu = await reponse.json();
        } catch (_) { throw new Error('Le serveur ne répond pas. Rien n\'a été enregistré.'); }
        if (!reponse.ok || !recu.success) { throw new Error(recu.error || 'Enregistrement refusé.'); }
        profils = recu.profils;
        return recu.profil;
    }
    /* Mêmes règles que le serveur, qui les contrôle de nouveau. */
    function verifierNom(texte, sauf) {
        var n = texte.trim().replace(/\s+/g, ' ').toLowerCase();
        if (!n) { throw new Error('Donnez un nom à ce profil.'); }
        if (/[\\/:*?"<>|]/.test(n)) { throw new Error('Le nom du profil ne peut pas contenir / \\ : * ? " < > |'); }
        if ([NOM_MODELE.toLowerCase(), SANS_NOM.toLowerCase(), 'normal'].indexOf(n) >= 0) { throw new Error('Ce nom est réservé. Choisissez-en un autre.'); }
        if (profils.concat(references).some(function (p) { return p.nom.toLowerCase() === n && p.id !== sauf; })) { throw new Error('Un profil porte déjà ce nom. Choisissez-en un autre.'); }
    }
    async function nommer() {
        var champ = $('demandeNom'), renomme = zone === 'renommer', envoi = champ.form.querySelector('[type=submit]');
        if (envoi.disabled) { return; }
        envoi.disabled = true;
        try {
            verifierNom(champ.value, renomme ? choisi : '');
            var p = renomme ? await appeler('PUT', '/' + choisi, { nom: champ.value }) : await appeler('POST', '', Object.assign({ nom: champ.value }, valeurs()));
            if (renomme) { zone = null; lister(); actualiser(); } else { choisir(p.id); }   // renommer ne perd pas des valeurs en cours
            dire(renomme ? 'Profil renommé « ' + p.nom + ' ».' : 'Profil « ' + p.nom + ' » enregistré. Il est dans la liste « Profil de demande ».');
            $('demandProfile').focus();
        } catch (e) {
            envoi.disabled = false;
            $('demandeNomErreur').textContent = e.message; champ.classList.add('is-invalid'); champ.focus();
        }
    }
    var GESTES = {
        nommer: function () { zone = 'nouveau'; bandeau(); },
        renommer: function () { zone = 'renommer'; bandeau(); },
        supprimer: function () { zone = 'supprimer'; bandeau(); $('demandeGarder').querySelector('button').focus(); },
        renoncer: function () { zone = null; bandeau(); },
        annuler: function () { choisir(choisi); dire(''); },
        courbeModele: function () { courbe = M.courbe.slice(); nomCharge = ''; var m = fautes.multi; champs(); if (m) { $('demandeMultiplicateur').dispatchEvent(new Event('input', { bubbles: true })); } actualiser(); },
        mettreAJour: async function () { var p = await appeler('PUT', '/' + choisi, valeurs()); choisir(p.id); dire('Profil « ' + p.nom + ' » mis à jour.'); },
        supprimerVraiment: async function () { var p = await appeler('DELETE', '/' + choisi); choisir(''); dire('Profil « ' + p.nom + ' » supprimé.'); $('demandProfile').focus(); }
    };
    bloc.addEventListener('click', async function (e) {
        var b = e.target.closest('[data-demande]');
        if (!b || b.disabled) { return; }
        b.disabled = true;   // un double clic n'envoie pas deux fois
        try { await GESTES[b.dataset.demande](); } catch (erreurServeur) { dire(erreurServeur.message); }
        b.disabled = false;
    });
    bloc.addEventListener('submit', function (e) { e.preventDefault(); nommer(); });
    $('demandProfile').addEventListener('change', function () { choisir(this.value); dire(''); });
    bloc.addEventListener('input', function (e) {
        var champ = e.target, v = lireNombre(champ.value || '');
        if (champ.id === 'demandeMultiplicateur') {
            if (v > 0 && v <= MULTI_MAX) { multi = v; delete fautes.multi; } else { fautes.multi = 'Indiquez un nombre supérieur à 0, ' + MULTI_MAX + ' au plus.'; }
        } else if (champ.dataset.heure !== undefined) {
            if (v >= 0 && v <= COEF_MAX) { courbe[+champ.dataset.heure] = v; delete fautes[champ.id]; } else { fautes[champ.id] = 'Chaque coefficient doit être un nombre de 0 à ' + COEF_MAX + '.'; }
        } else { return; }
        if (courbe.every(function (x) { return x === 0; })) { fautes.nulle = 'La demande ne peut pas être nulle toute la journée.'; } else { delete fautes.nulle; }
        nomCharge = ''; zone = null; dire('');
        marquer(); actualiser();
    });

    // ---------- Profils à comparer ----------
    function codes() { return Array.prototype.map.call($('choixProfils').querySelectorAll('input:checked'), function (c) { return c.value; }); }
    function choixComparaison() {
        var z = $('choixProfils');
        if (z.hidden) { return; }
        var siens = [{ id: 'NORMAL', nom: M.nom }].concat(profils), tous = siens.concat(references);
        var coches = cochesFaites || siens.slice(0, COMPARES_MAX).map(function (p) { return p.id; });
        z.innerHTML = '<div class="hp-demande__liste">' + tous.map(function (p) { return '<label><input class="form-check-input" type="checkbox" value="' + esc(p.id) + '"' + (coches.indexOf(p.id) >= 0 ? ' checked' : '') + '> <span>' + esc(p.nom) + '</span></label>'; }).join('') + '</div>'
            + '<button type="button" class="btn btn-primary btn-sm" id="comparerProfils"></button><p class="hp-champ__aide mb-0">De 2 à ' + COMPARES_MAX + ' profils, enregistrés ou de référence, avec les autres réglages ci-dessus.'
            + (modifie() ? ' Les valeurs modifiées ne sont comparées qu\'une fois enregistrées.' : '') + '</p>';
        compter();
    }
    function compter() {
        var b = $('comparerProfils'), n = codes().length;
        if (b) { b.disabled = n < 2 || n > COMPARES_MAX || fautif(); b.textContent = 'Comparer ' + n + ' profil' + (n > 1 ? 's' : ''); }
    }
    function ouvrirComparaison(ouvre) { $('choixProfils').hidden = !ouvre; $('autoWorkflowBtn').setAttribute('aria-expanded', ouvre ? 'true' : 'false'); choixComparaison(); }
    $('autoWorkflowBtn').addEventListener('click', function () { ouvrirComparaison($('choixProfils').hidden); });
    $('choixProfils').addEventListener('change', function () {
        cochesFaites = codes(); compter();
        if (cochesFaites.some(function (c) { var p = trouve(c); return p && p.courbe && !plate(p.courbe); })) { annoncer(true); }
    });
    $('choixProfils').addEventListener('click', function (e) { if (e.target.id === 'comparerProfils') { window.runAutoWorkflow(); } });

    // ---------- Ouverture de la page ----------
    document.addEventListener('hp:modele', function (e) {
        var d = e.detail || {};
        if (d.demande) { M = d.demande; connu = M.base_m3h > 0 || M.fixe_m3h.some(function (v) { return v > 0; }); }
        profils = d.profils || []; references = d.references || [];
        if (M.motifs > 1) { $('demandeCourbeAide').textContent = 'Moyenne des ' + M.motifs + ' courbes du modèle. Tant que vous ne la modifiez pas, chaque nœud garde la sienne ; une fois modifiée, elle s\'applique à tous.'; }
        variait = !plate(M.courbe);   // durée du modèle déjà proposée par le serveur
        choisir('');
        dire(d.profils_erreur || '');
    });
    window.addEventListener('resize', function () { if (!fautif()) { tracer(); } });

    window.HPDemande = { lire: lire, poser: poser, erreur: erreur, nom: nom, varie: varie, codes: codes, fermerChoix: function () { ouvrirComparaison(false); } };
}());
