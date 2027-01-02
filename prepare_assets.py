"""Restore the signed offline preview and pinned HRA models without network access."""
import base64
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
APK = ROOT / "downloads/BETA.apk"
ASSETS = ROOT / "app/assets"
BASE_SHA256 = "d2ba3d8bf6db72f593011357132c96ef3fea790831bf5dd62c4731f4cf771e54"


APK_SHA256 = "febfd6d0e81637b24e1ea94460a306e1f2e9afc6b51cb54a417fa0a74b17865b"
READER_SHA256 = "9e8cd1aa766102b6ca3225fc465fd8a3170f5b4db7914efc5d7f507c43a88770"
PLAYER_SHA256 = "ccbb7029b5cac10007d5dc16e155fd612632e49ee8c816cd86e244676f351ee5"


def apply_preview(base):
    """Reconstruct the signed player update using unchanged asset bytes from 2.6."""
    if hashlib.sha256(base).hexdigest() != BASE_SHA256:
        raise RuntimeError("Incomplete base APK in downloads/parts")
    chunks = json.loads((APK.parent / "preview27.json").read_text())
    return b"".join(base[chunk[0]:chunk[0]+chunk[1]] if isinstance(chunk, list)
                    else base64.b64decode(chunk, validate=True) for chunk in chunks)


def apply_reader(base):
    if hashlib.sha256(base).hexdigest() != PLAYER_SHA256:
        raise RuntimeError("Incomplete player APK")
    chunks = json.loads((APK.parent / "preview28.json").read_text())
    return b"".join(base[c[0]:c[0]+c[1]] if isinstance(c, list)
                    else base64.b64decode(c, validate=True) for c in chunks)


def apply_order(base):
    if hashlib.sha256(base).hexdigest() != READER_SHA256:
        raise RuntimeError("Incomplete reader APK")
    chunks = json.loads((APK.parent / "preview29.json").read_text())
    return b"".join(base[c[0]:c[0]+c[1]] if isinstance(c, list)
                    else base64.b64decode(c, validate=True) for c in chunks)


def restore():
    if not APK.exists() or hashlib.sha256(APK.read_bytes()).hexdigest() != APK_SHA256:
        with NamedTemporaryFile(dir=APK.parent, delete=False) as stream:
            temp = Path(stream.name)
            for part in sorted((APK.parent / "parts").glob("apkpart*")):
                with part.open("rb") as src:
                    copyfileobj(src, stream)
        try:
            temp.write_bytes(apply_order(apply_reader(apply_preview(temp.read_bytes()))))
        except Exception:
            temp.unlink()
            raise
        if hashlib.sha256(temp.read_bytes()).hexdigest() != APK_SHA256:
            temp.unlink()
            raise RuntimeError("Incomplete Android preview. Restore downloads/parts from Git.")
        temp.replace(APK)
    with ZipFile(APK) as bundle:
        for name in ("pdf.js", "pdf.worker.js", "PDFJS-LICENSE", "lectures.json"):
            (ASSETS / name).write_bytes(bundle.read("assets/assets/" + name))
        for key, info in json.loads((ASSETS / "models.json").read_text()).items():
            path = ASSETS / (key + ".glb")
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == info["sha"]:
                continue
            blob = bundle.read("assets/assets/" + path.name)
            if hashlib.sha256(blob).hexdigest() != info["sha"]:
                raise RuntimeError("Invalid atlas model: " + key)
            path.write_bytes(blob)


if __name__ == "__main__":
    restore()
