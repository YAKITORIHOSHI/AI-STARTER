"""Discover GGUF models and keep incomplete downloads separate from installed files."""

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import time
from urllib.parse import unquote, urljoin, urlsplit

from web_browser import PublicConnection, public_target


MODEL_SIZES = {
    "qwen2.5-coder-7b-instruct-q4_k_m.gguf": 4683073536,
    "qwen2.5-coder-14b-instruct-q5_k_m.gguf": 10508873152,
}
CHUNK = 1024 * 1024


@dataclass(frozen=True)
class ModelFile:
    path: Path
    label: str
    url: str = ""


def model_links(manifest, directory):
    sources = {}
    if not manifest.is_file():
        return sources
    label = ""
    for line in manifest.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            label = line[1:-1].strip()
        elif line.startswith("https://"):
            name = unquote(urlsplit(line).path.rsplit("/", 1)[-1])
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.gguf", name, re.IGNORECASE):
                sources[name] = ModelFile(directory / name, label, line)
            label = ""
    return sources


def read_models(directory, manifest, registry):
    models = model_links(manifest, directory)
    paths = sorted(directory.glob("*.gguf"))
    if registry.is_file():
        stored = json.loads(registry.read_text(encoding="utf-8"))
        if isinstance(stored, list):
            paths.extend(Path(item) for item in stored if isinstance(item, str))
    locations = {item.path.resolve() for item in models.values()}
    extra = []
    for path in paths:
        resolved = path.resolve()
        if resolved in locations or path.name.lower().startswith("mmproj") or not path.is_file():
            continue
        locations.add(resolved)
        extra.append(ModelFile(path, ""))
    return [*models.values(), *extra]


def is_gguf(path):
    if path.suffix.lower() != ".gguf":
        return False
    with path.open("rb") as source:
        header = source.read(24)
    return len(header) == 24 and header[:4] == b"GGUF" and int.from_bytes(header[4:8], "little") in (2, 3)


def remember_model(path, registry):
    if path.name.lower().startswith("mmproj") or not is_gguf(path):
        raise ValueError("Choose a supported GGUF model file.")
    update_registration(path, registry, add=True)


def read_settings(settings):
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_last_model(settings):
    data = read_settings(settings)
    path, gpu = data.get("path"), data.get("use_gpu")
    return Path(path) if isinstance(path, str) and path else None, gpu if isinstance(gpu, bool) else None


def remember_setting(settings, key, value):
    settings.parent.mkdir(parents=True, exist_ok=True)
    with download_lock(settings.with_suffix(".lock"), "Settings are being saved in another window. Try again."):
        data = read_settings(settings)
        data[key] = value(data.get(key)) if callable(value) else value
        staging = settings.with_suffix(".tmp")
        staging.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
        staging.replace(settings)
        return data[key]


def remember_loaded_model(settings, path, use_gpu):
    settings.parent.mkdir(parents=True, exist_ok=True)
    with download_lock(settings.with_suffix(".lock")):
        staging = settings.with_suffix(".tmp")
        staging.write_text(json.dumps({"path": str(path), "use_gpu": use_gpu}) + "\n", encoding="utf-8")
        staging.replace(settings)


def update_registration(path, registry, *, add):
    registry.parent.mkdir(parents=True, exist_ok=True)
    with download_lock(registry.with_suffix(".lock")):
        paths = json.loads(registry.read_text(encoding="utf-8")) if registry.is_file() else []
        target = str(path.resolve())
        paths = list(dict.fromkeys([*paths, target])) if add else [item for item in paths if item != target]
        staging = registry.with_suffix(".tmp")
        staging.write_text(json.dumps(paths, indent=2) + "\n", encoding="utf-8")
        staging.replace(registry)


def library_owns(path, directory):
    return path.parent.resolve() == directory.resolve()


def uninstall_model(path, directory, registry):
    if library_owns(path, directory):
        with download_lock(path.with_suffix(".gguf.lock")):
            path.unlink(missing_ok=True)
            path.with_suffix(".gguf.part").unlink(missing_ok=True)
            path.with_suffix(".gguf.download.json").unlink(missing_ok=True)
    if registry.is_file():
        update_registration(path, registry, add=False)


@contextmanager
def download_lock(path, conflict="This model is already downloading in another window."):
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(conflict) from error
        yield


