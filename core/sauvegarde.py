"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Sauvegarde de la base et des fichiers, vérification, restauration dans un emplacement vide.

Dossier de sauvegarde :
    objets/ab/<sha256>            contenu d'un fichier, une seule fois même s'il figure dans dix sauvegardes
    2026-12-25_023000/base.*      copie de la base (SQLite) ou archive pg_dump (PostgreSQL)
    2026-12-25_023000/manifeste.json   ce que contient la sauvegarde, avec l'empreinte de chaque fichier

La base est copiée avant les fichiers : un fichier ajouté entre les deux est en trop, jamais manquant.
Une restauration n'écrit jamais sur des données existantes.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Optional

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

logger = logging.getLogger(__name__)

MANIFESTE = "manifeste.json"
EN_COURS = ".en_cours"
FORMAT_NOM = "%Y-%m-%d_%H%M%S"
BLOC = 1024 * 1024


class SauvegardeImpossible(RuntimeError):
    """La sauvegarde ou la restauration ne peut pas se faire ; rien n'a été remplacé."""


def _empreinte(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        while bloc := f.read(BLOC):
            h.update(bloc)
    return h.hexdigest()


def _objet(racine: Path, empreinte: str) -> Path:
    return racine / "objets" / empreinte[:2] / empreinte


def _sous(racine: Path, relatif: str) -> Path:
    """Chemin d'un fichier restauré, toujours sous la racine, même si le manifeste a été modifié."""
    cible = (racine / relatif).resolve()
    if not cible.is_relative_to(racine.resolve()):
        raise SauvegardeImpossible(f"Chemin refusé dans le manifeste : {relatif}")
    return cible


# ---------- Base de données ----------

def _comptes(connexion) -> dict[str, int]:
    tables = sorted(inspect(connexion).get_table_names())
    citer = connexion.dialect.identifier_preparer.quote
    return {t: int(connexion.execute(text(f"SELECT COUNT(*) FROM {citer(t)}")).scalar_one()) for t in tables}


def _outil_pg(nom: str, url, arguments: list[str]) -> None:
    """Lance un outil PostgreSQL ; le mot de passe passe par l'environnement, jamais par la ligne de commande."""
    programme = shutil.which(nom)
    if not programme:
        raise SauvegardeImpossible(f"{nom} est introuvable : installer le client PostgreSQL.")
    connexion = ["--host", url.host or "localhost", "--port", str(url.port or 5432), "--username", url.username or "",
                 "--no-password"]
    resultat = subprocess.run([programme, *connexion, *arguments], capture_output=True, text=True, errors="replace",
                              env={**os.environ, "PGPASSWORD": url.password or ""})
    if resultat.returncode != 0:
        raise SauvegardeImpossible(f"{nom} a échoué (code {resultat.returncode}) : {resultat.stderr.strip()[-500:]}")


def _copier_base(adresse: str, dossier: Path) -> dict[str, Any]:
    url = make_url(adresse)
    genre = url.get_backend_name()
    if genre == "sqlite":
        source = Path(url.database or "")
        if not url.database or url.database == ":memory:" or not source.is_file():
            raise SauvegardeImpossible(f"Base SQLite introuvable : {source.name or 'en mémoire'}")
        fichier = dossier / "base.sqlite3"
        origine, copie = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True), sqlite3.connect(fichier)
        try:
            origine.backup(copie)   # copie cohérente même si l'application écrit pendant ce temps
        finally:
            copie.close()
            origine.close()
        comptes = _controler_sqlite(fichier)
    elif genre == "postgresql":
        fichier = dossier / "base.dump"
        moteur = create_engine(adresse)
        try:
            # Comptes et archive pris sur le même instantané : la restauration se compare ligne à ligne.
            with moteur.connect().execution_options(isolation_level="REPEATABLE READ") as c:
                instantane = c.execute(text("SELECT pg_export_snapshot()")).scalar_one()
                comptes = _comptes(c)
                _outil_pg("pg_dump", url, ["--format=custom", "--no-owner", f"--snapshot={instantane}",
                                           f"--file={fichier}", f"--dbname={url.database}"])
        finally:
            moteur.dispose()
    else:
        raise SauvegardeImpossible(f"Moteur de base non pris en charge : {genre}")
    return {"moteur": genre, "fichier": fichier.name, "sha256": _empreinte(fichier), "octets": fichier.stat().st_size,
            "lignes": comptes}


def _controler_sqlite(fichier: Path) -> dict[str, int]:
    moteur = create_engine(f"sqlite:///{fichier.as_posix()}")
    try:
        with moteur.connect() as c:
            etat = c.execute(text("PRAGMA integrity_check")).scalar_one()
            if etat != "ok":
                raise SauvegardeImpossible(f"Base copiée illisible : {etat}")
            return _comptes(c)
    finally:
        moteur.dispose()


