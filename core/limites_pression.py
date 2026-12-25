"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Deux limites de pression distinctes : la pression maximale de service (protège l'abonné) et la
        pression nominale des conduites (PN, protège le tuyau ; saisie par l'utilisateur, absente du format
        EPANET). Sépare les nœuds desservis des points sans abonné, repère les altitudes douteuses et
        rédige les avertissements repris tels quels par l'atelier, les résultats, la note et les rapports.
"""

from pathlib import Path

import numpy as np

from core.donnees_terrain import nombre, sections_inp
from core.epanet_interface import calculer_series, charger_reseau, pompes_a_puissance_seule
from core.inp_parser import unites_modele
from core.modele_inp import UNITES_PAR_LS

PN_BARS = (6, 10, 16, 20, 25)
M_PAR_BAR = 10.197             # hauteur d'eau équivalente à 1 bar
UNITES_PRESSION = {'PSI': (0.70307, 'psi'), 'KPA': (0.10197, 'kPa'), 'BAR': (M_PAR_BAR, 'bar'), 'FEET': (0.3048, 'pieds'), 'METERS': (1.0, 'm')}
PRESSION_REQUISE_MIN_M = 1.0   # EPANET écrit 0,1 quand l'auteur du modèle n'a rien choisi : ce n'est pas une pression de service
ECART_PDA_M = 0.1              # écart minimal entre pressions minimale et requise admis par EPANET (erreur 208 en dessous)
DEMANDE_NULLE_LS = 1e-6
ALTITUDE_VOISINE_MIN_M = 20.0  # un nœud à 0 m n'est douteux que si le reste du réseau est nettement plus haut
PART_CONSEIL = 0.10            # à partir de cette part de nœuds desservis, la limite elle-même est à revoir
LISTE_MAX = 50
PRESSION_IMPOSSIBLE_M = 100 * M_PAR_BAR   # 100 bar : plus haute classe de pression des tuyaux en fonte (EN 545, C100)


def _fr(valeur, chiffres=0) -> str:
    return f'{valeur:,.{chiffres}f}'.replace(',', '\u202f').replace('.', ',')


def _noms(elements, maximum=3) -> str:
    noms = [str(e) for e in elements[:maximum]]
    if len(elements) > maximum:
        return ', '.join(noms) + f' et {_fr(len(elements) - maximum)} autre' + ('s' if len(elements) - maximum > 1 else '')
    return ' et '.join([', '.join(noms[:-1]), noms[-1]]) if len(noms) > 1 else ''.join(noms)


def lire_pn(valeur) -> int | None:
    """PN choisie dans l'atelier ; None si elle est inconnue ou hors de la liste proposée."""
    pn = nombre(valeur)
    return int(pn) if pn in PN_BARS else None


def _options_pression(inp_path) -> tuple[str, dict]:
    """(unité de pression du fichier, {REQUIRED, MINIMUM, EXPONENT}) lus dans [OPTIONS] ; clés absentes du fichier omises."""
    unite, lues = 'PSI' if unites_modele(inp_path)[1] else 'METERS', {}
    for mots in sections_inp(inp_path).get('OPTIONS', []):
        cle = [m.upper() for m in mots]
        if cle[0] == 'PRESSURE' and len(cle) > 1 and cle[1] in UNITES_PRESSION:
            unite = cle[1]
        elif len(cle) > 2 and (cle[1] == 'PRESSURE' and cle[0] in ('REQUIRED', 'MINIMUM') or cle[:2] == ['PRESSURE', 'EXPONENT']):
            valeur = nombre(mots[2])
            if valeur is not None:
                lues['EXPONENT' if cle[1] == 'EXPONENT' else cle[0]] = valeur
    return unite, lues