@contextmanager
def https_response(url, method, headers, cancel):
    upstream = {}
    for _ in range(8):
        if cancel.is_set():
            raise InterruptedError
        parts, host, port, addresses = public_target(url)
        if parts.scheme != "https":
            raise ValueError("Downloads require HTTPS.")
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection = PublicConnection(host, port, addresses, secure=True, timeout=18)
        try:
            connection.request(method, target, headers={
                "User-Agent": "AI-Starter/1.0", "Accept-Encoding": "identity", **headers,
            })
            with connection.getresponse() as response:
                for key in ("X-Linked-Size", "X-Linked-ETag"):
                    if response.getheader(key):
                        upstream[key] = response.getheader(key)
                location = response.getheader("Location")
                if response.status in (301, 302, 303, 307, 308) and location:
                    if method == "HEAD" and "X-Linked-Size" in upstream:
                        yield response, upstream
                        return
                    url = urljoin(url, location)
                    continue
                yield response, upstream
                return
        finally:
            connection.close()
    raise RuntimeError("The download redirected too many times.")


def _download_chunk(url, partial, offset, total, progress, cancel):
    with https_response(url, "GET", {"Range": f"bytes={offset}-"}, cancel) as (response, _):
        if response.status == 206:
            match = re.fullmatch(r"bytes (\d+)-\d+/(\d+)", response.getheader("Content-Range", ""))
            if not match or int(match[1]) != offset or int(match[2]) != total:
                raise RuntimeError("The model host returned a different download range.")
        elif response.status == 200:
            offset = 0
        elif response.status >= 500 or response.status in (408, 429):
            raise OSError(f"The model host returned HTTP {response.status}.")
        else:
            raise RuntimeError(f"The model host returned HTTP {response.status}.")
        updated = 0.0
        with partial.open("ab" if offset else "wb") as output:
            while not cancel.is_set() and (data := response.read(CHUNK)):
                output.write(data)
                offset += len(data)
                if offset > total:
                    raise RuntimeError("The download is larger than the advertised model.")
                now = time.monotonic()
                if now - updated >= 0.2:
                    progress(offset, total, "Downloading")
                    updated = now
        if cancel.is_set():
            raise InterruptedError
        if offset < total:
            raise OSError("The model download ended early.")


def download_model(url, path, progress, cancel):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".gguf.part")
    state = path.with_suffix(".gguf.download.json")
    with download_lock(path.with_suffix(".gguf.lock")):
        if path.is_file() and is_gguf(path):
            return
        with https_response(url, "HEAD", {}, cancel) as (response, upstream):
            size = upstream.get("X-Linked-Size") or response.getheader("Content-Length")
            digest = upstream.get("X-Linked-ETag", "").strip('"')
            if not size or not size.isdigit() or int(size) < 24 or response.status >= 400:
                raise RuntimeError(f"Could not verify the model download size (HTTP {response.status}).")
            total = int(size)
        identity = json.dumps({"url": url, "size": total, "sha256": digest})
        if partial.is_file() and (not state.is_file() or state.read_text() != identity):
            partial.unlink()
        state.write_text(identity, encoding="utf-8")
        for attempt in range(4):
            if cancel.is_set():
                raise InterruptedError
            offset = partial.stat().st_size if partial.is_file() else 0
            if offset == total:
                break
            if offset > total:
                partial.unlink()
                offset = 0
            if shutil.disk_usage(path.parent).free < total - offset:
                raise RuntimeError("Free more disk space before downloading this model.")
            try:
                _download_chunk(url, partial, offset, total, progress, cancel)
                break
            except InterruptedError:
                raise
            except (OSError, http.client.HTTPException):
                if attempt == 3:
                    raise
                progress(offset, total, "Reconnecting")
                if cancel.wait(1):
                    raise InterruptedError
        progress(total, total, "Verifying")
        with partial.open("rb") as source:
            if source.read(4) != b"GGUF":
                raise RuntimeError("The downloaded file is not a GGUF model.")
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                source.seek(0)
                checksum = hashlib.sha256()
                while chunk := source.read(4 * CHUNK):
                    if cancel.is_set():
                        raise InterruptedError
                    checksum.update(chunk)
        if re.fullmatch(r"[0-9a-f]{64}", digest) and checksum.hexdigest() != digest:
            partial.unlink()
            raise RuntimeError("The model checksum did not match its source.")
        if cancel.is_set():
            raise InterruptedError
        partial.replace(path)
        state.unlink(missing_ok=True)
