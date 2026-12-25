"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-03-27
Date de modification : 2026-12-25
Objet : Ouverture d'un réseau EPANET et calcul hydraulique. Chaque ouverture travaille sur une copie
        privée du modèle, et une erreur d'EPANET arrête le calcul au lieu de produire un résultat faux.
        Le réseau ouvert est toujours en unités métriques : m, mm, m/s, kW (ADR 0012).
"""

import hashlib
import os
import re
import shutil
import tempfile
import time
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from epyt.epanet import epanet

from core import memoire_calculs
from core.controle_modele import exiger_modele_accepte
from core.echec_calcul import expliquer
from core.inp_parser import MARQUE_RESTITUTION, UNITES_US

UNSUPPORTED_SECTIONS = {"[VSD_PUMPS]"}


ESSAIS_CALCUL = 3
# Erreurs qui invalident le calcul : exécution (101 à 110), réseau incomplet ou mal relié (223 à 233)
# et fichiers (301 à 309) ; manuel EPANET 2.2, annexe B.
_ERREUR_CALCUL = re.compile(r'\berror (10[1-9]|110|22[3-7]|233|30[1-9])\b', re.IGNORECASE)

KW_PAR_CH = 0.7457   # valeur utilisée par EPANET
# Codes du toolkit EPANET 2.3
_PUISSANCE_POMPE, _POMPE_A_PUISSANCE, _UNITE_PRESSION, _METRES, _DUREE = 18, 0, 25, 2, 0


_RESTITUTION = re.compile(rf'^\s*{MARQUE_RESTITUTION}\s+(\d+)', re.MULTILINE)
_LECTURES = {   # grandeur EPyT : (nœud ou lien, code du toolkit EPANET 2.3)
    'Pressure': ('noeud', 11), 'Demand': ('noeud', 9), 'Head': ('noeud', 10),
    'DemandDeficit': ('noeud', 27), 'DemandRequested': ('noeud', 32), 'DemandDelivered': ('noeud', 31),
    'Flow': ('lien', 8), 'Velocity': ('lien', 9), 'Energy': ('lien', 13),
}
_GRANDEURS_COURANTES = ('Pressure', 'Flow', 'Velocity', 'Demand', 'Head', 'DemandRequested', 'DemandDelivered', 'DemandDeficit')


class ErreurCalculEpanet(RuntimeError):
    """EPANET n'a pas pu mener le calcul hydraulique à son terme."""


def _sans_sections_ignorees(fichier_inp: str):
    """(texte, sections retirées) : sections propres à HydroPilot qu'EPANET refuse."""
    out, removed_sections, skipping = [], [], False
    for line in Path(fichier_inp).read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            skipping = stripped.upper() in UNSUPPORTED_SECTIONS
            if skipping:
                removed_sections.append(stripped.upper())
        if not skipping:
            out.append(line)
    return "".join(out), removed_sections


def _copie_privee(fichier_inp: str):
    """(copie, dossier, sections retirées).

    EPyT écrit ses fichiers de travail (<nom>_temp.inp, .txt, .bin) à côté du modèle ouvert : deux
    ouvertures simultanées du même fichier s'écrasent, et ces restes passeraient pour des modèles du projet.
    """
    dossier = tempfile.mkdtemp(prefix="hp_reseau_")
    copie = Path(dossier) / Path(fichier_inp).name
    texte, removed_sections = _sans_sections_ignorees(fichier_inp)
    if removed_sections:
        copie.write_text(texte, encoding="utf-8")
    else:
        shutil.copyfile(fichier_inp, copie)
    return str(copie), dossier, removed_sections


def _en_unites_metriques(wn) -> None:
    """Passe le réseau ouvert en unités métriques et rétablit la puissance des pompes (ADR 0012).

    EPANET 2.3 garde la puissance en chevaux mais la relit comme des kW dans un modèle métrique : une pompe
    de 10 kW en fournit 13,4. Un modèle déjà métrique en est atteint aussi.
    """
    api = wn.api
    pompes = {}
    nombre_liens = int(api.ENgetcount(wn.ToolkitConstants.EN_LINKCOUNT))
    for i in range(1, nombre_liens + 1):
        if api.ENgetlinktype(i) == wn.ToolkitConstants.EN_PUMP and api.ENgetpumptype(i) == _POMPE_A_PUISSANCE:
            pompes[i] = float(api.ENgetlinkvalue(i, _PUISSANCE_POMPE))
    if wn.getFlowUnits() in UNITES_US:
        api.ENsetflowunits(wn.ToolkitConstants.EN_CMH)
    if int(api.ENgetoption(_UNITE_PRESSION)) != _METRES:
        api.ENsetoption(_UNITE_PRESSION, _METRES)
    for i, chevaux in pompes.items():
        api.ENsetlinkvalue(i, _PUISSANCE_POMPE, chevaux * KW_PAR_CH)


