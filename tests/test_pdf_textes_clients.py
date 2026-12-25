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
