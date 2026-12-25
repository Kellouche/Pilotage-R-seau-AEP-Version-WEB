"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Calcul EPANET d'un réseau dont des ouvrages sont fermés entre deux instants (ADR 0028). La demande
        dépend de la pression, sans et avec l'arrêt. Pendant l'arrêt, aucune commande, règle ni courbe de
        marche du modèle ne peut rouvrir l'ouvrage ; à la remise en service, il reprend l'état qu'il a au même
        instant dans le calcul sans arrêt. Une fermeture qu'EPANET n'applique pas arrête le calcul.
"""

import warnings
from types import SimpleNamespace

import numpy as np

from core.echec_calcul import expliquer
from core.epanet_interface import ErreurCalculEpanet, charger_reseau
from core.modele_inp import UNITES_PAR_LS

HEURE_S = 3600
M3H_PAR_LS = 3.6
DEBIT_NUL_M3H = 0.05          # résidu admis dans un ouvrage fermé
DIAMETRE_FERME_MM = 0.1       # clapet anti-retour : EPANET refuse de changer son état, on le rétrécit
ESSAIS_SANS_EQUILIBRE = 10
ESSAIS_REPRISE = 200
AMORTISSEMENTS = (0.1, 10)    # reprises d'un instant sans équilibre, la seconde si la première ne suffit pas
# Codes du toolkit EPANET 2.3
_DIAMETRE, _ETAT, _REGLAGE, _COURBE_DE_MARCHE, _ETAT_POMPE = 0, 11, 12, 15, 16
_PRESSION, _FOURNI, _DEMANDE, _NIVEAU, _NIVEAU_MIN, _NIVEAU_MAX = 11, 31, 32, 8, 20, 21
_DEBIT = 8
_CLAPET, _TUYAU, _POMPE = 0, 1, 2
_DUREE, _PAS, _PAS_RAPPORT, _DEBUT_RAPPORT = 0, 1, 5, 6
_REINITIALISER_DEBITS = 10
_ESSAIS, _SANS_EQUILIBRE, _AMORTISSEMENT = 0, 14, 17
_CODES_SANS_EQUILIBRE = (1, 2)
_POMPE_ARRETEE = 2
_POMPE_BLOQUEE = (0, 1)        # arrêtée par EPANET faute de charge ou d'alimentation, pas par une commande


class ArretImpossible(ValueError):
    """L'arrêt demandé ne peut pas être calculé ; le message s'adresse à l'utilisateur."""


