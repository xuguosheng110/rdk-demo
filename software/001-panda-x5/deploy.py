#!/usr/bin/env python3
"""Install SW-001 as the current desktop user. Leave drivers and calibration alone."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FAIR = ROOT / "rdk-fair"
STEREO = ROOT / "rdk-stereo"
HOME = Path.home()
BASE = HOME / ".local/share/rdk-panda"
APP = BASE / "app"
CALIB = HOME / ".local/share/rdk-stereo/stereo_local.yaml"
UNITS = HOME / ".config/systemd/user"
START = HOME / ".config/autostart/rdk-stereo.desktop"
SERVICES = [FAIR / "rdk-stereo.service", FAIR / "rdk-stereo-depth.service",
            STEREO / "rdk-stereo-camera.service"]
MAIN = SERVICES[0].name
TROS = Path("/opt/tros/humble")
MODELS = [
    TROS / "share/hobot_stereonet/config/DStereoV2.5_int16_544_448_96.bin",
    TROS / "lib/mono2d_body_detection/config/multitask_body_head_face_hand_kps_960x544.hbm",
    TROS / "lib/hand_lmk_detection/config/handLMKs.hbm",
    TROS / "lib/hand_gesture_detection/config/gestureDet_8x21.hbm",
    Path("/app/pydev_demo/02_detection_sample/02_ultralytics_yolo11/yolo11n_detect_bayese_640x640_nv12.bin"),
    Path("/app/pydev_demo/03_instance_segmentation_sample/02_ultralytics_yolo11_seg/yolo11n_seg_bayese_640x640_nv12.bin"),
]


def check():
    missing = []
    for path in [CALIB, TROS / "setup.bash", *MODELS,
                 Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
                 FAIR / "models/faceID.hbm", FAIR / "models/yunet.onnx"]:
        if not path.is_file() or not os.access(path, os.R_OK) or not path.stat().st_size:
            missing.append(str(path))
    for pkg in ("mono2d_body_detection", "hand_lmk_detection", "hand_gesture_detection"):
        if not os.access(TROS / "lib" / pkg / pkg, os.X_OK):
            missing.append(pkg)
    for exe in ("g++", "systemctl", "uconv", "sha256sum"):
        if not shutil.which(exe):
            missing.append(exe)
    if missing:
        raise SystemExit("缺少依赖或标定文件，请按安装指南补齐\n  " + "\n  ".join(missing))
    subprocess.run(["sha256sum", "-c", "models/SHA256SUMS.txt"], cwd=FAIR, check=True)
    probe = """source /opt/tros/humble/setup.bash &&
        ros2 pkg prefix mipi_cam && ros2 pkg prefix hobot_stereonet &&
        /usr/bin/python3 -B -c 'import cv2, numpy, tkinter, rclpy, hobot_dnn
from sensor_msgs.msg import Image
from ai_msgs.msg import PerceptionTargets
from PIL import ImageTk
from cryptography.fernet import Fernet
assert hasattr(cv2, "FaceDetectorYN")'"""
    subprocess.run(["bash", "-c", probe], check=True)
    subprocess.run(["systemd-analyze", "--user", "verify", *SERVICES], check=True)
    print("基础检查通过。需另行确认 X11、相机接线、标定内容和屏幕。")


def stage(folder):
    dest = folder / "rdk-fair"
    (dest / "models").mkdir(parents=True)
    (folder / "rdk-stereo").mkdir()
    for name in ("app.py", "engines.py", "controls.py", "metrics.py", "names.py",
                 "stream.py", "tros_pose.py", "ui.py", "home.png", "wink.png", "icon.png",
                 "models/yunet.onnx", "models/faceID.hbm", "models/SHA256SUMS.txt"):
        shutil.copy2(FAIR / name, dest / name)
    for name in ("preview.py", "depth_filter.py"):
        shutil.copy2(STEREO / name, folder / "rdk-stereo" / name)
    subprocess.run(["g++", "-O2", "-std=c++17", "-fPIC", "-shared", "-Wall",
                    "-o", dest / "face_roi.so", FAIR / "face_roi.cpp", "-ldnn"], check=True)
    subprocess.run(["sha256sum", "-c", "models/SHA256SUMS.txt"], cwd=dest, check=True)


def service(*args, required=True):
    return subprocess.run(["systemctl", "--user", *args], check=required).returncode == 0


def destinations(autostart):
    files = {UNITS / f.name: f for f in SERVICES}
    if autostart:
        files[START] = FAIR / START.name
    return files


def restore(backup):
    if not (backup / "ready").is_file() or (backup / "restored").exists():
        raise SystemExit("没有可恢复的快照")
    marker = APP / ".snapshot"
    if not marker.is_file() or marker.read_text() != backup.name:
        raise SystemExit("快照与当前安装不匹配，请按升级的逆序回退")
    if service("is-active", "--quiet", MAIN, required=False):
        service("stop", MAIN)
    if APP.exists():
        APP.rename(backup / "replaced")
    if (backup / "app").exists():
        (backup / "app").rename(APP)
    for target in destinations((backup / "autostart").exists()):
        source = backup / target.name
        if source.exists():
            shutil.copy2(source, target)
        else:
            target.unlink(missing_ok=True)
    service("daemon-reload")
    (backup / "restored").touch()
    if (backup / "running").exists():
        service("start", MAIN)
    print("已恢复升级前的服务与启动项")


def install(autostart):
    files = destinations(autostart)
    if any(f.is_symlink() for f in [APP, *files]):
        raise SystemExit("发现自定义符号链接，请先检查安装目标")
    BASE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BASE) as work:
        staged = Path(work) / "app"
        stage(staged)
        backup = BASE / datetime.now().strftime("backup-%Y%m%d-%H%M%S")
        backup.mkdir()
        (staged / ".snapshot").write_text(backup.name)
        for target in files:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                shutil.copy2(target, backup / target.name)
        if autostart:
            (backup / "autostart").touch()
        if service("is-active", "--quiet", MAIN, required=False):
            (backup / "running").touch()
            service("stop", MAIN)
        (backup / "ready").touch()
        try:
            if APP.exists():
                APP.rename(backup / "app")
            staged.rename(APP)
        except OSError:
            if (backup / "app").exists():
                (backup / "app").rename(APP)
            if (backup / "running").exists():
                service("start", MAIN)
            raise
        try:
            for target, source in files.items():
                shutil.copy2(source, target)
            service("daemon-reload")
            service("start", MAIN)
        except (OSError, subprocess.CalledProcessError):
            restore(backup)
            raise
        print("已提交启动请求，请核对屏幕和日志。需要回退时运行 python3 deploy.py rollback", backup.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "install", "rollback"))
    parser.add_argument("snapshot", nargs="?")
    parser.add_argument("--autostart", action="store_true", help="登录后启动")
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "rollback":
        if not re.fullmatch(r"backup-\d{8}-\d{6}", args.snapshot or ""):
            parser.error("请提供安装时输出的快照名")
        return restore(BASE / args.snapshot)
    check()
    if args.action == "install":
        install(args.autostart)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
