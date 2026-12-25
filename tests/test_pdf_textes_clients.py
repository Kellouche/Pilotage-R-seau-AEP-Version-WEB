"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Devis, proforma et bon de commande : un texte saisi par le client s'écrit tel quel, il n'est jamais lu comme une
        balise. Une image citée dans un nom ferait sinon ouvrir au serveur un fichier ou une adresse.
"""

from types import SimpleNamespace

import pytest

from core import proforma_generator
from core.proforma_generator import generate_proforma_pdf, generate_purchase_order_pdf
from core.quotas import get_plan_limits

NOMS = ["Bureau <A&B>", "Régie <b>des eaux", '<img src="http://127.0.0.1:9/x.png" width="5" height="5"/>Régie', "R&D </font>"]


@pytest.fixture
def ecrits(monkeypatch):
    """Texte visible de chaque paragraphe, après lecture des balises par ReportLab."""
    textes, vrai = [], proforma_generator.Paragraph

    def paragraphe(texte, *a, **k):
        p = vrai(texte, *a, **k)
        assert not [f for f in p.frags if getattr(f, "cbDefn", None)], "image insérée"
        textes.append(p.getPlainText())
        return p

    monkeypatch.setattr(proforma_generator, "Paragraph", paragraphe)
    return textes


@pytest.mark.parametrize("nom", NOMS)
@pytest.mark.parametrize("type_doc", ["devis", "proforma"])
def test_devis_et_proforma(ecrits, nom, type_doc):
    pdf = generate_proforma_pdf(nom, nom, nom, "bet", 12, doc_type=type_doc)
    assert pdf.startswith(b"%PDF") and sum(t.count(nom) for t in ecrits) >= 3


@pytest.mark.parametrize("nom", NOMS)
@pytest.mark.parametrize("statut", ["pending", "approved", "rejected"])
def test_bon_de_commande(ecrits, nom, statut):
    commande = SimpleNamespace(order_ref=nom, entity_name=nom, contact_name=nom, contact_email=nom, target_plan="bet", status=statut,
                               duration_months=12, amount_dzd=1000.0, admin_notes=nom, license_token="HP-ESSAI")
    pdf = generate_purchase_order_pdf(commande)
    assert pdf.startswith(b"%PDF") and sum(t.count(nom) for t in ecrits) >= (5 if statut == "rejected" else 4)


def test_le_devis_ne_promet_que_les_limites_appliquees(ecrits):
    """Il annonçait 15 000 nœuds au bureau d'études, qui en a 1 500, et une télégestion qui n'existe pas (25/12/2026)."""
    generate_proforma_pdf("Régie", "C", "c@regie-eaux.test", "bet")
    generate_proforma_pdf("Régie", "C", "c@regie-eaux.test", "exploitation")
    texte, limites = " ".join(ecrits), get_plan_limits("bet")
    assert limites["max_nodes"] == 1500
    assert f"jusqu'à 1 500 nœuds, {limites['max_projects']} projets, {limites['max_members']} collaborateurs" in texte
    assert not [mot for mot in ("15 000", "télégestion", "Sonelgaz", "certifi") if mot in texte]


def test_un_seul_format_de_montant():
    """Le bon de commande écrivait « 378,000 DA », lisible comme 378 dinars."""
    from core.proforma_generator import _montant
    assert _montant(378000) == "378 000,00"
    assert _montant(1234567.5) == "1 234 567,50"
