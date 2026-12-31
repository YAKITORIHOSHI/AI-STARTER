from contextlib import contextmanager
import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from app_updates import REPOSITORY, download_update, select_update, version_key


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
