/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-24
 * Date de modification : 2026-12-24
 * Objet : Avertissements du calcul (window.HPAvertissements), communs à l'atelier, aux résultats, à la
 *         note et à la galerie. Les textes et les valeurs viennent du calcul (core/limites_pression.py) : une
 *         seule rédaction. Deux limites distinctes : service (abonné) et pression nominale (conduite).
 */
(function () {
    'use strict';

    var ICONES = { crit: 'fa-circle-exclamation', warn: 'fa-triangle-exclamation', ok: 'fa-circle-check', info: 'fa-circle-info' };
    var ROLES = { refoulement: 'sortie de pompe', aspiration: 'aspiration de pompe', amont_vanne: 'amont de vanne', passage: 'nœud de passage' };
    var EN_LISTE = 5;
    var $ = function (id) { return document.getElementById(id); };

    function echapper(t) {
        var d = document.createElement('div');
        d.textContent = String(t == null ? '' : t);
        return d.innerHTML.replace(/"/g, '&quot;');
    }
    function fr(v, dec) { return Number(v).toLocaleString('fr-FR', { minimumFractionDigits: dec || 0, maximumFractionDigits: dec || 0 }); }

    function lignes(messages) {
        return messages.map(function (m) {
            return '<li data-etat="' + echapper(m.etat) + '"><i class="fas ' + (ICONES[m.etat] || ICONES.info) + '" aria-hidden="true"></i><span><strong>'
                + echapper(m.titre) + '</strong> ' + echapper(m.texte) + '</span></li>';
        }).join('');
    }
    /* Messages du calcul ; « importants » : seulement les défauts constatés. */
    function messages(resultats, importants) {
        return (((resultats || {}).limites_pression || {}).avertissements || []).filter(function (m) {
            return !importants || m.etat === 'crit' || m.etat === 'warn';
        });
    }
    /* « PN16 (163 m) », « non renseignée », ou null pour un calcul antérieur à ce contrôle. */
    function pn(resultats) {
        var bloc = (resultats || {}).limites_pression;
        if (!bloc) { return null; }
        return bloc.pn ? 'PN' + bloc.pn.bar + ' (' + fr(bloc.pn.limite_m) + ' m)' : 'non renseignée';
    }
    function remplirListe(liste, zone, contenu) {
        liste.innerHTML = lignes(contenu);
        zone.hidden = !contenu.length;
    }

    // ---------- Page de résultats ----------
    function carte(etat, valeur, unite, libelle, elements, total) {
        return '<div class="hp-limites__carte" data-etat="' + etat + '"><p class="hp-limites__valeur">' + valeur + (unite ? '<small>' + unite + '</small>' : '') + '</p>'
            + '<p class="hp-limites__libelle">' + libelle + '</p>'
            + (elements.length ? '<ol>' + elements.slice(0, EN_LISTE).map(function (e) {
                return '<li><span>' + echapper(e.id) + (e.role ? '<small>' + ROLES[e.role] + '</small>' : '') + '</span><b>' + fr(e.max_m, 1) + ' m</b></li>';
            }).join('') + '</ol>' + (total > EN_LISTE ? '<p class="hp-limites__suite">et ' + fr(total - EN_LISTE) + ' autre' + (total - EN_LISTE > 1 ? 's' : '') + '</p>' : '') : '')
            + '</div>';
    }
    /* « lecture » : anomalies relevées par hp-lecture.js, à la suite de celles du calcul. */
    function rendreResultats(resultats, lecture) {
        // Tout sauf une bonne nouvelle : une PN inconnue doit aussi se voir en tête de page.
        var tous = messages(resultats).filter(function (m) { return m.etat !== 'ok'; }).concat(lecture || []);
        remplirListe($('resAvertissementsListe'), $('resAvertissements'), window.HPLecture ? window.HPLecture.trier(tous) : tous);
        var bloc = resultats.limites_pression, zone = $('resLimites');
        zone.closest('.hp-res-etape').hidden = !bloc;
        if (!bloc) { return; }
        var seuil = fr(bloc.seuil_max_m) + ' m', p = bloc.pn;
        zone.innerHTML = carte(bloc.desservis_dessus ? 'warn' : 'ok', fr(bloc.desservis_dessus), ' / ' + fr(bloc.desservis),
            '<b>Abonnés.</b> Nœuds desservis au-dessus de ' + seuil + ', la limite de service', bloc.plus_fortes, bloc.desservis_dessus)
            + carte('neutre', fr(bloc.nb_sans_abonne), '', '<b>Sans abonné.</b> Points au-dessus de ' + seuil + ' qui ne desservent personne : pression souvent normale à cet endroit', bloc.sans_abonne, bloc.nb_sans_abonne)
            + (p ? carte(p.nb_dessus ? 'crit' : 'ok', fr(p.nb_dessus), ' / ' + fr(p.conduites), '<b>Conduites.</b> Au-dessus de PN' + p.bar + ' (' + fr(p.limite_m) + ' m), hors coups de bélier', p.dessus, p.nb_dessus)
                : carte('neutre', 'Non vérifié', '', '<b>Conduites.</b> Pression nominale (PN) non renseignée. <a href="' + echapper(zone.dataset.url) + '">L\'indiquer dans les paramètres</a>', [], 0));
    }

    window.HPAvertissements = { messages: messages, lignes: lignes, remplirListe: remplirListe, pn: pn, rendreResultats: rendreResultats };

    // ---------- Atelier : avertir avant le calcul ----------
    var champMax = $('pressureMax'), champPn = $('pressionNominale');
    if (!champMax || !champPn || !$('pressionAvis')) { return; }
    var dernier = null, pnTouchee = false;

    function actualiser() {
        var liste = [], max = parseFloat(champMax.value), option = champPn.selectedOptions[0], limite = parseFloat(option && option.dataset.limite);
        if (isFinite(limite) && max > limite) {
            liste.push({ etat: 'warn', titre: 'Limites incohérentes.', texte: 'Des conduites PN' + option.value + ' ne supportent que ' + fr(limite) + ' m : abaissez la pression maximale de service.' });
        }
        if (dernier && dernier.desservis_dessus && max === dernier.seuil_max_m) {
            liste.push({ etat: 'warn', titre: 'Dernier calcul :', texte: fr(dernier.desservis_dessus) + ' nœuds desservis sur ' + fr(dernier.desservis) + ' dépassaient ' + fr(max)
                + ' m, jusqu\'à ' + fr(dernier.desservis_max.max_m, 1) + ' m. Modifiez cette limite si votre réseau est conçu pour une pression plus élevée.' });
        }
        remplirListe($('pressionAvis'), $('pressionAvis'), liste);
    }
    champMax.addEventListener('input', actualiser);
    champPn.addEventListener('change', function () { pnTouchee = true; actualiser(); });
    document.addEventListener('hp:reglages', function () { pnTouchee = true; actualiser(); });
    document.addEventListener('hp:resultats', function (e) {
        dernier = (e.detail || {}).limites_pression || null;
        // La PN décrit le réseau : celle du dernier calcul est reprise tant que l'utilisateur n'y a pas touché.
        if (!pnTouchee && dernier && dernier.pn) { champPn.value = String(dernier.pn.bar); }
        actualiser();
    });
    // Altitudes douteuses lues dans le fichier dès l'ouverture (_scripts.html, /get_simulation_profiles).
    document.addEventListener('hp:modele', function (e) { remplirListe($('modeleAvis'), $('modeleAvis'), (e.detail || {}).avertissements || []); });
}());
