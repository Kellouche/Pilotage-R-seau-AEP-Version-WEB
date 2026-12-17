/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-17
 * Date de modification : 2026-12-17
 * Objet : Interactions de la page /design : nuancier lu depuis les tokens, aperçu du mode sombre,
 *         graphiques de démonstration (données d'exemple, clairement signalées comme telles).
 */
(function () {
    'use strict';

    const graphiques = [];

    function lireToken(nom) {
        return getComputedStyle(document.documentElement).getPropertyValue(nom).trim();
    }

    function dessinerNuanciers() {
        document.querySelectorAll('[data-swatches]').forEach(function (conteneur) {
            conteneur.textContent = '';
            conteneur.getAttribute('data-swatches').split(',').forEach(function (nom) {
                const valeur = lireToken(nom);
                const carte = document.createElement('div');
                carte.className = 'sg-swatch';
                const pastille = document.createElement('div');
                pastille.className = 'sg-swatch__chip';
                pastille.style.background = 'var(' + nom + ')';
                const meta = document.createElement('div');
                meta.className = 'sg-swatch__meta';
                const titre = document.createElement('div');
                titre.className = 'sg-swatch__name';
                titre.textContent = nom.replace('--hp-', '');
                const code = document.createElement('div');
                code.className = 'sg-swatch__value';
                code.textContent = valeur;
                meta.append(titre, code);
                carte.append(pastille, meta);
                conteneur.appendChild(carte);
            });
        });
    }

    function dessinerGraphiques() {
        if (!window.Chart || !window.HPCharts) {
            return;
        }
        window.HPCharts.appliquer();
        graphiques.forEach(function (g) { g.destroy(); });
        graphiques.length = 0;

        const heures = Array.from({ length: 25 }, function (_, h) { return h + ' h'; });
        // Données d'exemple (forme de courbe journalière), sans valeur métier.
        const noeudA = heures.map(function (_, h) { return 34 - 9 * Math.sin((h - 3) / 24 * 2 * Math.PI) - (h >= 7 && h <= 10 ? 6 : 0); });
        const noeudB = heures.map(function (_, h) { return 26 - 7 * Math.sin((h - 4) / 24 * 2 * Math.PI) - (h >= 18 && h <= 21 ? 4 : 0); });
        const s1 = window.HPCharts.serie(0);
        const s2 = window.HPCharts.serie(1);

        graphiques.push(new window.Chart(document.getElementById('sgLine'), {
            type: 'line',
            data: {
                labels: heures,
                datasets: [
                    { label: 'Nœud J-12', data: noeudA, borderColor: s1, backgroundColor: window.HPCharts.transparence(s1, 0.08), fill: true },
                    { label: 'Nœud J-48', data: noeudB, borderColor: s2, backgroundColor: s2 },
                ],
            },
            options: {
                scales: {
                    y: { title: { display: true, text: 'Pression (m)' }, suggestedMin: 0 },
                    x: { ticks: { maxTicksLimit: 9 } },
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            label: function (ctx) { return ctx.dataset.label + ' : ' + window.HPCharts.nombre(ctx.parsed.y, 1) + ' m'; },
                        },
                    },
                },
            },
        }));

        graphiques.push(new window.Chart(document.getElementById('sgBar'), {
            type: 'bar',
            data: {
                labels: ['Sous-pression', 'Surpression', ['Vitesse', 'hors plage'], 'Avertissements'],
                datasets: [{ label: 'Nombre d\'éléments', data: [370, 0, 494, 494], backgroundColor: window.HPCharts.serie(0) }],
            },
            options: {
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true } },
            },
        }));
    }

    document.getElementById('sgToggleTheme').addEventListener('click', function () {
        const racine = document.documentElement;
        const sombre = racine.getAttribute('data-bs-theme') === 'dark';
        racine.setAttribute('data-bs-theme', sombre ? 'light' : 'dark');
        this.innerHTML = sombre
            ? '<i class="fas fa-circle-half-stroke" aria-hidden="true"></i> Aperçu mode sombre'
            : '<i class="fas fa-circle-half-stroke" aria-hidden="true"></i> Revenir au mode clair';
        dessinerNuanciers();
        dessinerGraphiques();
    });

    dessinerNuanciers();
    dessinerGraphiques();
})();
