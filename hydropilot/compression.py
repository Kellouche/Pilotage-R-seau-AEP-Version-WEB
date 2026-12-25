"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Compression (gzip) des réponses JSON volumineuses. Les résultats d'un réseau de 2 000 nœuds pèsent plusieurs Mo :
        sans compression, leur téléchargement dure plus longtemps que tout le reste de la page.
        Seul le JSON est compressé : les pages HTML portent le jeton CSRF, que la compression pourrait laisser deviner.
"""

from __future__ import annotations

import gzip

from flask import request

TAILLE_MINIMALE = 10_000   # octets ; en dessous, le gain ne vaut pas le calcul
NIVEAU = 4                 # quatre à dix fois plus petit pour une fraction de seconde de calcul


def compresser_json(reponse):
    """À brancher en after_request ; rend la réponse, compressée si le navigateur l'accepte."""
    if reponse.mimetype != 'application/json' or reponse.direct_passthrough or reponse.is_streamed:
        return reponse
    reponse.vary.add('Accept-Encoding')
    if (reponse.status_code != 200 or 'Content-Encoding' in reponse.headers or 'Content-Range' in reponse.headers
            or not request.accept_encodings['gzip'] or (reponse.content_length or 0) < TAILLE_MINIMALE):
        return reponse
    reponse.set_data(gzip.compress(reponse.get_data(), NIVEAU, mtime=0))
    reponse.headers['Content-Encoding'] = 'gzip'
    return reponse
