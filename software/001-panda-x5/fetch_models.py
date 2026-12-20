"""Fetch only the two pinned third-party weights. No device data is sent."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import urllib.request

APP = Path(__file__).resolve().parent / "rdk-fair"
SOURCES = {
    "faceID.hbm": "https://raw.githubusercontent.com/D-Robotics/faceid/1d2dee111b813cf6bf45373f6a9859e2c4e3fc02/config/x5/faceID.hbm",
    "yunet.onnx": "https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
}


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
        return h.hexdigest()


def prepare(folder=None):
    for line in (APP / "models/SHA256SUMS.txt").read_text().splitlines():
        expected, filename = line.split()
        dest = APP / filename
        if dest.is_file():
            if digest(dest) != expected:
                raise ValueError(f"{dest.name} 校验失败，请移开旧文件再试")
            print(dest.name, "OK")
            continue
        print("准备", dest.name, flush=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            path = Path(tmp) / dest.name
            source = ((folder / dest.name).open("rb") if folder else
                      urllib.request.urlopen(SOURCES[dest.name], timeout=60))
            with source, path.open("wb") as out:
                shutil.copyfileobj(source, out)
            if digest(path) != expected:
                raise ValueError(f"{dest.name} 校验失败，请核对模型版本和 Git LFS 文件")
            os.replace(path, dest)
        print(dest.name, "OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-dir", type=Path, help="离线导入已有模型")
    try:
        prepare(parser.parse_args().from_dir)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"模型准备中断，{exc}") from None
