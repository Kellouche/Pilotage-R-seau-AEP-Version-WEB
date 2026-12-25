"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Avis de fin de calcul par courriel. Pendant un calcul, un utilisateur peut demander à être prévenu ; sa demande est
        gardée dans projects/<id>/avis_fin.json jusqu'à la fin de ce calcul, puis effacée. Le message donne le nom du projet,
        l'issue et un lien : aucun résultat ne sort du site. Point d'entrée unique pour brancher un autre canal : avertir_fin().
"""

import html
import json
import logging
import os
import threading
import uuid
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import select

from core.acces_projet import decision_acces_projet
from core.adresse_site import adresse_site
from core.changement_adresse import _corps
from core.database import get_db_session
from core.etat_calcul import lire_etat, remplacer_fichier
from core.mailer import _envoyer_email, _nom_affichable, envoi_possible
from core.models import Project, User

logger = logging.getLogger(__name__)

FICHIER_AVIS = 'avis_fin.json'
# Issue du calcul : objet du message, phrase, page ouverte par le lien.
ISSUES = {
    'termine': ('Calcul terminé', 'est terminé. Ses résultats sont prêts.', '/resultats', 'Ouvrir les résultats'),
    'comparaison': ('Comparaison terminée', "est terminé : les profils de demande sont comparés. Le classement est dans l'atelier.", '', "Ouvrir l'atelier"),
    'echec': ("Calcul non abouti", "n'a pas abouti. L'atelier en donne la cause.", '', "Ouvrir l'atelier"),
    'interrompu': ('Calcul interrompu', "a été interrompu par un arrêt du service. Relancez-le depuis l'atelier.", '', "Ouvrir l'atelier"),
}


def avis_possible() -> bool:
    """Un message ne part que si un serveur de courriel et l'adresse publique du site sont réglés."""
    return envoi_possible() and bool(adresse_site())


def _lire(fichier: Path) -> dict:
    try:
        contenu = json.loads(fichier.read_text(encoding='utf-8'))
        return contenu if isinstance(contenu, dict) else {}
    except (OSError, ValueError):
        return {}


def _demandes(dossier: Path, job_id) -> list[str]:
    """Utilisateurs à prévenir pour ce calcul ; une demande faite pour un calcul précédent ne compte pas."""
    avis = _lire(dossier / FICHIER_AVIS)
    return [str(u) for u in avis.get('utilisateurs') or []] if job_id and avis.get('job_id') == job_id else []


def est_demande(dossier: Path, user_id: str) -> bool:
    return str(user_id) in _demandes(dossier, lire_etat(dossier).get('job_id'))


def demander(dossier: Path, user_id: str, voulu: bool) -> None:
    """Enregistre ou retire la demande de cet utilisateur pour le calcul en cours."""
    job_id = lire_etat(dossier).get('job_id')
    utilisateurs = [u for u in _demandes(dossier, job_id) if u != str(user_id)] + ([str(user_id)] if voulu else [])
    cible = dossier / FICHIER_AVIS
    if not job_id or not utilisateurs:
        cible.unlink(missing_ok=True)
        return
    temporaire = cible.with_name(f'{FICHIER_AVIS}.{uuid.uuid4().hex}.tmp')
    temporaire.write_text(json.dumps({'job_id': job_id, 'utilisateurs': utilisateurs}), encoding='utf-8')
    remplacer_fichier(temporaire, cible)


def _destinataires(slug: str, utilisateurs: list[str]) -> tuple[str, list[tuple[str, str]]]:
    """Nom du projet et (nom, adresse) de ceux qui peuvent encore l'ouvrir : compte actif, adresse vérifiée, projet de leur organisation."""
    with get_db_session() as session:
        projet = session.execute(select(Project).where(Project.slug == slug)).scalars().first()
        nom_projet = projet.name if projet and projet.name else slug
        comptes = session.execute(select(User).where(
            User.id.in_(utilisateurs), User.is_active.is_(True), User.email_verified.is_(True))).scalars().all()
        lus = [(u.full_name or '', u.email, [m.organization for m in u.memberships]) for u in comptes]
    return nom_projet, [(nom, adresse) for nom, adresse, orgs in lus if any(decision_acces_projet(slug, org) == 'proprietaire' for org in orgs)]


def _envoyer(slug: str, utilisateurs: list[str], issue: str) -> None:
    try:
        objet, phrase, page, bouton = ISSUES[issue]
        nom, destinataires = _destinataires(slug, utilisateurs)
        nom = ' '.join(nom.split())[:80]   # saisi par un utilisateur : ni saut de ligne ni longueur libre dans l'objet
        lien = f'{adresse_site()}/simulation/{quote(slug)}{page}'
        lien_html = (f'<p><a href="{html.escape(lien)}" style="display:inline-block;padding:12px 20px;border-radius:8px;'
                     f'background:#0b7a85;color:#ffffff;text-decoration:none;font-weight:600;">{html.escape(bouton)}</a></p>')
        for personne, adresse in destinataires:
            bonjour, texte = _nom_affichable(personne), f'Le calcul du projet « {nom} » {phrase}'
            _envoyer_email(adresse, f'HydroPilot — {objet} : {nom}',
                           f"Bonjour {bonjour},\n\n{texte}\n\n{lien}\n\nVous recevez ce message parce que vous l'avez demandé pendant ce calcul.\n",
                           _corps(objet, html.escape(bonjour), html.escape(texte), lien_html), 'Avis de fin de calcul', lien)
    except Exception:
        logger.exception("Avis de fin de calcul non envoyé (projet=%s)", slug)


def avertir_fin(slug: str, job_id, issue: str | None) -> None:
    """À appeler à la fin d'un calcul ; issue None : calcul arrêté par l'utilisateur, personne n'est prévenu. Ne lève jamais d'erreur."""
    try:
        dossier = Path('projects') / slug
        if not _demandes(dossier, job_id):   # personne, ou une demande faite pour un autre calcul : elle reste à lui
            return
        pris = dossier / f'{FICHIER_AVIS}.{uuid.uuid4().hex}.pris'
        os.replace(dossier / FICHIER_AVIS, pris)   # un seul processus prend la demande : jamais deux messages
        avis = _lire(pris)
        pris.unlink(missing_ok=True)
        if issue and avis.get('utilisateurs') and avis.get('job_id') == job_id:
            # Un fil à part : un serveur de courriel lent ne retient pas le calcul suivant.
            threading.Thread(target=_envoyer, args=(slug, [str(u) for u in avis['utilisateurs']], issue)).start()
    except Exception:
        logger.exception("Avis de fin de calcul non traité (projet=%s)", slug)


def avertir_interrompus() -> None:
    """Au démarrage : prévient pour les calculs coupés par l'arrêt précédent. Un calcul qui tourne ailleurs n'est pas touché."""
    from core.identite_processus import processus_disparu
    for fichier in Path('projects').glob(f'*/{FICHIER_AVIS}'):
        etat = lire_etat(fichier.parent)
        if etat.get('status') == 'running' and not etat.get('en_attente') and processus_disparu(etat.get('proprietaire')):
            avertir_fin(fichier.parent.name, etat.get('job_id'), 'interrompu')
