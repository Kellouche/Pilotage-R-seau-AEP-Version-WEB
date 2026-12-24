"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-24
Objet : Fonctionnement des pompes et des réservoirs (core/ouvrages.py) : durées, énergie, commandes,
        transferts entre bâches, unités, réseau sans ouvrage.
"""

import pytest

from core.ouvrages import calculer_ouvrages

ENTETE = """[JUNCTIONS]
 N0 10 0
 N1 10 10
[RESERVOIRS]
 R1 {bache}
[TANKS]
 T1 40 2 0 5 3 0
[PIPES]
 C1 R1 N0 10 300 130 0 Open
 C2 N1 T1 100 200 130 0 Open
[PUMPS]
 P1 N0 N1 HEAD 1 {vitesse}
[CURVES]
 1 20 45
[PATTERNS]
 V 1 0
"""
FIN = """[TIMES]
 Duration {duree}:00
 Hydraulic Timestep 0:05
 Pattern Timestep 1:00
 Report Timestep 0:05
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""
NIVEAU = "[CONTROLS]\n LINK P1 OPEN IF NODE T1 BELOW 1\n LINK P1 CLOSED IF NODE T1 ABOVE 3\n"


@pytest.fixture
def ouvrages(tmp_path):
    def calculer(commande='', bache=10, vitesse='', duree=24, contenu=None):
        chemin = tmp_path / 'reseau.inp'
        chemin.write_text(contenu or ENTETE.format(bache=bache, vitesse=vitesse) + commande + FIN.format(duree=duree), encoding='utf-8')
        return calculer_ouvrages(chemin)
    return calculer


def test_pompe_commandee_par_le_niveau(ouvrages):
    o = ouvrages(NIVEAU)
    pompe, cuve = o['pompes'][0], o['reservoirs'][0]
    assert o['duree_h'] == 24
    assert pompe['commande'] == {'type': 'niveau', 'reservoir': 'T1', 'demarre': 1.0, 'arrete': 3.0}
    assert not pompe['continue'] and pompe['demarrages'] >= 1
    assert 0 < pompe['marche_h'] < 24
    assert sum(fin - debut for debut, fin, _ in pompe['plages']) == pytest.approx(pompe['marche_h'], abs=0.01)
    assert -0.05 < pompe['aspiration_min_m'] < 0 and pompe['etat'] == 'ok'   # écart invisible à l'affichage
    assert None in pompe['aspiration_m']                       # rien à afficher à l'arrêt
    assert pompe['puissance_kw'] * pompe['marche_h'] == pytest.approx(pompe['energie_kwh'], rel=0.01)
    assert cuve['etat'] == 'ok' and cuve['au_minimum_h'] == 0
    assert 0.8 < cuve['bas_m'] < cuve['haut_m'] < 3.2


def test_les_volumes_se_bouclent(ouvrages):
    o = ouvrages(NIVEAU)
    assert o['demande_m3'] == pytest.approx(10 * 3.6 * 24, rel=0.001)
    pompe, cuve = o['pompes'][0], o['reservoirs'][0]
    assert pompe['volume_m3'] == pytest.approx(o['demande_m3'] + cuve['bilan_m3'], rel=0.01)


@pytest.mark.parametrize('commande, vitesse, attendu', [
    ('[CONTROLS]\n LINK P1 CLOSED AT TIME 6\n', '', 'horaire'),
    ('[RULES]\n RULE 1\n IF TANK T1 LEVEL ABOVE 3\n THEN PUMP P1 STATUS IS CLOSED\n', '', 'regle'),
    ('', 'PATTERN V', 'profil'),
])
def test_autres_commandes(ouvrages, commande, vitesse, attendu):
    pompe = ouvrages(commande, vitesse=vitesse)['pompes'][0]
    assert pompe['commande'] == {'type': attendu}
    assert pompe['marche_h'] < 24


def test_sans_commande_et_reservoir_vide(ouvrages):
    """Bâche trop basse : la pompe tourne sans arrêt, aspire trop bas, et la cuve finit au minimum."""
    o = ouvrages(bache=-5)
    pompe, cuve = o['pompes'][0], o['reservoirs'][0]
    assert pompe['commande'] is None and pompe['continue'] and pompe['demarrages'] == 0
    assert pompe['aspiration_min_m'] < o['pression_vapeur_m'] and pompe['etat'] == 'crit'
    assert o['rendement_defaut'] is True and o['rendement_pct'] == 75
    assert cuve['etat'] in ('ok', 'crit')


def test_pompe_jamais_en_marche(ouvrages):
    pompe = ouvrages('[STATUS]\n P1 Closed\n', duree=2)['pompes'][0]
    assert pompe['marche_h'] == 0 and pompe['plages'] == []
    assert pompe['debit_moyen_ls'] is None and pompe['aspiration_min_m'] is None and pompe['puissance_kw'] is None


def test_un_seul_instant(ouvrages):
    o = ouvrages(NIVEAU, duree=0)
    assert o['duree_h'] == 0 and len(o['heures']) == 1


def test_transfert_entre_baches(ouvrages):
    contenu = ENTETE.format(bache=10, vitesse='').replace(' R1 10\n', ' R1 10\n R2 40\n').replace(' N1 10 10\n', ' N1 10 0\n') \
        .replace('[TANKS]\n T1 40 2 0 5 3 0\n', '').replace('N1 T1', 'N1 R2') + FIN.format(duree=3)
    o = ouvrages(contenu=contenu)
    assert o['reservoirs'] == []
    assert (o['pompes'][0]['de_bache'], o['pompes'][0]['vers_bache']) == ('R1', 'R2')


def test_sans_ouvrage(ouvrages):
    contenu = "[JUNCTIONS]\n N1 10 5\n[RESERVOIRS]\n R1 60\n[PIPES]\n C1 R1 N1 100 150 130 0 Open\n" + FIN.format(duree=2)
    assert ouvrages(contenu=contenu) is None


def test_seuils_convertis_en_metres(ouvrages):
    """Modèle en unités américaines : seuils de commande et niveaux affichés en mètres."""
    contenu = """[JUNCTIONS]
 N0 30 0
 N1 30 150
[RESERVOIRS]
 R1 30
[TANKS]
 T1 130 6 0 16 10 0
[PIPES]
 C1 R1 N0 30 12 130 0 Open
 C2 N1 T1 300 8 130 0 Open
[PUMPS]
 P1 N0 N1 HEAD 1
[CURVES]
 1 320 150
[CONTROLS]
 LINK P1 OPEN IF NODE T1 BELOW 3
 LINK P1 CLOSED IF NODE T1 ABOVE 10
""" + FIN.format(duree=24).replace('LPS', 'GPM')
    o = ouvrages(contenu=contenu)
    commande = o['pompes'][0]['commande']
    assert commande['demarre'] == pytest.approx(0.914, abs=0.001) and commande['arrete'] == pytest.approx(3.048, abs=0.001)
    assert o['reservoirs'][0]['niveau_max_m'] == pytest.approx(4.877, abs=0.01)
    assert o['demande_m3'] == pytest.approx(150 * 0.0630902 * 3.6 * 24, rel=0.001)
