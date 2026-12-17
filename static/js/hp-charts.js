/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Thème Chart.js commun à toute l'application (window.HPCharts). Lit les tokens CSS
 *         (tokens.css) pour que graphiques et interface partagent la même palette, en clair comme
 *         en sombre. Palette catégorielle validée (ordre fixe, jamais recyclée) ; un seul axe Y par
 *         graphique ; états métier réservés (ok, vigilance, sérieux, critique) et toujours doublés
 *         d'un libellé. À charger après Chart.js, avant la création des graphiques.
 */
(function (global) {
    'use strict';

    const NB_SERIES = 8;

    function lireToken(nom, repli) {
        const valeur = getComputedStyle(document.documentElement).getPropertyValue(nom).trim();
        return valeur || repli;
    }

    /** Couleurs courantes (relues à chaque appel : suit le mode clair/sombre). */
    function couleurs() {
        const series = [];
        for (let i = 1; i <= NB_SERIES; i += 1) {
            series.push(lireToken('--hp-series-' + i, '#257de0'));
        }
        return {
            series: series,
            surface: lireToken('--hp-chart-surface', '#ffffff'),
            encre: lireToken('--hp-chart-ink', '#151b23'),
            encreSecondaire: lireToken('--hp-chart-ink-secondary', '#666666'),
            grille: lireToken('--hp-chart-grid', '#e7e7e7'),
            axe: lireToken('--hp-chart-axis', '#c2c2c2'),
            etats: {
                ok: lireToken('--hp-ok-mark', '#0aac23'),
                warn: lireToken('--hp-warn-mark', '#fbb315'),
                serious: lireToken('--hp-serious-mark', '#f18a59'),
                crit: lireToken('--hp-crit-mark', '#dc3c3d'),
                info: lireToken('--hp-info-mark', '#2370cd'),
                neutre: lireToken('--hp-neutral-mark', '#8a94a3'),
            },
            police: lireToken('--hp-font-sans', 'system-ui, sans-serif'),
        };
    }

    /** Couleur de la série d'indice n (0 → série 1). Au-delà de 8 : regrouper en « Autres ». */
    function serie(n) {
        const palette = couleurs().series;
        if (n >= palette.length) {
            console.warn('HPCharts : plus de 8 séries — regrouper en « Autres » ou découper en petits multiples.');
            return couleurs().etats.neutre;
        }
        return palette[n];
    }

    /** Couleur réservée à un état métier : 'ok' | 'warn' | 'serious' | 'crit' | 'info' | 'neutre'. */
    function etat(nom) {
        const e = couleurs().etats;
        return e[nom] || e.neutre;
    }

    /** Version translucide d'une couleur hexadécimale (remplissage d'aire). */
    function transparence(hex, alpha) {
        const h = hex.replace('#', '');
        const r = parseInt(h.substring(0, 2), 16);
        const g = parseInt(h.substring(2, 4), 16);
        const b = parseInt(h.substring(4, 6), 16);
        return 'rgba(' + r + ', ' + g + ', ' + b + ', ' + alpha + ')';
    }

    /** Applique le thème aux valeurs par défaut de Chart.js (idempotent). */
    function appliquer() {
        if (!global.Chart) {
            console.warn('HPCharts : Chart.js absent — thème non appliqué.');
            return;
        }
        const c = couleurs();
        const d = global.Chart.defaults;

        d.font.family = c.police;
        d.font.size = 12;
        d.color = c.encreSecondaire;
        d.borderColor = c.grille;
        d.maintainAspectRatio = false;
        d.interaction.mode = 'index';
        d.interaction.intersect = false;

        // Traits fins, extrémités arrondies, points discrets (affichés au survol).
        d.elements.line.borderWidth = 2;
        d.elements.line.tension = 0.25;
        d.elements.point.radius = 0;
        d.elements.point.hoverRadius = 5;
        d.elements.point.hitRadius = 8;
        d.elements.point.borderWidth = 2;
        d.elements.point.backgroundColor = c.surface;
        d.elements.bar.borderRadius = 4;
        d.elements.bar.borderSkipped = 'start';
        d.elements.bar.borderWidth = 0;
        d.elements.arc.borderWidth = 2;
        d.elements.arc.borderColor = c.surface;

        // Légende : pastilles carrées, texte en encre secondaire (jamais à la couleur de la série).
        d.plugins.legend.position = 'top';
        d.plugins.legend.align = 'start';
        d.plugins.legend.labels.boxWidth = 10;
        d.plugins.legend.labels.boxHeight = 10;
        d.plugins.legend.labels.padding = 14;
        d.plugins.legend.labels.color = c.encreSecondaire;
        d.plugins.legend.labels.usePointStyle = false;

        // Infobulle : surface inverse, chiffres alignés.
        d.plugins.tooltip.backgroundColor = c.encre;
        d.plugins.tooltip.titleColor = c.surface;
        d.plugins.tooltip.bodyColor = c.surface;
        d.plugins.tooltip.borderWidth = 0;
        d.plugins.tooltip.cornerRadius = 6;
        d.plugins.tooltip.padding = 10;
        d.plugins.tooltip.boxPadding = 4;
        d.plugins.tooltip.usePointStyle = false;
        d.plugins.tooltip.titleFont = { weight: '600' };

        d.plugins.title.display = false;

        // Axes : grille en filet discret, axe de base marqué.
        if (d.scale) {
            d.scale.grid.color = c.grille;
            d.scale.grid.tickColor = 'transparent';
            d.scale.border.color = c.axe;
            d.scale.ticks.color = c.encreSecondaire;
            d.scale.ticks.padding = 6;
        }
        if (d.scales && d.scales.category) {
            global.Chart.defaults.set('scales.category', { grid: { display: false } });
        }

        // Palette catégorielle par défaut, dans l'ordre validé.
        d.color = c.encreSecondaire;
        global.Chart.defaults.datasets.line.borderColor = c.series[0];
        global.Chart.defaults.datasets.bar.backgroundColor = c.series[0];
    }

    /** Format numérique français (espace insécable fine, virgule décimale). */
    const formatteurs = {};
    function nombre(valeur, decimales) {
        const n = typeof decimales === 'number' ? decimales : 1;
        if (!formatteurs[n]) {
            formatteurs[n] = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 0, maximumFractionDigits: n });
        }
        return valeur === null || valeur === undefined || Number.isNaN(valeur) ? '—' : formatteurs[n].format(valeur);
    }

    global.HPCharts = {
        couleurs: couleurs,
        serie: serie,
        etat: etat,
        transparence: transparence,
        appliquer: appliquer,
        nombre: nombre,
    };

    if (global.Chart) {
        appliquer();
    }
})(window);
