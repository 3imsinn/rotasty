import sys
import os
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

import robot
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from Magnolia import Magnolia, check_export, _settings


class RemoteTests(unittest.TestCase):
    def test_robot_webmate_login_and_export(self):
        url = "https://author.example.org/.magnolia/admincentral#app:definitions-app:problems"
        env = dict(MAGNOLIA_URL=url, MAGNOLIA_USER="tester", MAGNOLIA_PASSWORD="dummy-secret",
                   WEBMATE_API_KEY="dummy", WEBMATE_PROJECT_ID=str(uuid4()))
        driver = Mock(current_url=url, capabilities={"se:downloadsEnabled": True})
        user, password, action = Mock(), Mock(), Mock()
        user.is_displayed.return_value = action.is_displayed.return_value = True
        driver.find_element.side_effect = [user, password, password, action]
        password.is_displayed.return_value = False
        driver.get_downloadable_files.side_effect = [[], ["problems.csv"]]
        driver.download_file.side_effect = lambda name, folder: (Path(folder) / name).write_text("Severity\nMINOR\n")
        suite = Path(__file__).resolve().parents[1] / "tests/magnolia/definitions.robot"
        with patch.dict(os.environ, env), TemporaryDirectory() as output, \
                patch("selenium.webdriver.Remote", return_value=driver) as remote, \
                patch("selenium.webdriver.Chrome") as local:
            rc = robot.run(str(suite), variable=["PROFIL:firefox"], outputdir=output)
            self.assertEqual(rc, 0)
            self.assertNotIn("dummy-secret", (Path(output) / "output.xml").read_text())
        local.assert_not_called()
        caps = remote.call_args.kwargs["options"].to_capabilities()
        self.assertEqual(caps["browserName"], "firefox")
        self.assertTrue(caps["se:downloadsEnabled"])
        self.assertFalse(caps["wm:autoScreenshots"])
        password.send_keys.assert_called_once()
        driver.quit.assert_called_once()

    def test_missing_download_support(self):
        app = Magnolia()
        app.driver = Mock(capabilities={})
        with self.assertRaisesRegex(RuntimeError, "se:downloadsEnabled"):
            app.export()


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
