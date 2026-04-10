"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Gestionnaire d'insertion des données de performance dans le schéma PostgreSQL.
"""

from __future__ import annotations
import pandas as pd
from typing import Dict, Any
from core.database_utils import DatabaseStarError

def insert_detail_pression(engine, id_sim: int, res_data: Dict[str, Any]) -> int:
    """Insère les enregistrements détaillés des dépassements de seuils de pression."""
    try:
        non_conf = res_data.get('final_analysis', {}).get('node_non_conformity', [])
        if not non_conf: return 0
        recs = [{'id_simulation': id_sim, 'node': i.get('node'), 'rate_pct': float(i.get('rate_pct', 0)), 'non_ok_count': int(i.get('non_ok_count', 0)), 'under_count': int(i.get('under_count', 0)), 'over_count': int(i.get('over_count', 0)), 'steps': int(i.get('steps', 0))} for i in non_conf]
        pd.DataFrame(recs).to_sql('detail_non_conformite_pression', engine, if_exists='append', index=False)
        return len(recs)
    except Exception as e: raise DatabaseStarError(f"Insert Pression fail: {e}")

def insert_detail_vitesse(engine, id_sim: int, res_data: Dict[str, Any]) -> int:
    """Insère les enregistrements détaillés des anomalies de vitesse dans les conduites."""
    try:
        non_conf = res_data.get('final_analysis', {}).get('node_velocity_non_conformity', [])
        if not non_conf: return 0
        recs = [{'id_simulation': id_sim, 'node': i.get('node'), 'rate_pct': float(i.get('rate_pct', 0)), 'non_ok_count': int(i.get('non_ok_count', 0)), 'low_count': int(i.get('low_count', 0)), 'high_count': int(i.get('high_count', 0)), 'steps': int(i.get('steps', 0))} for i in non_conf]
        pd.DataFrame(recs).to_sql('detail_non_conformite_vitesse', engine, if_exists='append', index=False)
        return len(recs)
    except Exception as e: raise DatabaseStarError(f"Insert Vitesse fail: {e}")

def insert_variantes(engine, id_sim: int, res_data: Dict[str, Any]) -> int:
    """Insère les indicateurs de performance des variantes d'évolution du réseau."""
    try:
        vars_f = res_data.get('future_variants', [])
        if not vars_f: return 0
        recs = []
        for v in vars_f:
            pk, vk = v.get('pressure_kpi', {}), v.get('velocity_kpi', {})
            recs.append({'id_simulation': id_sim, 'variant_key': v.get('key'), 'variant_label': v.get('label'), 'score': float(v.get('score', 0)), 'pressure_kpi_max_node': pk.get('max_node'), 'pressure_kpi_max_rate': float(pk.get('max_rate', 0)), 'pressure_kpi_mean_rate': float(pk.get('mean_rate', 0)), 'velocity_kpi_max_node': vk.get('max_node'), 'velocity_kpi_max_rate': float(vk.get('max_rate', 0)), 'velocity_kpi_mean_rate': float(vk.get('mean_rate', 0))})
        pd.DataFrame(recs).to_sql('detail_variantes_futur', engine, if_exists='append', index=False)
        return len(recs)
    except Exception as e: raise DatabaseStarError(f"Insert Variantes fail: {e}")
