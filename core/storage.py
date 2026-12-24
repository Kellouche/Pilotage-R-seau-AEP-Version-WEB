"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-10-25
Date de modification : 2026-12-24
Objet : Couche d'abstraction du stockage des artefacts (ArtifactStore) — SaaS Phase 1.2 (ADR-0004).

Permet de stocker les artefacts volumineux (fichiers .inp, résultats, graphiques 300 DPI,
rapports PDF, séries temporelles) indépendamment du système de fichiers local du serveur.

Backends disponibles :
- LocalStore : pour le développement local et la suite de tests (stockage sous dossier racine)
- S3Store : pour le staging et la production (compatible AWS S3, MinIO, Scaleway, Cloudflare R2)

Partitionnement multi-tenant garanti :
Toute clé d'artefact est préfixée par : {org_id}/{project_id}/{relative_path}
"""

import abc
import mimetypes
import os
from pathlib import Path
from typing import List, Optional, Union


class StorageError(Exception):
    """Erreur générique du système de stockage d'artefacts."""
    pass


class StorageNotFoundError(StorageError):
    """Artefact introuvable dans le store."""
    pass


class ArtifactStore(abc.ABC):
    """Interface abstraite pour le stockage d'artefacts d'un réseau."""

    @staticmethod
    def build_key(org_id: str, project_id: str, artifact_path: str) -> str:
        """Construit une clé normalisée et partitionnée par organisation et projet."""
        clean_org = str(org_id).strip().replace("\\", "/").strip("/")
        clean_prj = str(project_id).strip().replace("\\", "/").strip("/")
        clean_path = str(artifact_path).strip().replace("\\", "/").lstrip("/")

        # Protection contre la traversée de répertoire
        parts = clean_path.split("/")
        if ".." in parts:
            raise ValueError(f"Traversée de répertoire interdite dans la clé : {artifact_path}")

        return f"{clean_org}/{clean_prj}/{clean_path}"

    @abc.abstractmethod
    def put_bytes(self, key: str, data: bytes, content_type: Optional[str] = None) -> str:
        """Écrit des données binaires sous la clé spécifiée."""
        pass

    @abc.abstractmethod
    def put_file(self, key: str, local_path: Union[str, Path], content_type: Optional[str] = None) -> str:
        """Téléverse un fichier local vers le store."""
        pass

    @abc.abstractmethod
    def get_bytes(self, key: str) -> bytes:
        """Récupère le contenu binaire d'un artefact."""
        pass

    def get_head(self, key: str, taille: int) -> bytes:
        """Premiers octets d'un artefact."""
        return self.get_bytes(key)[:taille]

    @abc.abstractmethod
    def get_file(self, key: str, destination_path: Union[str, Path]) -> Path:
        """Télécharge un artefact vers un chemin local."""
        pass

    @abc.abstractmethod
    def exists(self, key: str) -> bool:
        """Indique si une clé existe dans le store. Lève StorageError si le store ne répond pas : absent n'est pas injoignable."""
        pass

    @abc.abstractmethod
    def verifier(self) -> None:
        """Interroge réellement le store ; lève StorageError s'il est inutilisable."""
        pass

    @abc.abstractmethod
    def delete(self, key: str) -> bool:
        """Supprime un artefact. Retourne True si supprimé."""
        pass

    @abc.abstractmethod
    def delete_prefix(self, prefix: str) -> int:
        """Supprime tous les artefacts commençant par un préfixe (ex. suppression d'un projet entier)."""
        pass

    @abc.abstractmethod
    def list_keys(self, prefix: str = "") -> List[str]:
        """Liste toutes les clés correspondant à un préfixe donné."""
        pass

    @abc.abstractmethod
    def generate_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        """Génère une URL d'accès sécurisée temporaire pour téléchargement direct."""
        pass


