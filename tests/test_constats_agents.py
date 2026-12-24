"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-23
Objet : Les constats des agents comptent tous les nœuds hors plage, pas seulement les quatre nœuds
        cités en exemple.
"""

from core.agent_conference import build_agent_conference


def _conference(**analyse):
    return build_agent_conference(
        analysis={'time_hour': 10.0, **analyse}, pressure_diag={'recurrence_ratio': 0.52}, energy_diag={},
        velocity_hotspots=[{'node': f'N{i}', 'low_count': 25, 'high_count': 0} for i in range(5)],
        mode_pompe='speed', asset_info={}, network_inventory={}, seuil_min=20, seuil_max=70,
    )


def test_constats_sur_tous_les_noeuds():
    c = _conference(under=[(f'N{i}', 10.0) for i in range(349)], over=[('H1', 80.0)],
                    velocity_low_nodes=[(f'N{i}', 0.1) for i in range(237)], velocity_high_nodes=[])
    pression, energie = c['theses'][0]['constat'], c['theses'][1]['constat']
    assert pression == ('Au pas critique, 349 nœuds en sous-pression et 1 nœud en surpression ; '
                        'au moins un nœud hors plage pendant 52,0 % des instants calculés.')
    assert '237 nœuds sous la vitesse minimale et 0 nœud au-dessus' in energie
    assert '349 nœuds en sous-pression' in c['transcript'][1]['text']


def test_constats_sans_anomalie():
    constat = _conference()['theses'][0]['constat']
    assert '0 nœud en sous-pression et 0 nœud en surpression' in constat
