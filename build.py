from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BIN_DIR = ROOT / "bin"
REQUIREMENTS_FILE = ROOT / "requirements.txt"
FFMPEG_URLS = [
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
]


def _ensure_pip() -> None:
    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        print("bootstrapping pip...")
        subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], check=True)


def ensure_dependencies() -> None:
    print("downloading python deps")
    _ensure_pip()

    cmd = [sys.executable, "-m", "pip", "install", "--upgrade"]
    if REQUIREMENTS_FILE.is_file():
        cmd += ["-r", str(REQUIREMENTS_FILE)]
    else:
        cmd += [
            "PySide6>=6.7.0",
            "yt-dlp>=2024.8.0",
            "requests>=2.31.0",
            "mutagen>=1.47.0",
            "pillow>=10.0.0",
        ]
    cmd.append("pyinstaller>=6.10.0")
    subprocess.run(cmd, check=True)
    print("nothing is missing,you are halfway done!")


def _download_file(url: str, dest: Path) -> None:
    try:
        import requests

        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
        return
    except ImportError:
        pass

    req = urllib.request.Request(url, headers={"User-Agent": "StreamVault-Builder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)


def ensure_ffmpeg() -> None:
    print("checking ffmpeg path")
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = BIN_DIR / "ffmpeg.exe"
    ffprobe_exe = BIN_DIR / "ffprobe.exe"
    if ffmpeg_exe.is_file() and ffprobe_exe.is_file():
        print("ffmpeg already installed")
        return

    print("downloading ffmpeg")
    with tempfile.TemporaryDirectory() as tmpdir:
        zip_path = Path(tmpdir) / "ffmpeg.zip"
        downloaded = False
        for url in FFMPEG_URLS:
            try:
                print(f"Fetching {url}...")
                _download_file(url, zip_path)
                downloaded = True
                break
            except Exception as exc:
                print(f"Mirror failed ({exc}), trying next...")

        if not downloaded or not zip_path.is_file():
            raise RuntimeError("ima get a bomb to github data center")

        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.namelist():
                base = Path(member).name.lower()
                if base in ("ffmpeg.exe", "ffprobe.exe"):
                    with zf.open(member) as src_f, open(BIN_DIR / base, "wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)

    if not (ffmpeg_exe.is_file() and ffprobe_exe.is_file()):
        raise RuntimeError("idk why did this happen fuck ffmpeg devs")
    print("ffmpeg extraction done!")


def _collect_windows_vc_runtime_args(sep: str) -> list[str]:
    if sys.platform != "win32":
        return []
    import os

    dll_names = (
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "msvcp140.dll",
        "msvcp140_1.dll",
        "msvcp140_2.dll",
        "concrt140.dll",
    )
    search_dirs = [
        Path(sys.executable).resolve().parent,
        Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32",
    ]
    args: list[str] = []
    seen: set[str] = set()
    for name in dll_names:
        for base in search_dirs:
            cand = base / name
            if cand.is_file() and name not in seen:
                seen.add(name)
                args.append(f"--add-binary={cand}{sep}.")
                break
    return args


def build() -> None:
    ensure_dependencies()
    ensure_ffmpeg()

    print("compiling")
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--onefile",
        f"--paths={ROOT}",
        "--name",
        "StreamVault",
        f"--distpath={ROOT / 'dist'}",
        f"--workpath={ROOT / 'build_app'}",
        f"--specpath={ROOT / 'build_app'}",
        "--collect-submodules=mutagen",
        "--exclude-module=PySide6.QtWebEngineCore",
        "--exclude-module=PySide6.QtWebEngineWidgets",
        "--exclude-module=PySide6.QtWebEngineQuick",
        "--exclude-module=PySide6.QtQuick",
        "--exclude-module=PySide6.QtQuickWidgets",
        "--exclude-module=PySide6.QtQml",
        "--exclude-module=PySide6.Qt3DCore",
        "--exclude-module=PySide6.Qt3DRender",
        "--exclude-module=PySide6.Qt3DInput",
        "--exclude-module=PySide6.Qt3DLogic",
        "--exclude-module=PySide6.Qt3DExtras",
        "--exclude-module=PySide6.QtMultimedia",
        "--exclude-module=PySide6.QtMultimediaWidgets",
        "--exclude-module=PySide6.QtCharts",
        "--exclude-module=PySide6.QtDataVisualization",
        "--exclude-module=PySide6.QtPdf",
        "--exclude-module=PySide6.QtPdfWidgets",
        "--exclude-module=PySide6.QtSql",
        "--exclude-module=PySide6.QtTest",
        "--exclude-module=PySide6.QtDesigner",
        "--exclude-module=PySide6.QtHelp",
        "--exclude-module=PySide6.QtBluetooth",
        "--exclude-module=PySide6.QtNfc",
        "--exclude-module=PySide6.QtPositioning",
        "--exclude-module=PySide6.QtLocation",
        "--exclude-module=PySide6.QtSensors",
        "--exclude-module=PySide6.QtSerialPort",
        "--exclude-module=PySide6.QtTextToSpeech",
        "--exclude-module=PySide6.QtOpenGL",
        "--exclude-module=PySide6.QtOpenGLWidgets",
        "--exclude-module=tkinter",
        "--exclude-module=unittest",
        "--exclude-module=pydoc",
        "--exclude-module=matplotlib",
        "--exclude-module=numpy",
        "--exclude-module=scipy",
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=shiboken6",
        f"--add-binary={BIN_DIR / 'ffmpeg.exe'}{sep}.",
        f"--add-binary={BIN_DIR / 'ffprobe.exe'}{sep}.",
        *_collect_windows_vc_runtime_args(sep),
        str(ROOT / "app.py"),
    ]
    subprocess.run(cmd, check=True)
    print("Built all-in-one StreamVault.exe ->", ROOT / "dist" / "StreamVault.exe")


if __name__ == "__main__":
    build()
