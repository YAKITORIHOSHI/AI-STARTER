from contextlib import contextmanager
import hashlib
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from app_updates import REPOSITORY, download_update, install_update, select_update, version_key
from runtime_env import runtime_environment


class AppUpdatesTest(unittest.TestCase):
    data = b"installer contents"

    def release(self, tag="latest"):
        return {
            "tag_name": tag,
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": name, "state": "uploaded", "size": len(self.data),
                    "browser_download_url": f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}",
                    "digest": "sha256:" + hashlib.sha256(self.data).hexdigest(),
                }
                for name in ("ai-starter_0.1.4_amd64.deb", "AI-Starter-0.1.4-Windows-x64-Setup.exe")
            ],
        }

    def test_selects_the_installed_platform_and_a_newer_version(self):
        latest = self.release()
        self.assertEqual(select_update(latest, "0.1.3-beta.3", "Linux", "x86_64").version, "0.1.4")
        self.assertTrue(select_update(self.release("v0.1.4"), "0.1.3", "Windows", "AMD64").filename.endswith(".exe"))
        self.assertIsNone(select_update(latest, "0.1.4", "Windows", "AMD64"))
        self.assertIsNone(select_update(latest, "0.1.10", "Linux", "x86_64"))
        self.assertLess(version_key("0.1.4-beta.10"), version_key("0.1.4"))

    def test_only_accepts_published_assets_from_the_official_release(self):
        latest = self.release()
        self.assertIsNone(select_update({**latest, "prerelease": True}, "0.1.3", "Linux", "x86_64"))
        latest["assets"][0]["browser_download_url"] = "https://example.org/ai-starter_0.1.4_amd64.deb"
        self.assertIsNone(select_update(latest, "0.1.3", "Linux", "x86_64"))
        latest = self.release()
        latest["assets"][0]["digest"] = None
        self.assertIsNone(select_update(latest, "0.1.3", "Linux", "x86_64"))

    def test_download_requires_the_published_digest(self):
        update = select_update(self.release(), "0.1.3", "Linux", "x86_64")
        data = self.data[:-1] + b"x"

        @contextmanager
        def get(*_):
            with BytesIO(data) as response:
                response.status = 200
                yield response, {}

        with TemporaryDirectory() as temporary, patch("app_updates.https_response", get):
            directory = Path(temporary)
            with self.assertRaisesRegex(ValueError, "published checksum"):
                download_update(update, directory, Event(), lambda *_: None)
            self.assertEqual(list(directory.iterdir()), [])

            data = self.data
            ready = download_update(update, directory, Event(), lambda *_: None)
            self.assertEqual(ready.read_bytes(), self.data)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux PyInstaller library path")
    def test_update_restart_removes_repeated_bundle_paths_and_preserves_user_paths(self):
        bundle = "/opt/ai-starter/_internal"
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "_MEIPASS", bundle, create=True), \
                patch.dict(os.environ, {"LD_LIBRARY_PATH": f"{bundle}:{bundle}"}, clear=True):
            for original in ("", bundle, f"{bundle}:{bundle}/"):
                os.environ["LD_LIBRARY_PATH_ORIG"] = original
                env = runtime_environment()
                self.assertNotIn("LD_LIBRARY_PATH", env)
                self.assertNotIn("LD_LIBRARY_PATH_ORIG", env)
            os.environ["LD_LIBRARY_PATH_ORIG"] = f"{bundle}:/custom/lib:{bundle}:/other"
            self.assertEqual(runtime_environment()["LD_LIBRARY_PATH"], "/custom/lib:/other")
            self.assertEqual(os.environ["LD_LIBRARY_PATH"], f"{bundle}:{bundle}")

    @unittest.skipUnless(sys.platform.startswith("linux"), "Debian metadata check")
    def test_metadata_errors_show_dpkg_diagnostic_and_stop_before_installation(self):
        update = select_update(self.release(), "0.1.3", "Linux", "x86_64")
        error = subprocess.CalledProcessError(1, "dpkg-deb", output="liblzma.so.5: XZ_5.4 not found")
        with TemporaryDirectory() as temporary, patch("app_updates.subprocess.check_output", side_effect=error), \
                patch("app_updates.subprocess.run") as run:
            path = Path(temporary) / update.filename
            path.write_bytes(self.data)
            with self.assertRaisesRegex(RuntimeError, "XZ_5.4 not found"):
                install_update(update, path)
            run.assert_not_called()
