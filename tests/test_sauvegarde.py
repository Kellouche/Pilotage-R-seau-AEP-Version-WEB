"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Sauvegardes (core/sauvegarde.py, scripts/sauvegarder.py) : restauration identique après perte totale, défauts
        détectés, aucune écriture sur des données existantes, rotation. La partie PostgreSQL ne tourne que si
        ESSAI_POSTGRES_URL désigne une base jetable (intégration continue).
"""

import json
import os
import shutil
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from core import sauvegarde as S
from core.models import Base, Organization, Project
from core.storage import LocalStore
from scripts import sauvegarder as commande

JOUR = datetime(2026, 12, 25, 2, 30)


def _remplir(adresse):
    moteur = create_engine(adresse)
    Base.metadata.create_all(moteur)
    with sessionmaker(bind=moteur)() as s:
        org = Organization(name="Régie autonome des eaux", slug="regie-sauvegarde")
        s.add(org)
        s.flush()
        s.add(Project(org_id=org.id, slug="reseau-a", name="Réseau d'été"))
        s.commit()
    moteur.dispose()


@pytest.fixture
def site(tmp_path):
    adresse = f"sqlite:///{(tmp_path / 'site.sqlite3').as_posix()}"
    _remplir(adresse)
    stockage = LocalStore(tmp_path / "stockage")
    stockage.put_bytes("org-1/reseau-a/data/réseau.inp", b"[JUNCTIONS]\n N1 10 5\n")
    projets = tmp_path / "projets"
    (projets / "reseau-a").mkdir(parents=True)
    (projets / "reseau-a" / "copie.inp").write_bytes(b"[JUNCTIONS]\n N1 10 5\n")
    (projets / "reseau-a" / "results_core.json").write_text('{"a": 1}', encoding="utf-8")
    return {"adresse": adresse, "stockage": stockage, "projets": projets, "racine": tmp_path / "sauvegardes", "tmp": tmp_path}


def _creer(site, instant=JOUR):
    return S.sauvegarder(site["racine"], site["adresse"], site["stockage"], site["projets"], maintenant=instant)


def _contenu(dossier):
    return {f.relative_to(dossier).as_posix(): f.read_bytes() for f in dossier.rglob("*") if f.is_file()}


def test_restauration_identique_apres_perte_totale(site):
    d = _creer(site)
    avant = _contenu(site["projets"]), _contenu(site["tmp"] / "stockage")
    shutil.rmtree(site["projets"])
    shutil.rmtree(site["tmp"] / "stockage")
    (site["tmp"] / "site.sqlite3").unlink()

    vers = site["tmp"] / "restaure"
    S.restaurer(d, vers)

    assert (_contenu(vers / "projets"), _contenu(vers / "stockage")) == avant
    moteur = create_engine(f"sqlite:///{(vers / 'base.sqlite3').as_posix()}")
    with sessionmaker(bind=moteur)() as s:
        assert s.scalar(select(Project.name)) == "Réseau d'été"
    moteur.dispose()
    assert LocalStore(vers / "stockage").get_bytes("org-1/reseau-a/data/réseau.inp").startswith(b"[JUNCTIONS]")


def test_contenu_commun_range_une_seule_fois(site):
    _creer(site)
    _creer(site, JOUR + timedelta(days=1))
    assert len(list((site["racine"] / "objets").glob("??/*"))) == 2   # le modèle, présent quatre fois, et les résultats
    assert not list((site["racine"] / "objets").glob(".*"))


def test_defaut_detecte_et_restauration_refusee(site):
    d = _creer(site)
    assert S.verifier(d) == []
    objet = next((site["racine"] / "objets").glob("??/*"))
    objet.write_bytes(b"abime")
    assert S.verifier(d)
    with pytest.raises(S.SauvegardeImpossible, match="abîmée"):
        S.restaurer(d, site["tmp"] / "restaure")
    assert not (site["tmp"] / "restaure").exists()


def test_base_abimee_detectee(site):
    d = _creer(site)
    with open(d / "base.sqlite3", "ab") as f:
        f.write(b"x")
    assert S.verifier(d) == ["la copie de la base manque ou a changé"]


def test_jamais_sur_des_donnees_existantes(site):
    d = _creer(site)
    vers = site["tmp"] / "occupe"
    vers.mkdir()
    (vers / "important.txt").write_text("à garder", encoding="utf-8")
    with pytest.raises(S.SauvegardeImpossible, match="pas vide"):
        S.restaurer(d, vers)
    assert [f.name for f in vers.iterdir()] == ["important.txt"]


def test_manifeste_modifie_ne_sort_pas_du_dossier(site):
    d = _creer(site)
    m = S.lire_manifeste(d)
    m["projets"]["../../evade.txt"] = next(iter(m["projets"].values()))
    (d / S.MANIFESTE).write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(S.SauvegardeImpossible, match="Chemin refusé"):
        S.restaurer(d, site["tmp"] / "x" / "restaure")
    assert not list(site["tmp"].rglob("evade.txt"))


def test_sauvegarde_interrompue_ne_compte_pas(site, monkeypatch):
    def panne(*_a, **_k):
        raise OSError("disque plein")
    monkeypatch.setattr(S, "_ranger_dossier", panne)
    with pytest.raises(OSError):
        _creer(site)
    assert S.lister(site["racine"]) == [] and S.age_derniere(site["racine"]) is None


def test_rotation_garde_les_recentes_et_une_par_mois(site):
    dates = [datetime(2026, 9, 1), datetime(2026, 9, 2), datetime(2026, 10, 5), datetime(2026, 12, 20), datetime(2026, 12, 21),
             datetime(2026, 12, 22)]
    for i, instant in enumerate(dates):
        (site["projets"] / "variable.txt").write_text(f"version {i}", encoding="utf-8")
        _creer(site, instant)
    assert S.purger(site["racine"], recentes=2, mois=2) == ["2026-09-01_000000", "2026-09-02_000000"]
    restantes = S.lister(site["racine"])
    assert [d.name[:10] for d in restantes] == ["2026-10-05", "2026-12-20", "2026-12-21", "2026-12-22"]
    assert all(S.verifier(d) == [] for d in restantes)
    assert len(list((site["racine"] / "objets").glob("??/*"))) == 2 + 4   # les deux versions retirées sont effacées
    with pytest.raises(S.SauvegardeImpossible):
        S.purger(site["racine"], recentes=0)


def test_dossier_de_sauvegarde_hors_des_donnees(site):
    with pytest.raises(S.SauvegardeImpossible, match="données sauvegardées"):
        S.sauvegarder(site["projets"] / "copies", site["adresse"], None, site["projets"])


def test_ligne_de_commande(site, monkeypatch, capsys):
    monkeypatch.chdir(site["tmp"])
    (site["tmp"] / "projets").rename(site["tmp"] / "projects")
    for cle, valeur in {"DATABASE_URL": site["adresse"], "STORAGE_LOCAL_ROOT": str(site["tmp"] / "stockage"),
                        "SAUVEGARDE_DOSSIER": str(site["racine"]), "STORAGE_BACKEND": "local"}.items():
        monkeypatch.setenv(cle, valeur)
    assert commande.main(["creer"]) == 0
    assert "relue sans défaut" in capsys.readouterr().out
    assert commande.main(["verifier"]) == 0
    nom = S.lister(site["racine"])[0].name
    assert commande.main(["restaurer", nom, "--vers", str(site["tmp"] / "retour")]) == 0
    assert (site["tmp"] / "retour" / "projets" / "reseau-a" / "results_core.json").is_file()
    assert commande.main(["restaurer", "absente", "--vers", str(site["tmp"] / "autre")]) == 1


def test_heure_de_la_prochaine_sauvegarde():
    assert commande.prochaine("02:30", datetime(2026, 12, 25, 1, 0)) == datetime(2026, 12, 25, 2, 30)
    assert commande.prochaine("02:30", datetime(2026, 12, 25, 2, 30)) == datetime(2026, 12, 26, 2, 30)


@pytest.mark.skipif(not os.environ.get("ESSAI_POSTGRES_URL"), reason="aucune base PostgreSQL d'essai")
def test_postgresql_sauvegarde_et_restaure(tmp_path):
    url = make_url(os.environ["ESSAI_POSTGRES_URL"])
    administration = create_engine(url, isolation_level="AUTOCOMMIT")
    noms = [f"sauvegarde_{uuid.uuid4().hex[:8]}" for _ in range(2)]
    try:
        with administration.connect() as c:
            for nom in noms:
                c.execute(text(f"CREATE DATABASE {nom}"))
        origine, retour = (url.set(database=n).render_as_string(hide_password=False) for n in noms)
        _remplir(origine)
        d = S.sauvegarder(tmp_path / "sauvegardes", origine)
        S.restaurer(d, tmp_path / "retour", retour)
        moteur = create_engine(retour)
        with moteur.connect() as c:
            assert c.scalar(select(func.count()).select_from(Project)) == 1
        moteur.dispose()
        with pytest.raises(S.SauvegardeImpossible, match="déjà des tables"):
            S.restaurer(d, tmp_path / "retour2", retour)
    finally:
        with administration.connect() as c:
            for nom in noms:
                c.execute(text(f"DROP DATABASE IF EXISTS {nom} WITH (FORCE)"))
        administration.dispose()
