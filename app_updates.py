"""Find and verify native installers from the official AI Starter release."""

from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import time

from model_library import CHUNK, https_response
from runtime_env import runtime_environment


REPOSITORY = "YAKITORIHOSHI/AI-STARTER"
RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+(?:-beta\.[0-9]+)?"


@dataclass(frozen=True)
class AppUpdate:
    version: str
    filename: str
    url: str
    size: int
    sha256: str


def version_key(version):
    if not re.fullmatch(VERSION, version):
        raise ValueError("The installer version is invalid.")
    stable, _, beta = version.partition("-beta.")
    return (*map(int, stable.split(".")), not beta, int(beta or "0"))


def select_update(release, installed, system, machine):
    if not isinstance(release, dict) or machine.lower() not in ("x86_64", "amd64"):
        return None
    if release.get("draft") is not False or release.get("prerelease") is not False:
        return None
    patterns = {
        "Linux": rf"ai-starter_({VERSION})_amd64\.deb",
        "Windows": rf"AI-Starter-({VERSION})-Windows-x64-Setup\.exe",
    }
    tag = release.get("tag_name", "")
    if system not in patterns or not isinstance(tag, str) or not re.fullmatch(rf"latest|v{VERSION}", tag):
        return None

    current = version_key(installed)
    assets = release.get("assets")
    if not isinstance(assets, list):
        return None
    updates = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        filename = asset.get("name", "")
        if not isinstance(filename, str):
            continue
        match = re.fullmatch(patterns[system], filename)
        if match is None or version_key(match[1]) <= current or tag not in ("latest", f"v{match[1]}"):
            continue
        url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{filename}"
        digest = asset.get("digest")
        size = asset.get("size")
        if (asset.get("state") != "uploaded" or asset.get("browser_download_url") != url
                or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
                or type(size) is not int or not 0 < size <= 2 * 1024 ** 3):
            continue
        updates.append(AppUpdate(match[1], filename, url, size, digest.removeprefix("sha256:")))
    return max(updates, key=lambda update: version_key(update.version), default=None)


def find_update(installed, cancel):
    with https_response(RELEASE_API, "GET", {"Accept": "application/vnd.github+json"}, cancel) as (response, _):
        if response.status == 404:
            return None
        if response.status != 200:
            raise RuntimeError(f"GitHub returned HTTP {response.status}.")
        release = json.loads(response.read(1024 * 1024))
    return select_update(release, installed, platform.system(), platform.machine())


def download_update(update, directory, cancel, progress):
    path = directory / update.filename
    partial = path.with_suffix(path.suffix + ".part")
    checksum = hashlib.sha256()
    received = 0
    next_update = 0.0
    try:
        with https_response(update.url, "GET", {}, cancel) as (response, _):
            if response.status != 200:
                raise RuntimeError(f"The installer download returned HTTP {response.status}.")
            with partial.open("wb") as file:
                while not cancel.is_set() and (data := response.read(CHUNK)):
                    received += len(data)
                    if received > update.size:
                        raise ValueError("The installer exceeded its published size.")
                    checksum.update(data)
                    file.write(data)
                    if time.monotonic() >= next_update:
                        progress(received, update.size)
                        next_update = time.monotonic() + 0.2
        if cancel.is_set():
            raise InterruptedError
        if received != update.size or checksum.hexdigest() != update.sha256:
            raise ValueError("The installer did not match the published checksum.")
        partial.replace(path)
        return path
    finally:
        partial.unlink(missing_ok=True)


def install_update(update, path):
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        for data in iter(lambda: source.read(CHUNK), b""):
            checksum.update(data)
    if checksum.hexdigest() != update.sha256:
        raise ValueError("The downloaded installer changed. Check for updates again.")
    if os.name == "nt":
        env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        subprocess.Popen([str(path), "/SILENT", "/NORESTART", "/CLOSEAPPLICATIONS", "/RELAUNCH=1"], env=env)
        return

    env = runtime_environment()
    expected = update.version.replace("-beta.", "~beta.")
    try:
        metadata = subprocess.check_output(["/usr/bin/dpkg-deb", "-f", str(path), "Package", "Version", "Architecture"],
                                           text=True, errors="replace", stderr=subprocess.STDOUT, timeout=10, env=env)
    except subprocess.CalledProcessError as error:
        detail = (error.output or "").strip()
        raise RuntimeError(f"Ubuntu could not read the update package.\n{detail}") from error
    if not {"Package: ai-starter", f"Version: {expected}", "Architecture: amd64"} <= set(metadata.splitlines()):
        raise ValueError("The package metadata did not match this AI Starter update.")
    command = ["/usr/bin/apt-get", "-y", "--no-remove", "--no-install-recommends",
               "-o", "DPkg::Lock::Timeout=60", "install", str(path)]
    if os.geteuid() != 0:
        sudo = shutil.which("sudo")
        authorized = sudo and subprocess.run([sudo, "-n", "-l", *command], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             timeout=5, env=env).returncode == 0
        if authorized:
            command[:0] = [sudo, "-n"]
        else:
            pkexec = shutil.which("pkexec")
            if not pkexec:
                raise RuntimeError("Ubuntu needs an administrator prompt to install the update.")
            command.insert(0, pkexec)
    result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, env=env)
    if result.returncode:
        lines = result.stdout.strip().splitlines()
        raise RuntimeError(lines[-1] if lines else "Ubuntu could not install the update.")
