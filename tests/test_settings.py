"""Check local configuration without reading any personal files."""
import os
import runpy
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import engine
import history
import prepare
import settings


class LocalSettings(unittest.TestCase):
    def test_import_from_another_directory(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            config = runpy.run_path(str(root / "settings.py"))
            self.assertEqual(config["MARKET_FILE"], root / "data" / "btc.csv.gz")
            self.assertEqual(config["DB_FILE"], root / "runtime" / "backtests.sqlite")
            self.assertEqual(config["STATIC_DIR"], root / "static")
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_reader_and_writer_share_the_same_market_file(self):
        self.assertEqual(prepare.TARGET, settings.MARKET_FILE)
        self.assertEqual(engine.FILE, settings.MARKET_FILE)
        self.assertEqual(history.DB, settings.DB_FILE)

    def test_log_level(self):
        with patch.dict(os.environ):
            os.environ.pop("FA_LOG_LEVEL", None)
            self.assertEqual(settings.log_level(), "INFO")
            os.environ["FA_LOG_LEVEL"] = " warning "
            self.assertEqual(settings.log_level(), "WARNING")
            os.environ["FA_LOG_LEVEL"] = "invalid"
            self.assertEqual(settings.log_level(), "INFO")
