"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Correction des unités d'un modèle (core/correction_unites.py, core/versions_modele.py,
        POST /modele/<projet>/unites) : seules les valeurs concernées changent, rien sans confirmation du
        fichier montré, original conservé et rétabli à l'identique, trace d'audit, droits et cloisonnement.
"""

import os

import pytest
from sqlalchemy import select, update

import core.database
from core.correction_unites import CorrectionImpossible, corriger, empreinte, proposer
from core.models import ApiKey, AuditLog, Project
from core.qualite_modele import analyser
from core.versions_modele import derniere_operation
from tests.test_qualite_modele import _modele
from tests.test_route_network_data import _entetes, client_reseau  # noqa: F401 (fixture)
from web_core import etat_resultats, garde_simulation, web_routes_qualite
from web_core.etat_resultats import _modele_remplace_depuis


def _contradictions(chemin):
    return [c["code"] for c in analyser(chemin)["constats"] if c["niveau"] == "verifier"]


@pytest.mark.parametrize("reglages,grandeur,attendu", [
    ({"diametres": (4, 6, 8)}, "diametre", [101.6, 203.2]),
    ({"diametres": (0.1, 0.15)}, "diametre", [100, 150]),
    ({"longueur": 328.08}, "longueur", [99.998784, 99.998784]),
    ({"unite": "GPM", "longueur": 100, "diametres": (152.4, 203.2)}, None, None),
])
def test_conversion_d_une_seule_grandeur(tmp_path, reglages, grandeur, attendu):
    chemin = _modele(tmp_path, **reglages)
    propositions = [p for p in proposer(chemin) if p["mode"] == "valeurs"]
    if grandeur is None:
        assert propositions == []
        return
    assert propositions[0]["grandeur"] == grandeur and propositions[0]["apres"] == pytest.approx(attendu)
    avant = chemin.read_bytes()
    contenu, _ = corriger(chemin, "valeurs")
    assert chemin.read_bytes() == avant
    chemin.write_bytes(contenu)
    assert _contradictions(chemin) == []


def test_seules_les_valeurs_concernees_changent(tmp_path):
    chemin = _modele(tmp_path, diametres=(4, 6))
    texte = chemin.read_text(encoding="utf-8").replace(" P0 N0", " Pà N0", 1).replace(
        "[OPTIONS]", "[VALVES]\n V1 N1 N2 6 PRV 30 0 ; vanne … d'entrée\n[OPTIONS]")
    chemin.write_bytes(texte.replace("\n", "\r\n").encode("utf-8"))
    contenu, proposition = corriger(chemin, "valeurs")
    attendu = chemin.read_text(encoding="utf-8").replace(" 100.0 4 130", " 100.0 101.6 130").replace(
        " 100.0 6 130", " 100.0 152.4 130").replace("N2 6 PRV", "N2 152.4 PRV")
    assert proposition["vannes"] == 1
    assert contenu.decode("utf-8") == attendu.replace("\n", "\r\n")


def test_fichier_entier_dans_l_autre_systeme(tmp_path):
    chemin = _modele(tmp_path, unite="LPS", longueur=328.08, diametres=(4, 6, 8))
    (proposition,) = proposer(chemin)
    assert proposition["mode"] == "unite" and proposition["diametre_mm"]["apres"] == pytest.approx([101.6, 203.2])
    with pytest.raises(CorrectionImpossible):
        corriger(chemin, "unite", "CMH")
    contenu, _ = corriger(chemin, "unite", "GPM")
    assert contenu == chemin.read_bytes().replace(b"Units LPS", b"Units GPM")


def test_unite_non_ecrite_ajoutee(tmp_path):
    chemin = _modele(tmp_path, unite="GPM", longueur=30.48, diametres=(100, 150))
    chemin.write_text(chemin.read_text(encoding="utf-8").replace(" Units GPM\n", ""), encoding="utf-8")
    contenu, _ = corriger(chemin, "unite", "LPS")
    assert b"[OPTIONS]\n Units LPS\n" in contenu.replace(b"\r\n", b"\n")


def test_les_deux_corrections_proposees_quand_rien_ne_tranche(tmp_path):
    assert [p["mode"] for p in proposer(_modele(tmp_path, longueur=100, diametres=(4, 6)))] == ["valeurs", "unite"]
    assert [p["mode"] for p in proposer(_modele(tmp_path, diametres=(0.1, 0.15)))] == ["valeurs"]
    assert proposer(_modele(tmp_path)) == []


@pytest.fixture
def projet(client_reseau, monkeypatch, tmp_path):  # noqa: F811
    """Projet « reseau-a » sur disque, longueurs en pieds dans un modèle métrique."""
    client, cles = client_reseau
    monkeypatch.chdir(tmp_path)
    dossier = tmp_path / "projects" / "reseau-a"
    (dossier / "data").mkdir(parents=True)
    inp = _modele(dossier / "data", longueur=328.08)
    monkeypatch.setattr(web_routes_qualite, "executer", lambda *a, **k: {"avertissement_profils": None})
    _droits("read,write")
    return client, cles, inp


def _droits(portee):
    with core.database.get_db_session() as session:
        session.execute(update(ApiKey).values(scopes=portee))


def _poster(client, cle, corps, projet="reseau-a"):
    return client.post(f"/modele/{projet}/unites", json=corps, headers=_entetes(cle))


def test_correction_confirmee_puis_original_retabli(projet):
    client, cles, inp = projet
    avant = inp.read_bytes()
    lu = client.get("/modele/reseau-a/qualite", headers=_entetes(cles["a"])).get_json()["correction"]
    assert lu["autorisee"] and lu["derniere"] is None and lu["empreinte"] == empreinte(avant)
    assert inp.read_bytes() == avant

    assert _poster(client, cles["a"], {"mode": "valeurs", "empreinte": lu["empreinte"]}).status_code == 200
    assert _contradictions(inp) == [] and [p.name for p in inp.parent.glob("*.inp")] == ["modele.inp"]
    (original,) = (inp.parent.parent / "originaux").iterdir()
    assert original.read_bytes() == avant
    with core.database.get_db_session() as session:
        trace = session.execute(select(AuditLog).where(AuditLog.target_id == "reseau-a")).scalar_one()
        org_id = trace.org_id
        assert trace.details["original"] == original.name and trace.details["empreinte_avant"] == empreinte(avant)

    lu = client.get("/modele/reseau-a/qualite", headers=_entetes(cles["a"])).get_json()["correction"]
    assert lu["propositions"] == [] and lu["derniere"]["original"] == original.name
    assert _poster(client, cles["a"], {"mode": "retablir", "empreinte": lu["empreinte"]}).status_code == 200
    assert inp.read_bytes() == avant and derniere_operation(org_id, "reseau-a")["corrige"] is False
    assert _poster(client, cles["a"], {"mode": "retablir", "empreinte": empreinte(avant)}).status_code == 404


def test_refus_sans_rien_modifier(projet, monkeypatch):
    client, cles, inp = projet
    avant = inp.read_bytes()
    bonne = empreinte(avant)
    assert _poster(client, cles["b"], {"mode": "valeurs", "empreinte": bonne}).status_code == 404
    assert _poster(client, cles["a"], {"mode": "valeurs", "empreinte": "autre"}).status_code == 409
    assert _poster(client, cles["a"], {"mode": "inconnu", "empreinte": bonne}).status_code == 400
    assert _poster(client, cles["a"], {"mode": "unite", "unite": "LPS", "empreinte": bonne}).status_code == 400
    with monkeypatch.context() as m:
        m.setattr(web_routes_qualite, "simulation_en_cours", lambda chemin: True)
        reponse = _poster(client, cles["a"], {"mode": "valeurs", "empreinte": bonne})
        assert reponse.status_code == 409 and reponse.get_json()["error"] == garde_simulation.MESSAGE_DEJA_EN_COURS
    with monkeypatch.context() as m:
        m.setattr(web_routes_qualite, "executer", lambda *a, **k: {"avertissement_profils": "Error 200"})
        assert _poster(client, cles["a"], {"mode": "valeurs", "empreinte": bonne}).status_code == 400
    assert inp.read_bytes() == avant and not (inp.parent.parent / "originaux").exists()


def test_observateur_et_demonstration_refuses(projet, monkeypatch):
    client, cles, inp = projet
    avant = inp.read_bytes()
    with monkeypatch.context() as m:
        m.setattr(web_routes_qualite, "PROJETS_DEMONSTRATION", ("reseau-a",))
        assert _poster(client, cles["a"], {"mode": "valeurs", "empreinte": empreinte(avant)}).status_code == 403
    _droits("read")
    assert _poster(client, cles["a"], {"mode": "valeurs", "empreinte": empreinte(avant)}).status_code in (403, 404)
    assert inp.read_bytes() == avant


def test_resultats_anterieurs_a_la_correction_signales(projet, monkeypatch):
    client, cles, inp = projet
    resultats = inp.parent.parent / "results_core.json"
    resultats.write_text("{}", encoding="utf-8")
    os.utime(resultats, (1000, 1000))
    _poster(client, cles["a"], {"mode": "valeurs", "empreinte": empreinte(inp.read_bytes())})
    with core.database.get_db_session() as session:
        projet_a = session.execute(select(Project).where(Project.slug == "reseau-a")).scalar_one()
        org = type("Org", (), {"id": projet_a.org_id})()
    monkeypatch.setattr(etat_resultats, "resolve_actor", lambda: (None, org, None))
    assert _modele_remplace_depuis("reseau-a", resultats) is True
    os.utime(resultats, None)
    assert _modele_remplace_depuis("reseau-a", resultats) is False
