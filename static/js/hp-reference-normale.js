/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-26
 * Date de modification : 2026-12-26
 * Objet : Simulation normale exigée par « Arrêt d'ouvrage » et « Incendie » (ADR 0028) : son état, son lancement accepté
 *         par l'utilisateur et le suivi de son calcul. Appels au serveur communs aux deux pages.
 */
(function () {
    'use strict';

    var A = window.HPArret, esc = A.esc, SUIVI_MS = 2500, EN_COURS = ['running', 'queued', 'pending'];

    async function appeler(url, corps) {
        var reponse = await fetch(url, corps ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) } : undefined);
        var lu = await reponse.json().catch(function () { return {}; });
        if (!reponse.ok) { var e = new Error(lu.error || 'Le serveur n\'a pas répondu correctement. Réessayez.'); e.lu = lu; throw e; }
        return lu;
    }

    /* o : { zone, projet, adresse, verbe (« comparer »), change() }. « lu » : dernier état donné par le serveur, null avant le premier. */
    function creer(o) {
        var suivi = null, moi = { lu: null };

        moi.dessiner = function () {
            var r = moi.lu, l = r.lancement, proposer = r.etat === 'perimee' || r.etat === 'absente', etats = {
                valable: ['ok', 'Valable', 'Calculée le ' + (r.date ? new Date(r.date).toLocaleDateString('fr-FR') : '–') + '. Demande du modèle, paramètres ordinaires, rien de changé depuis.'],
                perimee: ['warn', 'Plus valable', esc(r.raison) + ' Il faut une simulation du cas normal avant de ' + o.verbe + '.'],
                absente: ['warn', 'Absente', 'Ce projet n\'a pas encore de simulation du cas normal. Il en faut une avant de ' + o.verbe + '.'],
                en_cours: ['info', 'En cours', esc(r.message || 'La simulation de ce projet est en cours.') + ' Vous pourrez ' + o.verbe + ' dès qu\'elle sera terminée.']
            }[r.etat];
            o.zone.innerHTML = '<span class="hp-status hp-status--' + etats[0] + '">' + etats[1] + '</span><p>' + etats[2] + '</p>'
                + (!proposer ? '' : l ? '<p>Elle utilisera le profil du modèle et les paramètres ordinaires (pression minimale ' + A.seuil(l.pressure_min) + ').' + (r.etat === 'perimee' ? ' Elle remplacera les résultats affichés du projet.' : '') + '</p><button type="button" class="btn btn-outline-primary btn-sm" data-lancer-normale>Accepter et lancer la simulation normale</button>'
                    : '<p>' + esc(r.empechement) + '</p>')
                + (r.erreur ? '<p class="ao-erreur" role="alert">' + esc(r.erreur) + '</p>' : '');
        };
        moi.lancer = async function () {
            o.zone.querySelector('[data-lancer-normale]').disabled = true;
            try {
                await appeler('/run_simulation', { project_id: o.projet, config_overrides: moi.lu.lancement });
                moi.lu = Object.assign({}, moi.lu, { etat: 'en_cours', message: '', erreur: '' });
                moi.suivre();
            } catch (erreur) { moi.lu = Object.assign({}, moi.lu, { erreur: erreur.message }); }
            o.change();
        };
        moi.suivre = function () {
            window.clearTimeout(suivi);
            suivi = window.setTimeout(async function () {
                try {
                    var etat = await appeler('/simulation_status/' + encodeURIComponent(o.projet));
                    if (EN_COURS.indexOf(String(etat.status).toLowerCase()) < 0) {
                        moi.lu = (await appeler(o.adresse + '/reference')).reference;
                        if (moi.lu.etat === 'en_cours') { moi.suivre(); }
                        if (moi.lu.etat !== 'valable' && etat.status !== 'completed' && etat.message) { moi.lu.erreur = 'La simulation normale n\'a pas abouti : ' + etat.message; }
                    } else {
                        moi.lu = Object.assign({}, moi.lu, { etat: 'en_cours', message: 'Calcul à ' + Math.round(etat.progress || 0) + ' %.' });
                        moi.suivre();
                    }
                    o.change();
                } catch (_) { moi.suivre(); }   // coupure passagère : le suivi reprend
            }, SUIVI_MS);
        };
        o.zone.addEventListener('click', function (e) { if (e.target.closest('[data-lancer-normale]')) { moi.lancer(); } });
        return moi;
    }

    window.HPReference = { appeler: appeler, creer: creer };
}());
