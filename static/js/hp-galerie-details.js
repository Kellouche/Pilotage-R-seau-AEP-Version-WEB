/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Compléments de lecture des sorties graphiques (window.HPGalerieDetails) : chemin de l'eau jusqu'au nœud le
 *         plus défavorable, part des nœuds par durée sous la pression minimale, linéaire par vitesse, diamètre et
 *         matériau, et conduite à tenir quand un point n'est pas alimenté. Tout vient du calcul et du modèle : un
 *         matériau que le modèle ne nomme pas n'est jamais deviné, la rugosité est montrée à sa place.
 */
(function () {
    'use strict';

    var A = window.HPAnalyse, fr = A.fr, esc = A.texte, vc = A._outils.valeurCourte, jeton = A._outils.jeton;
    // Diamètre intérieur maximal (mm), nom et couleur : mêmes classes que le plan « Arrêt d'ouvrage » (ADR 0029).
    var CLASSES_DN = [[55, 'DN 50 et moins', '--hp-series-4'], [90, 'DN 60 à 80', '--hp-accent'], [113, 'DN 100', '--hp-series-5'],
        [175, 'DN 125 à 150', '--hp-series-6'], [275, 'DN 200 à 250', '--hp-series-7'], [Infinity, 'DN 300 et plus', '--hp-blue-700']];
    var NOMS_RUGOSITE = { 'H-W': 'coefficient de Hazen-Williams', 'D-W': 'en mm', 'C-M': 'coefficient de Manning' };
    var RANGS_MAX = 6;

    // ---------- Linéaire par vitesse, diamètre et matériau ----------
    function ligne(libelle, couleur, liens) {
        return { libelle: libelle, couleur: couleur, n: liens.length, valeur: liens.reduce(function (t, l) { return t + (isFinite(l.longueur) ? l.longueur : 0); }, 0) / 1000 };
    }
    function parDiametre(liens) {
        var reste = liens.slice(), lignes = CLASSES_DN.map(function (c) {
            var pris = reste.filter(function (l) { return l.diametre > 0 && l.diametre <= c[0]; });
            reste = reste.filter(function (l) { return pris.indexOf(l) < 0; });
            return ligne(c[1], jeton(c[2]), pris);
        });
        return lignes.concat(ligne('Diamètre absent', jeton('--hp-carte-noeud'), reste)).filter(function (l) { return l.n; });
    }
    function parMateriau(liens) {
        var lots = {};
        liens.forEach(function (l) { var m = l.materiau || 'Non indiqué'; (lots[m] = lots[m] || []).push(l); });
        return Object.keys(lots).map(function (m) { return ligne(m, jeton(m === 'Non indiqué' ? '--hp-carte-noeud' : '--hp-series-1'), lots[m]); })
            .sort(function (a, b) { return (a.libelle === 'Non indiqué') - (b.libelle === 'Non indiqué') || b.valeur - a.valeur; });
    }
    /* Une barre par valeur du modèle ; au-delà de six valeurs, des tranches de même largeur. */
    function parRugosite(liens) {
        var couleur = jeton('--hp-series-1'), connus = liens.filter(function (l) { return l.rugosite > 0; }), valeurs = {};
        connus.forEach(function (l) { valeurs[l.rugosite] = true; });
        var tri = Object.keys(valeurs).map(Number).sort(function (a, b) { return a - b; }), lignes;
        if (tri.length <= RANGS_MAX) {
            lignes = tri.map(function (v) { return ligne(vc(v), couleur, connus.filter(function (l) { return l.rugosite === v; })); });
        } else {
            var pas = window.HPPlanOutils.pasRond((tri[tri.length - 1] - tri[0]) / (RANGS_MAX - 1)), lots = {};
            connus.forEach(function (l) { var k = Math.floor(l.rugosite / pas + 1e-9); (lots[k] = lots[k] || []).push(l); });
            lignes = Object.keys(lots).map(Number).sort(function (a, b) { return a - b; }).map(function (k) {
                return ligne(vc(Number((k * pas).toPrecision(6))) + ' à ' + vc(Number(((k + 1) * pas).toPrecision(6))), couleur, lots[k]);
            });
        }
        if (connus.length < liens.length) { lignes.push(ligne('Rugosité absente', jeton('--hp-carte-noeud'), liens.filter(function (l) { return !(l.rugosite > 0); }))); }
        return lignes;
    }
    /* Trois répartitions du même linéaire : { groupes: [{ titre, lignes }], note }. */
    function lineaire(d, reseau) {
        var nommes = d.liens.filter(function (l) { return l.materiau; }), n = nommes.length, note = '';
        var groupes = [{ titre: 'Par vitesse de pointe', lignes: d.repartitionV }, { titre: 'Par diamètre intérieur', lignes: parDiametre(d.liens) }];
        if (n && n * 2 >= d.liens.length) {
            groupes.push({ titre: 'Par matériau', lignes: parMateriau(d.liens) });
            note = 'Matériau lu dans la description des conduites du modèle.';
        } else {
            groupes.push({ titre: 'Par rugosité (' + (NOMS_RUGOSITE[(reseau || {}).formule_perte] || 'valeur du modèle') + ')', lignes: parRugosite(d.liens) });
            note = 'Le modèle ' + (n ? 'nomme le matériau de ' + fr(n) + ' conduite' + (n > 1 ? 's' : '') + ' seulement sur ' + fr(d.liens.length) : 'ne nomme pas le matériau des conduites')
                + ' : la rugosité, la seule donnée qui en dépend, est montrée à sa place. Pour l\'obtenir, écrivez le matériau (PEHD, PVC, fonte…) dans la description de chaque conduite sous EPANET.';
        }
        return { groupes: groupes.filter(function (g) { return g.lignes.length; }), note: note };
    }

    // ---------- Part des nœuds par durée sous la pression minimale ----------
    function classesDurees(d) {
        var noeuds = d.abonnes.filter(function (n) { return isFinite(n.sous); }), classes = A.classesDuree(d.totalH);
        if (!noeuds.length || !(d.totalH > 0)) { return []; }
        return classes.map(function (c, i) {
            var n = noeuds.filter(function (x) { return A.rangDuree(x.sous, classes) === i; }).length;
            return { libelle: i ? c.libelle : 'jamais (0 h)', couleur: jeton(c.jeton), n: n, pct: n / noeuds.length * 100 };
        });
    }
    function pourcent(p) { return fr(p, p > 0 && p < 10 ? 1 : 0) + '\u00a0%'; }
    function classesHtml(lignes) {
        return lignes.map(function (l) {
            return '<li><span class="hp-res-pastille-carte" style="background:' + l.couleur + '"></span><span>' + esc(l.libelle) + '</span><strong>' + pourcent(l.pct) + '</strong><small>' + fr(l.n) + '</small>'
                + '<i class="gal-classes__barre" style="width:' + l.pct.toFixed(1) + '%;background:' + l.couleur + '"></i></li>';
        }).join('');
    }
    function classesTexte(lignes) { return lignes.map(function (l) { return l.libelle + ' : ' + pourcent(l.pct) + ' (' + fr(l.n) + ')'; }).join(' ; '); }

    // ---------- Chemin de l'eau ----------
    var VISIBLES = 12;
    function cheminHtml(t) {
        var noms = t.points.map(function (p) { return p.id; }), bout = function (id, fort) { return fort ? '<strong>' + esc(id) + '</strong>' : esc(id); };
        var ecrire = function (liste) { return liste.map(function (id, i) { return bout(id, i === 0 || i === liste.length - 1); }).join(' → '); };
        if (noms.length <= VISIBLES) { return '<p class="gal-trajet">' + ecrire(noms) + '</p>'; }
        return '<details class="gal-trajet"><summary>' + bout(noms[0], true) + ' → ' + noms.slice(1, 4).map(esc).join(' → ') + ' → … → ' + noms.slice(-4, -1).map(esc).join(' → ') + ' → ' + bout(noms[noms.length - 1], true)
            + '<span>Voir les ' + fr(noms.length) + ' points</span></summary><p>' + ecrire(noms) + '</p></details>';
    }
    function cheminTexte(t) { return 'Chemin de l\'eau : ' + t.points.map(function (p) { return p.id; }).join(' → ') + '.'; }

    // ---------- Point non alimenté : ce que cela veut dire, qui fait quoi ----------
    /* ch : chemin de HPGalerieProfil.chemins ; ctx : { reseau, demande (réglage de demande du calcul) }. */
    function conseil(ch, ctx) {
        var heure = window.HPLecture.heure, a = isFinite(ch.heure) ? ' à ' + heure(ch.heure) : '', de = isFinite(ch.heure) ? ' de ' + heure(ch.heure) : '';
        var c = (ctx.demande || {}).courbe || [], coef = c.length === 24 && isFinite(ch.heure) ? c[Math.floor(ch.heure) % 24] * (Number(ctx.demande.multiplicateur) || 1) : NaN;
        var pire = ch.pire && ch.pire.perte > 0 ? ch.pire : null, infos = pire ? ((ctx.reseau || {}).links || []).filter(function (l) { return l.id === pire.segment; })[0] || {} : {};
        var estConduite = !infos.type || infos.type === 'pipe', nom = pire ? { pump: 'la pompe ', valve: 'la vanne ' }[infos.type] || 'la conduite ' : '';
        // Perte chiffrée seulement si la pression à l'aval reste possible : au-delà, c'est un artefact de la demande imposée.
        var aval = pire && (ch.points || [])[pire.i], reelle = !!aval && aval.pression_m > (window.HPPlans ? window.HPPlans.SEUIL_PRESSION_VAPEUR_M : -10);
        var details = pire ? [infos.diameter && estConduite ? 'DN ' + fr(infos.diameter) : '', reelle ? fr(pire.perte, 1) + ' m de charge perdus' + (pire.longueur > 0 ? ' sur ' + fr(pire.longueur * 1000) + ' m' : '') : ''].filter(Boolean) : [];
        var troncon = pire ? nom + pire.segment + (details.length ? ' (' + details.join(', ') + ')' : '') : '';
        var r = { titre: (ch.modePDA ? 'Non servi : ' : 'Demande non satisfaite : ') + ch.cible + a, sens: '', faire: [] };
        if (ch.seule) {
            r.sens = ch.source + ' seule, les autres sources fermées, n\'arrive pas à alimenter ' + ch.cible + '. Elle ne peut donc pas remplacer les autres sources pour ce secteur.';
            r.faire.push(['Exploitant', 'en cas d\'arrêt des autres sources, prévoir un secours pour ce secteur (maillage, citernes) ou garder une seconde source ouverte.']);
            r.faire.push(['Bureau d\'études', 'chiffrer l\'arrêt des autres sources dans « Arrêt d\'ouvrage »' + (troncon ? ', puis étudier le renforcement de ' + troncon + ', la plus forte perte du trajet.' : '.')]);
        } else {
            r.sens = 'Toutes les sources sont ouvertes, mais l\'eau perd trop de charge en route : en réalité, ' + ch.cible + ' serait mal alimenté ou sans eau à ce moment.';
            r.faire.push(['Exploitant', 'vérifier que les vannes du trajet sont ouvertes en grand et mesurer la pression à ' + ch.cible + a + '. Si elle est bonne, le modèle est à corriger : saisir la mesure dans « Données terrain ».']);
            r.faire.push(['Bureau d\'études', 'vérifier la demande' + de + (isFinite(coef) ? ' (coefficient ' + vc(coef) + ')' : '') + (troncon ? ', puis étudier le renforcement de ' + troncon + ', la plus forte perte du trajet.' : '.')]);
        }
        r.faire.push(['Débit réellement livré', '« Arrêt d\'ouvrage » le calcule, pour le cas normal aussi, et compte les points sans eau.']);
        r.reserve = ch.modePDA ? '' : 'Aucune pression n\'est tracée : EPANET impose toute la demande et aboutit ici à une valeur impossible dans la réalité.';
        return r;
    }

    window.HPGalerieDetails = { lineaire: lineaire, classesDurees: classesDurees, classesHtml: classesHtml, classesTexte: classesTexte, cheminHtml: cheminHtml, cheminTexte: cheminTexte, conseil: conseil };
}());