def parametres_pda(inp_path, seuil_service) -> dict:
    """Demande dépendante de la pression d'un scénario « source seule » : {pmin, preq, pexp, du_modele, note} (ADR 0019).

    Preq est la pression minimale du projet. Pmin et l'exposant sont ceux du fichier, à défaut ceux d'EPANET (0 m et 0,5).
    EPANET refuse (erreur 208) un Preq qui ne dépasse pas Pmin d'au moins 0,1 et resterait alors en demande imposée.
    """
    unite, lues = _options_pression(inp_path)
    preq, pmin, pexp, du_modele, note = float(seuil_service), 0.0, 0.5, [], None
    minimum = round(lues.get('MINIMUM', 0) * UNITES_PRESSION[unite][0], 2)
    if minimum > 0 and preq >= minimum + ECART_PDA_M:
        pmin = minimum
        du_modele.append('pmin')
    elif minimum > 0:
        note = f'La pression minimale du fichier EPANET ({_fr(minimum, 1)} m) atteint celle du projet : 0 m est retenu.'
    if lues.get('EXPONENT', 0) > 0:
        pexp = lues['EXPONENT']
        du_modele.append('pexp')
    if preq < ECART_PDA_M:
        preq = ECART_PDA_M
        note = 'Pression requise de 0,1 m : le plus petit écart admis par EPANET.'
    return {'pmin': pmin, 'preq': preq, 'pexp': pexp, 'du_modele': du_modele, 'note': note}


def pression_requise_du_modele(inp_path) -> dict | None:
    """Pression requise écrite dans le fichier (REQUIRED PRESSURE, EPANET 2.2) : {metres, texte} ; None si elle est absente."""
    unite, lues = _options_pression(inp_path)
    requise = lues.get('REQUIRED')
    facteur, symbole = UNITES_PRESSION[unite]
    metres = round((requise or 0) * facteur, 1)
    if metres < PRESSION_REQUISE_MIN_M:
        return None
    texte = f'{_fr(metres, 0 if metres == int(metres) else 1)} m'
    return {'metres': metres, 'texte': texte if unite == 'METERS' else f'{texte} ({f"{requise:g}".replace(".", ",")} {symbole})'}


def altitudes_douteuses(inp_path) -> dict | None:
    """Jonctions à 0 m dans un réseau nettement plus haut : {noeuds, autres_m} ; None s'il n'y en a pas."""
    metres = 0.3048 if unites_modele(inp_path)[1] else 1.0
    cotes = {m[0]: (nombre(m[1]) if len(m) > 1 else 0.0) for m in sections_inp(inp_path).get('JUNCTIONS', [])}
    nulles = [n for n, z in cotes.items() if z == 0]
    autres = [z * metres for z in cotes.values() if z]
    if not nulles or not autres:
        return None
    bas = float(np.percentile(autres, 5))
    return {'noeuds': nulles, 'autres_m': round(bas, 1)} if bas > ALTITUDE_VOISINE_MIN_M else None


def avertissement_altitude(altitudes, pressions=None) -> dict | None:
    """Avertissement sur les altitudes à 0 m, avant calcul (atelier) ou après (avec la pression obtenue)."""
    if not altitudes:
        return None
    noeuds = altitudes['noeuds']
    plusieurs = len(noeuds) > 1
    calculee = f" ({_fr(max(pressions))} m)" if pressions else ''
    return {
        'code': 'altitude', 'etat': 'warn',
        'titre': 'Altitudes à vérifier.' if plusieurs else 'Altitude à vérifier.',
        'texte': f"{_noms(noeuds)} {'sont' if plusieurs else 'est'} à 0 m dans le modèle, alors que presque tout le réseau est "
                 f"au-dessus de {_fr(altitudes['autres_m'])} m : {'leur pression' if plusieurs else 'sa pression'}{calculee} n'est pas "
                 f"fiable. Corrigez {'ces altitudes' if plusieurs else 'cette altitude'} dans le fichier EPANET.",
    }


def _avertissement_impossible(impossible) -> dict:
    """Pression qu'aucune conduite ne supporte : c'est le modèle qui est en cause, pas le réseau."""
    k, pompes = impossible['nombre'], impossible['pompes_puissance']
    texte = (f"{_fr(k)} point{'s' if k > 1 else ''} au-dessus de {_fr(PRESSION_IMPOSSIBLE_M)} m (100 bar), jusqu'à "
             f"{_fr(impossible['max_m'], 1)} m ({impossible['id']}) : aucune conduite d'eau potable ne supporte une telle pression, "
             "ce résultat n'est pas physique. ")
    if pompes:
        plusieurs = len(pompes) > 1
        texte += (f"{'Les pompes' if plusieurs else 'La pompe'} {_noms(pompes)} {'sont décrites' if plusieurs else 'est décrite'} "
                  "par une puissance seule : la hauteur calculée grandit alors sans limite quand le débit devient très faible. "
                  "Remplacez cette puissance par la courbe du constructeur.")
    else:
        texte += 'Vérifiez les unités, les courbes de pompe et les altitudes du modèle.'
    return {'code': 'impossible', 'etat': 'crit', 'titre': 'Pression impossible.', 'texte': texte}


