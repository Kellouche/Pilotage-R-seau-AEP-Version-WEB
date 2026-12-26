"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-26
Objet : Carte des interventions de la galerie (static/js/hp-galerie-interventions.js, exécuté par node) : lieux, défaut
        mesuré, ordre, effet de la variante et raison quand il n'y a rien à faire ; modèle d'un projet dont le nom contient
        « future » ; manœuvres annoncées seulement si elles sont écrites ; consignes d'un réseau sans pompe.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from core.inp_parser import find_inp_file
from core.reporting import actions_exploitation

RACINE = Path(__file__).resolve().parents[1]
sans_node = pytest.mark.skipif(shutil.which("node") is None, reason="node absent")

RESEAU = {
    "nodes": [{"id": "R1", "type": "reservoir", "head": 50}] + [{"id": n, "type": "junction", "elevation": 10} for n in ("J1", "J2", "J3")],
    "links": [{"id": f"C{i}", "type": "pipe", "from": a, "to": b, "length": 100, "diameter": 100}
              for i, (a, b) in enumerate((("R1", "J1"), ("J1", "J2"), ("J2", "J3")), 1)],
    "coordinates": {"J1": {"x": 1, "y": 2}, "J2": {"x": 3, "y": 4}, "J3": {"x": 5, "y": 6}},
}
IMMEDIAT = ["Stagnation instantanée sur J3: lancer une purge ciblée.",
            "Sous-pression sur J2: maintenir une consigne favorable (vitesse 0.75) et vérifier immédiatement les vannes."]
STRUCTUREL = ["Couloir de J2: déficit 12.50 m, étudier renforcement hydraulique."]


def _resultats(immediat=(), court=(), structurel=(), **desktop):
    pressions = {"J1": [30, 30, 30], "J2": [30, 7.5, 30], "J3": [30, 30, 30]}
    vitesses = {"C1": [1, 1, 1], "C2": [1, 1, 1], "C3": [0.1, 0.1, 0.1]}
    return {
        "params_used": {"seuil": 20, "seuil_max": 70, "seuil_vitesse_min": 0.3, "seuil_vitesse_max": 2},
        "simulation": {
            "time_hours": [0, 1, 2], "node_pressure_ts": pressions, "link_velocity_ts": vitesses,
            "node_pressure_stats": {k: {"min": min(v), "max": max(v), "avg": 20} for k, v in pressions.items()},
            "link_velocity_stats": {k: {"min": min(v), "max": max(v), "avg": 1} for k, v in vitesses.items()},
        },
        "decision_intelligence": {"actions_by_horizon": {
            cle: [{"action": a, "agent_source": "Agent Pression"} for a in liste]
            for cle, liste in (("immediat_0_24h", immediat), ("court_terme_1_7j", court), ("structurel_plus_7j", structurel))}},
        "desktop_result": desktop,
    }


def _variante(**autres):
    taux = lambda a, b: {"current": {"mean_rate": a}, "future": {"mean_rate": b}}  # noqa: E731
    return {"kpis": {"comparatif_futur": {
        "selected_variant": "Variante 1 - Pilotage Hydraulique", "pressure": taux(23.8, 10.7), "velocity": taux(72.1, 73.1),
        "future_actions": ["Exploitation sectorisée: multiplicateur global de demande réglé à 0.92 (écrêtage pointe).",
                           "C1: programmation horaire vanne virtuelle (OUVERT en pointe 08:00, FERMÉ hors pointe dès 14:00)."]}}, **autres}


def _analyser(resultats, regles=0, reseau=RESEAU):
    modules = [str(RACINE / "static" / "js" / f"{m}.js") for m in
               ("hp-analyse", "hp-lecture", "hp-resultats-donnees", "hp-trajet", "hp-galerie-interventions")]
    script = """
global.window = {}; global.document = { documentElement: {} };
global.getComputedStyle = () => ({ getPropertyValue: () => '#000000' });
%s.forEach(m => require(m));
const e = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const H = [['immediat_0_24h','I','Immédiat',''],['court_terme_1_7j','C','Court terme',''],['structurel_plus_7j','S','Structurel','']];
const d = window.HPResultatsDonnees.deriver(e.resultats, e.reseau, window.HPAnalyse, H), P = window.HPInterventions;
const I = P.analyser(d, e.reseau, e.regles);
console.log(JSON.stringify({ I, resume: P.resume(I), effet: P.effetHtml(I), tableau: P.tableau(I, e.reseau), mentions: P.mentions(I) }));
""" % json.dumps(modules)
    sortie = subprocess.run(["node", "-e", script], input=json.dumps({"reseau": reseau, "resultats": resultats, "regles": regles}),
                            capture_output=True, text=True, encoding="utf-8")
    assert sortie.returncode == 0, sortie.stderr
    return json.loads(sortie.stdout.replace("\u202f", " ").replace("\u00a0", " "))


