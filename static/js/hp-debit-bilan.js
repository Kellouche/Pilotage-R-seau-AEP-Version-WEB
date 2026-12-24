/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-23
 * Date de modification : 2026-12-23
 * Objet : Modification de débit (ADR 0011), affichage commun à l'atelier, aux résultats et à la note
 *         (window.HPDebitBilan) : phrase de résumé, tableau avant et après, bandeau des résultats.
 *         Toutes les valeurs viennent de deux calculs EPANET (core/modification_debit.py).
 */
(function () {
    'use strict';

    function fr(v, decimales) {
        return Number(v).toLocaleString('fr-FR', { maximumFractionDigits: decimales === undefined ? 2 : decimales });
    }
    function el(balise, texte, classe) {
        var e = document.createElement(balise);
        if (texte) { e.textContent = texte; }
        if (classe) { e.className = classe; }
        return e;
    }

    /* « 2 l/s ajoutés au nœud N2 », « 5 l/s retirés à tout le réseau ». */
    function resume(b) {
        var valeur = Math.abs(b.debit_ls), s = valeur >= 2 ? 's' : '';
        return fr(valeur) + ' l/s ' + (b.debit_ls > 0 ? 'ajouté' : 'retiré') + s + ' '
            + (b.noeud ? 'au nœud ' + b.noeud : 'à tout le réseau');
    }

    function tableau(b) {
        var a = b.avant, p = b.apres, s = b.seuils;
        var ls = function (v) { return fr(v) + ' l/s'; }, m = function (v) { return fr(v, 1) + ' m'; };
        var lignes = [];
        if (b.noeud) {
            lignes.push(['Demande de ' + b.noeud, ls(a.demande_noeud), ls(p.demande_noeud)]);
            lignes.push(['Pression minimale de ' + b.noeud, m(a.pression_noeud), m(p.pression_noeud)]);
        }
        lignes.push(['Demande du réseau', ls(a.demande), ls(p.demande)]);
        Object.keys(p.sources).forEach(function (id) { lignes.push(['Débit fourni par ' + id, ls(a.sources[id]), ls(p.sources[id])]); });
        lignes.push(['Pression la plus basse', m(a.pression_min) + ' (' + a.noeud_min + ')', m(p.pression_min) + ' (' + p.noeud_min + ')']);
        var nom = p.desservis === undefined ? 'Jonctions' : 'Nœuds desservis';   // calcul antérieur : tous les nœuds
        lignes.push([nom + ' sous ' + fr(s.seuil) + ' m', fr(a.jonctions_sous), fr(p.jonctions_sous)]);
        lignes.push([nom + ' au-dessus de ' + fr(s.seuil_max) + ' m', fr(a.jonctions_dessus), fr(p.jonctions_dessus)]);
        lignes.push(['Conduites hors plage de vitesse', fr(a.conduites_hors), fr(p.conduites_hors)]);

        var t = el('table', '', 'hp-debit__tableau'), tete = el('tr'), corps = el('tbody'), thead = el('thead');
        t.append(el('caption', 'Deux calculs EPANET ; débits moyens sur la durée simulée'));
        ['', 'Avant', 'Après'].forEach(function (x) {
            var th = el(x ? 'th' : 'td', x);
            if (x) { th.scope = 'col'; }
            tete.append(th);
        });
        thead.append(tete);
        lignes.forEach(function (l) {
            var tr = el('tr'), th = el('th', l[0]);
            th.scope = 'row';
            tr.append(th, el('td', l[1]), el('td', l[2]));
            if (l[1] !== l[2]) { tr.className = 'is-change'; }
            corps.append(tr);
        });
        t.append(thead, corps);
        return t;
    }

    function rendre(zone, b) {
        zone.replaceChildren();
        zone.hidden = !b;
        if (!b) { return; }
        var titre = el('h3', 'Débit modifié pour ce calcul : ' + resume(b), 'hp-res-releves__titre');
        titre.id = 'resDebitTitre';
        var detail = el('details');
        detail.append(el('summary', 'Voir l\'avant et l\'après'), tableau(b));
        zone.append(titre, el('p', 'Tous les résultats de cette page tiennent compte de cette modification. Le modèle importé et vos relevés ne changent pas.'), detail);
    }

    window.HPDebitBilan = { resume: resume, tableau: tableau, rendre: rendre };
})();