def _avertissements(bloc) -> list:
    messages = [avertissement_altitude(bloc['altitudes'], bloc.get('altitudes_pressions'))]
    if bloc.get('impossible'):
        messages.append(_avertissement_impossible(bloc['impossible']))
    pn, seuil, n = bloc['pn'], bloc['seuil_max_m'], bloc['desservis_dessus']
    if n:
        texte = (f"{_fr(n)} nœud{'s' if n > 1 else ''} desservi{'s' if n > 1 else ''} sur {_fr(bloc['desservis'])} "
                 f"dépasse{'nt' if n > 1 else ''} {_fr(seuil)} m, jusqu'à {_fr(bloc['desservis_max']['max_m'], 1)} m "
                 f"({bloc['desservis_max']['id']}).")
        # Une pression impossible ne se règle pas en relevant la limite de service.
        if n >= PART_CONSEIL * bloc['desservis'] and bloc['desservis_max']['max_m'] <= PRESSION_IMPOSSIBLE_M:
            texte += (" Si votre réseau est conçu pour une pression plus élevée, modifiez la pression maximale dans les "
                      "paramètres ; sinon, une réduction de pression est à prévoir.")
        messages.append({'code': 'service', 'etat': 'warn', 'titre': 'Pression élevée chez les abonnés.', 'texte': texte})
    if not pn:
        messages.append({'code': 'pn_inconnue', 'etat': 'info', 'titre': 'Tenue des conduites non vérifiée.',
                         'texte': "La pression nominale (PN) n'est pas renseignée et un fichier EPANET ne la contient pas. "
                                  "Indiquez-la dans les paramètres pour contrôler les conduites."})
        return [m for m in messages if m]
    k = pn['nb_dessus']
    if k:
        messages.append({'code': 'conduites', 'etat': 'crit', 'titre': 'Pression nominale dépassée.',
                         'texte': f"{_fr(k)} conduite{'s' if k > 1 else ''} sur {_fr(pn['conduites'])} "
                                  f"dépasse{'nt' if k > 1 else ''} la limite PN{pn['bar']} ({_fr(pn['limite_m'])} m), jusqu'à "
                                  f"{_fr(pn['dessus'][0]['max_m'], 1)} m ({pn['dessus'][0]['id']}). Vérifiez la classe de "
                                  f"{'ces conduites' if k > 1 else 'cette conduite'} ou réduisez la pression."})
    else:
        messages.append({'code': 'conduites_ok', 'etat': 'ok', 'titre': f"Conduites conformes à PN{pn['bar']}.",
                         'texte': f"Aucune ne dépasse {_fr(pn['limite_m'])} m, hors coups de bélier."})
    if seuil > pn['limite_m']:
        messages.append({'code': 'limites', 'etat': 'warn', 'titre': 'Limites incohérentes.',
                         'texte': f"La pression maximale de service ({_fr(seuil)} m) dépasse ce que supportent des conduites "
                                  f"PN{pn['bar']} ({_fr(pn['limite_m'])} m). Abaissez-la dans les paramètres."})
    return [m for m in messages if m]


def completer_rapports(chemins, bloc) -> None:
    """Ajoute les avertissements à la fin des rapports texte du calcul (décision, audit hydraulique)."""
    pn = bloc['pn']
    lignes = ['', '=' * 72, 'Limites de pression et avertissements',
              f"- Pression maximale de service : {_fr(bloc['seuil_max_m'])} m",
              '- Pression nominale des conduites : ' + (f"PN{pn['bar']} ({_fr(pn['limite_m'])} m)" if pn else 'non renseignée'),
              f"- Nœuds desservis au-dessus de la limite de service : {_fr(bloc['desservis_dessus'])} sur {_fr(bloc['desservis'])}",
              f"- Points sans abonné au-dessus de cette limite : {_fr(bloc['nb_sans_abonne'])}"]
    lignes += [f"- {m['titre']} {m['texte']}" for m in bloc['avertissements']]
    for chemin in chemins:
        if chemin and Path(str(chemin)).is_file():
            with Path(chemin).open('a', encoding='utf-8', newline='\n') as flux:
                flux.write('\n'.join(lignes) + '\n')


