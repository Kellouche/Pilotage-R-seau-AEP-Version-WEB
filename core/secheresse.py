"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Sécheresse (ADR 0037) : eau que reçoit chaque point pendant une journée où une ou plusieurs sources en donnent moins,
        puis effet des réponses de l'exploitant (réduire la consommation, nouvel apport, tour d'eau). Le modèle est celui de la
        simulation normale et n'est jamais modifié ; toutes les valeurs viennent d'EPANET.
"""

import numpy as np

from core.arret_epanet import HEURE_S, ArretImpossible
from core.arret_ouvrage import PART_SANS_EAU, _grille, _heures
from core.calage_terrain import ModeleTerrain
from core.incendie import _RUGOSITE_LISSE, LARGE_MM
from core.limites_pression import parametres_pda
from core.modele_inp import pas_du_modele
from core.sources_reseau import NEGLIGEABLE_M3H, ReseauSigne, Ressources

JOUR_H = 24
MANQUES = (10, 20, 30, 40, 50)      # % ; paliers des plans de pénurie de la loi californienne (Water Code, art. 10632)
MANQUE_DEPART = 30
TOUR_H = 6                          # durée d'un tour d'eau
COUVERTURE_TOUR = 0.95              # part des points que les secteurs doivent couvrir pour qu'un tour d'eau ait un sens
VOLUMES_M3 = (1, 1_000_000)         # nouvel apport, par jour
VIDE_M, BAISSE_M = -10, 5           # une pompe n'aspire plus sous le vide ; écart exigé avec le jour normal
ESSAIS_POMPES = 6                   # reprises pour trouver quelles pompes s'arrêtent avec la source
MARCHE_MIN_S = 60                   # plus courte marche d'une pompe pendant le calcul
_APPORT, _APPORT_NOEUD, _APPORT_BACHE, _APPORT_CLAPET = 'HP_SEC_AV', 'HP_SEC_AN', 'HP_SEC_AB', 'HP_SEC_AC'
# Codes du toolkit EPANET 2.3
_COTE, _PRESSION, _DEBIT, _ETAT, _REGLAGE = 0, 11, 8, 11, 12
_DIAMETRE, _LONGUEUR, _RUGOSITE, _PERTE, _ETAT_INITIAL = 0, 1, 2, 3, 4
_NOMBRE_DE_LIENS, _MULTIPLICATEUR, _PERTE_DE_CHARGE, _PAS, _HEURE = 2, 4, 7, 1, 11
_JONCTION, _RESERVE = 0, 1
_TYPE_CLAPET, _TYPE_CONDUITE, _TYPE_LIMITEUR = 0, 1, 6


class ReseauSecheresse(ReseauSigne):
    """Réseau où chaque source passe par un limiteur de débit, ouvert un jour normal, et où un apport peut être placé.

    Entre la source et ses liaisons sortantes s'ajoutent une conduite d'un mètre, très large, et le limiteur : sans limite,
    ils ne changent rien. L'apport est une réserve suivie d'un clapet et d'un limiteur, fermé tant qu'il ne sert pas.
    """

    def __init__(self, inp_path, pda, ressources):
        self.lues = ressources
        self.vanne = {s: f'HP_SEC_V{k}' for k, s in enumerate(ressources.sources)}
        pompes = [p for liste in (*ressources.pompes.values(), *ressources.relais.values()) for p in liste]
        super().__init__(inp_path, pda, [*dict.fromkeys(pompes), *self.vanne.values(), _APPORT])
        self.suivis = tuple(self.vanne.values())
        self.temoin, self.temoin_max, self.aspiration = None, -np.inf, {}

    def _conduite(self, nom, genre, de, vers):
        api = self.wn.api
        api.ENaddlink(nom, genre, de, vers)
        lien = int(api.ENgetlinkindex(nom))
        for propriete, valeur in ((_DIAMETRE, LARGE_MM), (_LONGUEUR, 1.0), (_RUGOSITE, _RUGOSITE_LISSE[int(api.ENgetoption(_PERTE_DE_CHARGE))]), (_PERTE, 0.0)):
            api.ENsetlinkvalue(lien, propriete, valeur)

    def _limiteur(self, nom, de, vers, ouvert):
        api = self.wn.api
        api.ENaddlink(nom, _TYPE_LIMITEUR, de, vers)
        lien = int(api.ENgetlinkindex(nom))
        for propriete, valeur in ((_DIAMETRE, LARGE_MM), (_PERTE, 0.0), (_ETAT_INITIAL, int(ouvert))):
            api.ENsetlinkvalue(lien, propriete, valeur)

    def _preparer(self):
        """Pose les limiteurs avant toute lecture des rangs : les nœuds ajoutés décalent ceux des sources et des réservoirs."""
        api = self.wn.api
        for k, (source, vanne) in enumerate(self.vanne.items()):
            cote, bouts = api.ENgetnodevalue(int(api.ENgetnodeindex(source)), _COTE), (f'HP_SEC_{k}A', f'HP_SEC_{k}B')
            for nom in bouts:
                api.ENaddnode(nom, _JONCTION)
                api.ENsetnodevalue(int(api.ENgetnodeindex(nom)), _COTE, cote)
            rang, aval = int(api.ENgetnodeindex(source)), int(api.ENgetnodeindex(bouts[1]))
            for nom in self.lues.departs[source]:
                lien = int(api.ENgetlinkindex(nom))
                de, a = (int(n) for n in api.ENgetlinknodes(lien))
                api.ENsetlinknodes(lien, aval if de == rang else de, aval if a == rang else a)
            self._conduite(f'HP_SEC_P{k}', _TYPE_CONDUITE, source, bouts[0])
            self._limiteur(vanne, *bouts, True)
        api.ENaddnode(_APPORT_NOEUD, _JONCTION)
        api.ENaddnode(_APPORT_BACHE, _RESERVE)
        self._conduite(_APPORT_CLAPET, _TYPE_CLAPET, _APPORT_BACHE, _APPORT_NOEUD)
        self._limiteur(_APPORT, _APPORT_NOEUD, min(self.lues.demandeurs), False)
        super()._preparer()
        self.noms_pompes = {i: str(api.ENgetlinkid(i)) for i in self.pompes}
        self.pas_s = int(api.ENgettimeparam(_PAS))

    def _equilibrer(self):
        """Lit aussi, à chaque instant équilibré, l'aspiration des pompes qui débitent et la pression du point témoin."""
        instant, equilibre = super()._equilibrer()
        if equilibre:
            api = self.wn.api
            for i in self.pompes:
                if abs(api.ENgetlinkvalue(i, _DEBIT)) * self.m3h > NEGLIGEABLE_M3H:
                    self.aspiration[i] = min(self.aspiration.get(i, 0.0), api.ENgetnodevalue(int(api.ENgetlinknodes(i)[0]), _PRESSION))
            if self.temoin:
                self.temoin_max = max(self.temoin_max, api.ENgetnodevalue(self.temoin, _PRESSION))
        return instant, equilibre

    def placer_apport(self, point, charge):
        """Arrivée de l'apport au point, à la pression donnée au-dessus de son altitude."""
        api = self.wn.api
        n = int(api.ENgetnodeindex(point))
        cote, arrivee = api.ENgetnodevalue(n, _COTE), int(api.ENgetnodeindex(_APPORT_NOEUD))
        api.ENsetlinknodes(self.liens[_APPORT], arrivee, n)
        api.ENsetnodevalue(arrivee, _COTE, cote)
        api.ENsetnodevalue(int(api.ENgetnodeindex(_APPORT_BACHE)), _COTE, cote + charge)


