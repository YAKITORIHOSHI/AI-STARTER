from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workspace_instructions import import_definition, workspace_catalog


class WorkspaceInstructionsTest(unittest.TestCase):
    def test_import_is_workspace_specific_and_preserves_same_named_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "workspace"
            workspace.mkdir()
            source = root / "review.md"
            source.write_text("First review instructions.", encoding="utf-8")
            self.assertEqual(import_definition(workspace, "agents", source), "review")
            source.write_text("Second review instructions.", encoding="utf-8")
            self.assertEqual(import_definition(workspace, "agents", source), "review-2")
            catalog = workspace_catalog(workspace, "agents")
            self.assertEqual(catalog["review"].read_text(), "First review instructions.")
            self.assertEqual(catalog["review-2"].read_text(), "Second review instructions.")
            self.assertEqual(import_definition(workspace, "agents", catalog["review"]), "review")
            self.assertEqual(workspace_catalog(root, "agents"), {})

    def test_catalog_skips_links_to_definitions_outside_the_workspace(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            agents = root / "workspace/.agents/agents"
            agents.mkdir(parents=True)
            secret = root / "external.md"
            secret.write_text("External instructions.", encoding="utf-8")
            try:
                (agents / "external.md").symlink_to(secret)
            except OSError:
                self.skipTest("This environment cannot create symbolic links.")
            self.assertEqual(workspace_catalog(root / "workspace", "agents"), {})
