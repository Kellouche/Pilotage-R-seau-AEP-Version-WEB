/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-23
 * Date de modification : 2026-12-23
 * Objet : Bandeau « relevés terrain » de la page de résultats (window.HPResultatsReleves) : dit si les
 *         relevés enregistrés ont ajusté la demande de ce calcul, sinon pourquoi, et met chaque valeur
 *         relevée face à la valeur calculée par EPANET. Rien n'est affiché sans relevé.
 */
(function () {
    'use strict';

    var UNITES = { pression: 'm', debit: 'l/s', debit_entrant: 'l/s' };
    var NOMS = { pression: 'pression', debit: 'débit', debit_entrant: 'débit entrant' };

    function fr(v, decimales) {
        return Number(v).toLocaleString('fr-FR', { maximumFractionDigits: decimales === undefined ? 1 : decimales });
    }
    function noeud(balise, texte, classe) {
        var e = document.createElement(balise);
        if (texte) { e.textContent = texte; }
        if (classe) { e.className = classe; }
        return e;
    }

    function message(b) {
        var c = b.calage || {};
        if (c.applique) {
            return { etat: 'ok', titre: 'Ce calcul tient compte de vos relevés',
                texte: 'La demande du modèle est multipliée par ' + fr(c.coefficient, 2) + ' pour que le réseau consomme le débit total relevé aux sources.' };
        }
        if (c.possible) {
            return { etat: 'warn', titre: 'Vos relevés n\'ont pas modifié ce calcul',
                texte: 'Ils servent seulement de comparaison. Pour ajuster la demande (coefficient ' + fr(c.coefficient, 2)
                    + '), cochez « Ajuster la demande au débit entrant mesuré », puis relancez.' };
        }
        return { etat: 'warn', titre: 'Vos relevés n\'ont pas modifié ce calcul',
            texte: 'Les résultats ci-dessous viennent de la demande d\'origine du modèle. ' + (c.raison || '') };
    }

    function rendre(zone, bilan) {
        zone.replaceChildren();
        zone.hidden = !bilan;
        if (!bilan) { return; }
        var m = message(bilan), titre = noeud('h3', m.titre, 'hp-res-releves__titre');
        titre.id = 'resRelevesTitre';
        zone.dataset.etat = m.etat;
        zone.append(titre, noeud('p', m.texte));
        if (bilan.lignes.length) {
            var liste = noeud('ul', '', 'hp-res-releves__liste');
            bilan.lignes.forEach(function (l) {
                var li = noeud('li'), u = ' ' + (UNITES[l.grandeur] || '');
                li.append(noeud('strong', l.element), ' ' + NOMS[l.grandeur] + ' à ' + l.date_heure.slice(11, 16)
                    + ' : relevé ' + fr(l.valeur) + u + ', calculé ' + fr(l.calcule) + u);
                liste.append(li);
            });
            zone.append(liste);
            if (bilan.nombre > bilan.lignes.length) {
                zone.append(noeud('p', 'Plus grands écarts, sur ' + fr(bilan.nombre) + ' relevés.', 'hp-res-releves__note'));
            }
        }
        var lien = noeud('a', 'Revoir mes relevés', 'btn btn-outline-secondary btn-sm');
        lien.href = zone.dataset.url;
        zone.append(lien);
    }

    window.HPResultatsReleves = { rendre: rendre };
})();
