import sys
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from Magnolia import check_export, _settings


@patch.dict(os.environ, {}, clear=True)
class SettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.login = self.root / "zugang.ini"
        self.login.write_text("[webmate]\nemail = other\n[magnolia]\nusername = tester\npassword = a%#b\n")

    def test_local(self):
        url = "https://example.org/.magnolia/admincentral#app:definitions-app:problems"
        self.login.write_text(self.login.read_text() + "url = " + url)
        self.assertEqual(_settings(self.root), (url, "tester", "a%#b"))

    def test_stages(self):
        (self.root / "environments.ini").write_text(
            "[start]\nhost=@qa\n[magnolia]\nqa=https://qa.example.org/.magnolia/admincentral\nint=https://int.example.org/")
        self.assertTrue(_settings(self.root)[0].endswith("#app:definitions-app:problems"))
        self.assertEqual(_settings(self.root, host="@int")[0], "https://int.example.org/")
        with self.assertRaises(ValueError):
            _settings(self.root, stage="missing")

    def test_pipeline(self):
        os.environ.update(MAGNOLIA_URL="https://ci.example.org/", MAGNOLIA_USER="ci", MAGNOLIA_PASSWORD="dummy")
        self.assertEqual(_settings(self.root), ("https://ci.example.org/", "ci", "dummy"))


class DefinitionsTests(unittest.TestCase):
    def test_allowed(self):
        check_export("Severity,Message\n")
        check_export("Severity,Message\nMINOR,mentions MAJOR\nDEPRECATED,old\n")

    def test_blocking(self):
        for level in ("SEVERE", "MAJOR"):
            with self.subTest(level=level), self.assertRaisesRegex(AssertionError, "1 " + level):
                check_export("\ufeffName;Problem severity\nx;MINOR\ny;" + level.lower())

    def test_unreadable(self):
        for data in ("", "<html>Login</html>", "Severity\nUNKNOWN", "Name,Severity\nx"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                check_export(data)
