"""Content-addressed media storage (Cloudflare R2 via S3 API, or local folder for trials)."""
from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

CACHE = "public, max-age=31536000, immutable"


@dataclass
class StoredFile:
    key: str
    url: str
    sha256: str
    size: int


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def key_for(sha: str, path: Path) -> str:
    return f"f/{sha[:2]}/{sha}{path.suffix.lower()}"


def prepare(path: Path, mime: str | None) -> Path:
    """Future compression hook. Today: returns the file untouched."""
    return path


class R2Store:
    def __init__(self, s3, bucket: str, public_base: str):
        self.s3, self.bucket, self.base = s3, bucket, public_base.rstrip("/")

    @classmethod
    def from_env(cls) -> "R2Store | LocalStore":
        if os.environ.get("BADR_FAKE_STORE") == "1":
            return LocalStore(Path(os.environ.get("BADR_FAKE_DIR", "fake_store")), os.environ["MEDIA_BASE_URL"])
        import boto3
        from botocore.config import Config
        s3 = boto3.client(
            "s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"], region_name="auto",
            config=Config(retries={"max_attempts": 5, "mode": "standard"}))
        return cls(s3, os.environ["R2_BUCKET"], os.environ["MEDIA_BASE_URL"])

    def _exists(self, key: str) -> bool:
        try:
            self.s3.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception as e:  # botocore ClientError 404
            code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def put_file(self, path: Path, mime: str | None) -> StoredFile:
        path = prepare(Path(path), mime)
        sha = sha256_of(path)
        key = key_for(sha, path)
        if not self._exists(key):
            self.s3.upload_file(str(path), self.bucket, key,
                                ExtraArgs={"ContentType": mime or "application/octet-stream", "CacheControl": CACHE})
        return StoredFile(key=key, url=f"{self.base}/{key}", sha256=sha, size=path.stat().st_size)


class LocalStore:
    """Same interface, writes to a local folder. Used with BADR_FAKE_STORE=1 for dry runs."""

    def __init__(self, directory: Path, public_base: str):
        self.dir, self.base = Path(directory), public_base.rstrip("/")
        self.put_count = 0

    def put_file(self, path: Path, mime: str | None) -> StoredFile:
        path = prepare(Path(path), mime)
        sha = sha256_of(path)
        key = key_for(sha, path)
        dest = self.dir / key
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            self.put_count += 1
        return StoredFile(key=key, url=f"{self.base}/{key}", sha256=sha, size=path.stat().st_size)