# ---------- Fichiers ----------

def _deposer(racine: Path, source: Path) -> tuple[str, int]:
    """Range le contenu d'un fichier dans objets/ et rend son empreinte ; un contenu déjà présent n'est pas recopié."""
    temporaire = racine / "objets" / f".depot-{os.getpid()}"
    temporaire.parent.mkdir(parents=True, exist_ok=True)
    h, octets = hashlib.sha256(), 0
    with open(source, "rb") as lu, open(temporaire, "wb") as ecrit:
        while bloc := lu.read(BLOC):
            h.update(bloc)
            ecrit.write(bloc)
            octets += len(bloc)
    empreinte = h.hexdigest()
    cible = _objet(racine, empreinte)
    if cible.exists() and cible.stat().st_size == octets:
        temporaire.unlink()
    else:
        cible.parent.mkdir(parents=True, exist_ok=True)
        os.replace(temporaire, cible)
    return empreinte, octets


def _fichiers_du_dossier(dossier: Path) -> Iterator[tuple[str, Path]]:
    for base, sous, noms in os.walk(dossier, followlinks=False):
        sous[:] = sorted(s for s in sous if not (Path(base) / s).is_symlink())
        for nom in sorted(noms):
            chemin = Path(base) / nom
            if not chemin.is_symlink():
                yield chemin.relative_to(dossier).as_posix(), chemin


def _ranger_dossier(racine: Path, dossier: Path) -> dict[str, list]:
    contenu = {}
    for relatif, chemin in _fichiers_du_dossier(dossier):
        try:
            contenu[relatif] = list(_deposer(racine, chemin))
        except FileNotFoundError:
            logger.info("Fichier supprimé pendant la sauvegarde : %s", relatif)
    return contenu


def _ranger_stockage(racine: Path, stockage) -> dict[str, list]:
    from core.storage import StorageNotFoundError
    contenu, passage = {}, racine / "objets" / f".lecture-{os.getpid()}"
    passage.parent.mkdir(parents=True, exist_ok=True)
    try:
        for cle in stockage.list_keys(""):
            try:
                stockage.get_file(cle, passage)
            except StorageNotFoundError:
                logger.info("Objet supprimé pendant la sauvegarde : %s", cle)
                continue
            contenu[cle] = list(_deposer(racine, passage))
    finally:
        passage.unlink(missing_ok=True)
    return contenu


# ---------- Opérations ----------