@sans_node
def test_lieux_defauts_mesures_et_ordre():
    r = _analyser(_resultats(IMMEDIAT, structurel=STRUCTUREL, **_variante()))
    lieux = r["I"]["lieux"]
    assert [(x["rang"], x["cle"], x["horizon"]) for x in lieux] == [(1, "J3", "I"), (2, "J2", "I")]
    assert lieux[0]["defauts"][0]["texte"].startswith("Eau trop lente : 0,10 m/s au plus dans la conduite C3, pour 0,30 m/s")
    # Le défaut vient des séries ; la consigne de pompe disparaît d'un réseau qui n'a pas de pompe.
    assert lieux[1]["defauts"] == [{"hors": True, "texte": "Pression minimale 7,5 m à 1 h, sous 20 m pendant 1 h."}]
    assert [(e["code"], e["texte"]) for e in lieux[1]["etapes"]] == [
        ("Immédiat 2", "Vérifier immédiatement les vannes."), ("Structurel 1", "Étudier renforcement hydraulique.")]
    assert r["resume"] == "2 lieux où intervenir, dont tous dans les 24 h. En premier : le nœud J3."
    assert [ligne[:4] for ligne in r["tableau"]["lignes"]] == [
        [1, "Nœud J3", 5, 6], [2, "Nœud J2", 3, 4], [2, "Nœud J2", 3, 4]]


@sans_node
def test_la_consigne_reste_si_le_reseau_a_une_pompe():
    reseau = {**RESEAU, "links": RESEAU["links"] + [{"id": "P1", "type": "pump", "from": "R1", "to": "J1"}]}
    etapes = _analyser(_resultats(IMMEDIAT), reseau=reseau)["I"]["lieux"][1]["etapes"]
    assert etapes[0]["texte"] == "Maintenir une consigne favorable (vitesse 0,75) et vérifier immédiatement les vannes."


@sans_node
def test_effet_seulement_ce_que_epanet_a_calcule():
    r = _analyser(_resultats(IMMEDIAT, **_variante()))
    assert r["I"]["effet"]["contenu"] == ["Demande de tout le réseau multipliée par 0,92."]
    assert "ne figurent pas dans le modèle simulé" in r["effet"] and "pas été simulées une par une" in r["effet"]
    assert all("effet" not in x or x["effet"] is None for x in r["I"]["lieux"])
    # Règles présentes dans le modèle : la manœuvre a été simulée, elle est citée.
    assert len(_analyser(_resultats(IMMEDIAT, **_variante()), regles=4)["I"]["effet"]["contenu"]) == 2
    # Taux par nœud gardés par le calcul : effet donné au lieu même.
    par_noeud = _variante(final_analysis={"node_non_conformity": [{"node": "J2", "rate_pct": 48}]}, future_node_non_conformity={"J2": 36})
    assert _analyser(_resultats(IMMEDIAT, **par_noeud))["I"]["lieux"][1]["effet"] == {"avant": 48, "apres": 36}
    assert "Aucun effet calculé" in _analyser(_resultats(IMMEDIAT))["effet"]


@sans_node
def test_conduite_a_agrandir_est_un_lieu_avec_son_effet():
    variante = _variante()
    variante["kpis"]["comparatif_futur"]["future_actions"] = [
        "C2: diamètre augmenté de 110 à 150 mm sur 100 m ; points passant sous 20 m : 2 → 0, pression la plus basse : 7.5 m → 29.0 m (calcul EPANET).",
        "C1: diamètre augmenté de 110.0 à 137.5 mm (renforcement sous-pression)."]     # facteur fixe : effet propre inconnu
    r = _analyser(_resultats(IMMEDIAT, **variante))
    lieu = r["I"]["lieux"][-1]
    assert [x["cle"] for x in r["I"]["lieux"]] == ["J3", "J2", "C2"]
    assert (lieu["rang"], lieu["type"], lieu["horizon"], lieu["calcule"]) == (3, "lien", "S", True)
    assert lieu["etapes"][0]["texte"] == ("Diamètre augmenté de 110 à 150 mm sur 100 m ; points passant sous 20 m : 2 → 0, "
                                          "pression la plus basse : 7,5 m → 29,0 m (calcul EPANET).")
    assert "Les autres interventions de la liste n'ont pas été simulées" in r["effet"]
    assert "Autres interventions non simulées une par une." in r["mentions"][-1]
    seul = _analyser(_resultats(**variante))
    assert [x["cle"] for x in seul["I"]["lieux"]] == ["C2"] and "simulées une par une" not in seul["effet"]


