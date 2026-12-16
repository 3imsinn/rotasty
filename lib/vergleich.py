"""Webmate: nur Status lesen oder abgeschlossene Selenium-Aufnahmen vergleichen."""
import sys
import time
from uuid import UUID
from urllib.parse import urlsplit
from robot.api import logger
from robot.api.deco import keyword
from robot.libraries.BuiltIn import BuiltIn
from webmate_sdk import AuthInfo, ProjectId, WebmateEnvironment, WebmateSession, BrowserSessionId
from webmate_sdk.exceptions import WebmateApiError
from verbindung import config, starte_webmate

ROBOT_AUTO_KEYWORDS = False


def _log(message):
    if __name__ == "__main__":
        print(message)
    else:
        logger.info(message, also_console=True)


def _connect(wm):
    api = WebmateEnvironment().with_base_url(wm["api"])
    session = WebmateSession(AuthInfo(wm["api_key"], wm.get("email") or None),
                             api, ProjectId(wm["project_id"]))
    return session


def _read(session, call, deadline):
    # SDK 0.1.3 exposes the HTTP timeout only on its transport.
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Zeitlimit für Statusabfrage erreicht")
    http = session._client
    previous = http._timeout
    try:
        http._timeout = (min(5, remaining / 3), min(20, remaining * 2 / 3))
        return call()
    finally:
        http._timeout = previous


def _wait(client, run, execution=None, seconds=180):
    end = time.monotonic() + seconds
    misses = 0
    last = "unbekannt"
    while time.monotonic() < end:
        try:
            info = _read(client, lambda: client.get_test_run(run), end) or {}
        except WebmateApiError as err:
            if err.status_code != 404:
                raise
            misses += 1
            _log(f"GetTestRun 404 ({misses}/3), Lauf {run}")
            if misses >= 3:
                detail = ""
                if execution:
                    try:
                        summary = _read(client, lambda: client.get_test_execution(execution), end) or {}
                        detail = f" Auftrag {execution}: {summary.get('executionStatus')} / {summary.get('evaluationStatus')}."
                    except WebmateApiError as e:
                        detail = f" GetTestExecution: {e.status_code}."
                raise RuntimeError(f"Lauf {run} dreimal nicht gefunden.{detail} TestLab prüfen. Kein Neustart.") from None
        else:
            status, verdict = info.get("executionStatus"), info.get("evaluationStatus")
            last = f"{status} / {verdict}"
            _log(f"{run}: {last}")
            if info.get("failure") or status in ("failed", "stopped"):
                raise RuntimeError(f"Webmate-Lauf fehlgeschlagen: {last}")
            if status == "completed":
                if verdict == "passed":
                    return
                if verdict == "failed":
                    raise AssertionError(f"Webmate hat Unterschiede gemeldet: {run}")
                if verdict not in ("pending_passed", "pending_failed"):
                    raise RuntimeError(f"Kein eindeutiges Urteil: {last}")
        time.sleep(max(0, min(2, end - time.monotonic())))
    raise TimeoutError(f"Lauf {run}: {last}. Webmate läuft möglicherweise weiter.")


def _capture(session, url, name):
    lib = BuiltIn().get_library_instance("SeleniumLibrary")
    before = len(lib.get_browser_ids())
    try:
        starte_webmate(name)
        driver = lib.driver
        driver.set_page_load_timeout(45)
        data = session.selenium.get_session_for_browser_session(driver.session_id) or {}
        bid = BrowserSessionId(data["browserSessionId"])
        run = str(UUID(data["seleniumCapabilities"]["testRunId"]))
        _log(f"{name}: Aufnahme {run}, Browser {bid}")
        try:
            lib.go_to(url)
            lib.wait_until_page_contains("Impressum", "15s")
            lib.location_should_be(url)
            state = session.browser_session.create_state(bid, "impressum")
            if not state:
                raise RuntimeError("Keine State-ID")
            _log(f"{name}: Prüfpunkt {state}")
        except Exception:
            try:
                session.test_mgmt.finish_test_run(run, {"status": "failed"})
            except Exception:
                _log("Aufnahme konnte nicht als fehlgeschlagen markiert werden")
            raise
        session.test_mgmt.finish_test_run(run, {"status": "passed"})
    finally:
        if len(lib.get_browser_ids()) > before:
            lib.close_browser()
    end = time.monotonic() + 60
    while time.monotonic() < end:
        client = session.browser_session
        if _read(client, lambda: client.get_browser_session_info(bid), end).end:
            _log(f"{name}: Webmate bestätigt das Sitzungsende")
            return dict(type="ExpeditionSpec", data=dict(type="OfflineExpeditionSpec", expeditionId=str(bid)))
        time.sleep(1)
    raise TimeoutError(f"{name}: Sitzung {bid} noch offen. Kein Vergleich gestartet.")


@keyword("Webmate Vergleich")
def webmate_vergleich(url, reference="", targets=""):
    wm = config()["webmate"]
    session = _connect(wm)
    existing = BuiltIn().get_variable_value("${WEBMATE_RUN_ID}", "")
    if existing:
        return _wait(session.test_mgmt, str(UUID(existing)))
    if urlsplit(url).path != "/impressum":
        raise ValueError("Diese Fassung prüft ausschließlich /impressum")
    names = [reference or wm["standard"]] + [n.strip() for n in (targets or wm["vergleich"]).split(",")]
    if not all(names) or len(names) != len(set(names)):
        raise ValueError("Unterschiedliche Profile wählen")
    shots = [_capture(session, url, name) for name in names]
    args = dict(referenceExpeditionSpec=shots[0],
                comparisonExpeditionSpecs=dict(type="List[ExpeditionSpec]", data=shots[1:]))
    spec = dict(executionName="simpletest " + url, testTemplateIdOrName=dict(name=wm["template"]),
                tags=[], models=[], associatedSessions=[],
                testRunCreationSpec=dict(type="SingleTestRunCreationSpec", assignmentSpec=args))
    _log("Starte genau einen Vergleich. Bei unklarer Antwort zuerst TestLab prüfen.")
    result = session.test_mgmt.create_test_execution(spec, start_immediately=True)
    run, execution = result.get("testRunId"), result.get("testExecutionId")
    _log(f"Vergleich: testRunId={run}, testExecutionId={execution}")
    if not run:
        raise RuntimeError("Lauf-ID fehlt. TestLab prüfen.")
    origin = urlsplit(wm["api"])
    _log(f"{origin.scheme}://{origin.netloc}/projects/{wm['project_id']}/testlab/testruns/{run}")
    _wait(session.test_mgmt, run, execution)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Nur Status lesen: python lib/vergleich.py TESTLAUF-UUID")
    _wait(_connect(config()["webmate"]).test_mgmt, str(UUID(sys.argv[1])), seconds=15)
