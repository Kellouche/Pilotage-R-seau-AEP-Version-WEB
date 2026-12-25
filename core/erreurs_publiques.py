"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Texte d'une erreur montré à l'utilisateur. Le détail technique (chemin du serveur, requête SQL, trace) reste dans
        le journal, retrouvable par une référence ; un message écrit pour l'utilisateur passe, sans les chemins.
"""

from __future__ import annotations

import logging
import re
import uuid

from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

# Erreurs du programme ou du système : leur texte n'aide pas l'utilisateur et décrit l'intérieur du serveur.
_TECHNIQUES = (SQLAlchemyError, KeyError, IndexError, TypeError, AttributeError, ImportError, NameError, UnicodeError)
_CHEMIN = re.compile(r"(?:(?<![\w])[A-Za-z]:[\\/]|(?<![\w/:.<])/(?=[\w.\-]+/))[^\s'\"<>|:]*")


def _nom_seul(trouve: re.Match) -> str:
    return re.split(r"[\\/]", trouve.group(0).rstrip("\\/"))[-1]


def detail_public(exc: BaseException) -> str:
    """Texte à montrer pour cette erreur ; à appeler depuis le bloc `except`."""
    texte = str(exc).strip()
    if not texte or isinstance(exc, _TECHNIQUES) or (isinstance(exc, OSError) and exc.errno is not None):
        reference = uuid.uuid4().hex[:8]
        logger.error("Erreur interne, référence %s", reference, exc_info=exc)
        return f"erreur interne, référence {reference} (détail dans le journal du serveur)"
    logger.warning("Erreur renvoyée à l'utilisateur : %s", texte, exc_info=exc)
    return _CHEMIN.sub(_nom_seul, texte)
