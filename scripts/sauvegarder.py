"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Sauvegarder, vérifier et restaurer la plateforme (règles dans core/sauvegarde.py).

    python -m scripts.sauvegarder creer
    python -m scripts.sauvegarder lister
    python -m scripts.sauvegarder verifier [nom]
    python -m scripts.sauvegarder restaurer <nom> --vers <dossier vide> [--base <adresse PostgreSQL vide>]
    python -m scripts.sauvegarder quotidien --heure 02:30        (service Docker « sauvegarde »)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from core import sauvegarde as S

logger = logging.getLogger("hydropilot.sauvegarde")


def _dossier() -> Path:
    return Path(os.environ.get("SAUVEGARDE_DOSSIER") or "sauvegardes")


def creer() -> Path:
    """Sauvegarde, relit ce qui vient d'être écrit, puis retire les plus anciennes ; jamais l'inverse."""
    from core.app_config import get_config
    from core.storage import get_storage
    adresse = os.environ.get("DATABASE_URL") or get_config().get_database_url()
    local = (os.environ.get("STORAGE_BACKEND") or "local").lower() == "local"
    # Avec un stockage S3, `projects/` n'est qu'une copie de travail du serveur : tout est dans le stockage.
    dossier = S.sauvegarder(_dossier(), adresse, get_storage(), Path("projects") if local else None)
    defauts = S.verifier(dossier)
    if defauts:
        raise S.SauvegardeImpossible(f"{dossier.name} est abîmée : {'; '.join(defauts[:5])}")
    print(f"{dossier.name} : {S.resume(S.lire_manifeste(dossier))}, relue sans défaut")
    for nom in S.purger(_dossier(), int(os.environ.get("SAUVEGARDE_RECENTES") or 14), int(os.environ.get("SAUVEGARDE_MOIS") or 6)):
        print(f"retirée : {nom}")
    return dossier


def prochaine(heure: str, maintenant: datetime) -> datetime:
    h, m = (int(x) for x in heure.split(":"))
    instant = maintenant.replace(hour=h, minute=m, second=0, microsecond=0)
    return instant if instant > maintenant else instant + timedelta(days=1)


def quotidien(heure: str) -> None:
    """Une sauvegarde par jour ; un échec est écrit au journal et retenté une heure après."""
    age = S.age_derniere(_dossier())
    suite = datetime.now() if age is None or age > 86400 else prochaine(heure, datetime.now())
    while True:
        attente = (suite - datetime.now()).total_seconds()
        if attente > 0:
            logger.info("Prochaine sauvegarde : %s", suite.strftime("%d/%m/%Y %H:%M"))
            time.sleep(attente)
        try:
            creer()
            suite = prochaine(heure, datetime.now())
        except Exception:
            logger.exception("Sauvegarde échouée ; nouvel essai dans une heure")
            suite = datetime.now() + timedelta(hours=1)


def _choisir(nom: str | None) -> Path:
    toutes = S.lister(_dossier())
    trouvee = next((d for d in toutes if d.name == nom), None) if nom else (toutes[-1] if toutes else None)
    if trouvee is None:
        raise S.SauvegardeImpossible(f"Sauvegarde introuvable : {nom or 'aucune'}")
    return trouvee


def main(arguments: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Sauvegarde et restauration d'HydroPilot")
    actions = p.add_subparsers(dest="action", required=True)
    actions.add_parser("creer")
    actions.add_parser("lister")
    actions.add_parser("verifier").add_argument("nom", nargs="?")
    r = actions.add_parser("restaurer")
    r.add_argument("nom")
    r.add_argument("--vers", required=True, type=Path)
    r.add_argument("--base", help="adresse d'une base PostgreSQL vide")
    actions.add_parser("quotidien").add_argument("--heure", default="02:30")
    a = p.parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if a.action == "creer":
            creer()
        elif a.action == "lister":
            for d in S.lister(_dossier()):
                print(f"{d.name}  {S.resume(S.lire_manifeste(d))}")
        elif a.action == "verifier":
            d = _choisir(a.nom)
            defauts = S.verifier(d)
            print("\n".join(defauts) if defauts else f"{d.name} : restaurable")
            return 1 if defauts else 0
        elif a.action == "restaurer":
            d = _choisir(a.nom)
            print(f"{d.name} restaurée dans {a.vers} : {S.resume(S.restaurer(d, a.vers, a.base))}")
        else:
            quotidien(a.heure)
    except S.SauvegardeImpossible as erreur:
        print(f"Refusé : {erreur}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
