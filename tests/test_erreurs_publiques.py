"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-12-25
Date de modification : 2026-12-25
Objet : Ce qu'une erreur montre à l'utilisateur, et ce qu'un bon de commande accepte (durée, justificatif).
"""
import pytest
from sqlalchemy.exc import OperationalError

from core.erreurs_publiques import detail_public
from core.licensing import calculate_default_amount_dzd, duree_licence, type_justificatif


@pytest.mark.parametrize("exc", [
    OperationalError("SELECT secret FROM users", {}, Exception("no such table")),
    PermissionError(13, "Permission denied", "/app/projects/x/results.json"),
    KeyError("org_id"),
    ValueError(""),
])
def test_erreur_technique_reste_au_journal(exc, caplog):
    texte = detail_public(exc)
    assert "référence" in texte and "users" not in texte and "/app" not in texte and "org_id" not in texte
    reference = texte.split("référence ")[1].split()[0]
    assert reference in caplog.text


@pytest.mark.parametrize("brut, attendu", [
    ("Modèle illisible : ligne 12", "Modèle illisible : ligne 12"),
    ("Fichier INP non trouvé: C:\\serveur\\projets\\ky9\\ky9.inp", "Fichier INP non trouvé: ky9.inp"),
    ("Fichier absent : /app/projects/ky9/ky9.inp", "Fichier absent : ky9.inp"),
    ("Débit 12 l/s, vitesse 1,2 m/s, plage 20/70 m", "Débit 12 l/s, vitesse 1,2 m/s, plage 20/70 m"),
])
def test_message_utile_conserve_sans_chemin(brut, attendu):
    assert detail_public(ValueError(brut)) == attendu


@pytest.mark.parametrize("valeur, mois", [("24", 24), ("abc", 12), (None, 12), ("-5", 1), ("0", 1), ("99999", 60)])
def test_duree_de_licence_bornee(valeur, mois):
    assert duree_licence(valeur) == mois
    assert calculate_default_amount_dzd("bet", duree_licence(valeur)) > 0


def test_type_d_un_justificatif_selon_son_contenu():
    assert type_justificatif(b"%PDF-1.7 ...") == "application/pdf"
    assert type_justificatif(b"\x89PNG\r\n\x1a\n...") == "image/png"
    assert type_justificatif(b"\xff\xd8\xff\xe0...") == "image/jpeg"
    assert type_justificatif(b"<html><script>") is None
    assert type_justificatif(None) is None
