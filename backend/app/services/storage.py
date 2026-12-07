import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile

from ..config import settings

# extension -> (content type, magic bytes prefix)
ALLOWED = {
    ".pdf": ("application/pdf", b"%PDF"),
    ".png": ("image/png", b"\x89PNG"),
    ".jpg": ("image/jpeg", b"\xff\xd8"),
    ".jpeg": ("image/jpeg", b"\xff\xd8"),
}


@dataclass
class SavedFile:
    path: str
    sha256: str
    size: int
    content_type: str
    original_name: str


async def save_upload(file: UploadFile) -> SavedFile:
    name = file.filename or "upload"
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(415, f"Unsupported file type '{ext}'. Use PDF, JPG or PNG.")
    content_type, magic = ALLOWED[ext]

    max_bytes = settings.max_upload_mb * 1024 * 1024
    chunks, size, h = [], 0, hashlib.sha256()
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")
        h.update(chunk)
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data.startswith(magic):
        raise HTTPException(400, "File content does not match its extension")

    folder = Path(settings.upload_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)
    return SavedFile(str(path), h.hexdigest(), size, content_type, name)