def controler_pressions(inp_path, seuil_max_m, pn_bar=None) -> dict:
    """Pressions maximales du calcul, rapportées aux deux limites ; valeurs lues dans EPANET, en mètres."""
    altitudes = altitudes_douteuses(inp_path)
    wn = charger_reseau(str(inp_path))
    try:
        noeuds, liens = [str(n) for n in wn.getNodeNameID()], [str(x) for x in wn.getLinkNameID()]
        jonctions = [int(i) - 1 for i in np.atleast_1d(wn.getNodeJunctionIndex())]
        bouts = [(int(a) - 1, int(b) - 1) for a, b in wn.getLinkNodesIndex()]
        types = [str(t).upper() for t in np.atleast_1d(wn.getLinkType())]
        par_ls = UNITES_PAR_LS[wn.getFlowUnits()]
        pompes_puissance = pompes_a_puissance_seule(wn)
        series, _ = calculer_series(wn, ['Pressure', 'Demand'])
    finally:
        wn.unload()

    maxima = np.asarray(series.Pressure, float).max(axis=0)
    demandes = np.asarray(series.Demand, float).max(axis=0) / par_ls
    rang = {n: i for i, n in enumerate(noeuds)}
    douteux = [rang[n] for n in (altitudes or {}).get('noeuds', []) if n in rang]
    pressions_douteuses = [round(float(maxima[i]), 1) for i in douteux]
    maxima[douteux] = np.nan

    roles = {}
    for (amont, aval), genre in zip(bouts, types, strict=True):
        if genre == 'PUMP':
            roles[aval] = 'refoulement'
            roles.setdefault(amont, 'aspiration')
        elif genre in ('PRV', 'PSV', 'PBV', 'FCV', 'TCV', 'GPV'):
            roles.setdefault(amont, 'amont_vanne')

    def fiche(i):
        return {'id': noeuds[i], 'max_m': round(float(maxima[i]), 1)}

    fiables = [i for i in jonctions if np.isfinite(maxima[i])]
    desservis = [i for i in fiables if demandes[i] > DEMANDE_NULLE_LS]
    servis = set(desservis)
    sans = sorted((i for i in fiables if i not in servis and maxima[i] > seuil_max_m), key=lambda i: -maxima[i])
    dessus = sorted((i for i in desservis if maxima[i] > seuil_max_m), key=lambda i: -maxima[i])

    impossibles = [i for i in fiables if maxima[i] > PRESSION_IMPOSSIBLE_M]
    impossible = {**fiche(max(impossibles, key=lambda i: maxima[i])), 'nombre': len(impossibles),
                  'pompes_puissance': pompes_puissance} if impossibles else None

    pn = None
    if pn_bar:
        limite = pn_bar * M_PAR_BAR
        # Une conduite est jugée sur la plus forte pression de ses deux extrémités (nœuds douteux écartés).
        conduites = [(liens[k], a if not maxima[b] > maxima[a] else b)
                     for k, (a, b) in enumerate(bouts) if types[k] in ('PIPE', 'CVPIPE')]
        fortes = sorted(((c, i) for c, i in conduites if maxima[i] > limite), key=lambda x: -maxima[x[1]])
        pn = {'bar': int(pn_bar), 'limite_m': round(limite, 1), 'conduites': len(conduites), 'nb_dessus': len(fortes),
              'dessus': [{'id': c, 'noeud': noeuds[i], 'max_m': round(float(maxima[i]), 1)} for c, i in fortes[:LISTE_MAX]]}

    bloc = {
        'seuil_max_m': float(seuil_max_m), 'desservis': len(desservis), 'desservis_dessus': len(dessus),
        'desservis_max': fiche(max(desservis, key=lambda i: maxima[i])) if desservis else None,
        'plus_fortes': [fiche(i) for i in dessus[:LISTE_MAX]],
        'nb_sans_abonne': len(sans), 'non_desservis': [noeuds[i] for i in jonctions if demandes[i] <= DEMANDE_NULLE_LS],
        'sans_abonne': [{**fiche(i), 'role': roles.get(i, 'passage')} for i in sans[:LISTE_MAX]],
        'altitudes': altitudes, 'altitudes_pressions': pressions_douteuses, 'pn': pn,
    }
    if impossible:
        bloc['impossible'] = impossible
    bloc['avertissements'] = _avertissements(bloc)
    return bloc