def pompes_a_puissance_seule(wn) -> list:
    """Pompes décrites par leur seule puissance (POWER), sans courbe hauteur-débit."""
    api, pompe = wn.api, wn.ToolkitConstants.EN_PUMP
    return [str(nom) for i, nom in enumerate(wn.getLinkNameID(), start=1)
            if api.ENgetlinktype(i) == pompe and api.ENgetpumptype(i) == _POMPE_A_PUISSANCE]


def charger_reseau(fichier_inp: str):
    """Charge un réseau EPANET depuis un fichier .inp."""
    if not os.path.exists(fichier_inp):
        raise FileNotFoundError(f"Fichier introuvable: {fichier_inp}")
    if os.path.getsize(fichier_inp) == 0:
        raise ValueError(f"Fichier .inp vide: {fichier_inp}")

    inp_for_epanet, dossier, removed_sections = _copie_privee(fichier_inp)

    # Evite le spam console EPyT (bannière load/unload) et valide le chargement réel.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            exiger_modele_accepte(inp_for_epanet)
            wn = epanet(inp_for_epanet, display_msg=False)
        except BaseException:
            shutil.rmtree(dossier, ignore_errors=True)
            raise
        fermer = wn.unload

        def fermer_et_nettoyer():
            try:
                fermer()
            finally:
                shutil.rmtree(dossier, ignore_errors=True)

        wn.unload = fermer_et_nettoyer
        load_errors = []
        for w in caught:
            msg = str(w.message).strip()
            if not msg:
                continue
            low = msg.lower()
            if "error 302" in low or "cannot open input file" in low:
                load_errors.append(msg)

    # Probe unique pour éviter une cascade de warnings 102 plus tard.
    try:
        node_ids = wn.getNodeNameID()
    except Exception as exc:
        try:
            wn.unload()
        except Exception:
            pass
        raise ValueError(f"Échec de chargement EPANET pour '{fichier_inp}'.") from exc

    if not node_ids:
        try:
            wn.unload()
        except Exception:
            pass
        extra = f" Détail: {load_errors[0]}" if load_errors else ""
        if removed_sections:
            extra += f" Sections ignorées: {', '.join(removed_sections)}."
        raise ValueError(f"Échec de chargement EPANET pour '{fichier_inp}'.{extra}")

    try:
        _en_unites_metriques(wn)
    except BaseException:
        wn.unload()
        raise
    wn.hp_restitution_s = restitution_du_modele(fichier_inp)
    wn.hp_modele = hashlib.sha256(Path(fichier_inp).read_bytes()).hexdigest()
    return wn


def restitution_du_modele(fichier_inp) -> int:
    """Écart entre deux instants gardés, en secondes ; 0 (tout modèle du client) pour les garder tous."""
    trouve = _RESTITUTION.search(Path(fichier_inp).read_text(encoding='utf-8', errors='ignore'))
    return int(trouve.group(1)) if trouve else 0


def _series_espacees(wn, grandeurs, espace_s, rangs=None, tout_lire=False):
    """Comme getComputedHydraulicTimeSeries, en ne gardant qu'un instant tous les « espace_s » et le dernier.

    « rangs » : {'noeud': …, 'lien': …}, rangs (à partir de 0) des seuls éléments à garder.
    Seuls les instants gardés sont lus : un calcul à 1 minute en écarte quatorze sur quinze.
    """
    duree = int(wn.api.ENgettimeparam(_DUREE))
    rangs = {'noeud': slice(None), 'lien': slice(None), **(rangs or {})}
    lecture = {'noeud': wn.api.ENgetnodevalues, 'lien': wn.api.ENgetlinkvalues}
    instants, valeurs = [], {g: [] for g in grandeurs}
    wn.api.ENopenH()
    try:
        wn.api.ENinitH(0)
        suite = 1
        while suite > 0:
            t = wn.api.ENrunH()
            # À lire avant ENnextH, qui avance déjà les réservoirs vers l'instant suivant.
            lues = {g: np.array(lecture[_LECTURES[g][0]](_LECTURES[g][1]))[rangs[_LECTURES[g][0]]]
                    for g in grandeurs} if tout_lire or t % espace_s == 0 or t >= duree else None
            suite = wn.api.ENnextH()
            if suite <= 0 and lues is None:
                break
            if t % espace_s == 0 or suite <= 0:
                instants.append(t)
                for g in grandeurs:
                    valeurs[g].append(lues[g])
    finally:
        wn.api.ENcloseH()
    if lues is None and suite <= 0:   # calcul arrêté avant la fin prévue : son dernier instant n'a pas été lu
        return _series_espacees(wn, grandeurs, espace_s, rangs, tout_lire=True)
    return SimpleNamespace(Time=np.array(instants), **{g: np.array(v) for g, v in valeurs.items()})


