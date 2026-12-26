/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-23
 * Date de modification : 2026-12-26
 * Objet : Exports de la galerie des sorties (window.HPGalerieExport) : image PNG de la figure telle
 *         qu'elle est affichée (cadrage compris, avec titre, légende, échelle et nord) à 300 points
 *         par pouce, et tableau CSV des seules valeurs tracées. Aucun appel au serveur, aucune valeur
 *         ajoutée ; un tableau vaut null quand la figure ne trace pas de valeurs.
 */
(function () {
    'use strict';

    var A = window.HPAnalyse;
    if (!A) { return; }
    var LARGEUR = 3000, PPP = 300;
    var POLICE = 'Inter, "Segoe UI", Arial, sans-serif';
    var STYLES = ['fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-opacity', 'stroke-dasharray', 'stroke-linecap',
        'stroke-linejoin', 'opacity', 'font-size', 'font-weight', 'text-anchor', 'dominant-baseline', 'paint-order',
        'vector-effect', 'visibility', 'display'];

    // ---------- Tableaux des valeurs tracées : { entetes, lignes } ----------
    function enveloppe(series, heures, lo, hi, unite) {
        var pts = A._outils.pointsEnveloppe(series, heures, lo, hi);
        return pts.length ? {
            entetes: ['Heure (h)', 'Minimum (' + unite + ')', '10e centile (' + unite + ')', 'Médiane (' + unite + ')',
                '90e centile (' + unite + ')', 'Maximum (' + unite + ')', 'Éléments hors plage', 'Éléments'],
            lignes: pts.map(function (p) { return [p.h, p.min, p.p10, p.med, p.p90, p.max, p.hors, p.total]; })
        } : null;
    }
    function serie(heures, valeurs, titre) {
        return valeurs && valeurs.length ? { entetes: ['Heure (h)', titre], lignes: heures.map(function (h, i) { return [h, valeurs[i]]; }) } : null;
    }
    function repartition(groupes, total) {
        var lignes = [];
        groupes.forEach(function (g) { g.lignes.forEach(function (l) { lignes.push([g.titre, l.libelle, l.valeur, total > 0 ? l.valeur / total * 100 : null, l.n]); }); });
        return lignes.length ? { entetes: ['Répartition', 'Classe', 'Linéaire (km)', 'Part du linéaire (%)', 'Conduites'], lignes: lignes } : null;
    }
    /* Chemin non alimenté : ses pressions ne sont pas physiques et ne sont pas tracées, donc pas de tableau. */
    function profil(ch) {
        return ch.nonSatisfaite ? null : {
            entetes: ['Distance depuis la source (km)', 'Nœud', 'Tronçon', 'Pression au sol (m)', 'Perte de charge cumulée (m)'],
            lignes: ch.points.map(function (p) { return [p.distance_km, p.noeud, p.segment, p.pression_m, p.chute_m]; })
        };
    }

    // ---------- CSV ----------
    /* Point-virgule et virgule décimale : ouverture directe dans un tableur français. */
    function cellule(v) {
        if (v === null || v === undefined || (typeof v === 'number' && !isFinite(v))) { return ''; }
        if (typeof v === 'number') { return String(Math.round(v * 1e4) / 1e4).replace('.', ','); }
        // Un identifiant qui commence par = + - @ serait lu comme une formule par le tableur.
        var t = String(v);
        if (/^[=+\-@\t\r]/.test(t)) { t = "'" + t; }
        return /[";\n\r]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }
    function csv(tableau) {
        return '\ufeff' + [tableau.entetes].concat(tableau.lignes).map(function (l) { return l.map(cellule).join(';'); }).join('\r\n') + '\r\n';
    }

    // ---------- PNG ----------
    function jeton(nom) { return A._outils.jeton(nom); }

    /* Copie autonome du SVG : les styles calculés remplacent les feuilles de style. */
    function copier(svg, largeur, hauteur) {
        var copie = svg.cloneNode(true);
        var origine = svg.querySelectorAll('*'), cibles = copie.querySelectorAll('*');
        for (var i = 0; i < origine.length; i++) {
            var calcule = getComputedStyle(origine[i]), regles = '';
            for (var j = 0; j < STYLES.length; j++) {
                var v = calcule.getPropertyValue(STYLES[j]);
                if (v) { regles += STYLES[j] + ':' + v + ';'; }
            }
            cibles[i].setAttribute('style', regles + (origine[i].tagName === 'text' || origine[i].tagName === 'tspan' ? "font-family:Inter,'Segoe UI',Arial,sans-serif;" : ''));
        }
        copie.removeAttribute('style');
        copie.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
        copie.setAttribute('width', largeur);
        copie.setAttribute('height', hauteur);
        return copie;
    }

    function chargerImage(svg) {
        return new Promise(function (ok, ko) {
            var image = new Image(), adresse = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' }));
            image.onload = function () { URL.revokeObjectURL(adresse); ok(image); };
            image.onerror = function () { URL.revokeObjectURL(adresse); ko(new Error('la figure ne peut pas être convertie en image')); };
            image.src = adresse;
        });
    }

    /* Entrées de légende affichées : [{ texte, couleur, bas (forme de trait) }]. */
    function entrees(zones) {
        var liste = [];
        zones.forEach(function (zone) {
            (zone ? Array.prototype.slice.call(zone.querySelectorAll('li')) : []).forEach(function (li) {
                var marque = li.querySelector('span, i'), texte = li.textContent.trim();
                if (!texte) { return; }
                var style = marque ? getComputedStyle(marque) : null, fond = style && style.backgroundColor;
                var trait = style && (parseFloat(style.height) || 0) <= 5;
                if (fond === 'rgba(0, 0, 0, 0)' || fond === 'transparent') { fond = style.color; }
                liste.push({ texte: texte, couleur: fond || null, trait: trait, forme: marque && marque.dataset.forme, rond: style && parseFloat(style.borderTopLeftRadius) > 3 });
            });
        });
        return liste;
    }

    /* Résolution inscrite dans le fichier (bloc pHYs) : 3000 px s'impriment sur 25,4 cm. */
    function avecResolution(octets) {
        var bloc = new Uint8Array(21), vue = new DataView(bloc.buffer), parMetre = Math.round(PPP / 0.0254);
        vue.setUint32(0, 9);
        [112, 72, 89, 115].forEach(function (c, i) { bloc[4 + i] = c; });
        vue.setUint32(8, parMetre); vue.setUint32(12, parMetre); bloc[16] = 1;
        var crc = -1;
        for (var i = 4; i < 17; i++) {
            crc ^= bloc[i];
            for (var k = 0; k < 8; k++) { crc = crc & 1 ? (crc >>> 1) ^ 0xEDB88320 : crc >>> 1; }
        }
        vue.setUint32(17, (crc ^ -1) >>> 0);
        return new Blob([octets.slice(0, 33), bloc, octets.slice(33)], { type: 'image/png' });   // après la signature et IHDR
    }

    /* o : { svg, titre, sous, mentions: [texte], legendes: [élément], scene (carte) } → Promise<Blob> */
    function png(o) {
        var boite = o.svg.getBoundingClientRect(), rapport = boite.height / boite.width;
        var marge = 70, utile = LARGEUR - 2 * marge, hFigure = Math.round(utile * rapport);
        var carte = !!o.scene;
        return chargerImage(copier(o.svg, utile, hFigure)).then(function (image) {
            var mesure = document.createElement('canvas').getContext('2d');
            var police = function (taille, gras) { return (gras ? '600 ' : '') + taille + 'px ' + POLICE; };
            var couper = function (texte, taille) {
                mesure.font = police(taille);
                var lignes = [], ligne = '';
                texte.split(/\s+/).forEach(function (mot) {
                    var essai = ligne ? ligne + ' ' + mot : mot;
                    if (ligne && mesure.measureText(essai).width > utile) { lignes.push(ligne); ligne = mot; } else { ligne = essai; }
                });
                return ligne ? lignes.concat(ligne) : lignes;
            };
            var mentions = [];
            o.mentions.filter(Boolean).forEach(function (t) { mentions = mentions.concat(couper(t, 36)); });
            var items = entrees(o.legendes), rangs = [], x = 0;
            mesure.font = police(38);
            items.forEach(function (it) {
                var l = 60 + mesure.measureText(it.texte).width + 60;
                if (!rangs.length || x + l > utile) { rangs.push([]); x = 0; }
                rangs[rangs.length - 1].push({ x: x, item: it });
                x += l;
            });
            var trait = carte && o.scene.querySelector('[data-role="echelle-trait"]'), echelle = carte && o.scene.querySelector('[data-role="echelle"]');
            var hTete = 190, hPied = 40 + rangs.length * 62 + (rangs.length ? 20 : 0) + mentions.length * 50;
            var toile = document.createElement('canvas');
            toile.width = LARGEUR; toile.height = hTete + hFigure + hPied + marge;
            var g = toile.getContext('2d');
            g.fillStyle = jeton('--hp-bg-surface'); g.fillRect(0, 0, toile.width, toile.height);
            g.fillStyle = jeton('--hp-text'); g.font = police(62, true); g.fillText(o.titre, marge, 95);
            g.fillStyle = jeton('--hp-text-secondary'); g.font = police(42); g.fillText(o.sous, marge, 155);
            if (carte) { g.fillStyle = jeton('--hp-carte-fond'); g.fillRect(marge, hTete, utile, hFigure); }
            g.drawImage(image, marge, hTete, utile, hFigure);
            if (carte) {
                var clair = jeton('--hp-carte-texte');
                g.fillStyle = clair; g.strokeStyle = clair; g.lineWidth = 5;
                // Nord, sous le texte de la grille : les ordonnées du modèle croissent vers le haut du plan.
                var nx = marge + utile - 80, ny = hTete + Math.round(17 * utile / boite.width) + 10;
                g.beginPath(); g.moveTo(nx, ny); g.lineTo(nx + 24, ny + 70); g.lineTo(nx, ny + 52); g.lineTo(nx - 24, ny + 70); g.closePath(); g.fill();
                g.font = police(44, true); g.textAlign = 'center'; g.fillText('N', nx, ny + 122); g.textAlign = 'start';
                var long = trait ? trait.getBoundingClientRect().width * utile / boite.width : 0;
                if (long && echelle.textContent.trim()) {
                    // Au-dessus des coordonnées de la grille, écrites au bas du plan ; le fond garde l'échelle lisible.
                    var ey = hTete + hFigure - Math.round(17 * utile / boite.width) - 24, ex = marge + 40;
                    g.font = police(38);
                    g.fillStyle = jeton('--hp-carte-fond');
                    g.fillRect(ex - 20, ey - 44, long + g.measureText(echelle.textContent.trim()).width + 64, 62);
                    g.fillStyle = clair;
                    g.beginPath(); g.moveTo(ex, ey - 18); g.lineTo(ex, ey); g.lineTo(ex + long, ey); g.lineTo(ex + long, ey - 18); g.stroke();
                    g.fillText(echelle.textContent.trim(), ex + long + 24, ey);
                }
            }
            var y = hTete + hFigure + 40;
            g.font = police(38);
            rangs.forEach(function (rang) {
                y += 42;
                rang.forEach(function (r) {
                    var x0 = marge + r.x, it = r.item;
                    if (it.couleur) {
                        g.fillStyle = it.couleur;
                        g.beginPath();
                        if (it.forme === 'pompe' || it.forme === 'vanne') {
                            var pointe = it.forme === 'pompe' ? y - 28 : y + 2, base = it.forme === 'pompe' ? y + 2 : y - 28;
                            g.moveTo(x0 + 17, pointe); g.lineTo(x0 + 34, base); g.lineTo(x0, base); g.closePath();
                        } else if (it.rond && !it.trait) { g.arc(x0 + 20, y - 13, 15, 0, 2 * Math.PI); } else { g.rect(x0, it.trait ? y - 17 : y - 28, it.trait ? 42 : 30, it.trait ? 8 : 30); }
                        g.fill();
                        g.strokeStyle = jeton('--hp-border-strong'); g.lineWidth = 2; g.stroke();   // un symbole blanc reste visible
                    }
                    g.fillStyle = jeton('--hp-text'); g.fillText(it.texte, x0 + 60, y);
                });
                y += 20;
            });
            if (rangs.length) { y += 20; }
            g.fillStyle = jeton('--hp-text-secondary'); g.font = police(36);
            mentions.forEach(function (t) { y += 44; g.fillText(t, marge, y); y += 6; });
            return new Promise(function (ok, ko) {
                toile.toBlob(function (b) { if (b) { ok(b); } else { ko(new Error('image trop grande pour ce navigateur')); } }, 'image/png');
            });
        }).then(function (b) { return b.arrayBuffer(); }).then(function (t) { return avecResolution(new Uint8Array(t)); });
    }

    function telecharger(blob, nom) {
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = nom;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    }

    window.HPGalerieExport = {
        enveloppe: enveloppe, serie: serie, repartition: repartition, profil: profil,
        csv: csv, png: png, telecharger: telecharger
    };
}());
