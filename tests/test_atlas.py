"""Check that the offline legend covers every named segmentation."""
import json
from pathlib import Path
import re

ASSETS = Path(__file__).resolve().parents[1] / "app/assets"


def data(name):
    return json.loads((ASSETS / name).read_text().split(" = ",1)[1].strip().rstrip(";"))


def test_atlas():
    views = data("views.js")
    names = data("structures.js")
    assert set(views) == set(names) | {"microbe","stomach"}
    for key, view in views.items():
        rows = view["rows"]
        labels = {label for label, color in rows}
        colors = {color for label, color in rows}
        assert len(labels) == len(colors) == len(rows)
        assert all(re.fullmatch(r"#[0-9A-F]{6}", color) for color in colors)
        assert 0 < len(view["shown"]) <= 4
        assert all(0 <= i < len(rows) for i in view["shown"])
        if key not in names:
            continue
        blob = (ASSETS / (key+".glb")).read_bytes()
        doc = json.loads(blob[20:20+int.from_bytes(blob[12:16],"little")])
        assert {n["name"] for n in doc["nodes"] if "mesh" in n} == set(names[key])
        assert labels == set(names[key].values())