def calculer_series(wn, grandeurs, rangs=None):
    """Comme _calculer, mais un calcul déjà fait sur un modèle identique est rendu depuis la mémoire.

    Active seulement pendant un travail (core.memoire_calculs). Toutes les grandeurs courantes sont alors lues
    en une fois : la demande livrée et les pressions d'un scénario viennent du même calcul.
    """
    if rangs is not None or not memoire_calculs.active():
        return _calculer(wn, grandeurs, rangs)
    cle = memoire_calculs.empreinte(wn)
    garde = memoire_calculs.lire(cle, grandeurs)
    if garde is None:
        toutes = list(dict.fromkeys([*_GRANDEURS_COURANTES, *grandeurs]))
        series, messages = _calculer(wn, toutes)
        memoire_calculs.garder(cle, {g: np.array(getattr(series, g)) for g in ('Time', *toutes)}, messages)
        garde = memoire_calculs.lire(cle, grandeurs)
    return SimpleNamespace(**garde[0]), garde[1]


def _calculer(wn, grandeurs, rangs=None):
    """(séries, avertissements) du calcul hydraulique ; ErreurCalculEpanet s'il n'aboutit pas.

    EPyT signale une erreur d'EPANET par un simple avertissement et rend quand même des valeurs
    sans signification (pression = -altitude). Une erreur de fichier peut être passagère : on réessaie.
    Avec « rangs », tous les pas de calcul sont rendus, pour ces seuls éléments (voir _series_espacees).
    """
    erreurs = []
    for essai in range(ESSAIS_CALCUL):
        if essai:
            time.sleep(0.3 * essai)
        with warnings.catch_warnings(record=True) as captures:
            warnings.simplefilter("always")
            espace_s = getattr(wn, 'hp_restitution_s', 0)
            if rangs is not None:
                series = _series_espacees(wn, grandeurs, 1, rangs)
            elif espace_s:
                series = _series_espacees(wn, grandeurs, espace_s)
            else:
                series = wn.getComputedHydraulicTimeSeries(grandeurs)
        messages = [str(w.message).strip() for w in captures if str(w.message).strip()]
        # La première erreur est la cause ; les suivantes (103…) en découlent.
        erreurs = list(dict.fromkeys(m for m in messages if _ERREUR_CALCUL.search(m)))
        if not erreurs:
            return series, messages
        if not any(re.search(r'error 30', m, re.IGNORECASE) for m in erreurs):
            break
    raise ErreurCalculEpanet(expliquer(wn, erreurs[0]))


def lancer_simulation(wn):
    """Lance une simulation hydraulique et retourne les résultats instantanés + temporels."""
    data, warning_messages = calculer_series(wn, ["Pressure", "Flow", "Velocity"])

    node_ids = wn.getNodeNameID()
    link_ids = wn.getLinkNameID()
    pressure_last = data.Pressure[-1]
    flow_last = data.Flow[-1]
    velocity_last = data.Velocity[-1]
    time_seconds = [float(t) for t in data.Time]
    time_hours = [t / 3600.0 for t in time_seconds]

    node_pressure = {
        node_id: float(pressure_last[idx])
        for idx, node_id in enumerate(node_ids)
    }
    node_pressure_ts = {
        node_id: [float(v) for v in data.Pressure[:, idx]]
        for idx, node_id in enumerate(node_ids)
    }
    link_flow = {
        link_id: float(flow_last[idx])
        for idx, link_id in enumerate(link_ids)
    }
    link_velocity = {
        link_id: float(velocity_last[idx])
        for idx, link_id in enumerate(link_ids)
    }
    link_flow_ts = {
        link_id: [float(v) for v in data.Flow[:, idx]]
        for idx, link_id in enumerate(link_ids)
    }
    link_velocity_ts = {
        link_id: [float(v) for v in data.Velocity[:, idx]]
        for idx, link_id in enumerate(link_ids)
    }

    return {
        "time": {"seconds": time_seconds, "hours": time_hours},
        "node": {"pressure": node_pressure, "pressure_ts": node_pressure_ts},
        "link": {
            "flowrate": link_flow,
            "flowrate_ts": link_flow_ts,
            "velocity": link_velocity,
            "velocity_ts": link_velocity_ts,
        },
        "warnings": warning_messages,
    }
