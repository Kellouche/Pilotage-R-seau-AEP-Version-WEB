"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Profils de demande de référence (ADR 0032) : valeurs publiées reprises exactement, source gardée dans les résultats,
        nom réservé, comparaison possible sans rien enregistrer.
"""

from pathlib import Path

import pytest
from test_profils_demande import _demandes

from core import profils_demande as pd
from core.calage_terrain import ModeleTerrain
from core.modele_inp import demande_du_modele
from core.profils_reference import PROFILS_REFERENCE, nom_complet, pour_l_atelier, source_de
from web_core.web_simulation_pipeline import _build_simulation_metadata

R1, R2 = PROFILS_REFERENCE
SANS_COURBE = """[JUNCTIONS]
 A 10 4
 B 10 6
 C 10 0
[RESERVOIRS]
 R 80
[PIPES]
 C1 R A 100 300 120
 C2 A B 100 300 120
 C3 B C 100 300 120
[OPTIONS]
 Units LPS
 Headloss H-W
[TIMES]
 Duration 24:00
 Hydraulic Timestep 1:00
[END]
"""


def test_biskra_reprend_le_tableau_publie():
    """Tableau 4 : 0-7 h 0,40 ; 7-10 h 1,40 ; 10-13 h 2,10 ; 13-20 h 1,30 ; 20-24 h 0,40."""
    c = R1['courbe']
    assert (set(c[:7]), set(c[7:10]), set(c[10:13]), set(c[13:20]), set(c[20:])) == ({0.4}, {1.4}, {2.1}, {1.3}, {0.4})


def test_ville_moyenne_reprend_le_tableau_publie():
    """Tableau 1, 10 000 à 50 000 habitants : la somme des pourcentages fait 100."""
    pourcentages = [round(v / 0.24, 2) for v in R2['courbe']]
    assert sum(pourcentages) == pytest.approx(100) and pourcentages[8:12] == [6.25] * 4 and pourcentages[0] == 1.5


@pytest.mark.parametrize('profil', PROFILS_REFERENCE, ids=lambda p: p['id'])
def test_un_profil_de_reference_ne_change_pas_le_volume_et_cite_sa_source(profil):
    assert len(profil['courbe']) == 24 and sum(profil['courbe']) / 24 == pytest.approx(1)
    assert profil['citation'] and len(profil['source']) > 40 and profil['lien'].startswith('https://')
    assert pd.lire_demande({**profil, 'nom': nom_complet(profil)})['nom'].endswith('(profil de référence)')


def test_epanet_applique_la_courbe_a_un_modele_sans_courbe(tmp_path):
    inp = tmp_path / 'm.inp'
    inp.write_text(SANS_COURBE, encoding='utf-8')
    avant = demande_du_modele(inp)
    assert _demandes(inp) == pytest.approx([36.0] * 24, rel=1e-3) and set(avant['valeurs']) == {1.0}      # demande constante
    donnees = {'profil': [], 'caler': False, 'consommateurs': [], 'mesures': []}
    with ModeleTerrain(str(inp), donnees, 1.0, courbe=R1['courbe']) as modele:
        assert _demandes(modele.chemin) == pytest.approx([36.0 * v for v in R1['courbe']], rel=1e-3)


def test_la_source_suit_les_resultats(tmp_path):
    inp = tmp_path / 'm.inp'
    inp.write_text(SANS_COURBE, encoding='utf-8')
    demande = {'nom': nom_complet(R1), 'multiplicateur': 1.5, 'courbe': list(R1['courbe'])}
    assert 'Masmoudi' in _build_simulation_metadata(str(inp), 'R1', 'PROFIL', demande=demande)['pattern']['label']
    demande['courbe'][3] = 0.5      # une heure modifiée : ce n'est plus la courbe publiée
    assert _build_simulation_metadata(str(inp), 'PROFIL', 'PROFIL', demande=demande)['pattern']['label'] == 'propre à ce calcul'
    assert source_de(None) == ''


def test_comparer_sans_rien_enregistrer(tmp_path):
    choix = pd.profils_a_comparer(tmp_path, ['NORMAL', 'R1', 'R2'])
    assert [c['code'] for c in choix] == ['NORMAL', 'R1', 'R2'] and choix[1]['demande']['courbe'] == R1['courbe']
    assert pd.code_demande('r2') == 'R2' and pd.code_demande('R9') == 'PROFIL'


def test_un_profil_de_reference_ne_se_modifie_ni_ne_se_remplace(tmp_path):
    with pytest.raises(pd.ProfilAbsent):
        pd.modifier(tmp_path, 'R1', {'multiplicateur': 2})
    with pytest.raises(pd.ProfilAbsent):
        pd.supprimer(tmp_path, 'R1')
    with pytest.raises(pd.DemandeInvalide, match='réservé'):
        pd.creer(tmp_path, {'nom': nom_complet(R1), 'multiplicateur': 2})


def test_plus_de_courbe_type_presentee_comme_une_mesure():
    racine = Path(__file__).resolve().parents[1]
    for fichier in ('static/js/hp-terrain.js', 'templates/simulation_v2/_donnees_pane.html'):
        assert 'residentiel' not in (racine / fichier).read_text(encoding='utf-8').lower()
    assert all(p['nom'].endswith('(profil de référence)') for p in pour_l_atelier())


def test_une_courbe_choisie_ne_compte_pas_comme_donnee_terrain():
    """Le contrôle des données lit le modèle d'origine : la copie de calcul contient la courbe choisie."""
    source = (Path(__file__).resolve().parents[1] / 'core/simulation_pipeline.py').read_text(encoding='utf-8')
    appel = source[source.index('data_readiness = evaluate_data_readiness('):]
    assert 'getattr(args, "inp_origine", None) or' in appel[:appel.index('\n    )')]
