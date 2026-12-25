"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Adresse publique du site, pour les liens envoyés par courriel. Elle vient du réglage ADRESSE_SITE et jamais de la
        requête : l'en-tête Host est choisi par le visiteur, qui pourrait faire envoyer à un client un lien vers son propre site.
"""

import logging
import os
from urllib.parse import urlsplit

from flask import current_app, url_for

logger = logging.getLogger(__name__)


def adresse_site() -> str:
    """« https://exemple.dz » sans barre finale, ou chaîne vide si rien d'utilisable n'est réglé.

    RENDER_EXTERNAL_URL est posée par l'hébergeur Render lui-même.
    """
    for nom in ("ADRESSE_SITE", "RENDER_EXTERNAL_URL"):
        valeur = os.environ.get(nom, "").strip()
        if not valeur:
            continue
        parties = urlsplit(valeur)
        if parties.scheme in ("http", "https") and parties.netloc:
            return f"{parties.scheme}://{parties.netloc}"
        logger.error("%s n'est pas une adresse complète (attendu : https://…) : réglage ignoré.", nom)
    return ""


def lien_courriel(route: str, **valeurs) -> str:
    """Lien complet à écrire dans un courriel ; chaîne vide en production si l'adresse du site n'est pas réglée."""
    site = adresse_site()
    if site:
        return site + url_for(route, **valeurs)
    if current_app.config.get("ENVIRONMENT") == "production":
        return ""
    return url_for(route, _external=True, **valeurs)