class _Manque:
    """Événement d'une journée entière (core.arret_epanet) : ce que les sources peuvent donner et ce que fait l'exploitant.

    permis : {source: volume permis depuis le début, à la fin de chaque heure}. Une source limitée par son débit ne donne que ce
    qui lui reste pour l'heure. Une source « par marche » alimente des pompes : elles tournent à leur débit ordinaire jusqu'à ce
    que l'eau de l'heure soit prise, puis s'arrêtent jusqu'à la suivante, avec les surpresseurs qu'elles alimentent.
    """

    def __init__(self, reseau, permis, normal, par_marche=(), tour=(), depart=0, ouvrir=(), apport=0.0):
        self.r, self.permis, self.normal, self.par_marche = reseau, permis, normal, dict(par_marche)
        self.tour, self.depart, self.ouvrir, self.apport = tour, depart, ouvrir, apport
        self.donne, self.debit = dict.fromkeys(permis, 0.0), dict.fromkeys(permis, 0.0)
        self.en_marche, self.arret_h, self.a_l_arret, self.t = {}, dict.fromkeys(self.par_marche, 0.0), set(), 0

    def _pompes(self, source):
        return [self.r.liens[p] for p in self.par_marche[source]]

    def _limiter(self, source, reste, t):
        api, vanne = self.r.wn.api, self.r.liens[self.r.vanne[source]]
        debit = reste / (t // HEURE_S + 1 - t / HEURE_S)
        if debit > NEGLIGEABLE_M3H:
            api.ENsetlinkvalue(vanne, _REGLAGE, debit / self.r.m3h)
        else:
            api.ENsetlinkvalue(vanne, _ETAT, 0)

    def _faire_marcher(self, source, reste, t) -> int:
        """Rend le plus long pas de calcul qui ne dépasse pas l'eau permise."""
        api, pompes, vanne = self.r.wn.api, self._pompes(source), self.r.liens[self.r.vanne[source]]
        debit = self.en_marche.get(source) or self.normal[source][t // HEURE_S]
        marche = reste / debit * HEURE_S if debit > NEGLIGEABLE_M3H else HEURE_S
        if reste > 0 and marche >= MARCHE_MIN_S:
            if source in self.a_l_arret:
                self.a_l_arret.discard(source)
                self.r._rouvrir(pompes, t)
            api.ENsetlinkvalue(vanne, _ETAT, 1)
            return int(marche)
        if source not in self.a_l_arret:
            self.a_l_arret.add(source)
            self.r._neutraliser(pompes, True)
        for i in pompes:   # à chaque pas : une règle du modèle a pu la remettre en marche
            api.ENsetlinkvalue(i, _ETAT, 0)
        api.ENsetlinkvalue(vanne, _ETAT, 0)
        return HEURE_S

    def avant(self, _en_cours):
        api, t = self.r.wn.api, int(self.r.wn.api.ENgettimeparam(_HEURE))
        h, ecoule, pas = t // HEURE_S, (t - self.t) / HEURE_S, self.r.pas_s
        for s, permis in self.permis.items():
            self.donne[s] += self.debit[s] * ecoule
            if s in self.a_l_arret and self.normal[s][self.t // HEURE_S] > NEGLIGEABLE_M3H:
                self.arret_h[s] += ecoule
            reste = permis[h] - self.donne[s]
            if s in self.par_marche:
                pas = min(pas, self._faire_marcher(s, reste, t))
            else:
                self._limiter(s, reste, t)
        self.t = t
        if self.par_marche:
            api.ENsettimeparam(_PAS, pas)
        for k, lien in enumerate(self.tour):
            api.ENsetlinkvalue(lien, _ETAT, int((h + self.depart) % JOUR_H // TOUR_H % len(self.tour) == k))
        for lien in self.ouvrir:
            api.ENsetlinkvalue(int(api.ENgetlinkindex(lien)), _ETAT, 1)
        if self.apport:
            api.ENsetlinkvalue(self.r.liens[_APPORT], _REGLAGE, self.apport / self.r.m3h)

    def apres(self, _en_cours, _equilibre):
        for s in self.permis:
            self.debit[s] = max(0.0, self.r.wn.api.ENgetlinkvalue(self.r.liens[self.r.vanne[s]], _DEBIT) * self.r.m3h)
            if s in self.par_marche and s not in self.a_l_arret and self.debit[s] > NEGLIGEABLE_M3H:
                self.en_marche[s] = self.debit[s]

    def finir(self):
        """Rend au modèle ses pompes et son pas de calcul."""
        for s in self.a_l_arret:
            self.arret_h[s] += JOUR_H - self.t / HEURE_S if self.normal[s][-1] > NEGLIGEABLE_M3H else 0
            self.r._neutraliser(self._pompes(s), False)
        self.r.wn.api.ENsettimeparam(_PAS, self.r.pas_s)


class Secheresse:
    """Jour normal d'un réseau, puis autant de journées de pénurie que nécessaire sur le même réseau ouvert."""

    def __init__(self, reseau, seuil, apport=None):
        self.r, self.seuil, self.lues = reseau, seuil, reseau.lues
        api = reseau.wn.api
        self.depart = int(round(float(reseau.wn.getTimeStartTime() or 0) / HEURE_S)) % JOUR_H
        reseau.demande_selon_pression()
        reseau.garder(np.array([n in self.lues.demandeurs for n in reseau.points]))
        if apport and apport['point'] not in self.lues.fermees:
            reseau.temoin = int(api.ENgetnodeindex(apport['point']))
        self.sans = reseau.calculer(JOUR_H)
        self.aspiration, reseau.temoin = reseau.aspiration, None
        self.besoin = self.sans.demande.sum(0)
        self.volumes = reseau.volumes   # négatif : la source reçoit de l'eau du réseau
        self.debit = {**{s: np.maximum(self.volumes[v], 0) for s, v in reseau.vanne.items()}, **self.lues.arrivees}
        self.entrees = {n: self._demandes_negatives(n) for n in self.lues.arrivees}
        self.actives = [s for s, q in self.debit.items() if s not in self.lues.fermees and q.sum() > 1e-3 * self.besoin.sum()]
        self.secteurs = self.lues.secteurs()
        self.couverts = sum(len(points) for _, points in self.secteurs)
        self.tour_possible = len(self.secteurs) > 1 and self.couverts >= COUVERTURE_TOUR * self.lues.desservis
        self.multiplicateur = api.ENgetoption(_MULTIPLICATEUR)
        self.par_marche = {}   # {source: pompes arrêtées avec elle}, si elles aspiraient sous le vide quand on bride son débit

    def _demandes_negatives(self, point) -> list:
        """[(rang du point, rang de la demande, valeur)] des demandes par lesquelles le modèle fait entrer de l'eau."""
        api = self.r.wn.api
        n = int(api.ENgetnodeindex(point))
        lues = [(n, k, api.ENgetbasedemand(n, k)) for k in range(1, int(api.ENgetnumdemands(n)) + 1)]
        return [d for d in lues if d[2] < 0]

    def _faire_entrer(self, part_de):
        """Règle ces arrivées ; part_de(point) : part de leur débit écrit dans le modèle."""
        for point, demandes in self.entrees.items():
            for n, k, valeur in demandes:
                self.r.wn.api.ENsetbasedemand(n, k, valeur * part_de(point))

    def _bilan(self, x, evenement=None, entrees=None) -> dict:
        d, f = self.sans.demande, x.fourni
        part = np.clip(f.sum(0) / self.besoin, 0, 1)
        volumes = self.r.volumes if evenement else self.volumes
        sources = {s: float(np.maximum(volumes[v], 0).sum()) for s, v in self.r.vanne.items()}
        sources.update({n: float(q.sum()) * (entrees or {}).get(n, 1.0) for n, q in self.lues.arrivees.items()})
        rendu = float(sum(np.minimum(volumes[v], 0).sum() for v in self.r.vanne.values()))
        apport, fourni = float(x.debit[_APPORT].sum()), float(f.sum())
        return {
            'part': _grille(np.floor(100 * part + 1e-6), 'u1'), 'fourni': round(fourni, 1), 'pire': int(np.floor(100 * part.min() + 1e-6)),
            'moitie': int((np.floor(100 * part + 1e-6) < 50).sum()), 'secs': int(((d > 1e-9) & (f <= PART_SANS_EAU * d)).any(0).sum()),
            'sources': {s: round(v, 1) for s, v in sources.items()}, 'apport': round(apport, 1),
            'reserves': round(fourni - sum(sources.values()) - rendu - apport, 1) if self.r.a_reserve else 0,
            'desequilibre': _heures(x.douteuses, 0, JOUR_H, self.depart),
            'pompes_arretees': {s: round(h, 1) for s, h in evenement.arret_h.items()} if evenement else {},
        }

    def normal(self) -> dict:
        return self._bilan(self.sans)

    def _sous_vide(self) -> set:
        """Pompes qui débitent en aspirant sous le vide, nettement plus bas qu'un jour normal."""
        return {self.r.noms_pompes[i] for i, p in self.r.aspiration.items() if p < min(VIDE_M, self.aspiration.get(i, 0.0) - BAISSE_M)}

    def _arreter_aussi(self, sous_vide, permis) -> bool:
        """Ajoute aux pompes arrêtées celles qui aspirent sous le vide : d'abord celles qui puisent dans une source limitée, puis les
        surpresseurs qu'elles alimentent. Faux s'il n'y a rien à ajouter."""
        directes = [s for s in permis if s not in self.par_marche and sous_vide & set(self.lues.pompes[s])]
        for s in directes:
            self.par_marche[s] = list(self.lues.pompes[s])
        prises, ajout = {p for liste in self.par_marche.values() for p in liste}, bool(directes)
        for s in () if directes else [s for s in self.par_marche if s in permis]:
            for p in self.lues.relais[s]:
                if p in sous_vide and p not in prises:
                    self.par_marche[s].append(p)
                    prises.add(p)
                    ajout = True
        return ajout

    def manque(self, sources, part) -> float:
        return part * sum(float(self.debit[s].sum()) for s in sources)

    def journee(self, sources, part, plafond, eco=False, tour=False, apport=None) -> dict:
        api = self.r.wn.api
        permis = {s: np.cumsum(self.debit[s]) * (1 - part) for s in sources if s not in self.entrees}
        if plafond:
            permis.update({s: np.cumsum(self.debit[s]) for s in self.actives if s not in sources and s not in self.entrees})
        entrees, garde = {n: 1 - part for n in sources if n in self.entrees}, 1.0
        ouvrir, debit, normal = (), 0.0, dict(self.debit)
        if apport:
            debit = apport['volume'] / JOUR_H
            if apport['point'] in self.lues.fermees:
                ouvrir, s = self.lues.fermees[apport['point']], apport['point']
                permis[s], normal[s], debit = np.cumsum(np.full(JOUR_H, debit)), np.full(JOUR_H, debit), 0.0
            else:
                self.r.placer_apport(apport['point'], max(self.seuil, self.r.temoin_max))
        rangs = [int(api.ENgetlinkindex(lien)) for lien, _ in self.secteurs] if tour else []
        if eco:   # le multiplicateur du modèle agit aussi sur les demandes négatives : elles sont relevées d'autant
            garde = max(0.01, 1 - self.manque(sources, part) / float(self.besoin.sum()))
            api.ENsetoption(_MULTIPLICATEUR, self.multiplicateur * garde)
        self._faire_entrer(lambda n: entrees.get(n, 1.0) / garde)
        try:
            for _ in range(ESSAIS_POMPES):
                evenement = _Manque(self.r, permis, normal, {s: p for s, p in self.par_marche.items() if s in permis}, rangs, self.depart, ouvrir, debit)
                self.r.aspiration = {}
                try:
                    x = self.r.calculer(JOUR_H, debut_h=0, fin_h=JOUR_H, evenement=evenement)
                finally:
                    evenement.finir()
                sous_vide = self._sous_vide()
                if not self._arreter_aussi(sous_vide, permis):
                    break
        finally:
            self._faire_entrer(lambda n: 1.0)
            api.ENsetoption(_MULTIPLICATEUR, self.multiplicateur)
        deja = {self.r.noms_pompes[i] for i, p in self.aspiration.items() if p < VIDE_M}
        r = {**self._bilan(x, evenement, entrees), 'sous_vide': sorted(sous_vide - deja)}
        if ouvrir:
            r['apport'] = r['sources'].pop(apport['point'], 0.0)
        return r


def _ouvrir(arguments):
    """(modèle effectif, fonction qui ouvre le réseau) communs aux deux tâches."""
    effectif = ModeleTerrain(arguments['inp'], arguments['donnees'])
    if arguments.get('pas_s'):   # pas déjà étudié et retenu par la simulation normale (ADR 0013)
        effectif.pas = {'modele_s': pas_du_modele(arguments['inp'])[0], 'pas_s': int(arguments['pas_s'])}
    seuil = float(arguments['seuil'])

    def reseau(chemin):
        pda = parametres_pda(chemin, seuil)
        lues = Ressources(chemin, pda)
        if not lues.demandeurs:
            raise ArretImpossible('Aucune jonction de ce modèle n\'a de demande : il n\'y a rien à comparer.')
        return ReseauSecheresse(chemin, pda, lues)
    return effectif, reseau, seuil


def _mieux_relie(inventaire_ouvrages, liens, points) -> str:
    """Point qui a la plus grande somme de diamètres : là où un apport se répartit le mieux."""
    diametre = {o['id']: o.get('diametre', 0) for o in inventaire_ouvrages if o['genre'] == 'conduite'}
    somme = dict.fromkeys(points, 0.0)
    for li in liens:
        for n in li[1:3]:
            if n in somme and not li[3]:
                somme[n] += diametre.get(li[0], 0)
    return max(points, key=lambda n: (somme[n], n))


def lire_sources(arguments) -> dict:
    """Tâche isolée (core.processus_epanet) : sources du réseau, ce qu'elles donnent un jour normal, secteurs possibles."""
    from core.arret_ouvrage import inventaire
    effectif, ouvrir, seuil = _ouvrir(arguments)
    with effectif as modele, ouvrir(modele.chemin) as r:
        s = Secheresse(r, seuil)
        return {
            'sources': [{'id': n, 'volume': round(float(s.debit[n].sum()), 1)} for n in s.actives], 'fermees': sorted(s.lues.fermees), 'remplit': s.lues.remplit,
            'arrivees': [n for n in s.actives if n in s.lues.arrivees], 'relie': _mieux_relie(inventaire(modele.chemin)['ouvrages'], s.lues.liens, r.points), 'demande': round(float(s.besoin.sum()), 1),
            'tour': {'possible': s.tour_possible, 'secteurs': len(s.secteurs), 'points': s.couverts, 'sur': s.lues.desservis},
        }


def calculer(arguments) -> dict:
    """Tâche isolée : journée normale, puis la même journée avec le manque d'eau, sans rien faire et pour chaque réponse."""
    sources, part, apport = list(dict.fromkeys(arguments['sources'])), int(arguments['manque']) / 100, arguments.get('apport')
    effectif, ouvrir, seuil = _ouvrir(arguments)
    with effectif as modele, ouvrir(modele.chemin) as r:
        if apport and apport['point'] not in r.lues.fermees and apport['point'] not in r.points:
            raise ArretImpossible(f'{apport["point"]} n\'est pas un point où un apport peut arriver.')
        s = Secheresse(r, seuil, apport)
        inconnue = next((n for n in sources if n not in s.actives), None)
        if inconnue is not None:
            raise ArretImpossible(f'{inconnue} n\'est pas une source qui alimente ce réseau un jour normal.')
        plafond = bool(arguments.get('plafond')) and len(sources) < len(s.actives)
        cas = {'rien': s.journee(sources, part, plafond), 'conso': s.journee(sources, part, plafond, eco=True)}
        if apport:
            cas['apport'] = s.journee(sources, part, plafond, apport=apport)
        if s.tour_possible:
            cas['tour'] = s.journee(sources, part, plafond, tour=True)
        return {
            'demande_faite': {'sources': sources, 'manque': int(arguments['manque']), 'plafond': plafond, 'apport': apport}, 'points': r.points, 'seuil': seuil,
            'pda': parametres_pda(modele.chemin, seuil), 'coefficient': modele.coefficient, 'depart': s.depart, 'besoin': round(float(s.besoin.sum()), 1),
            'volume_manquant': round(s.manque(sources, part), 1), 'reservoirs': len(s.lues.reservoirs), 'normal': s.normal(), 'cas': cas,
            'remplit': s.lues.remplit, 'actives': s.actives, 'apport_ferme': bool(apport) and apport['point'] in s.lues.fermees,
            'tour': {'possible': s.tour_possible, 'heures': TOUR_H, 'couverts': s.couverts, 'sur': s.lues.desservis,
                     'secteurs': [{'conduite': lien, 'points': len(points)} for lien, points in s.secteurs]},
        }
