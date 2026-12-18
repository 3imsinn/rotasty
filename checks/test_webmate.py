"""Offline regression checks for the Robot integration and Webmate status handling."""
from configparser import ConfigParser
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import requests
import robot
from selenium import webdriver

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import vergleich
import auswahl
import verbindung
from webmate_sdk.exceptions import WebmateApiError


class WebmateTests(unittest.TestCase):
    def test_state_capture_honors_extended_read_timeout(self):
        transport = Mock()
        transport._timeout = (1, 2)
        client = Mock()
        client._client = transport
        observed = []

        with patch("vergleich.time.monotonic", return_value=100):
            result = vergleich._read(
                client,
                lambda: observed.append(transport._timeout) or "ok",
                deadline=340,
                read_limit=240,
            )

        self.assertEqual(result, "ok")
        self.assertEqual(observed, [(5, 235)])
        self.assertEqual(transport._timeout, (1, 2))

    @patch("vergleich.time.sleep")
    def test_404_stops_without_restart(self, sleep):
        client = Mock()
        client.get_test_run.side_effect = WebmateApiError("missing", status_code=404)
        with self.assertRaisesRegex(RuntimeError, "dreimal"):
            vergleich._wait(client, "run")
        self.assertEqual(client.get_test_run.call_count, 3)
        client.create_test_execution.assert_not_called()

    @patch("vergleich.time.sleep")
    def test_pending_is_not_success(self, sleep):
        client = Mock()
        client.get_test_run.side_effect = [
            {"executionStatus": "completed", "evaluationStatus": verdict}
            for verdict in ("pending_passed", "failed")
        ]
        with self.assertRaises(AssertionError):
            vergleich._wait(client, "run")

    def test_visual_comparison(self):
        self._compare(["HOST:example.org", "VERGLEICH:firefox"],
                      ["chrome", "firefox"], ["example.org"] * 2)

    def test_multiple_hosts_use_same_profile(self):
        self._compare(["HOST:ref.example.org", "ZIELHOSTS:int.example.org,qa.example.org"],
                      ["chrome"] * 3, ["ref.example.org", "int.example.org", "qa.example.org"])

    def test_aliases_and_ports(self):
        with tempfile.TemporaryDirectory() as config_dir, patch.object(verbindung, "ROOT", Path(config_dir)):
            Path(config_dir, "environments.ini").write_text("[hosts]\nQA = Example.org:443\n")
            self.assertEqual(verbindung.zielhost("@qa"), "example.org")
            self.assertEqual(verbindung.zielhost("example.org:8443"), "example.org:8443")
            for invalid in ("@missing", "", "https://example.org", "name@host", "host/path", "example.org:65536"):
                with self.assertRaises(ValueError):
                    verbindung.zielhost(invalid)

    def test_invalid_plan_creates_no_session(self):
        with patch.object(vergleich, "_connect"), patch.object(vergleich, "BuiltIn") as built, \
                patch.object(verbindung, "config", return_value={"webmate": {"standard": "chrome"}}), \
                patch.object(vergleich, "_capture") as capture:
            built.return_value.get_variable_value.return_value = ""
            for targets, hosts in [("", "EXAMPLE.org:443"), ("", "a,b,a"), ("firefox", "a"), ("", "a,")]:
                with self.assertRaises(ValueError):
                    vergleich.webmate_vergleich("https://example.org/impressum", "", targets, hosts)
            capture.assert_not_called()

    def test_explorer_without_arguments(self):
        self._compare([], ["firefox", "firefox"], ["ref.example.org", "int.example.org"],
                      local=True)

    def test_picker_overrides_start_values(self):
        with patch.object(auswahl, "_choose", return_value=("@integration", "chrome", ["@abnahme"], "")) as pick:
            self._compare(["AUSWAHL:an"], ["chrome"] * 2, ["int.example.org", "ref.example.org"], local=True)
            pick.assert_called_once()

    def test_explicit_overrides(self):
        self._compare(["HOST:qa.example.org", "PROFIL:chrome", "ZIELHOSTS:dev.example.org"],
                      ["chrome", "chrome"], ["qa.example.org", "dev.example.org"], local=True)

    def _compare(self, variables, browsers, hosts, local=False):
        original_read = ConfigParser.read

        def read_config(parser, path, **kwargs):
            if Path(path).name == "environments.ini":
                if local:
                    parser.read_string("""[hosts]
abnahme = ref.example.org
integration = int.example.org
[start]
host = @abnahme
zielhosts = @integration
profil = firefox
visual = an
""")
                return []
            return original_read(parser, path, **kwargs)

        events, visited, ids = [], [], []

        def remote(command_executor, options):
            events.append(options.to_capabilities()["browserName"])
            driver = Mock(session_id=str(uuid4()), capabilities={})
            def navigate(url):
                visited.append(url)
                driver.current_url = url
            driver.get.side_effect = navigate
            driver.find_elements.return_value = [Mock()]
            driver.quit.side_effect = lambda: events.append("quit")
            return driver

        def api(session, method, url, **kwargs):
            action = url.rstrip("/").split("/")[-1]
            events.append(action)
            if action == "seleniumsession":
                ids.append(str(uuid4()))
                result = dict(browserSessionId=ids[-1], seleniumCapabilities=dict(testRunId=str(uuid4())))
            elif action == "states":
                self.assertEqual(kwargs["json"]["optMatchingId"], "impressum")
                result = str(uuid4())
            elif action == "finish":
                result = {}
            elif action == "info":
                result = dict(id=str(uuid4()), optEnd="closed")
            elif action == "testexecutions":
                spec = kwargs["json"]["testRunCreationSpec"]["assignmentSpec"]
                self.assertEqual(spec["referenceExpeditionSpec"]["data"]["type"], "OfflineExpeditionSpec")
                order = [spec["referenceExpeditionSpec"], *spec["comparisonExpeditionSpecs"]["data"]]
                self.assertEqual([entry["data"]["expeditionId"] for entry in order], ids)
                result = dict(testRunId=str(uuid4()))
            else:
                result = dict(executionStatus="completed", evaluationStatus="passed")
            response = requests.Response()
            response.status_code = 200
            response._content = json.dumps(result).encode()
            return response

        env = dict(WEBMATE_API_KEY="dummy", WEBMATE_PROJECT_ID=str(uuid4()), WEBMATE_EMAIL="test@example.org")
        with tempfile.TemporaryDirectory() as output, patch.dict(os.environ, env), \
                patch.object(ConfigParser, "read", read_config), patch.object(webdriver, "Remote", remote), patch.object(requests.Session, "request", api):
            rc = robot.run(str(ROOT / "tests/copa/impressum.robot"), include="visual",
                           variable=variables if local else ["VISUAL:an", "PROFIL:chrome", *variables],
                           outputdir=output)
        self.assertEqual(rc, 0)
        cycle = ["seleniumsession", "states", "finish", "quit", "info"]
        expected = [item for browser in browsers for item in [browser, *cycle]]
        self.assertEqual(events[:-1], [*expected, "testexecutions"])
        self.assertEqual(visited, [f"https://{host}/impressum" for host in hosts])
