"""Find and verify native installers from the official AI Starter release."""

from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
from queue import Empty, SimpleQueue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk

from model_library import CHUNK, https_response
from starter_ui import FONT, MUTED, PANEL, dialog_surface, present_dialog, show_dialog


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

    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original is not None:
            env["LD_LIBRARY_PATH"] = original
    expected = update.version.replace("-beta.", "~beta.")
    metadata = subprocess.check_output(["/usr/bin/dpkg-deb", "-f", str(path), "Package", "Version", "Architecture"],
                                       text=True, stderr=subprocess.STDOUT, timeout=10, env=env)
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


class UpdatePanel:
    """Keep release checks and downloads off the Tk event loop."""

    def __init__(self, root, rail, version, can_restart):
        self.root = root
        self.version = version
        self.can_restart = can_restart
        self.cancel = threading.Event()
        self.events = SimpleQueue()
        self.stage = None
        self.update = None
        self.installer = None
        self.installing = None
        self.applied = False

        panel = ttk.Frame(rail, style="Rail.Card.TFrame", padding=(10, 9))
        panel.pack(side="bottom", fill="x", padx=14, pady=16)
        self.button = ttk.Button(panel, text="Check for updates", command=self.check)
        self.button.pack(fill="x")
        self.status = tk.Label(panel, text=f"Version {version}", wraplength=158,
                               justify="left", bg=PANEL, fg=MUTED, font=(FONT, 9))
        self.status.pack(anchor="w", padx=2, pady=(5, 0))
        root.protocol("WM_DELETE_WINDOW", self.close_window)
        root.after(1600, self.auto_check)

    def close_window(self):
        if self.installing is None:
            self.root.destroy()

    def auto_check(self):
        self.check()
        self.root.after(4 * 60 * 60 * 1000, self.auto_check)

    def check(self):
        if self.button.instate(["disabled"]) or self.installer:
            return
        self.status.configure(text="Checking GitHub…")
        self.start(self.prepare)

    def prepare(self):
        self.update = find_update(self.version, self.cancel)
        if self.update is None:
            return "current", None
        if self.stage is None:
            self.stage = Path(tempfile.mkdtemp(prefix="ai-starter-update-"))
        self.events.put(("progress", f"Downloading {self.update.version}…"))
        self.installer = download_update(
            self.update, self.stage, self.cancel,
            lambda done, size: self.events.put(("progress", f"Downloading {self.update.version} · {done / size:.0%}")),
        )
        return "ready", None

    def apply(self):
        if not self.can_restart():
            show_dialog(self.root, "Update ready", "Finish the current model task before restarting.")
            return
        if not show_dialog(self.root, "Install AI Starter update",
                           f"Version {self.update.version} is ready. Restarting closes the current conversation.",
                           action="Install and restart", cancel=True):
            return
        dialog, card = dialog_surface(self.root, "Updating AI Starter")
        self.installing = dialog
        dialog.protocol("WM_DELETE_WINDOW", lambda: None)
        tk.Label(card, text=f"Installing version {self.update.version}…", bg=PANEL, fg=MUTED,
                 font=(FONT, 11)).pack(anchor="w", pady=(8, 12))
        progress = ttk.Progressbar(card, mode="indeterminate", length=280)
        progress.pack(fill="x")
        progress.start(18)
        present_dialog(dialog, self.root)
        self.start(self.install)

    def install(self):
        install_update(self.update, self.installer)
        return "installed", None

    def start(self, work):
        self.button.state(["disabled"])

        def run():
            try:
                self.events.put(work())
            except (OSError, RuntimeError, ValueError, http.client.HTTPException, subprocess.SubprocessError) as error:
                self.events.put(("error", str(error) or "The update was interrupted."))

        threading.Thread(target=run, daemon=True).start()
        self.root.after(100, self.poll)

    def poll(self):
        while True:
            try:
                event, value = self.events.get_nowait()
            except Empty:
                self.root.after(100, self.poll)
                return
            if event == "progress":
                self.status.configure(text=value)
                continue
            if event == "installed":
                self.applied = True
                self.root.destroy()
                return
            if event == "ready":
                self.status.configure(text=f"Version {self.update.version} ready")
                self.button.configure(text="Install and restart", command=self.apply)
            elif event == "current":
                self.status.configure(text=f"Version {self.version} is up to date")
            elif self.installing is not None:
                self.installing.destroy()
                self.installing = None
                self.installer.unlink(missing_ok=True)
                self.installer = None
                self.status.configure(text="Update installation failed")
                self.button.configure(text="Check for updates", command=self.check)
                show_dialog(self.root, "Update failed", value)
            else:
                self.status.configure(text=value)
            self.button.state(["!disabled"])
            return

    def close(self):
        self.cancel.set()
        if self.stage is not None and (not self.applied or os.name != "nt"):
            shutil.rmtree(self.stage, ignore_errors=True)
        if self.applied and os.name != "nt":
            env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
            subprocess.Popen([sys.executable], env=env, start_new_session=True)
