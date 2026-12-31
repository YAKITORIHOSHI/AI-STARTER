from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from model_library import model_links, read_models, remember_model, uninstall_model


class ModelLibraryTest(unittest.TestCase):
    def test_missing_link_is_listed_and_local_registration_survives_reload(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "AI-LINKS"
            manifest.write_text("[7B]\nhttps://example.org/files/qwen-7b.gguf\n", encoding="utf-8")
            directory = root / "AI-Model"
            registry = directory / "added-models.json"
            linked = model_links(manifest, directory)["qwen-7b.gguf"]
            self.assertFalse(linked.path.exists())
            local = root / "custom.gguf"
            local.write_bytes(b"GGUF" + (3).to_bytes(4, "little") + b"\0" * 16)
            remember_model(local, registry)
            remember_model(local, registry)
            models = read_models(directory, manifest, registry)
            self.assertEqual([item.path for item in models], [linked.path, local.resolve()])
            self.assertEqual(models[0].url, "https://example.org/files/qwen-7b.gguf")

            linked.path.write_bytes(local.read_bytes())
            uninstall_model(linked.path, directory, registry)
            self.assertFalse(linked.path.is_file())
            uninstall_model(local.resolve(), directory, registry)
            self.assertTrue(local.is_file())
            self.assertEqual(read_models(directory, manifest, registry), [linked])