class LocalStore(ArtifactStore):
    """Stockage local sur système de fichiers pour dev et tests."""

    def __init__(self, root_dir: Union[str, Path]):
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        parts = clean_key.split("/")
        if ".." in parts:
            raise ValueError(f"Clé de stockage invalide : {key}")
        target = (self.root_dir / clean_key).resolve()
        # Vérification anti-traversée
        if not str(target).startswith(str(self.root_dir)):
            raise ValueError(f"Accès hors du répertoire racine interdit : {key}")
        return target

    def put_bytes(self, key: str, data: bytes, content_type: Optional[str] = None) -> str:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def put_file(self, key: str, local_path: Union[str, Path], content_type: Optional[str] = None) -> str:
        src = Path(local_path)
        if not src.exists():
            raise FileNotFoundError(f"Fichier local introuvable : {local_path}")
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(src.read_bytes())
        return key

    def get_bytes(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.exists() or not target.is_file():
            raise StorageNotFoundError(f"Artefact introuvable : {key}")
        return target.read_bytes()

    def get_head(self, key: str, taille: int) -> bytes:
        target = self._resolve(key)
        if not target.exists() or not target.is_file():
            raise StorageNotFoundError(f"Artefact introuvable : {key}")
        with target.open("rb") as f:
            return f.read(taille)

    def get_file(self, key: str, destination_path: Union[str, Path]) -> Path:
        target = self._resolve(key)
        if not target.exists() or not target.is_file():
            raise StorageNotFoundError(f"Artefact introuvable : {key}")
        dest = Path(destination_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(target.read_bytes())
        return dest

    def exists(self, key: str) -> bool:
        try:
            target = self._resolve(key)
            return target.exists() and target.is_file()
        except ValueError:
            return False

    def verifier(self) -> None:
        if not self.root_dir.is_dir() or not os.access(self.root_dir, os.R_OK | os.W_OK):
            raise StorageError(f"Dossier de stockage inutilisable : {self.root_dir}")

    def delete(self, key: str) -> bool:
        try:
            target = self._resolve(key)
            if target.exists() and target.is_file():
                target.unlink()
                return True
            return False
        except ValueError:
            return False

    def delete_prefix(self, prefix: str) -> int:
        clean_prefix = str(prefix).replace("\\", "/").strip("/")
        target_dir = self.root_dir / clean_prefix
        count = 0
        if target_dir.exists():
            if target_dir.is_dir():
                for p in list(target_dir.rglob("*")):
                    if p.is_file():
                        p.unlink()
                        count += 1
                try:
                    import shutil
                    shutil.rmtree(target_dir, ignore_errors=True)
                except Exception:
                    pass
            elif target_dir.is_file():
                target_dir.unlink()
                count = 1
        return count

    def list_keys(self, prefix: str = "") -> List[str]:
        clean_prefix = str(prefix).replace("\\", "/").strip("/")
        start_dir = self.root_dir / clean_prefix if clean_prefix else self.root_dir
        if not start_dir.exists():
            return []

        keys = []
        if start_dir.is_file():
            rel = start_dir.relative_to(self.root_dir)
            return [str(rel).replace("\\", "/")]

        for p in start_dir.rglob("*"):
            if p.is_file():
                rel = p.relative_to(self.root_dir)
                keys.append(str(rel).replace("\\", "/"))
        return sorted(keys)

    def generate_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        # En mode local, on fournit une URL interne vers le endpoint de streaming
        clean_key = str(key).replace("\\", "/").lstrip("/")
        return f"/api/artifacts/download?key={clean_key}"


class S3Store(ArtifactStore):
    """Stockage objet compatible S3 (AWS S3, MinIO, Scaleway, R2)."""

    def __init__(
        self,
        bucket_name: str,
        endpoint_url: Optional[str] = None,
        region_name: str = "eu-west-3",
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
    ):
        try:
            import boto3
            from botocore.config import Config
        except ImportError as e:
            raise StorageError("La bibliothèque 'boto3' est requise pour utiliser S3Store.") from e

        self.bucket_name = bucket_name
        self.endpoint_url = endpoint_url
        def client(**reglages):
            return boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                region_name=region_name,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                config=Config(signature_version="s3v4", **reglages),
            )

        self.client = client(connect_timeout=5)
        # Sonde /ready : réponse en moins de 5 s (HEALTHCHECK du Dockerfile), sans nouvelle tentative.
        self._client_sonde = lambda: client(connect_timeout=2, read_timeout=2, retries={"total_max_attempts": 1})

    def put_bytes(self, key: str, data: bytes, content_type: Optional[str] = None) -> str:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        mime = content_type or mimetypes.guess_type(clean_key)[0] or "application/octet-stream"
        try:
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=clean_key,
                Body=data,
                ContentType=mime,
            )
            return clean_key
        except Exception as e:
            raise StorageError(f"Échec d'écriture S3 ({clean_key}) : {e}") from e

    def put_file(self, key: str, local_path: Union[str, Path], content_type: Optional[str] = None) -> str:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        src = Path(local_path)
        if not src.exists():
            raise FileNotFoundError(f"Fichier local introuvable : {local_path}")
        mime = content_type or mimetypes.guess_type(str(src))[0] or "application/octet-stream"
        try:
            with open(src, "rb") as f:
                self.client.put_object(
                    Bucket=self.bucket_name,
                    Key=clean_key,
                    Body=f,
                    ContentType=mime,
                )
            return clean_key
        except Exception as e:
            raise StorageError(f"Échec téléversement S3 ({clean_key}) : {e}") from e

    def get_bytes(self, key: str) -> bytes:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        try:
            resp = self.client.get_object(Bucket=self.bucket_name, Key=clean_key)
            return resp["Body"].read()
        except self.client.exceptions.NoSuchKey:
            raise StorageNotFoundError(f"Artefact S3 introuvable : {key}")
        except Exception as e:
            raise StorageError(f"Erreur lecture S3 ({clean_key}) : {e}") from e

    def get_head(self, key: str, taille: int) -> bytes:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        try:
            resp = self.client.get_object(Bucket=self.bucket_name, Key=clean_key, Range=f"bytes=0-{taille - 1}")
            return resp["Body"].read()
        except self.client.exceptions.NoSuchKey:
            raise StorageNotFoundError(f"Artefact S3 introuvable : {key}")
        except Exception as e:
            raise StorageError(f"Erreur lecture S3 ({clean_key}) : {e}") from e

    def get_file(self, key: str, destination_path: Union[str, Path]) -> Path:
        data = self.get_bytes(key)
        dest = Path(destination_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest

    def exists(self, key: str) -> bool:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=clean_key)
            return True
        except Exception as e:
            code = str(((getattr(e, "response", None) or {}).get("Error") or {}).get("Code", ""))
            if code in ("404", "NoSuchKey", "NotFound"):
                return False
            raise StorageError(f"Stockage S3 injoignable ({clean_key}) : {e}") from e

    def verifier(self) -> None:
        try:
            self._client_sonde().head_bucket(Bucket=self.bucket_name)
        except Exception as e:
            raise StorageError(f"Stockage S3 injoignable ({self.bucket_name}) : {e}") from e

    def delete(self, key: str) -> bool:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        try:
            self.client.delete_object(Bucket=self.bucket_name, Key=clean_key)
            return True
        except Exception:
            return False

    def delete_prefix(self, prefix: str) -> int:
        clean_prefix = str(prefix).replace("\\", "/").lstrip("/")
        count = 0
        try:
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket_name, Prefix=clean_prefix):
                items = page.get("Contents", [])
                if items:
                    delete_objects = [{"Key": item["Key"]} for item in items]
                    self.client.delete_objects(
                        Bucket=self.bucket_name,
                        Delete={"Objects": delete_objects}
                    )
                    count += len(delete_objects)
            return count
        except Exception as e:
            raise StorageError(f"Échec suppression préfixe S3 ({clean_prefix}) : {e}") from e

    def list_keys(self, prefix: str = "") -> List[str]:
        clean_prefix = str(prefix).replace("\\", "/").lstrip("/")
        keys = []
        try:
            paginator = self.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket_name, Prefix=clean_prefix):
                for item in page.get("Contents", []):
                    keys.append(item["Key"])
            return sorted(keys)
        except Exception as e:
            raise StorageError(f"Échec listing S3 ({clean_prefix}) : {e}") from e

    def generate_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        clean_key = str(key).replace("\\", "/").lstrip("/")
        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": clean_key},
                ExpiresIn=expires_in,
            )
        except Exception as e:
            raise StorageError(f"Échec URL présignée S3 ({clean_key}) : {e}") from e


