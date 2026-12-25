"""Validate the documented configuration examples without changing deployed rules."""

import re
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

from personainsight.models.registry import load


class ExtensionTests(TestCase):
    def test_documented_extension(self):
        root = Path(__file__).parents[2]
        examples = re.findall(
            r"```yaml\n(.*?)```",
            (root / "docs/design/memory-extension-design.md").read_text(),
            re.DOTALL,
        )
        with TemporaryDirectory() as folder:
            config = copytree(root / "config/memory", Path(folder) / "memory")
            for name, example in zip(
                ("observations", "profiles"), examples, strict=True
            ):
                with (config / f"{name}.yaml").open("a") as stream:
                    stream.write("\n" + example)
            _, _, observations, profiles = load(config)
            self.assertEqual(observations["reading_days"].parameters["window_days"], 7)
            self.assertIn("reading_days", profiles["reading_summary"].observations)
            path = config / "profiles.yaml"
            path.write_text(
                path.read_text().replace("reading_days", "missing_direction")
            )
            with self.assertRaisesRegex(ValueError, "无效画像依赖"):
                load(config)
