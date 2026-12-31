"""Offline repair must not change configuration until the client is usable."""

import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from dotenv import dotenv_values

from scripts.database.gaussdb import repair


class RepairTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = self.root / ".env"
        self.original = (
            b"MEM0_DB_DRIVER=gaussdb\nMEM0_DB_DSN='dbname=test'\n"
            b"MEM0_GAUSSDB_MODE=Centralized\n# preserve this comment\n"
        )
        self.env.write_bytes(self.original)
        self.enterContext(
            patch.dict(os.environ, {"PERSONA_ROOT": tmp.name}, clear=True)
        )

    def test_bad_archive_does_not_install_or_write(self):
        source = self.root / ".runtime/gaussdb-check"
        source.mkdir(parents=True)
        (source / "Centralized.tar.gz").write_bytes(b"invalid")
        with patch.object(repair, "ensure_package") as install:
            with self.assertRaisesRegex(SystemExit, "SHA256"):
                repair.main()
            install.assert_not_called()
        self.assertEqual(self.env.read_bytes(), self.original)

    def test_save_backup_and_reuse(self):
        lib = self.root / "client"
        lib.mkdir()
        (lib / "libpq.so.5").touch()
        repair.save_config(self.env, self.original, "client")
        with (
            patch.object(repair, "ensure_package"),
            patch.object(repair, "probe", return_value=0) as probe,
        ):
            repair.main()
            probe.assert_called_once_with(lib)
        self.assertEqual(dotenv_values(self.env)[repair.KEY], "client")
        self.assertTrue(self.env.read_bytes().startswith(self.original))
        (backup,) = (self.root / ".runtime").glob("gaussdb.env.*")
        self.assertEqual(backup.read_bytes(), self.original)
        self.assertEqual(backup.stat().st_mode & 0o077, 0)

    def test_concurrent_change_preserved(self):
        self.env.write_bytes(b"# edited")
        with self.assertRaisesRegex(SystemExit, "变化"):
            repair.save_config(self.env, self.original, "client")
        self.assertEqual(self.env.read_bytes(), b"# edited")