def get_storage(backend: Optional[str] = None, root_dir: Optional[str] = None) -> ArtifactStore:
    """
    Factory pour obtenir l'instance d'ArtifactStore selon l'environnement.
    Par défaut en dev/test : LocalStore dans 'uploads/artifacts'.
    En production : S3Store configuré via variables d'environnement.
    """
    mode = backend or os.environ.get("STORAGE_BACKEND", "local").lower()

    if mode == "s3":
        bucket = os.environ.get("S3_BUCKET_NAME", "hydropilot-artifacts")
        endpoint = os.environ.get("S3_ENDPOINT_URL")
        region = os.environ.get("S3_REGION_NAME", "eu-west-3")
        # Deux noms admis : ceux d'AWS (docker-compose.yml) et ceux de .env.example.
        access_key = os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("S3_ACCESS_KEY_ID")
        secret_key = os.environ.get("AWS_SECRET_ACCESS_KEY") or os.environ.get("S3_SECRET_ACCESS_KEY")
        return S3Store(
            bucket_name=bucket,
            endpoint_url=endpoint,
            region_name=region,
            access_key=access_key,
            secret_key=secret_key,
        )

    # Mode local par défaut
    target_root = root_dir or os.environ.get("STORAGE_LOCAL_ROOT", "uploads/artifacts")
    return LocalStore(root_dir=target_root)