@sans_node
def test_couloir_et_actions_sans_lieu():
    r = _analyser(_resultats(court=["Couloir R1→J2: chute 26.02 m, requalifier les pertes de charge.", "Vérifier le réglage des PRV."]))["I"]
    assert [(x["type"], x["ids"], x["defauts"][0]["texte"]) for x in r["lieux"]] == [
        ("couloir", ["R1", "J2"], "Chute de pression de 26,02 m entre R1 et J2.")]
    assert [e["texte"] for e in r["generales"]] == ["Vérifier le réglage des PRV."]


@sans_node
def test_aucune_intervention_dit_pourquoi():
    conforme = _resultats(["Maintenir la consigne vitesse 1.00 et surveiller la plage [20, 70] m."])
    conforme["params_used"].update(seuil=5, seuil_vitesse_min=0.05)
    r = _analyser(conforme)
    assert r["I"]["lieux"] == [] and r["tableau"] is None
    assert r["resume"] == ("Aucune intervention à prévoir : sur la période simulée, les 3 jonctions restent entre 5 et 70 m "
                           "et les 3 conduites entre 0,05 et 2,00 m/s en pointe.")
    # Défauts mesurés mais rien d'enregistré : jamais « tout va bien ».
    assert _analyser(_resultats())["resume"].startswith("Aucune intervention enregistrée par ce calcul. Mesuré pourtant : 1 jonction sur 3")
    assert _analyser(_resultats(court=["Vérifier le réglage des PRV."]))["resume"].startswith("Aucun lieu précis : les agents proposent une action")


@pytest.mark.parametrize("fichiers, attendu", [
    (["R_future_pilotage.inp", "R_future_pilotage_temp.inp", "R_future_pilotage_future_pilotage.inp"], "R_future_pilotage.inp"),
    (["R.inp", "R_temp.inp", "R_future_pilotage.inp"], "R.inp"),
    (["temperance.inp", "temperance_temp.inp"], "temperance.inp"),
    (["R_temp.inp"], None),
])
def test_modele_d_un_projet_au_nom_de_variante(tmp_path, monkeypatch, fichiers, attendu):
    monkeypatch.chdir(tmp_path)
    dossier = tmp_path / "projects" / "p" / "data"
    dossier.mkdir(parents=True)
    for f in fichiers:
        (dossier / f).write_text("", encoding="utf-8")
    assert find_inp_file("p") == (attendu and f"projects/p/data/{attendu}")


@pytest.mark.parametrize("texte, attendu", [("[RULES]\nRULE A\nRULE B\n[END]\n", 2), ("[END]\n\n[RULES]\nRULE A\n", 0)])
def test_regles_apres_la_fin_du_modele_non_comptees(tmp_path, texte, attendu):
    """EPANET cesse de lire à [END] : une règle écrite après n'a jamais été simulée."""
    from web_core.web_routes_galerie import _nombre_de_regles
    modele = tmp_path / "m.inp"
    modele.write_text(texte, encoding="utf-8")
    assert _nombre_de_regles(modele) == attendu


def test_consignes_d_un_reseau_sans_pompe():
    analyse = {"under": [1], "over": [1], "min_node": "J1", "max_node": "J2"}
    appel = lambda **k: " ".join(actions_exploitation(analyse, [], 0.75, "speed", 20, 70, **k))  # noqa: E731
    assert "vitesse 0.75" in appel() and "arrêt temporaire" in appel()
    sans = appel(sans_pompe=True)
    assert "consigne" not in sans and "arrêt" not in sans
    assert "Sous-pression sur J1: vérifier immédiatement" in sans and "Surpression sur J2: réduire temporairement la pression" in sans


def test_image_publiee_en_francais_et_tous_les_lieux_nommes():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from core.network_map import _nommer_lieux

    source = (RACINE / "core" / "network_map.py").read_text(encoding="utf-8")
    assert "Recommended" not in source and "Renforcement à étudier" in source
    fig, ax = plt.subplots(dpi=100)
    ax.set_xlim(0, 100), ax.set_ylim(0, 100)
    lieux = {"GD1097": (50, 50), "wNode_2": (52, 52), "wNode_1": (53, 51), "3_512": (50.5, 50)}
    _nommer_lieux(fig, ax, lieux)
    assert {t.get_text() for t in ax.texts} == set(lieux)
    plt.close(fig)