class ReseauArretable:
    """Réseau ouvert une fois, calculé autant de fois qu'il y a d'arrêts à comparer. À utiliser avec « with »."""

    def __init__(self, inp_path, pda, liens_vises):
        """« liens_vises » : tous les liens qui seront fermés dans un des arrêts."""
        self.inp, self.pda, self.vises = str(inp_path), pda, list(liens_vises)

    def __enter__(self):
        self.wn = charger_reseau(self.inp)
        try:
            self._preparer()
        except BaseException:
            self.wn.unload()
            raise
        return self

    def __exit__(self, *_):
        self.wn.unload()

    def _preparer(self):
        wn, api = self.wn, self.wn.api
        self.selon_pression = False
        self.points = [str(n) for n in wn.getNodeJunctionNameID()]
        rang_noeud = {str(n): i for i, n in enumerate(wn.getNodeNameID())}
        rang_lien = {str(n): i for i, n in enumerate(wn.getLinkNameID(), start=1)}
        self.rangs = np.array([rang_noeud[n] for n in self.points], dtype=int)
        self.liens = {n: rang_lien[n] for n in self.vises}
        self.m3h = M3H_PAR_LS / UNITES_PAR_LS[wn.getFlowUnits()]
        self.genre = {i: int(api.ENgetlinktype(i)) for i in self.liens.values()}
        self.diametre = {i: float(api.ENgetlinkvalue(i, _DIAMETRE)) for i, g in self.genre.items() if g == _CLAPET}
        self.marche = {i: int(api.ENgetlinkvalue(i, _COURBE_DE_MARCHE)) for i, g in self.genre.items() if g == _POMPE}
        self.arret_total = None
        if any(self.marche.values()):   # une courbe à zéro garde la pompe arrêtée à chaque pas
            api.ENaddpattern('HP_ARRET')
            self.arret_total = int(api.ENgetpatternindex('HP_ARRET'))
            api.ENsetpattern(self.arret_total, [0.0], 1)
        self.pompes = [int(i) for i in np.atleast_1d(wn.getLinkPumpIndex())] if wn.getLinkPumpCount() else []
        cuves = {int(i) for i in np.atleast_1d(wn.getNodeTankIndex())} if wn.getNodeTankCount() else set()
        self.a_reserve = bool(cuves)
        self.cuves_de = {i: [n for n in api.ENgetlinknodes(i) if n in cuves] for i in self.liens.values()}
        self.commandes = {}   # lien : commandes simples qui agissent sur lui
        for c in range(1, int(wn.getControlCount() or 0) + 1):
            lien = int(api.ENgetcontrol(c)[1])
            if lien in self.genre:
                self.commandes.setdefault(lien, []).append(c)
        api.ENsettimeparam(_DEBUT_RAPPORT, 0)
        api.ENsettimeparam(_PAS_RAPPORT, HEURE_S)
        if api.ENgetoption(_SANS_EQUILIBRE) < 0:   # le modèle demande l'arrêt du calcul : continuer, et signaler ces heures
            api.ENsetoption(_SANS_EQUILIBRE, ESSAIS_SANS_EQUILIBRE)
        if int(api.ENgettimeparam(_PAS)) > HEURE_S:
            api.ENsettimeparam(_PAS, HEURE_S)
        self.repos_bloquees = {}   # pompes bloquées par EPANET dans ce même calcul : {instant: {pompe}}
        self.repos = {}   # état des ouvrages visés dans le calcul sans arrêt : {instant: {lien: (ouvert, réglage)}}

    def demande_selon_pression(self):
        """Passe le réseau en demande dépendante de la pression ; avant cet appel, le modèle garde son propre mode."""
        self.wn.setDemandModel('PDA', self.pda['pmin'], self.pda['preq'], self.pda['pexp'])
        if self.wn.getDemandModel().DemandModelType != 'PDA':
            raise ErreurCalculEpanet('EPANET a refusé la demande dépendante de la pression.')
        self.selon_pression = True

    def garder(self, retenus):
        """Limite les calculs suivants aux jonctions retenues (masque)."""
        self.points = [n for n, garde in zip(self.points, retenus, strict=True) if garde]
        self.rangs = self.rangs[retenus]

    def _etat(self, lien):
        """(ouvert, réglage) commandé à cet instant. Une fermeture passagère d'EPANET (réservoir plein ou vide,
        pompe qui ne peut pas refouler) n'est pas une commande : l'ouvrage reste « ouvert »."""
        api = self.wn.api
        ouvert = api.ENgetlinkvalue(lien, _ETAT) > 0
        if not ouvert and self.genre[lien] == _POMPE:
            ouvert = int(api.ENgetlinkvalue(lien, _ETAT_POMPE)) != _POMPE_ARRETEE
        elif not ouvert and self.cuves_de[lien]:
            for n in self.cuves_de[lien]:
                niveau = api.ENgetnodevalue(n, _NIVEAU)
                ouvert = ouvert or any(abs(niveau - api.ENgetnodevalue(n, borne)) < 1e-3 for borne in (_NIVEAU_MIN, _NIVEAU_MAX))
        return ouvert, float(api.ENgetlinkvalue(lien, _REGLAGE))

    def _neutraliser(self, liens, actif):
        """Retire (ou rend) aux commandes du modèle la main sur ces ouvrages."""
        api = self.wn.api
        for i in liens:
            for c in self.commandes.get(i, []):
                api.ENsetcontrolenabled(c, 0 if actif else 1)
            if self.marche.get(i):
                api.ENsetlinkvalue(i, _COURBE_DE_MARCHE, self.arret_total if actif else self.marche[i])
            if i in self.diametre:
                api.ENsetlinkvalue(i, _DIAMETRE, DIAMETRE_FERME_MM if actif else self.diametre[i])

    def _rouvrir(self, liens, instant):
        api = self.wn.api
        self._neutraliser(liens, False)
        for i in liens:
            if self.genre[i] == _CLAPET:
                continue
            ouvert, reglage = self.repos[max(t for t in self.repos if t <= instant)][i]
            api.ENsetlinkvalue(i, _ETAT, 1 if ouvert else 0)
            if ouvert and self.genre[i] != _TUYAU and reglage > 0:
                api.ENsetlinkvalue(i, _REGLAGE, reglage)
        self._relancer_pompes(instant)

    def _equilibrer(self) -> tuple[int, bool]:
        """Calcule l'instant courant : (instant, équilibre trouvé). Une pompe décrite par sa seule puissance fait osciller EPANET
        quand l'eau manque ; il est alors relancé au même instant avec plus d'essais et un amortissement. Le calcul en
        demande imposée n'est pas repris : il doit rester celui de la simulation normale."""
        api = self.wn.api
        instant, code = int(api.ENrunH()), api.errcode
        if code in _CODES_SANS_EQUILIBRE and self.selon_pression:
            essais, amorti = api.ENgetoption(_ESSAIS), api.ENgetoption(_AMORTISSEMENT)
            api.ENsetoption(_ESSAIS, max(essais, ESSAIS_REPRISE))
            for valeur in AMORTISSEMENTS:
                api.ENsetoption(_AMORTISSEMENT, valeur)
                instant, code = int(api.ENrunH()), api.errcode
                if code not in _CODES_SANS_EQUILIBRE:
                    break
            api.ENsetoption(_ESSAIS, essais)
            api.ENsetoption(_AMORTISSEMENT, amorti)
        if code > 100:
            raise ErreurCalculEpanet(expliquer(self.wn, f'Error {code}'))
        return instant, code not in _CODES_SANS_EQUILIBRE

    def _bloquees(self) -> set:
        return {i for i in self.pompes if int(self.wn.api.ENgetlinkvalue(i, _ETAT_POMPE)) in _POMPE_BLOQUEE}

    def _relancer_pompes(self, instant):
        """Une pompe privée d'eau par l'arrêt peut rester bloquée dans EPANET après le retour de l'eau : son débit nul est
        alors une solution numérique, pas un fonctionnement. Elle est relancée si elle marche au même instant sans l'arrêt ; EPANET l'arrête de nouveau s'il le faut."""
        api = self.wn.api
        bloquees = {i: api.ENgetlinkvalue(i, _REGLAGE) for i in sorted(self._bloquees() - self.repos_bloquees[instant])}
        if not bloquees:
            return
        for i in bloquees:
            api.ENsetlinkvalue(i, _ETAT, 0)
        api.ENrunH()
        for i, vitesse in bloquees.items():
            api.ENsetlinkvalue(i, _ETAT, 1)
            if vitesse > 0:
                api.ENsetlinkvalue(i, _REGLAGE, vitesse)

    def calculer(self, heures, arretes=(), debut_h=0, fin_h=0):
        """Une ligne par heure et une colonne par point : pression la plus basse (m), eau demandée et fournie (m³).

        Les volumes sont cumulés sur les pas réels d'EPANET, plus courts qu'une heure s'il le faut. Un instant sans équilibre
        n'est pas compté (« ecartees ») ; une heure qui n'a aucun instant équilibré garde les valeurs d'EPANET (« douteuses »).
        """
        api = self.wn.api
        fermes = [self.liens[n] for n in arretes]
        if not fermes:
            self.repos, self.repos_bloquees = {}, {}
        a, b = int(debut_h * HEURE_S), int(fin_h * HEURE_S)
        duree, p = int(heures * HEURE_S), self.rangs
        r, brut = (SimpleNamespace(pression=np.full((heures, len(p)), np.inf), demande=np.zeros((heures, len(p))),
                                   fourni=np.zeros((heures, len(p))), debit={n: np.zeros(heures) for n in self.vises}) for _ in range(2))
        compte = np.zeros(heures)   # part de chaque heure calculée avec un équilibre
        api.ENsettimeparam(_DUREE, duree)
        ferme = False
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            api.ENopenH()
            try:
                api.ENinitH(_REINITIALISER_DEBITS)
                instant, suite = 0, 1
                while suite > 0 and instant < duree:
                    if fermes and a <= instant < b:
                        if not ferme:
                            self._neutraliser(fermes, True)
                            ferme = True
                        for i in fermes:   # à chaque pas : une règle du modèle a pu le rouvrir
                            if self.genre[i] != _CLAPET:
                                api.ENsetlinkvalue(i, _ETAT, 0)
                    elif ferme:
                        self._rouvrir(fermes, instant)
                        ferme = False
                    instant, equilibre = self._equilibrer()
                    h = instant // HEURE_S
                    pression = np.array(api.ENgetnodevalues(_PRESSION))[p]
                    demande, fourni = np.array(api.ENgetnodevalues(_DEMANDE))[p], np.array(api.ENgetnodevalues(_FOURNI))[p]
                    debits = {n: api.ENgetlinkvalue(i, _DEBIT) * self.m3h for n, i in self.liens.items()}
                    if ferme:
                        fuite = next((n for n in arretes if abs(debits[n]) > DEBIT_NUL_M3H), None)
                        if fuite:
                            raise ArretImpossible(f'EPANET laisse passer de l\'eau dans {fuite} malgré sa fermeture : cet arrêt ne peut pas être calculé.')
                    if not fermes and self.genre:
                        self.repos[instant] = {i: self._etat(i) for i in self.genre}
                        self.repos_bloquees[instant] = self._bloquees()
                    if instant >= duree:
                        break
                    suite = int(api.ENnextH())
                    part = suite / HEURE_S
                    x = r if equilibre else brut
                    compte[h] += part if equilibre else 0
                    x.pression[h] = np.minimum(x.pression[h], pression)
                    x.demande[h] += demande * self.m3h * part
                    x.fourni[h] += fourni * self.m3h * part
                    for n, q in debits.items():
                        x.debit[n][h] += abs(q) * part
                    instant += suite
            finally:
                if ferme:
                    self._neutraliser(fermes, False)
                api.ENcloseH()
        rates = np.isfinite(brut.pression).any(1)
        r.douteuses, r.ecartees = ({int(h) for h in np.flatnonzero(rates & v)} for v in (compte < 1e-6, compte >= 1e-6))
        for h in r.douteuses:
            r.pression[h], r.demande[h], r.fourni[h] = brut.pression[h], brut.demande[h], brut.fourni[h]
            for n in self.vises:
                r.debit[n][h] = brut.debit[n][h]
        for h in r.ecartees:   # moyenne des instants équilibrés, étendue à l'heure
            for serie in (r.demande, r.fourni, *r.debit.values()):
                serie[h] /= compte[h]
        if not np.isfinite(r.pression).all():
            raise ErreurCalculEpanet('EPANET s\'est arrêté avant la fin de la période demandée.')
        return r
