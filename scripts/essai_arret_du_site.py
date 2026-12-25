"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Preuve réelle, avec EPANET : le site est arrêté brutalement pendant une simulation confiée au worker. Le calcul doit
        se terminer, son résultat se lire après le redémarrage du site, et valoir celui d'un calcul mené sans arrêt.
        Tout se passe dans un dossier et une base temporaires.
Usage : python -m scripts.essai_arret_du_site projects/SC2026-Base/data/<modele>.inp
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SITE = """
import sys; sys.path.insert(0, {racine!r})
from hydropilot import create_app
from core.auth import create_user_with_org
from core.database import get_db_session
from core.models import Project
app = create_app('development'); app.config.update(AUTH_REQUIRED=False)
with get_db_session() as s:
    if not s.query(Project).count():
        org = create_user_with_org(session=s, email='essai@regie-eaux.test', password='Essai-2026-solide', full_name='E', org_name='E',
                                   billing_plan='exploitation')[1]
        s.add(Project(org_id=org.id, slug='essai', name='essai')); s.commit()
app.run(host='127.0.0.1', port={port}, threaded=True)
"""
WORKER = "import sys; sys.path.insert(0, {racine!r}); from core.worker import run_worker_loop; run_worker_loop()"


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Essai:
    def __init__(self, modele: Path, par_worker: bool):
        self.dossier, self.port = Path(tempfile.mkdtemp(prefix="hydropilot_arret_")), _port()
        (self.dossier / "projects/essai/data").mkdir(parents=True)
        shutil.copy(modele, self.dossier / "projects/essai/data" / modele.name)
        self.env = {**os.environ, "DATABASE_URL": f"sqlite:///{(self.dossier / 'essai.sqlite3').as_posix()}", "PYTHONUTF8": "1",
                    "CALCULS_PAR_WORKER": str(par_worker).lower(), "STORAGE_LOCAL_ROOT": str(self.dossier / "stockage"),
                    "PYTHONPATH": str(RACINE), "WORKER_POLL_INTERVAL": "0.5"}
        self.processus: list[subprocess.Popen] = []

    def demarrer(self, code: str, journal: str) -> subprocess.Popen:
        with open(self.dossier / journal, "ab") as f:
            p = subprocess.Popen([sys.executable, "-c", code.format(racine=str(RACINE), port=self.port)], cwd=self.dossier,
                                 env=self.env, stdout=f, stderr=f)
        self.processus.append(p)
        return p

    def appeler(self, chemin: str, corps: dict | None = None) -> dict:
        requete = urllib.request.Request(f"http://127.0.0.1:{self.port}{chemin}", headers={"Content-Type": "application/json"},
                                         data=json.dumps(corps).encode() if corps is not None else None)
        with urllib.request.urlopen(requete, timeout=30) as r:
            return json.load(r)

    def site(self) -> subprocess.Popen:
        p = self.demarrer(SITE, "site.log")
        for _ in range(120):
            try:
                self.appeler("/health")
                return p
            except OSError:
                time.sleep(0.5)
        raise RuntimeError(f"site muet, voir {self.dossier / 'site.log'}")

    def etat(self) -> dict:
        try:
            return json.loads((self.dossier / "projects/essai/simulation_status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def attendre(self, condition, delai: float) -> None:
        fin = time.monotonic() + delai
        while not condition(self.etat()):
            if time.monotonic() > fin:
                raise RuntimeError(f"délai dépassé, état : {self.etat()}")
            time.sleep(0.2)

    def fermer(self) -> None:
        for p in self.processus:
            _arreter(p)


def _arreter(p: subprocess.Popen) -> None:
    """Arrêt brutal, avec le lanceur que le venv de Windows place devant l'interpréteur."""
    if p.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/F", "/T"], capture_output=True)
        else:
            p.kill()
        p.wait(timeout=20)


def _simuler(modele: Path, avec_arret: bool) -> dict:
    e = Essai(modele, par_worker=avec_arret)
    try:
        site = e.site()
        if avec_arret:
            e.demarrer(WORKER, "worker.log")
        e.appeler("/run_simulation", {"project_id": "essai", "config": {"scenario": "normal"}})
        if avec_arret:
            e.attendre(lambda s: s.get("status") == "running" and s.get("progress", 0) >= 5, 120)
            _arreter(site)
            print(f"site arrêté à {e.etat().get('progress')} % du calcul", flush=True)
        e.attendre(lambda s: s.get("status") in ("completed", "failed", "interrupted", "cancelled"), 600)
        if avec_arret:
            e.site()
        resultat = e.appeler("/get_project_results/essai")
        return {"statut": e.appeler("/simulation_status/essai")["status"], "synthese": resultat.get("summary")}
    finally:
        e.fermer()
        shutil.rmtree(e.dossier, ignore_errors=True)


def main(modele: str) -> int:
    with ThreadPoolExecutor(2) as x:
        sans, avec = x.map(lambda a: _simuler(Path(modele), a), (False, True))
    differences = {k for k in {**(sans["synthese"] or {}), **(avec["synthese"] or {})}
                   if (sans["synthese"] or {}).get(k) != (avec["synthese"] or {}).get(k)}
    print(f"sans arrêt : {sans['statut']} ; site arrêté : {avec['statut']} ; {len(sans['synthese'] or {})} indicateurs, "
          f"différences : {sorted(differences) or 'aucune'}")
    return 0 if sans["statut"] == avec["statut"] == "completed" and sans["synthese"] and not differences else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
