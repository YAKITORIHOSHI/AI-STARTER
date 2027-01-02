"""Assemble the desktop bundle and its native installer on the build host."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from PIL import Image
from PyInstaller.archive.readers import CArchiveReader


ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
EXE_NAME = "AI-Starter.exe" if WINDOWS else "AI-Starter"
RUNTIME_NAME = "llama-server.exe" if WINDOWS else "llama-server"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def app_bundle(stage, archive, browsers, search, version):
    dist = stage / "dist"
    options = [
        "--noconfirm", "--onedir", "--windowed", "--noupx", "--name", "AI-Starter",
        "--distpath", str(dist), "--workpath", str(stage / "work"), "--specpath", str(stage),
        "--add-data", f"{ROOT / 'AI-LINKS'}:.", "--add-data", f"{ROOT / 'assets/ai-starter.png'}:assets",
        "--collect-all", "playwright",
    ]
    if WINDOWS:
        options.extend(("--icon", str(ROOT / "assets/ai-starter.ico")))
    run(sys.executable, "-m", "PyInstaller", *options, str(ROOT / "qt_starter.py"))
    bundle = dist / "AI-Starter"
    archive_contents = CArchiveReader(str(bundle / EXE_NAME)).open_embedded_archive("PYZ.pyz").toc
    if missing := {"qwen_chat", "chat_history", "chat_view", "workspace_instructions", "workspace_tools"} - archive_contents.keys():
        raise RuntimeError(f"The application bundle is missing: {', '.join(sorted(missing))}.")
    internal = bundle / "_internal"
    (internal / "APP_VERSION").write_text(version + "\n", encoding="utf-8")
    unpacked = stage / "llama-release"
    if WINDOWS:
        with zipfile.ZipFile(archive) as weights:
            weights.extractall(unpacked)
    else:
        with tarfile.open(archive) as weights:
            weights.extractall(unpacked, filter="data")
    runtime = next(unpacked.rglob(RUNTIME_NAME))
    llama = internal / "llama"
    llama.mkdir()
    for file in runtime.parent.iterdir():
        if file.name == RUNTIME_NAME or file.suffix.lower() == ".dll" or ".so" in file.name or file.name == "LICENSE":
            shutil.copy2(file, llama / file.name, follow_symlinks=False)
    bundled_browsers = internal / "browsers"
    shutil.copytree(browsers, bundled_browsers, ignore=shutil.ignore_patterns(".links"))
    if not WINDOWS:
        for manifest in bundled_browsers.rglob("*.deps"):
            manifest.chmod(0o644)
    tools = internal / "tools"
    tools.mkdir()
    search_binary = tools / ("wigolo.exe" if WINDOWS else "wigolo")
    shutil.copy2(search, search_binary)
    if not WINDOWS:
        search_binary.chmod(0o755)
    run(str(llama / RUNTIME_NAME), "--version")
    return bundle


def debian_package(bundle, stage, output, version):
    package = stage / "debian"
    app = package / "opt" / "ai-starter"
    app.parent.mkdir(parents=True)
    shutil.copytree(bundle, app, symlinks=True)

    launch = package / "usr" / "bin" / "ai-starter"
    launch.parent.mkdir(parents=True)
    launch.write_text('#!/bin/sh\nexec /opt/ai-starter/AI-Starter "$@"\n', encoding="utf-8")
    launch.chmod(0o755)
    desktop = package / "usr/share/applications/ai-starter.desktop"
    desktop.parent.mkdir(parents=True)
    shutil.copy2(ROOT / "packaging/ai-starter.desktop", desktop)
    icon = package / "usr/share/icons/hicolor/256x256/apps/ai-starter.png"
    icon.parent.mkdir(parents=True)
    with Image.open(ROOT / "assets/ai-starter.png") as original:
        original.thumbnail((256, 256), Image.Resampling.LANCZOS)
        original.save(icon)

    # Bundled system libraries target the build machine's glibc. Release CI uses Ubuntu 22.04.
    glibc = os.confstr("CS_GNU_LIBC_VERSION").split()[-1]
    depends = (
        f"libc6 (>= {glibc}), libstdc++6, libgomp1, libx11-6, libxext6, libxft2, libxrender1, "
        "libfontconfig1, libnss3, libnspr4, libglib2.0-0 | libglib2.0-0t64, libdbus-1-3, "
        "libatk1.0-0 | libatk1.0-0t64, libatk-bridge2.0-0 | libatk-bridge2.0-0t64, "
        "libxkbcommon0, libxcb1, libxcomposite1, libxdamage1, libxfixes3, libxrandr2, "
        "libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-xkb1, "
        "libxkbcommon-x11-0, libegl1, libgl1, "
        "libgbm1, libvulkan1, libasound2 | libasound2t64"
    )
    control = package / "DEBIAN" / "control"
    control.parent.mkdir()
    debian_version = version.replace("-beta.", "~beta.")
    control.write_text(
        f"Package: ai-starter\nVersion: {debian_version}\nSection: utils\nPriority: optional\n"
        "Architecture: amd64\nMaintainer: YAKITORIHOSHI\n"
        f"Depends: {depends}\n"
        "Homepage: https://github.com/YAKITORIHOSHI/AI-STARTER\n"
        "Description: Local AI chat, vision, and web research\n"
        " AI Starter manages local GGUF models and runs an offline chat engine.\n",
        encoding="utf-8",
    )
    artifact = output / f"ai-starter_{version}_amd64.deb"
    run("dpkg-deb", "-Zxz", "-z3", "--root-owner-group", "--build", str(package), str(artifact))
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=(ROOT / "APP_VERSION").read_text(encoding="utf-8").strip())
    parser.add_argument("--llama", type=Path, required=True)
    parser.add_argument("--browsers", type=Path, required=True)
    parser.add_argument("--wigolo", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    parser.add_argument("--inno", type=Path)
    args = parser.parse_args()
    version = args.version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-beta\.\d+)?", version):
        parser.error("Use a version such as 0.1.3-beta.1.")
    if WINDOWS and args.inno is None:
        parser.error("Windows packaging requires the path to ISCC.exe.")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ai-starter-build-") as directory:
        stage = Path(directory)
        bundle = app_bundle(stage, args.llama.resolve(), args.browsers.resolve(), args.wigolo.resolve(), version)
        if WINDOWS:
            name = f"AI-Starter-{version}-Windows-x64-Setup"
            run(str(args.inno), f"/DAppVersion={version}", f"/DBundleDir={bundle}",
                f"/O{output}", f"/F{name}", str(ROOT / "packaging/ai-starter.iss"))
            artifact = output / f"{name}.exe"
        else:
            artifact = debian_package(bundle, stage, output, version)
        print(artifact)


if __name__ == "__main__":
    main()
