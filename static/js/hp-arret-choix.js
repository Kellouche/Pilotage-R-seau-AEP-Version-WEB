/*
 * Projet : HydroPilot SaaS (AEP)
 * Auteur : Dr Abdelhakim KELLOUCHE
 * Date de création : 2026-12-25
 * Date de modification : 2026-12-26
 * Objet : Page « Arrêt d'ouvrage » : recherche d'un ouvrage par son nom ou son genre, au-dessus du plan. Un choix
 *         l'ajoute aux ouvrages à arrêter ou l'en retire, et le plan le montre. Seul accès au clavier, et seul
 *         moyen de choisir quand le modèle n'a pas de coordonnées.
 */
(function () {
    'use strict';

    var A = window.HPArret, VISIBLES = 40;

    function simple(t) { return String(t).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }

    /* Ouvrages dont le nom contient le texte (nom exact, puis début du nom, puis le reste) ; ensuite ceux dont le genre
       commence par ce texte : « pompe » les donne toutes. « permis » : genres possibles, ou null pour tous. */
    function trouver(ouvrages, texte, permis) {
        var t = simple(texte).trim(), rangs = [[], [], [], []];
        if (!t) { return []; }
        ouvrages.forEach(function (o) {
            if (permis && permis.indexOf(o.genre) < 0) { return; }
            var id = simple(o.id), noms = A.GENRES[o.genre].map(simple), place = id.indexOf(t);
            if (id === t || noms[0] + ' ' + id === t) { rangs[0].push(o); } else if (place === 0) { rangs[1].push(o); } else if (place > 0) { rangs[2].push(o); } else if (noms.some(function (n) { return n.indexOf(t) === 0; }) || (noms[0] + ' ' + id).indexOf(t) === 0) { rangs[3].push(o); }
        });
        return rangs[0].concat(rangs[1], rangs[2], rangs[3]);
    }

    /* o : { ouvrages, permis(), choisis(), choisir(ouvrage), textes }. Rend { element, viser() } : viser() place le curseur dans le champ. */
    function creer(o) {
        var boite = document.createElement('div'), vise = 0, vus = [], dit = o.textes || { invite: 'Rechercher un ouvrage', nom: 'Rechercher un ouvrage à arrêter', liste: 'Ouvrages trouvés', rien: 'Aucun ouvrage de ce nom' };
        boite.className = 'ao-recherche';
        boite.innerHTML = '<i class="fas fa-magnifying-glass" aria-hidden="true"></i><input type="search" class="form-control form-control-sm" id="aoRecherche" autocomplete="off" spellcheck="false" placeholder="' + dit.invite + '" aria-label="' + dit.nom + '" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="aoTrouves">'
            + '<ul class="ao-recherche__liste" id="aoTrouves" role="listbox" aria-label="' + dit.liste + '" hidden></ul>';
        var champ = boite.querySelector('input'), liste = boite.querySelector('ul');

        function fermer() { liste.hidden = true; champ.setAttribute('aria-expanded', 'false'); champ.removeAttribute('aria-activedescendant'); }
        function marquer() {
            liste.querySelectorAll('[data-rang]').forEach(function (li, k) { li.classList.toggle('vise', k === vise); });
            var li = liste.querySelector('.vise');
            if (li) { champ.setAttribute('aria-activedescendant', li.id); li.scrollIntoView({ block: 'nearest' }); } else { champ.removeAttribute('aria-activedescendant'); }
        }
        function remplir() {
            var tous = trouver(o.ouvrages, champ.value, o.permis()), retenus = o.choisis();
            if (!champ.value.trim()) { fermer(); return; }
            vus = tous.slice(0, VISIBLES);
            liste.innerHTML = vus.map(function (x, k) {
                var pris = retenus.indexOf(x.cle) >= 0;
                return '<li role="option" id="aoTrouve' + k + '" data-rang="' + k + '" aria-selected="' + pris + '"' + (x.arrete ? ' class="est-arrete"' : '') + '><i class="' + (pris ? 'fas fa-square-check' : 'far fa-square') + '" aria-hidden="true"></i><span>' + A.esc(A.nom(x))
                    + '<small>' + (x.arrete ? 'Déjà à l\'arrêt dans le modèle' : A.esc(A.detail(x))) + '</small></span></li>';
            }).join('') + (tous.length > VISIBLES ? '<li class="ao-recherche__note">' + A.nb(tous.length - VISIBLES) + ' autres : précisez la recherche</li>' : '') + (vus.length ? '' : '<li class="ao-recherche__note">' + dit.rien + '</li>');
            liste.hidden = false;
            champ.setAttribute('aria-expanded', 'true');
            marquer();
        }
        function prendre(k) {
            if (!vus[k]) { return; }
            fermer();
            champ.focus();
            champ.select();   // le nom suivant remplace celui-ci dès la première lettre
            o.choisir(vus[k]);
        }
        champ.addEventListener('input', function () { vise = 0; remplir(); });
        champ.addEventListener('click', function () { if (liste.hidden) { remplir(); } });
        champ.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                if (liste.hidden) { remplir(); return; }
                vise = Math.max(0, Math.min(vus.length - 1, vise + (e.key === 'ArrowDown' ? 1 : -1)));
                marquer();
            } else if (e.key === 'Enter') {
                e.preventDefault();   // jamais l'envoi du formulaire
                if (liste.hidden) { remplir(); } else { prendre(vise); }
            } else if (e.key === 'Escape' && !liste.hidden) { e.preventDefault(); fermer(); }
        });
        liste.addEventListener('pointerdown', function (e) { e.preventDefault(); });   // le champ garde le curseur
        liste.addEventListener('click', function (e) { var li = e.target.closest('[data-rang]'); if (li) { vise = +li.dataset.rang; prendre(vise); } });
        champ.addEventListener('blur', fermer);
        return { element: boite, viser: function () { champ.focus(); champ.select(); } };
    }

    window.HPArretChoix = { creer: creer, trouver: trouver };
}());
