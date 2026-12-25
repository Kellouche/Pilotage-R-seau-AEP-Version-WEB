/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-25
 * Objet : Page « Qualité du modèle », correction des unités : effet chiffré de chaque correction possible,
 *         application en deux temps (choisir, puis confirmer) et retour au fichier d'origine. Les chiffres
 *         viennent de /modele/<projet>/qualite ; rien n'est modifié avant la confirmation.
 */
(function () {
    'use strict';

    var bloc = document.getElementById('qualiteCorrection'), corps = document.getElementById('qualiteCorrectionCorps');
    if (!bloc || !corps) { return; }
    var adresse = '/modele/' + encodeURIComponent(document.getElementById('qualite').dataset.projet) + '/unites';
    var NOMS = { longueur: 'longueurs', diametre: 'diamètres' };

    function creer(nom, classe, texte) {
        var e = document.createElement(nom);
        if (classe) { e.className = classe; }
        if (texte !== undefined) { e.textContent = texte; }
        return e;
    }
    function nombre(v) { return Number(v).toLocaleString('fr-FR', { maximumSignificantDigits: 4 }); }
    function etendue(b, unite) { return !b ? '—' : (b[0] === b[1] ? nombre(b[0]) : nombre(b[0]) + ' à ' + nombre(b[1])) + ' ' + unite; }
    function pluriel(n, mot) { return n.toLocaleString('fr-FR') + ' ' + mot + (n > 1 ? 's' : ''); }

    /* Tableau avant et après : ce qu'EPANET lit aujourd'hui, ce qu'il lira. */
    function tableau(lignes) {
        var t = creer('table', 'hp-qualite__table hp-qualite__effet'), tete = creer('tr'), corpsTable = creer('tbody'), thead = creer('thead');
        ['Lu par EPANET', 'Aujourd\'hui', 'Après'].forEach(function (nom) {
            var th = creer('th', '', nom);
            th.scope = 'col';
            tete.appendChild(th);
        });
        thead.appendChild(tete);
        t.appendChild(thead);
        lignes.forEach(function (l) {
            var tr = creer('tr'), th = creer('th', '', l[0]);
            th.scope = 'row';
            tr.appendChild(th);
            tr.appendChild(creer('td', '', l[1]));
            tr.appendChild(creer('td', '', l[2]));
            corpsTable.appendChild(tr);
        });
        t.appendChild(corpsTable);
        return t;
    }

    function envoyer(corpsRequete, zone, boutons) {
        boutons.forEach(function (b) { b.disabled = true; });
        zone.textContent = 'Vérification par EPANET…';
        fetch(adresse, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(corpsRequete) })
            .then(function (r) { return r.json().catch(function () { return {}; }); })
            .then(function (d) {
                if (d.success) { window.location.reload(); return; }
                throw new Error(d.error || 'La correction n\'a pas pu être appliquée.');
            })
            .catch(function (e) {
                zone.textContent = e instanceof TypeError ? 'Serveur injoignable : rien n\'a été confirmé, rechargez la page pour vérifier.' : e.message;
                boutons.forEach(function (b) { b.disabled = false; });
            });
    }

    /* Un bouton, puis la question : la seconde étape seule modifie le modèle. `requete` rend null si un choix manque. */
    function confirmer(parent, libelle, question, requete) {
        var barre = creer('div', 'hp-qualite__actions'), etat = creer('p', 'hp-qualite__etat'), ouvrir = creer('button', 'btn btn-outline-secondary btn-sm', libelle);
        etat.setAttribute('role', 'status');
        ouvrir.type = 'button';
        function repos() {
            barre.textContent = '';
            barre.appendChild(ouvrir);
            etat.textContent = '';
        }
        ouvrir.addEventListener('click', function () {
            var donnees = requete();
            if (!donnees) { etat.textContent = 'Choisissez d\'abord l\'unité de débit du modèle.'; return; }
            var oui = creer('button', 'btn btn-primary btn-sm', 'Confirmer'), non = creer('button', 'btn btn-outline-secondary btn-sm', 'Annuler');
            oui.type = non.type = 'button';
            oui.addEventListener('click', function () { envoyer(donnees, etat, [oui, non]); });
            non.addEventListener('click', function () { repos(); ouvrir.focus(); });
            barre.textContent = '';
            barre.appendChild(oui);
            barre.appendChild(non);
            etat.textContent = question(donnees);
            oui.focus();
        });
        repos();
        parent.appendChild(barre);
        parent.appendChild(etat);
    }

    function parValeurs(p, c, article) {
        var nom = NOMS[p.grandeur];
        article.appendChild(creer('h3', '', 'Convertir les ' + nom + ' de ' + p.ecrite + ' en ' + p.attendue));
        article.appendChild(creer('p', '', 'À choisir si l\'unité déclarée est la bonne et que ' + (p.grandeur === 'diametre' ? 'seuls les ' : 'seules les ') + nom
            + ' sont dans une autre unité : ' + pluriel(p.conduites, 'conduite') + (p.vannes ? ' et ' + pluriel(p.vannes, 'vanne') : '') + '. Le reste du fichier ne change pas.'));
        article.appendChild(tableau([[nom.charAt(0).toUpperCase() + nom.slice(1), etendue(p.avant, p.attendue), etendue(p.apres, p.attendue)]]));
        if (c.autorisee) {
            confirmer(article, 'Convertir les ' + nom, function () { return 'Convertir les ' + nom + ' dans le modèle du projet ? L\'original est conservé.'; },
                function () { return { mode: 'valeurs', empreinte: c.empreinte }; });
        }
    }

    function parUnite(p, c, article) {
        article.appendChild(creer('h3', '', 'Corriger l\'unité déclarée (' + p.actuelle + ')'));
        article.appendChild(creer('p', '', 'À choisir si tout le fichier est écrit en système ' + p.systeme + ' et que seule l\'unité déclarée est fausse. Aucune valeur n\'est réécrite, '
            + 'mais EPANET les lira toutes autrement : diamètres, longueurs, altitudes, débits et courbes.'));
        var lignes = [['Diamètres', etendue(p.diametre_mm.avant, 'mm'), etendue(p.diametre_mm.apres, 'mm')]];
        if (p.longueur_mediane_m) {
            lignes.push(['Longueur médiane', nombre(p.longueur_mediane_m.avant) + ' m', nombre(p.longueur_mediane_m.apres) + ' m']);
        }
        article.appendChild(tableau(lignes));
        if (!c.autorisee) { return; }
        var etiquette = creer('label', 'form-label', 'Unité de débit du modèle'), choix = creer('select', 'form-select form-select-sm');
        choix.id = 'qualiteUnite';
        etiquette.htmlFor = choix.id;
        choix.appendChild(new Option('À choisir', ''));
        p.choix.forEach(function (u) { choix.appendChild(new Option(u.unite + ' (' + u.nom + ')', u.unite)); });
        article.appendChild(etiquette);
        article.appendChild(choix);
        confirmer(article, 'Corriger l\'unité', function (d) { return 'Déclarer le modèle en ' + d.unite + ' ? L\'original est conservé.'; },
            function () { return choix.value ? { mode: 'unite', unite: choix.value, empreinte: c.empreinte } : null; });
    }

    function afficher(c) {
        if (!c || (!c.propositions.length && !c.derniere)) { return; }
        corps.textContent = '';
        if (c.propositions.length) {
            corps.appendChild(creer('p', 'hp-qualite__etendue', (c.propositions.length > 1 ? 'Deux corrections sont possibles, à vous de dire laquelle correspond au fichier. ' : '')
                + 'Rien n\'est modifié sans votre confirmation.'
                + (c.autorisee ? '' : ' Seul un ingénieur ou un responsable de l\'organisation peut l\'appliquer, sur un projet qui lui appartient.')));
        }
        var grille = creer('div', 'hp-qualite__corrections');
        c.propositions.forEach(function (p) {
            var article = creer('article');
            (p.mode === 'valeurs' ? parValeurs : parUnite)(p, c, article);
            grille.appendChild(article);
        });
        if (c.derniere) {
            var d = c.derniere, article = creer('article'), date = new Date(d.date);
            article.appendChild(creer('h3', '', 'Unités corrigées le ' + date.toLocaleDateString('fr-FR') + ' à ' + date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })));
            article.appendChild(creer('p', '', (d.mode === 'unite' ? 'Unité déclarée : ' + d.unite + '.' : 'Grandeur convertie : ' + NOMS[d.grandeur] + '.')
                + ' Fichier d\'origine conservé : ' + d.original + '. Les résultats calculés avant cette date sont à recalculer.'));
            if (c.autorisee) {
                confirmer(article, 'Rétablir le fichier d\'origine', function () { return 'Remettre le fichier d\'origine à la place du modèle corrigé ?'; },
                    function () { return { mode: 'retablir', empreinte: c.empreinte }; });
            }
            grille.appendChild(article);
        }
        corps.appendChild(grille);
        bloc.hidden = false;
    }
    window.HPQualiteCorrection = { afficher: afficher };
}());