def sauvegarder(racine: Path, adresse_base: str, stockage=None, dossier_projets: Optional[Path] = None,
                maintenant: Optional[datetime] = None) -> Path:
    """Crée une sauvegarde complète et rend son dossier. Interrompue, elle garde le suffixe `.en_cours` et ne compte pas."""
    racine = Path(racine)
    if dossier_projets and racine.resolve().is_relative_to(Path(dossier_projets).resolve()):
        raise SauvegardeImpossible("Le dossier de sauvegarde ne peut pas être dans les données sauvegardées.")
    maintenant = maintenant or datetime.now()
    final = racine / maintenant.strftime(FORMAT_NOM)
    travail = final.with_name(final.name + EN_COURS)
    if final.exists() or travail.exists():
        raise SauvegardeImpossible(f"La sauvegarde {final.name} existe déjà.")
    travail.mkdir(parents=True, mode=0o700)
    manifeste = {"version": 1, "date": maintenant.isoformat(timespec="seconds"), "base": _copier_base(adresse_base, travail),
                 "stockage": _ranger_stockage(racine, stockage) if stockage is not None else None,
                 "projets": _ranger_dossier(racine, Path(dossier_projets)) if dossier_projets and Path(dossier_projets).is_dir() else None}
    (travail / MANIFESTE).write_text(json.dumps(manifeste, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(travail, final)
    logger.info("Sauvegarde %s terminée : %s", final.name, resume(manifeste))
    return final


def lister(racine: Path) -> list[Path]:
    """Sauvegardes terminées, de la plus ancienne à la plus récente."""
    racine = Path(racine)
    return sorted(d for d in racine.iterdir() if d.is_dir() and (d / MANIFESTE).is_file() and _date(d)) if racine.is_dir() else []


def _date(dossier: Path) -> Optional[datetime]:
    try:
        return datetime.strptime(dossier.name, FORMAT_NOM)
    except ValueError:
        return None


def lire_manifeste(dossier: Path) -> dict[str, Any]:
    return json.loads((Path(dossier) / MANIFESTE).read_text(encoding="utf-8"))


def resume(manifeste: dict[str, Any]) -> str:
    fichiers = [v for partie in ("stockage", "projets") for v in (manifeste.get(partie) or {}).values()]
    return (f"{sum(manifeste['base']['lignes'].values())} lignes en base, {len(fichiers)} fichiers, "
            f"{(sum(v[1] for v in fichiers) + manifeste['base']['octets']) / 1e6:.1f} Mo")


def verifier(dossier: Path) -> list[str]:
    """Relit toute la sauvegarde ; rend la liste des défauts, vide si elle est restaurable."""
    dossier = Path(dossier)
    manifeste, defauts, vus = lire_manifeste(dossier), [], {}
    base = dossier / manifeste["base"]["fichier"]
    if not base.is_file() or _empreinte(base) != manifeste["base"]["sha256"]:
        defauts.append("la copie de la base manque ou a changé")
    elif manifeste["base"]["moteur"] == "sqlite" and _controler_sqlite(base) != manifeste["base"]["lignes"]:
        defauts.append("la copie de la base n'a pas le nombre de lignes attendu")
    for partie in ("stockage", "projets"):
        for nom, (empreinte, _octets) in (manifeste.get(partie) or {}).items():
            if empreinte not in vus:
                objet = _objet(dossier.parent, empreinte)
                vus[empreinte] = objet.is_file() and _empreinte(objet) == empreinte
            if not vus[empreinte]:
                defauts.append(f"{partie} : {nom} manque ou a changé")
    return defauts


def restaurer(dossier: Path, vers: Path, adresse_base: Optional[str] = None) -> dict[str, Any]:
    """Restaure dans le dossier `vers`, qui doit être vide : base.sqlite3, stockage/, projets/.

    Archive PostgreSQL : `adresse_base` désigne une base vide où la charger. Le nombre de lignes est ensuite comparé.
    """
    dossier, vers = Path(dossier), Path(vers)
    defauts = verifier(dossier)
    if defauts:
        raise SauvegardeImpossible(f"Sauvegarde abîmée, rien n'a été restauré : {'; '.join(defauts[:5])}")
    if vers.exists() and any(vers.iterdir()):
        raise SauvegardeImpossible(f"Le dossier {vers} n'est pas vide : rien n'a été restauré.")
    manifeste = lire_manifeste(dossier)
    base = manifeste["base"]
    if base["moteur"] == "postgresql":
        lignes = _charger_postgresql(dossier / base["fichier"], adresse_base)
        vers.mkdir(parents=True, exist_ok=True)
    else:
        vers.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dossier / base["fichier"], vers / "base.sqlite3")
        lignes = _controler_sqlite(vers / "base.sqlite3")
    if lignes != base["lignes"]:
        raise SauvegardeImpossible("La base restaurée n'a pas le nombre de lignes de la sauvegarde.")
    for partie in ("stockage", "projets"):
        for nom, (empreinte, _octets) in (manifeste.get(partie) or {}).items():
            cible = _sous(vers / partie, nom)
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_objet(dossier.parent, empreinte), cible)
    return manifeste


def _charger_postgresql(archive: Path, adresse: Optional[str]) -> dict[str, int]:
    if not adresse:
        raise SauvegardeImpossible("Indiquer l'adresse d'une base PostgreSQL vide pour cette sauvegarde.")
    url, moteur = make_url(adresse), create_engine(adresse)
    try:
        with moteur.connect() as c:
            if inspect(c).get_table_names():
                raise SauvegardeImpossible("La base de destination contient déjà des tables : rien n'a été restauré.")
        _outil_pg("pg_restore", url, ["--no-owner", "--exit-on-error", "--single-transaction", f"--dbname={url.database}",
                                      str(archive)])
        with moteur.connect() as c:
            return _comptes(c)
    finally:
        moteur.dispose()


def purger(racine: Path, recentes: int = 14, mois: int = 6) -> list[str]:
    """Garde les `recentes` dernières sauvegardes et la première de chacun des `mois` derniers mois ; rend les supprimées."""
    if recentes < 1:
        raise SauvegardeImpossible("Il faut garder au moins une sauvegarde.")
    racine, toutes = Path(racine), lister(racine)
    premieres: dict[str, Path] = {}
    for d in toutes:
        premieres.setdefault(d.name[:7], d)
    gardees = set(toutes[-recentes:]) | {premieres[m] for m in sorted(premieres)[-mois:]} if mois > 0 else set(toutes[-recentes:])
    supprimees = [d for d in toutes if d not in gardees]
    for d in supprimees:
        shutil.rmtree(d)
    if supprimees:
        utiles = {v[0] for d in lister(racine) for m in [lire_manifeste(d)]
                  for partie in ("stockage", "projets") for v in (m.get(partie) or {}).values()}
        for objet in (racine / "objets").glob("??/*"):
            if objet.name not in utiles:
                objet.unlink()
    return [d.name for d in supprimees]


def age_derniere(racine: Path, maintenant: Optional[datetime] = None) -> Optional[float]:
    """Âge en secondes de la dernière sauvegarde terminée ; None s'il n'y en a aucune."""
    toutes = lister(racine)
    return ((maintenant or datetime.now()) - _date(toutes[-1])).total_seconds() if toutes else None
