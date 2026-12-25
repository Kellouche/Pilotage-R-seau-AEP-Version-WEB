"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-24
Date de modification : 2026-12-25
Objet : Journaux du serveur et du worker sur la sortie standard. Chaque ligne porte le numéro de la requête
        web et celui du calcul en cours. Texte en développement, une ligne JSON en production ;
        LOG_FORMAT (json ou texte) et LOG_LEVEL l'emportent. Les adresses de courriel sont masquées en JSON.
"""

import functools
import json
import logging
import logging.config
import os
import re
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

ENTETE_REQUETE = 'X-Request-ID'
NUMERO_VALIDE = re.compile(r'[A-Za-z0-9-]{8,64}')
ADRESSE = re.compile(r'([\w.+-])[\w.+-]*@([\w-]+(?:\.[\w-]+)+)')

requete: ContextVar[str | None] = ContextVar('requete', default=None)
travail: ContextVar[str | None] = ContextVar('travail', default=None)

logger = logging.getLogger('hydropilot.requetes')


def masquer(texte: str) -> str:
    """« prenom.nom@regie-eaux.dz » devient « p…@regie-eaux.dz » : assez pour reconnaître un compte, pas pour en dresser la liste."""
    return ADRESSE.sub(r'\1…@\2', texte)


class Contexte(logging.Filter):
    """Ajoute à chaque ligne la requête et le calcul en cours."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id, record.job_id = requete.get(), travail.get()
        return True


class FormatJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        ligne = {
            'date': datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec='milliseconds'),
            'niveau': record.levelname, 'source': record.name, 'message': masquer(record.getMessage()),
        }
        for cle in ('request_id', 'job_id'):
            if getattr(record, cle, None):
                ligne[cle] = getattr(record, cle)
        if record.exc_info:
            ligne['erreur'] = masquer(self.formatException(record.exc_info))
        return json.dumps(ligne, ensure_ascii=False)


def configurer(production: bool = False) -> None:
    choix = os.environ.get('LOG_FORMAT', '').strip().lower()
    en_json = choix == 'json' or (production and choix != 'texte')
    niveau = os.environ.get('LOG_LEVEL', 'INFO').strip().upper()
    if niveau not in ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'):
        niveau = 'INFO'
    logging.config.dictConfig({
        'version': 1, 'disable_existing_loggers': False,
        'filters': {'contexte': {'()': Contexte}},
        'formatters': {'texte': {'format': '[%(levelname)s] %(message)s'}, 'json': {'()': FormatJson}},
        'handlers': {'console': {
            'class': 'logging.StreamHandler', 'stream': 'ext://sys.stdout',
            'formatter': 'json' if en_json else 'texte', 'filters': ['contexte'],
        }},
        'root': {'handlers': ['console'], 'level': niveau},
        'loggers': {'werkzeug': {'level': 'ERROR', 'handlers': ['console'], 'propagate': False}},
    })


def installer(app) -> None:
    """Numérote chaque requête, le rend au client (X-Request-ID) et consigne les réponses en erreur du serveur."""
    from flask import request

    @app.before_request
    def numeroter():
        recu = request.headers.get(ENTETE_REQUETE, '')   # posé par le serveur frontal, s'il y en a un
        requete.set(recu if NUMERO_VALIDE.fullmatch(recu) else uuid.uuid4().hex)

    @app.after_request
    def consigner(reponse):
        if requete.get():
            reponse.headers[ENTETE_REQUETE] = requete.get()
        if reponse.status_code >= 500:
            # Le chemin seul : les paramètres d'adresse peuvent contenir des données personnelles.
            logger.error("Réponse %s : %s %s", reponse.status_code, request.method, request.path)
        return reponse

    @app.teardown_request
    def oublier(_erreur):
        requete.set(None)   # le même thread sert ensuite une autre requête


def suivre_travail(fonction):
    """Décore une fonction dont le premier argument est job_id : ses lignes de journal portent ce numéro."""
    @functools.wraps(fonction)
    def suivie(job_id, *args, **kwargs):
        jeton = travail.set(str(job_id))
        try:
            return fonction(job_id, *args, **kwargs)
        finally:
            travail.reset(jeton)
    return suivie
