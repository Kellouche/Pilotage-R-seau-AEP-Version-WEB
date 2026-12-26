/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Page « Sécheresse » : lecture du calcul du serveur, verdict, comparaison des réponses, références, rapport A4 et
 *         tableau CSV. Toutes les valeurs viennent d'EPANET ; aucun calcul hydraulique ici.
 */
(function () {
    'use strict';

    var A = window.HPArret, nb = A.nb, pl = A.pl, esc = A.esc;
    var SANS_SOURCE = 'Un jour normal, aucune source ne donne d\'eau à ce réseau : les réservoirs suffisent pour la journée. Il n\'y a donc pas de manque à simuler.';
    var ORDRE = ['rien', 'conso', 'apport', 'tour'], NOMS = { rien: 'Ne rien faire', conso: 'Réduire la consommation', apport: 'Nouvel apport', tour: 'Tour d\'eau' };
    var m3 = function (v) { return nb(v) + ' m³'; };
    /* Une petite part garde une décimale : « 0 % de moins » ne voudrait rien dire. */
    function pourcent(v) { return nb(v, v < 10 && Math.round(v * 10) % 10 ? 1 : 0) + ' %'; }
    function heures(h) { return nb(h, h < 10 && Math.round(h * 10) % 10 ? 1 : 0) + ' h'; }

    function decoder(texte) {
        var brut = atob(texte), octets = new Uint8Array(brut.length);
        for (var i = 0; i < brut.length; i++) { octets[i] = brut.charCodeAt(i); }
        return octets;
    }
    function classe(v) { return v >= 80 ? 'assez' : v >= 50 ? 'moitie' : 'peu'; }

    function lire(lu) {
        var ouvrir = function (x) { return Object.assign({}, x, { part: decoder(x.part) }); };
        var r = {
            sources: lu.demande_faite.sources, niveau: lu.demande_faite.manque, plafond: lu.demande_faite.plafond, apport: lu.demande_faite.apport, points: lu.points, seuil: lu.seuil, pda: lu.pda,
            coefficient: lu.coefficient, besoin: lu.besoin, manque: lu.volume_manquant, reservoirs: lu.reservoirs, remplit: lu.remplit, ferme: lu.apport_ferme, actives: lu.actives, tour: lu.tour, normal: ouvrir(lu.normal), cas: {}
        };
        r.eco = r.besoin ? 100 * r.manque / r.besoin : 0;
        r.reponses = ORDRE.filter(function (c) { return lu.cas[c]; });
        r.reponses.forEach(function (c) { r.cas[c] = ouvrir(lu.cas[c]); });
        /* Le point le plus mal servi si l'on ne fait rien : le premier endroit où essayer un apport. */
        r.mal = r.points[r.cas.rien.part.reduce(function (k, v, i, t) { return v < t[k] ? i : k; }, 0)];
        return r;
    }
    function compter(x) { var n = { assez: 0, moitie: 0, peu: 0 }; x.part.forEach(function (v) { n[classe(v)]++; }); return n; }

    function sousMoitie(n) { return n ? nb(n) + (n > 1 ? '\u00a0points reçoivent moins de la moitié de leur eau' : '\u00a0point reçoit moins de la moitié de son eau') : 'aucun point ne reçoit moins de la moitié de son eau'; }
    function majuscule(t) { return t.charAt(0).toUpperCase() + t.slice(1); }
    function phrase(r, c) { return { rien: 'Sans rien faire', conso: 'Si tous consomment ' + pourcent(r.eco) + ' de moins', apport: 'Avec le nouvel apport', tour: 'Avec un tour d\'eau' }[c]; }
    function titre(r, c) { return phrase(r, c) + ', ' + sousMoitie(r.cas[c].moitie); }

    function aide(r, c) {
        if (c === 'rien') { return 'L\'eau va d\'abord aux points les mieux placés.'; }
        if (c === 'conso') { return r ? 'Tous les abonnés consomment ' + pourcent(r.eco) + ' de moins : c\'est l\'eau qui manque, rapportée à la demande du réseau.' : 'Tous les abonnés économisent l\'eau qui manque.'; }
        if (c === 'tour') { return 'Dernier recours. ' + (r ? pl(r.tour.secteurs.length, 'secteur', 'secteurs') + ' servis chacun leur tour, toutes les ' + r.tour.heures + ' heures.' : 'Des secteurs servis chacun leur tour.'); }
        var debut = 'Forage, citernes ou raccordement à un réseau voisin.';
        if (!r || !r.apport || !r.cas.apport) { return debut + ' Choisissez où il arrive, sur le plan ou par son nom.'; }
        var pris = r.cas.apport.apport;
        return debut + (pris >= r.apport.volume * 0.99 ? ' Le réseau prend tout l\'apport.' : ' Le réseau n\'en prend que ' + m3(pris) + ' par jour, ' + (r.ferme ? 'au niveau d\'eau que le modèle donne à cette source.' : 'à la pression habituelle de ce point.'));
    }

    /* Pourquoi la page ne propose pas de tour d'eau ; « t » : { secteurs (nombre), points, sur }. */
    function sansTour(t) {
        return 'Tour d\'eau impossible à simuler ici : ' + (t.secteurs ? (t.secteurs > 1 ? 'les secteurs alimentés par une seule conduite ne couvrent' : 'le seul secteur alimenté par une seule conduite ne couvre') + ' que ' + nb(t.points) + ' points sur ' + nb(t.sur) + '.' : 'aucun secteur important n\'est alimenté par une seule conduite.');
    }
    function remplissage(remplit) {
        var s = Object.keys(remplit);
        return s.length ? A.enListe(s) + (s.length > 1 ? ' n\'alimentent' : ' n\'alimente') + ' aucun abonné : ' + A.enListe(s.map(function (n) { return n + ' remplit ' + A.enListe(remplit[n]); })) + '.' : '';
    }

    function entrees(l) { return l.length ? A.enListe(l) + (l.length > 1 ? ' sont des points où' : ' est un point où') + ' le modèle fait entrer de l\'eau (demande négative).' : ''; }

    function detail(r, c) {
        var x = r.cas[c], l = [], deja = x.part.reduce(function (n, v, i) { return n + (v < 50 && r.normal.part[i] < 50 ? 1 : 0); }, 0);
        if (deja) { l.push((deja > 1 ? 'Dont ' + nb(deja) + ' déjà mal servis' : 'Dont un déjà mal servi') + ' un jour normal.'); }
        if (c !== 'rien') { l.push('Sans rien faire : ' + (r.cas.rien.moitie ? pl(r.cas.rien.moitie, 'point', 'points') : 'aucun point') + '.'); }
        l.push('Le point le plus mal servi reçoit ' + x.pire + ' % de son eau, contre ' + r.normal.pire + ' % un jour normal.');
        if (x.secs) { l.push(nb(x.secs) + (x.secs > 1 ? ' points sont' : ' point est') + ' sans eau à certaines heures.'); }
        Object.keys(r.normal.sources).forEach(function (s) {
            var plus = (x.sources[s] || 0) - r.normal.sources[s];
            if (r.sources.indexOf(s) < 0 && plus >= 1) { l.push(esc(s) + ' doit donner ' + m3(plus) + ' de plus qu\'un jour normal.'); }
        });
        if (r.reservoirs) { l.push(echangeReservoirs(x.reserves, r.normal.reserves)); }
        Object.keys(x.pompes_arretees).forEach(function (s) { if (x.pompes_arretees[s] >= 0.1) { l.push('Faute d\'eau, les pompes de ' + esc(s) + ' s\'arrêtent ' + heures(x.pompes_arretees[s]) + ' dans la journée.'); } });
        return l.join(' ');
    }
    function echangeReservoirs(v, normal) {
        var dire = function (q) { return q >= 0.5 ? 'donnent ' + m3(q) : q <= -0.5 ? 'se remplissent de ' + m3(-q) : 'gardent leur eau'; };
        return 'Les réservoirs ' + dire(v) + ' ; un jour normal, ils ' + dire(normal) + '.';
    }
    function verdict(r, c) {
        var x = r.cas[c];
        return '<h2>' + esc(titre(r, c)) + '</h2><p>' + detail(r, c) + '</p>'
            + (x.sous_vide.length ? '<p class="se-reserve"><strong>À confirmer :</strong> dans ce calcul, ' + A.enListe(x.sous_vide.slice(0, 4).map(esc)) + (x.sous_vide.length > 1 ? ' aspirent' : ' aspire') + ' plus d\'eau qu\'il n\'en arrive. En réalité, ' + (x.sous_vide.length > 1 ? 'ces pompes marcheraient' : 'cette pompe marcherait') + ' moins longtemps.</p>' : '')
            + (x.desequilibre.length ? '<p class="se-reserve"><strong>À confirmer :</strong> EPANET n\'a pas trouvé d\'équilibre à certaines heures (' + A.enListe(x.desequilibre.map(A.heure)) + ').</p>' : '');
    }

    function nomComplet(r, c) { return c === 'apport' ? NOMS.apport + ' à ' + r.apport.point : NOMS[c]; }
    function meilleure(r) { return r.reponses.slice().sort(function (a, b) { return r.cas[a].moitie - r.cas[b].moitie || r.cas[b].pire - r.cas[a].pire; })[0]; }
    function conclusion(r) {
        var b = meilleure(r);
        var egales = r.reponses.filter(function (c) { return r.cas[c].moitie === r.cas[b].moitie; }).length > 1;
        return (b === 'rien' ? 'Aucune réponse ne fait mieux que ne rien faire.' : egales ? 'Plusieurs réponses laissent aussi peu de points sous la moitié de leur eau. Celle qui aide le plus le point le plus mal servi : « ' + NOMS[b] + ' ».' : 'La réponse qui laisse le moins de points mal servis : « ' + NOMS[b] + ' ».')
            + (r.reponses.indexOf('apport') < 0 ? ' Le nouvel apport n\'est pas comparé : choisissez d\'abord où il arrive.' : '') + (r.tour.possible ? '' : ' ' + sansTour({ secteurs: r.tour.secteurs.length, points: r.tour.couverts, sur: r.tour.sur }));
    }
    function tableau(r, choix) {
        var ligne = function (nom, x, choisie) {
            return '<tr' + (choisie ? ' class="se-ligne"' : '') + '><th scope="row">' + esc(nom) + '</th><td class="n">' + nb(x.fourni) + '</td>' + (r.reservoirs ? '<td class="n">' + nb(x.reserves) + '</td>' : '') + '<td class="n">' + nb(x.moitie) + '</td><td class="n">' + nb(x.secs) + '</td><td class="n">' + x.pire + ' %</td></tr>';
        };
        return '<div class="ao-defile"><table class="ao-table se-table"><thead><tr><th scope="col">Réponse</th><th scope="col" class="n">Eau distribuée<br>(m³ par jour)</th>' + (r.reservoirs ? '<th scope="col" class="n">dont prise dans<br>les réservoirs</th>' : '') + '<th scope="col" class="n">Points sous la moitié<br>de leur eau</th><th scope="col" class="n">Points sans eau<br>à certaines heures</th><th scope="col" class="n">Eau reçue par le<br>point le plus mal servi</th></tr></thead><tbody>'
            + ligne('Un jour normal', r.normal) + r.reponses.map(function (c) { return ligne(nomComplet(r, c), r.cas[c], c === choix); }).join('') + '</tbody></table></div>';
    }
    function secteurs(r) {
        return '<p>Pour servir un secteur, on ouvre sa conduite et on ferme celle des autres. Tours de ' + r.tour.heures + ' heures, à partir de minuit, dans cet ordre :</p><ol>' + r.tour.secteurs.map(function (s) { return '<li>conduite ' + esc(s.conduite) + ' : ' + pl(s.points, 'point', 'points') + '</li>'; }).join('') + '</ol>';
    }

    function references(seuil) {
        return '<ul class="se-references">'
            + '<li><strong>Niveaux de 10 à 50 %.</strong> Paliers fixés par la loi californienne pour les plans de pénurie des services d\'eau : <a href="https://california.public.law/codes/water_code_section_10632" target="_blank" rel="noopener">Water Code, article 10632</a>. Ce n\'est pas une règle algérienne ; nous n\'avons pas trouvé de texte officiel algérien équivalent.</li>'
            + '<li><strong>Réponses.</strong> Guide de l\'agence américaine de l\'environnement (EPA) pour les services d\'eau : connaître l\'eau disponible, améliorer le rendement du réseau, réduire la demande, trouver une autre ressource. <a href="https://www.epa.gov/waterutilityresponse/drought-response-and-recovery-guide-water-utilities" target="_blank" rel="noopener">Guide sécheresse</a>. Il conseille aussi de réparer les fuites : leur effet n\'est pas chiffré ici, car le modèle ne les contient pas.</li>'
            + '<li><strong>Nouvel apport.</strong> Débit constant sur la journée, à la pression habituelle du point d\'arrivée et au moins à la pression requise (' + A.seuil(seuil) + '). Le réseau peut en prendre moins que prévu, la nuit surtout : la page le dit. Une source fermée dans le modèle est proposée comme les autres points ; elle garde son propre niveau d\'eau.</li>'
            + '<li><strong>Tour d\'eau.</strong> Absent des réponses de l\'EPA. Une distribution intermittente augmente le risque de contamination du réseau (<a href="https://dspace.mit.edu/handle/1721.1/118666" target="_blank" rel="noopener">Taylor, MIT, 2018</a>) : c\'est le dernier recours. Il n\'est proposé que si des secteurs alimentés chacun par une seule conduite couvrent presque tout le réseau (95 % des points).</li>'
            + '<li><strong>Part reçue.</strong> Eau livrée à un point divisée par sa demande, sur une journée : le « supply ratio » des études sur la distribution intermittente (<a href="https://www.iitr.ac.in/rwc2020/pdf/papers/RWC_105_Katineni_R_et_al.pdf" target="_blank" rel="noopener">Katineni et Nanduri, 2020</a>).</li>'
            + '<li><strong>Calcul.</strong> ' + methode() + '</li></ul>';
    }
    function methode() {
        return 'Une source qui manque d\'eau donne au plus, heure après heure, sa part habituelle moins le manque ; ce qu\'elle n\'a pas donné reste disponible. Si elle alimente des pompes, elles s\'arrêtent quand cette part est prise. '
            + 'EPANET suppose les autres sources sans limite : la page affiche ce qu\'elles doivent donner de plus.';
    }
    function suppositions(r) {
        var l = [methode(), 'Une seule journée est calculée' + (r.reservoirs ? ', à partir des niveaux de réservoirs du modèle : une sécheresse plus longue les viderait davantage.' : '.'), 'Sous ' + A.seuil(r.seuil) + ', les abonnés reçoivent moins d\'eau, comme dans la page « Arrêt d\'ouvrage ».',
            'L\'eau stockée chez les abonnés et les fuites ne sont pas dans le modèle.', r.sources.length < r.actives.length ? (r.plafond ? 'Les autres sources ne donnent pas plus qu\'un jour normal.' : 'Les autres sources peuvent donner davantage : vérifiez que c\'est possible.') : ''];
        if (Math.abs((r.coefficient || 1) - 1) > 0.005) { l.push('La demande est calée sur vos relevés : coefficient ' + nb(r.coefficient, 2) + '.'); }
        return '<ul>' + l.filter(Boolean).map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ul>';
    }
    function rappel(r) {
        var normal = r.sources.reduce(function (t, s) { return t + (r.normal.sources[s] || 0); }, 0);
        return nb(r.niveau) + ' % d\'eau en moins à ' + A.enListe(r.sources.map(esc)) + ' : ' + m3(normal - r.manque) + ' par jour au lieu de ' + m3(normal);
    }
    function rapport(r, c, nom, figures) {
        var a = r.apport && r.cas.apport;
        return '<article class="ao-feuille"><header><h2>Sécheresse : effet et réponses</h2><p class="mb-0">Réseau ' + esc(nom) + '. ' + rappel(r) + '. Établi le ' + new Date().toLocaleDateString('fr-FR') + '.</p></header>'
            + '<p class="ao-feuille__essentiel">' + esc(titre(r, c)) + '</p><p>' + detail(r, c) + '</p><h3>Comparaison des réponses</h3>' + tableau(r, c) + '<p class="mt-2">' + conclusion(r) + '</p>'
            + (a ? '<p>Nouvel apport : ' + m3(r.apport.volume) + ' par jour offerts à ' + esc(r.apport.point) + ', ' + m3(a.apport) + ' pris par le réseau.</p>' : '') + figures
            + (c === 'tour' ? '<h3>Secteurs du tour d\'eau</h3>' + secteurs(r) : '') + '<h3>Ce que ce calcul suppose</h3>' + suppositions(r)
            + '<div class="ao-visa"><div>Établi par</div><div>Responsable de l\'exploitation</div><div>Date et signature</div></div></article>';
    }
    function csv(r) {
        var champ = function (t) { return /[;"\r\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : /^[=+\-@]/.test(t) ? '\'' + t : t; };
        return [['Point', 'Un jour normal (%)'].concat(r.reponses.map(function (c) { return champ(nomComplet(r, c) + ' (%)'); })).join(';')].concat(r.points.map(function (id, i) {
            return [champ(id), r.normal.part[i]].concat(r.reponses.map(function (c) { return r.cas[c].part[i]; })).join(';');
        })).join('\r\n');
    }

    window.HPSecheresseTextes = {
        SANS_SOURCE: SANS_SOURCE, ORDRE: ORDRE, NOMS: NOMS, lire: lire, classe: classe, compter: compter, sousMoitie: function (n) { return majuscule(sousMoitie(n)); }, aide: aide, sansTour: sansTour, remplissage: remplissage, entrees: entrees,
        verdict: verdict, titre: titre, conclusion: conclusion, tableau: tableau, secteurs: secteurs, references: references, rappel: rappel, rapport: rapport, csv: csv, m3: m3
    };
}());
