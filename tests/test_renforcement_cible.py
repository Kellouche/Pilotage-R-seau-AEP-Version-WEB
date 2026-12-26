"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-26
Date de modification : 2026-12-26
Objet : Conduites limitantes proposées par l'agent hydraulicien : la bonne conduite, au plus petit diamètre utile, avec
        l'effet qu'un calcul EPANET séparé retrouve.
"""

import numpy as np
import pytest

from core import renforcement_cible as rc
from core.epanet_interface import charger_reseau
from core.future_network import build_future_inp

# L'eau passe par C1, C2 puis C3 ; C2, longue et étroite, fait perdre la pression de N2 et N3. N4 est près de la source.
MODELE = """[JUNCTIONS]
 N1 10 5
 N2 10 5
 N3 {altitude} 10
 N4 -5 5
[RESERVOIRS]
 R1 60
[PIPES]
 C1 R1 N1 300 300 130 0 Open
 C2 N1 N2 1500 {c2} 130 0 Open
 C3 N2 N3 100 200 130 0 Open
 C4 N1 N4 200 200 130 0 Open
[TIMES]
 Duration 3:00
 Hydraulic Timestep 1:00
[OPTIONS]
 Units LPS
 Headloss H-W
[END]
"""


@pytest.fixture
def modele(tmp_path):
    def ecrire(c2=90, altitude=12):
        chemin = tmp_path / 'm.inp'
        chemin.write_text(MODELE.format(c2=c2, altitude=altitude), encoding='utf-8')
        return chemin
    return ecrire


def pressions(chemin) -> dict:
    wn = charger_reseau(str(chemin))
    try:
        p = np.asarray(wn.getComputedHydraulicTimeSeries(['Pressure']).Pressure)
        return dict(zip(map(str, wn.getNodeNameID()), p.min(axis=0)))
    finally:
        wn.unload()


def sous(chemin, seuil) -> int:
    return sum(1 for n, p in pressions(chemin).items() if n != 'R1' and p < seuil)


def test_la_conduite_etranglee_au_plus_petit_diametre_suffisant(modele, tmp_path):
    source = modele()
    avant = source.read_bytes()
    r = rc.chercher_agrandissements(source, 20, 90)
    assert (r['avant'], r['complet']) == (sous(source, 20), True) and r['avant'] == 2
    [t] = r['travaux']
    assert (t['conduite'], t['longueur'], t['avant'], t['dn'], t['reste']) == ('C2', 1500.0, 90.0, 125, 0)
    assert sous(modele(c2=100), 20) == 2 and sous(modele(c2=125), 20) == 0      # calculs séparés : DN 100 ne suffit pas
    assert t['pression_min'] == pytest.approx(min(v for n, v in pressions(modele(c2=125)).items() if n != 'R1'), abs=0.01)
    assert modele().read_bytes() == avant


def test_la_variante_porte_ce_diametre_et_rien_d_autre(modele, tmp_path):
    source, sortie = modele(), tmp_path / 'v.inp'
    v = rc.variante_conduites_limitantes(rc.chercher_agrandissements(source, 20, 90), 3, 20)
    assert (v['key'], v['label']) == ('conduites_limitantes', 'Variante 3 - Agrandissement des conduites limitantes')
    r = build_future_inp(inp_path=str(source), output_inp_path=str(sortie), pump_id=None, mode_pompe='speed', consigne=1.0,
                         pressure_diag={'persistent_under_nodes': [('N3', 1.0)]}, seuil_min=20, seuil_max=90,
                         pressure_mean_nonconformity=50, variant_name=v['key'], design=v['design'])
    basse = min(p for n, p in pressions(source).items() if n != 'R1')
    haute = min(p for n, p in pressions(sortie).items() if n != 'R1')
    assert basse < 0 and r['modifie'] and r['actions'] == [
        f"C2: diamètre augmenté de 90 à 125 mm sur 1500 m ; points passant sous 20 m : 2 → 0, pression la plus basse : "
        f"négative → {haute:.1f} m (calcul EPANET)."]
    assert pressions(sortie) == pytest.approx(pressions(modele(c2=125)), abs=0.01)


def test_rien_a_proposer_quand_rien_ne_manque(modele):
    r = rc.chercher_agrandissements(modele(c2=300), 20, 90)
    assert (r['avant'], r['travaux'], rc.avis(r, 20), rc.variante_conduites_limitantes(r, 1, 20)) == (0, [], '', None)


def test_un_point_trop_haut_n_est_pas_mis_sur_le_compte_des_conduites(modele):
    r = rc.chercher_agrandissements(modele(c2=300, altitude=55), 20, 90)
    assert r['avant'] == 1 and r['travaux'] == []
    assert rc.avis(r, 20) == ("Agent Hydraulicien: aucun des agrandissements de conduite essayés ne réduit nettement le manque de "
                              "pression sans créer de surpression (1 point passe sous 20 m).")


def test_aucun_travail_ne_cree_de_surpression(modele):
    def haute(**x):
        return max(p for n, p in pressions(modele(altitude=-30, **x)).items() if n != 'R1')

    [libre] = rc.chercher_agrandissements(modele(altitude=-30), 20, 200)['travaux']
    seuil_max = haute(c2=libre['dn']) - 1        # le diamètre retenu sans limite dépasserait celle-ci
    [borne] = rc.chercher_agrandissements(modele(altitude=-30), 20, seuil_max)['travaux']
    assert borne['dn'] < libre['dn'] and haute(c2=borne['dn']) <= seuil_max


def test_modele_trop_grand_dit_sans_chercher(modele, monkeypatch):
    monkeypatch.setattr(rc, 'VALEURS_MAX', 10)
    r = rc.chercher_agrandissements(modele(), 20, 90)
    assert (r['complet'], r['travaux']) == (False, []) and 'trop grand' in rc.avis(r, 20)


def test_diametres_du_commerce():
    assert rc._diametres(163.6) == [200, 250, 300] and rc._diametres(200) == [250, 300, 350] and rc._diametres(2000) == []
