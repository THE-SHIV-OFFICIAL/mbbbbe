"""Restore the signed offline preview and pinned HRA models without network access."""
import hashlib
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
APK = ROOT / "downloads/BETA.apk"
ASSETS = ROOT / "app/assets"
APK_SHA256 = "d2ba3d8bf6db72f593011357132c96ef3fea790831bf5dd62c4731f4cf771e54"


def restore():
    if not APK.exists() or hashlib.sha256(APK.read_bytes()).hexdigest() != APK_SHA256:
        with NamedTemporaryFile(dir=APK.parent, delete=False) as stream:
            temp = Path(stream.name)
            for part in sorted((APK.parent / "parts").glob("apkpart*")):
                with part.open("rb") as src:
                    copyfileobj(src, stream)
        if hashlib.sha256(temp.read_bytes()).hexdigest() != APK_SHA256:
            temp.unlink()
            raise RuntimeError("Incomplete Android preview. Restore downloads/parts from Git.")
        temp.replace(APK)
    with ZipFile(APK) as bundle:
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
