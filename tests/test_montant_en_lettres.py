"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Montant en toutes lettres des devis, proforma et bons de commande.
"""

import pytest

from core.proforma_generator import amount_to_french_words


@pytest.mark.parametrize("montant, attendu", [
    (0, "Zéro dinar algérien"),
    (1, "Un dinar algérien"),
    (71, "Soixante-et-onze dinars algériens"),
    (80, "Quatre-vingts dinars algériens"),
    (81, "Quatre-vingt-un dinars algériens"),
    (200, "Deux cents dinars algériens"),
    (80000, "Quatre-vingt mille dinars algériens"),
    (200000, "Deux cent mille dinars algériens"),
    (280000, "Deux cent quatre-vingt mille dinars algériens"),
    (449820, "Quatre cent quarante-neuf mille huit cent vingt dinars algériens"),
    (1000000, "Un million de dinars algériens"),
    (1071000, "Un million soixante-et-onze mille dinars algériens"),
    (80000000, "Quatre-vingts millions de dinars algériens"),
    (35000.5, "Trente-cinq mille dinars algériens et cinquante centimes"),
    (35000.01, "Trente-cinq mille dinars algériens et un centime"),
    (99.999, "Cent dinars algériens"),
])
def test_montant_en_lettres(montant, attendu):
    assert amount_to_french_words(montant) == attendu
