"""
Auteur            : Dr Kellouche Abdelhakim
Application       : Hydropilot
Date de création  : 27/03/2026
Date de modification : 10/04/2026
Descriptif        : Utilitaires de gestion des dimensions pour le schéma en étoile PostgreSQL.
"""

from __future__ import annotations
from datetime import datetime
from sqlalchemy import text
from typing import Optional, Dict, Any, Tuple

class DatabaseStarError(Exception):
    """Exception personnalisée pour les erreurs liées au schéma décisionnel."""
    pass

def _safe_execute(engine, query, params=None, op_name="Opération"):
    """Exécute une requête SQL de manière sécurisée avec gestion de transaction."""
    try:
        with engine.connect() as conn:
            res = conn.execute(text(query), params or {})
            conn.commit()
            return res
    except Exception as e:
        msg = f"❌ ERREUR [{op_name}]: {str(e)}"
        print(msg); raise DatabaseStarError(msg) from e

def get_or_create_calendrier(engine, date_obj: datetime) -> int:
    """Récupère ou initialise une entrée temporelle dans dim_calendrier."""
    id_date = int(date_obj.strftime('%Y%m%d'))
    try:
        with engine.connect() as conn:
            if conn.execute(text("SELECT 1 FROM dim_calendrier WHERE id_date=:i"), {'i': id_date}).fetchone():
                return id_date
            
            per = 'Nuit'
            if 6 <= date_obj.hour < 12: per = 'Matin'
            elif 12 <= date_obj.hour < 14: per = 'Midi'
            elif 14 <= date_obj.hour < 18: per = 'Après-midi'
            elif 18 <= date_obj.hour < 22: per = 'Soirée'
            
            sql = """INSERT INTO dim_calendrier (id_date, date_complete, annee, trimestre, mois, mois_nom, semaine, jour_mois, jour_semaine, jour_semaine_nom, est_weekend, est_jour_ferie, heure, minute, periode_journee)
                     VALUES (:id, :dt, :y, :q, :m, :mn, :w, :dm, :dw, :dwn, :we, :hol, :h, :mi, :p)"""
            params = {
                'id': id_date, 'dt': date_obj.date(), 'y': date_obj.year, 'q': (date_obj.month-1)//3+1, 'm': date_obj.month,
                'mn': ['', 'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre'][date_obj.month],
                'w': date_obj.isocalendar()[1], 'dm': date_obj.day, 'dw': date_obj.weekday()+1,
                'dwn': ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'][date_obj.weekday()],
                'we': date_obj.weekday() >= 5, 'hol': False, 'h': date_obj.hour, 'mi': date_obj.minute, 'p': per
            }
            conn.execute(text(sql), params); conn.commit()
            return id_date
    except Exception as e: raise DatabaseStarError(f"Calendrier fail: {e}")

def get_or_create_projet(engine, p_id: str, res_data: Dict[str, Any]) -> int:
    """Gère l'existence du projet dans dim_projet et met à jour son horodatage."""
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT id_projet FROM dim_projet WHERE project_id=:i"), {'i': p_id}).fetchone()
            if row:
                conn.execute(text("UPDATE dim_projet SET date_derniere_simulation=CURRENT_TIMESTAMP WHERE id_projet=:i"), {'i': row[0]})
                conn.commit(); return row[0]
            
            sql = "INSERT INTO dim_projet (project_id, nom_projet, reseau_nom, date_creation, date_derniere_simulation, actif) VALUES (:i, :n, :rn, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, TRUE) RETURNING id_projet"
            res = conn.execute(text(sql), {'i': p_id, 'n': p_id, 'rn': res_data.get('network', p_id)})
            conn.commit(); return res.fetchone()[0]
    except Exception as e: raise DatabaseStarError(f"Projet fail: {e}")

def get_or_create_scenario(engine, s_name: str, args) -> int:
    """Enregistre un nouveau scénario de simulation avec ses paramètres configurés."""
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT id_scenario FROM dim_scenario WHERE scenario_name=:n"), {'n': s_name}).fetchone()
            if row: return row[0]
            
            sql = """INSERT INTO dim_scenario (scenario_name, profile, mode_pompe, time_step_s, max_rounds, seuil_pression_min, seuil_pression_max, seuil_vitesse_min, seuil_vitesse_max, seuil_recurrence_pression, seuil_recurrence_energie, seuil_recurrence_vitesse, comparatif_scope, skip_courbes, skip_audit_hydraulique, inlet_demand_multiplier)
                     VALUES (:n, :p, :m, :ts, :mr, :spn, :spx, :svn, :svx, :rpn, :ren, :rvn, :cs, :sc, :sah, 1.0) RETURNING id_scenario"""
            params = {
                'n': s_name, 'p': getattr(args, 'profile', None), 'm': getattr(args, 'mode_pompe', None), 'ts': float(getattr(args, 'time_step_s', 0) or 0), 'mr': int(getattr(args, 'max_rounds', 0)),
                'spn': float(getattr(args, 'seuil', 0)), 'spx': float(getattr(args, 'seuil_max', 0)), 'svn': float(getattr(args, 'seuil_vitesse_min', 0)), 'svx': float(getattr(args, 'seuil_vitesse_max', 0)),
                'rpn': float(getattr(args, 'seuil_recurrence_pression', 0)), 'ren': float(getattr(args, 'seuil_recurrence_energie', 0)), 'rvn': float(getattr(args, 'seuil_recurrence_vitesse', 0)),
                'cs': getattr(args, 'comparatif_scope', None), 'sc': bool(getattr(args, 'skip_courbes', False)), 'sah': bool(getattr(args, 'skip_audit_hydraulique', False))
            }
            res = conn.execute(text(sql), params); conn.commit(); return res.fetchone()[0]
    except Exception as e: raise DatabaseStarError(f"Scenario fail: {e}")

def get_verdict_id(engine, v_code: str) -> int:
    """Traduit un code verdict (OK, ALERTE, CRITIQUE) en identifiant numérique."""
    norm = str(v_code).upper().strip()
    with engine.connect() as conn:
        row = conn.execute(text("SELECT id_verdict FROM dim_verdict WHERE verdict_code=:c"), {'c': norm}).fetchone()
        if row: return row[0]
        raise DatabaseStarError(f"Verdict '{norm}' inconnu.")

def test_database_connection(engine) -> Tuple[bool, str]:
    """Valide la connectivité et l'intégrité du schéma de la base de données."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            req = ['dim_calendrier', 'dim_projet', 'dim_scenario', 'dim_verdict', 'fait_simulation_kpi', 'detail_non_conformite_pression', 'detail_non_conformite_vitesse', 'detail_variantes_futur']
            sql = "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name IN :t"
            ext = [r[0] for r in conn.execute(text(sql), {'t': tuple(req)}).fetchall()]
            miss = set(req) - set(ext)
            if miss: return False, f"Tables manquantes: {', '.join(miss)}"
            return True, "Schéma en étoile validé."
    except Exception as e: return False, str(e)
