"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-23
Date de modification : 2026-12-25
Objet : Traduction des réglages de l'atelier en configuration de calcul, commune à la simulation
        simple et à la comparaison des scénarios.
"""

import math

from core.epanet_patterns import lire_scenario
from core.limites_pression import lire_pn
from core.modification_debit import lire_modification
from core.profils_demande import CODE_SANS_ENREGISTREMENT, lire_demande

DUREE_MAX_H = 168


def as_float(value, default=None):
    try:
        return float(str(value).strip().replace(',', '.'))
    except (TypeError, ValueError):
        return default


def as_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on', 'oui'}


def _premier(reglages, cles, defaut=None):
    return next((reglages[cle] for cle in cles if cle in reglages), defaut)


def _mode_pompe(valeur) -> str:
    texte = str(valeur or '').strip().lower()
    return 'speed' if texte in {'speed', 'vitesse variable', 'variable speed', 'vv'} else 'onoff'


def _pas_de_temps_s(valeur) -> float:
    """Pas de calcul imposé, en secondes ; 0 pour le pas automatique (ADR 0013)."""
    brut = as_float(valeur)
    if brut is None or brut <= 0:
        return 0.0
    # L'atelier envoie des heures (0,0833 / 0,25 / 0,5 / 1) ; une grande valeur est déjà en secondes.
    return float(round(brut * 3600.0 if brut <= 24 else brut))


def _duree_h(valeur):
    """Durée simulée en heures ; None pour garder celle du modèle."""
    duree = as_float(valeur)
    if duree is None or not math.isfinite(duree) or duree <= 0:
        return None
    return min(duree, DUREE_MAX_H)


def construire_config(payload) -> dict:
    payload = dict(payload or {})
    reglages = payload.get('config_overrides') or payload

    def nombre(cles, defaut):
        # Champ vidé par l'utilisateur : le navigateur envoie null.
        return as_float(_premier(reglages, cles, defaut), float(defaut))

    def booleen(cles, defaut=False):
        return as_bool(_premier(reglages, cles, defaut), defaut)

    demande = lire_demande(reglages.get('demande'))   # multiplicateur et courbe de l'atelier (ADR 0031)
    return {
        'scenario': CODE_SANS_ENREGISTREMENT if demande else lire_scenario(_premier(reglages, ['scenario', 'scenario_name'], 'normal')),
        'demande': demande,
        'mode_pompe': _mode_pompe(_premier(reglages, ['pumpMode', 'pump_mode', 'mode_pompe'])),
        'seuil': nombre(['pressureMin', 'pressure_min'], 20),
        'seuil_max': nombre(['pressureMax', 'pressure_max'], 70),
        'pn_bar': lire_pn(_premier(reglages, ['pressionNominale', 'pn_bar'])),
        'seuil_vitesse_min': nombre(['velocityMin', 'velocity_min'], 0.3),
        'seuil_vitesse_max': nombre(['velocityMax', 'velocity_max'], 2),
        'speed_start': nombre(['consigneStart', 'consigne_start', 'start_setpoint'], 0.75),
        'max_rounds': int(_premier(reglages, ['maxRounds', 'max_rounds', 'max_iterations'], 10)),
        'time_step_s': _pas_de_temps_s(_premier(reglages, ['timeStep', 'time_step'], 0.0)),
        'modification_debit': lire_modification(reglages.get('modification_debit')),
        'duree_h': _duree_h(_premier(reglages, ['duration', 'duree_h'])),
        'seuil_recurrence_pression': nombre(['seuilRecurrencePression', 'seuil_recurrence_pression'], 30),
        'seuil_recurrence_energie': nombre(['seuilRecurrenceEnergie', 'seuil_recurrence_energie'], 30),
        'seuil_recurrence_vitesse': nombre(['seuilRecurrenceVitesse', 'seuil_recurrence_vitesse'], 30),
        'seuil_listing_non_conformites': nombre(['seuilListingNonConformites', 'seuil_listing_non_conformites'], 5),
        'comparatif_scope': _premier(reglages, ['comparatifScope', 'comparatif_scope'], 'all'),
        'skip_courbes': booleen(['skipCourbes', 'skip_courbes']),
        'sources_seules': booleen(['sourcesSeules', 'sources_seules']),   # une source ouverte à la fois (ADR 0017)
        'skip_audit_hydraulique': booleen(['skipAuditHydraulique', 'skip_audit_hydraulique']),
        'console_compact': booleen(['consoleCompact', 'console_compact', 'compact_console'], True),
        'etat_start': int(_premier(reglages, ['etatStart', 'etat_start', 'initial_state'], 1)),
        'profile': _premier(reglages, ['selectedProfile', 'profile', 'demand_profile', 'demandProfile'], 'MODELE') or 'MODELE',
        'use_document_daily_inputs': booleen(['useDocumentDailyInputs', 'use_document_daily_inputs']),
        'use_hourly_pattern': booleen(['useHourlyPattern', 'use_hourly_pattern']),
        'genererGraphiquesHauteResolution': booleen(['genererGraphiquesHauteResolution', 'generer_graphiques_haute_resolution']),
        'skipPdfReports': booleen(['skipPdfReports', 'skip_pdf_reports']),
        'skipPressureProfiles': booleen(['skipPressureProfiles', 'skip_pressure_profiles']),
    }
