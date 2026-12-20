"""Offline checks for HW-001 and SW-001. Standard library only."""
from pathlib import Path
import json
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "hardware/001-panda-x5"
SW = ROOT / "software/001-panda-x5"


def check_software():
    for source in SW.rglob("*.py"):
        compile(source.read_bytes(), str(source), "exec")
    for path in ("deploy.py", "fetch_models.py", "rdk-fair/face_roi.cpp",
                 "rdk-stereo/rdk-stereo-camera.service", "rdk-fair/rdk-stereo.service",
                 "rdk-fair/rdk-stereo-depth.service", "rdk-lcd35f/Makefile"):
        require((SW / path).is_file(), "Missing " + path)
    for file in [SW / "rdk-fair/home.png", *(SW / "images").glob("*.png")]:
        data = file.read_bytes()
        require(data.startswith(b"\x89PNG\r\n\x1a\n") and
                struct.unpack_from(">II", data, 16) == (480, 320), str(file))
    sums = (SW / "rdk-fair/models/SHA256SUMS.txt").read_text().splitlines()
    require(len(sums) == 2 and
            {row[66:] for row in sums} == {"models/faceID.hbm", "models/yunet.onnx"} and
            all(re.fullmatch(r"[a-f0-9]{64}  models/\S+", row) for row in sums),
            "Unexpected weights manifest")
    subprocess.run([sys.executable, "-B", str(SW / "test_offline.py")], check=True)
    print("SW-001 OK | sources, screenshots, model manifest, navigation and installer tests")


def require(test, detail):
    if not test:
        raise ValueError(detail)


def main():
    for md in ROOT.rglob("*.md"):
        for link in re.findall(r'\]\(([^)]+)\)', md.read_text(encoding="utf-8")):
            if not link.startswith(("https://", "http://", "#")):
                require((md.parent / link.split("#")[0]).exists(), f"{md}: {link}")
    for name in ("front", "rear", "clip-B", "clip-C", "clip-L"):
        raw = (CASE / "stl" / (name + ".stl")).read_bytes()
        triangles = struct.unpack_from("<I", raw, 80)[0]
        require(triangles and len(raw) == 84 + 50 * triangles, "Bad STL: " + name)
    for name in ("front", "rear", "clip-B", "clip-C", "clip-L", "panda-assembly"):
        raw = (CASE / "cad" / (name + ".step")).read_bytes().strip()
        require(raw.startswith(b"ISO-10303-21;") and raw.endswith(b"END-ISO-10303-21;"), name)

    def record(name):
        return json.loads((CASE / "checks" / (name + ".json")).read_text(encoding="utf-8"))

    require(record("hardware")["unexpected"] == {}, "Hardware collision")
    require(record("bearing")["unexpected"] == {}, "Unexpected stop contact")
    tests = record("path")
    require(len(tests) == 7 and all(not t["contacts"] and t["tested"] == 264
                                    for t in tests.values()), "Path check")
    for job, count in (("full", 8), ("rear", 1)):
        plate = record("slice")[job]
        with ZipFile(CASE / "print" / ("panda-" + job + "-H3C.3mf")) as z:
            require(z.testzip() is None and not any(n.endswith(".gcode") for n in z.namelist()), job)
            cfg = json.loads(z.read("Metadata/project_settings.config"))
            require(cfg["enable_prime_tower"] == "0" and not plate["prime_tower"], "Tower")
            model = ET.fromstring(z.read("3D/3dmodel.model"))
            require(len(model.find("{*}build")) == count, job)
            objects = ET.fromstring(z.read("Metadata/model_settings.config")).findall("object")
            names = []
            for obj in objects:
                attrs = {v.get("key"): v.get("value") for v in obj.findall("metadata")}
                names.append(attrs["name"])
                support = attrs.get("enable_support", cfg["enable_support"])
                require((support == "1") == (attrs["name"] == "A56_shell"), attrs["name"])
            require(len(names) == count and sorted(names) == sorted(plate["parts"]), names)
            require(plate["plate_bounds_ok"] and plate["support"] == (job == "full"), job)
    print("HW-001 OK | 5 STL | 6 STEP | full 8 / rear 1 | records and links checked")
    check_software()


if __name__ == "__main__":
    main()
