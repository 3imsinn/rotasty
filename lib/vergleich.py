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
import verbindung

ROBOT_AUTO_KEYWORDS = False


class WebmateTechnicalError(RuntimeError):
    """Webmate-Infrastrukturfehler, kein fachlich fehlgeschlagener Test."""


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


def _read(session, call, deadline, read_limit=20):
    # SDK 0.1.3 exposes the HTTP timeout only on its transport.
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Zeitlimit für Statusabfrage erreicht")
    connect_timeout = min(5, max(0.1, remaining / 3))
    read_timeout = min(read_limit, max(0.1, remaining - connect_timeout))
    http = session._client
    previous = http._timeout
    try:
        http._timeout = (connect_timeout, read_timeout)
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


def _capture(session, url, name, state_seconds=240, session_end_seconds=120):
    lib = BuiltIn().get_library_instance("SeleniumLibrary")
    before = len(lib.get_browser_ids())
    try:
        verbindung.starte_webmate(name)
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
            _log(f"{name}: Fordere visuellen Prüfpunkt an (Zeitlimit {state_seconds}s)")
            deadline = time.monotonic() + state_seconds
            try:
                state = _read(
                    session.browser_session,
                    lambda: session.browser_session.create_state(bid, "impressum"),
                    deadline,
                    read_limit=state_seconds,
                )
            except (TimeoutError, WebmateApiError) as err:
                if "timed out" not in str(err).lower() and "timeout" not in str(err).lower():
                    raise
                raise WebmateTechnicalError(
                    f"Webmate hat den visuellen Prüfpunkt nicht innerhalb von "
                    f"{state_seconds} Sekunden bestätigt ({type(err).__name__}: {err}). "
                    "Das ist ein technischer Webmate-Fehler, kein visueller Unterschied. "
                    "TestLab prüfen; Rotasty startet keinen zweiten Prüfpunkt."
                ) from None
            if not state:
                raise RuntimeError("Keine State-ID")
            _log(f"{name}: Prüfpunkt {state}")
        except WebmateTechnicalError:
            try:
                session.test_mgmt.finish_test_run(run, {"status": "stopped"})
                _log("Aufnahme wegen Webmate-Timeout technisch gestoppt")
            except Exception:
                _log("Aufnahme konnte nicht als technisch gestoppt markiert werden")
            raise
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
    end = time.monotonic() + session_end_seconds
    while time.monotonic() < end:
        client = session.browser_session
        if _read(client, lambda: client.get_browser_session_info(bid), end).end:
            _log(f"{name}: Webmate bestätigt das Sitzungsende")
            return dict(type="ExpeditionSpec", data=dict(type="OfflineExpeditionSpec", expeditionId=str(bid)))
        time.sleep(1)
    raise TimeoutError(
        f"{name}: Sitzung {bid} nach {session_end_seconds} Sekunden noch offen. "
        "Kein Vergleich gestartet."
    )


def _seconds(settings, key, default):
    try:
        value = int(settings.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"{key} muss eine ganze Sekundenzahl sein") from None
    if not 1 <= value <= 900:
        raise ValueError(f"{key} muss zwischen 1 und 900 Sekunden liegen")
    return value


@keyword("Webmate Vergleich")
def webmate_vergleich(url, reference="", targets="", target_hosts=""):
    wm = verbindung.config()["webmate"]
    state_seconds = _seconds(wm, "state_timeout", 240)
    session_end_seconds = _seconds(wm, "session_end_timeout", 120)
    session = _connect(wm)
    existing = BuiltIn().get_variable_value("${WEBMATE_RUN_ID}", "")
    if existing:
        return _wait(session.test_mgmt, str(UUID(existing)))
    if urlsplit(url).path != "/impressum":
        raise ValueError("Diese Fassung prüft ausschließlich /impressum")
    profile = reference or wm["standard"]
    if target_hosts:
        if targets:
            raise ValueError("Für einen Hostvergleich nur PROFIL und ZIELHOSTS angeben. VERGLEICH ist für Browser.")
        hosts = [verbindung.zielhost(urlsplit(url).netloc)] + [verbindung.zielhost(h) for h in target_hosts.split(",")]
        if len(set(hosts)) != len(hosts):
            raise ValueError("Referenz und Zielhosts müssen verschieden sein")
        plan = [(f"https://{host}/impressum", profile) for host in hosts]
        title = f"rotasty /impressum [{profile}] {hosts[0]} → {', '.join(hosts[1:])}"
    else:
        names = [profile] + [n.strip() for n in (targets or wm["vergleich"]).split(",")]
        if not all(names) or len(names) != len(set(names)):
            raise ValueError("Unterschiedliche Profile wählen")
        plan = [(url, name) for name in names]
        title = "simpletest " + url
    shots = []
    for index, (address, name) in enumerate(plan):
        role = "Referenz" if index == 0 else f"Ziel {index}"
        _log(f"{role}: {address} [{name}]")
        shots.append(_capture(session, address, name, state_seconds, session_end_seconds))
    args = dict(referenceExpeditionSpec=shots[0],
                comparisonExpeditionSpecs=dict(type="List[ExpeditionSpec]", data=shots[1:]))
    spec = dict(executionName=title, testTemplateIdOrName=dict(name=wm["template"]),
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
    _wait(_connect(verbindung.config()["webmate"]).test_mgmt, str(UUID(sys.argv[1])), seconds=15)
