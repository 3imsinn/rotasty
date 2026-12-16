"""Offline regression checks for the Robot integration and Webmate status handling."""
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
from webmate_sdk.exceptions import WebmateApiError


class WebmateTests(unittest.TestCase):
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
        events = []

        def remote(command_executor, options):
            events.append(options.to_capabilities()["browserName"])
            driver = Mock(session_id=str(uuid4()), capabilities={})
            driver.current_url = "https://example.org/impressum"
            driver.find_elements.return_value = [Mock()]
            driver.quit.side_effect = lambda: events.append("quit")
            return driver

        def api(session, method, url, **kwargs):
            action = url.rstrip("/").split("/")[-1]
            events.append(action)
            if action == "seleniumsession":
                result = dict(browserSessionId=str(uuid4()), seleniumCapabilities=dict(testRunId=str(uuid4())))
            elif action == "states":
                result = str(uuid4())
            elif action == "finish":
                result = {}
            elif action == "info":
                result = dict(id=str(uuid4()), optEnd="closed")
            elif action == "testexecutions":
                spec = kwargs["json"]["testRunCreationSpec"]["assignmentSpec"]
                self.assertEqual(spec["referenceExpeditionSpec"]["data"]["type"], "OfflineExpeditionSpec")
                result = dict(testRunId=str(uuid4()))
            else:
                result = dict(executionStatus="completed", evaluationStatus="passed")
            response = requests.Response()
            response.status_code = 200
            response._content = json.dumps(result).encode()
            return response

        env = dict(WEBMATE_API_KEY="dummy", WEBMATE_PROJECT_ID=str(uuid4()), WEBMATE_EMAIL="test@example.org")
        with tempfile.TemporaryDirectory() as output, patch.dict(os.environ, env), \
                patch.object(webdriver, "Remote", remote), patch.object(requests.Session, "request", api):
            rc = robot.run(str(ROOT / "tests/copa/impressum.robot"), include="visual",
                           variable=["HOST:example.org", "VISUAL:an", "PROFIL:chrome", "VERGLEICH:firefox"],
                           outputdir=output)
        self.assertEqual(rc, 0)
        cycle = ["seleniumsession", "states", "finish", "quit", "info"]
        self.assertEqual(events[:-1], ["chrome", *cycle, "firefox", *cycle, "testexecutions"])
