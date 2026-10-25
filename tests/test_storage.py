"""
Tests unitaires pour la couche d'abstraction ArtifactStore (core/storage.py).
"""

from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from core.storage import (
    ArtifactStore,
    LocalStore,
    S3Store,
    StorageError,
    StorageNotFoundError,
    get_storage,
)


def test_build_key_sanitization():
    """Vérifie la construction sécurisée des clés d'artefacts multi-tenant."""
    key = ArtifactStore.build_key("org_123", "proj_456", "inputs/network.inp")
    assert key == "org_123/proj_456/inputs/network.inp"

    # Nettoyage des barres obliques superflues
    key2 = ArtifactStore.build_key("/org_123/", "\\proj_456\\", "/reports/audit.pdf")
    assert key2 == "org_123/proj_456/reports/audit.pdf"

    # Rejet strict du path traversal
    with pytest.raises(ValueError, match="Traversée de répertoire interdite"):
        ArtifactStore.build_key("org_123", "proj_456", "../secrets.txt")

    with pytest.raises(ValueError, match="Traversée de répertoire interdite"):
        ArtifactStore.build_key("org_123", "proj_456", "data/../../passwords.json")


def test_local_store_lifecycle(tmp_path):
    """Vérifie le cycle de vie complet d'un artefact dans LocalStore."""
    store = LocalStore(root_dir=tmp_path)

    key = ArtifactStore.build_key("org_a", "proj_b", "results/results_core.json")
    content = b'{"status": "ok", "kpis": [1, 2, 3]}'

    # 1. Existence avant écriture
    assert store.exists(key) is False

    # 2. Écriture binaire
    stored_key = store.put_bytes(key, content, content_type="application/json")
    assert stored_key == key
    assert store.exists(key) is True

    # 3. Lecture binaire
    fetched = store.get_bytes(key)
    assert fetched == content

    # 4. Lecture inexistante
    with pytest.raises(StorageNotFoundError):
        store.get_bytes("org_a/proj_b/nonexistent.txt")

    # 5. Écriture et lecture par fichier
    local_src = tmp_path / "source.txt"
    local_src.write_text("Données d'export CSV", encoding="utf-8")

    csv_key = ArtifactStore.build_key("org_a", "proj_b", "exports/data.csv")
    store.put_file(csv_key, local_src)
    assert store.exists(csv_key) is True

    local_dest = tmp_path / "downloaded.txt"
    store.get_file(csv_key, local_dest)
    assert local_dest.read_text(encoding="utf-8") == "Données d'export CSV"

    # 6. Listing des clés
    keys = store.list_keys(prefix="org_a/proj_b")
    assert len(keys) == 2
    assert "org_a/proj_b/exports/data.csv" in keys
    assert "org_a/proj_b/results/results_core.json" in keys

    # 7. Suppression individuelle
    assert store.delete(key) is True
    assert store.exists(key) is False
    assert store.delete(key) is False  # Déjà supprimé

    # 8. Suppression par préfixe (ex. tout un projet)
    deleted_count = store.delete_prefix("org_a/proj_b")
    assert deleted_count >= 1
    assert store.list_keys(prefix="org_a/proj_b") == []


def test_local_store_security_traversal(tmp_path):
    """Vérifie le blocage de traversée de répertoire dans LocalStore."""
    store = LocalStore(root_dir=tmp_path)

    with pytest.raises(ValueError):
        store._resolve("../../outside.txt")


def test_get_storage_factory(tmp_path, monkeypatch):
    """Vérifie la sélection de backend via get_storage()."""
    # Par défaut (local)
    store = get_storage(backend="local", root_dir=str(tmp_path))
    assert isinstance(store, LocalStore)
    assert store.root_dir == tmp_path.resolve()

    # Via variable d'environnement STORAGE_BACKEND=s3
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET_NAME", "test-bucket")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "mock_key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "mock_secret")

    with patch("boto3.client") as mock_boto:
        mock_boto.return_value = MagicMock()
        store_s3 = get_storage()
        assert isinstance(store_s3, S3Store)
        assert store_s3.bucket_name == "test-bucket"


def test_s3_store_operations():
    """Vérifie les opérations S3Store avec mock boto3."""
    with patch("boto3.client") as mock_boto:
        mock_client = MagicMock()
        mock_boto.return_value = mock_client

        store = S3Store(bucket_name="my-bucket", access_key="test", secret_key="test")

        # 1. put_bytes
        store.put_bytes("org1/p1/doc.pdf", b"%PDF-1.4...", content_type="application/pdf")
        mock_client.put_object.assert_called_with(
            Bucket="my-bucket",
            Key="org1/p1/doc.pdf",
            Body=b"%PDF-1.4...",
            ContentType="application/pdf"
        )

        # 2. get_bytes
        mock_body = MagicMock()
        mock_body.read.return_value = b"Hello S3"
        mock_client.get_object.return_value = {"Body": mock_body}

        data = store.get_bytes("org1/p1/doc.pdf")
        assert data == b"Hello S3"

        # 3. exists
        assert store.exists("org1/p1/doc.pdf") is True

        # 4. delete
        assert store.delete("org1/p1/doc.pdf") is True
        mock_client.delete_object.assert_called_with(Bucket="my-bucket", Key="org1/p1/doc.pdf")

        # 5. presigned url
        mock_client.generate_presigned_url.return_value = "https://s3.amazonaws.com/my-bucket/org1/p1/doc.pdf?token=123"
        url = store.generate_presigned_url("org1/p1/doc.pdf", expires_in=1800)
        assert "token=123" in url
