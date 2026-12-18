import csv
import io
import os
from configparser import ConfigParser, Error
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from robot.api import SkipExecution, logger
from robot.api.deco import keyword, library
from robot.libraries.BuiltIn import BuiltIn
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


CONFIG = Path(__file__).resolve().parents[1] / "config"


def _section(root, filename, section):
    parser = ConfigParser(interpolation=None)
    try:
        parser.read(root / filename, encoding="utf-8-sig")
    except (Error, UnicodeError):
        raise ValueError(f"Syntax oder Kodierung von {filename} prüfen") from None
    return dict(parser[section]) if section in parser else {}


def _settings(root, stage="", host=""):
    login = _section(root, "zugang.ini", "magnolia")
    urls = _section(root, "environments.ini", "magnolia")
    url = os.getenv("MAGNOLIA_URL", "").strip()
    if not url and not stage:
        url = login.get("url") or login.get("magnolia_url", "")
    if not url and (urls or stage):
        start = _section(root, "environments.ini", "start")
        key = (stage or host or start.get("host", "")).strip().lstrip("@").lower()
        if not key and len(urls) == 1:
            key = next(iter(urls))
        url = urls.get(key, "")
        if not url:
            raise ValueError("Magnolia-Stufe in environments.ini [magnolia] prüfen oder -v STUFE:abnahme angeben")
    if not url:
        if any(login.values()):
            raise ValueError("In zugang.ini [magnolia] url oder in environments.ini [magnolia] die Teststufe ergänzen")
        raise SkipExecution("Keine Magnolia-Konfiguration vorhanden")
    target = urlsplit(url)
    if target.scheme != "https" or not target.hostname or target.username is not None:
        raise ValueError("Magnolia benötigt eine HTTPS-Adresse ohne Zugangsdaten")
    if not target.fragment and target.path.rstrip("/").endswith("/.magnolia/admincentral"):
        url += "#app:definitions-app:problems"
    user = os.getenv("MAGNOLIA_USER") or login.get("username") or login.get("user") or login.get("magnolia_user")
    password = os.getenv("MAGNOLIA_PASSWORD") or login.get("password") or login.get("magnolia_password")
    if not user or not password:
        raise ValueError("In config/zugang.ini unter [magnolia] username und password setzen")
    return url, user, password


def check_export(text):
    """Accept only a structured, unambiguous severity column."""
    text = text.lstrip("\ufeff")
    for delimiter in (";", ",", "\t"):
        reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
        header = [s.strip().lower() for s in next(reader, [])]
        indices = [i for i, h in enumerate(header) if h in
                   ("severity", "problem severity", "schweregrad", "schwere", "problem severity level")]
        if len(indices) == 1:
            break
    else:
        raise ValueError("Kein lesbarer Problems-Export mit Schweregradspalte. Exportformat prüfen.")
    counts = dict.fromkeys(("SEVERE", "MAJOR", "MINOR", "DEPRECATED"), 0)
    for row in reader:
        if not row:
            continue
        if len(row) != len(header):
            raise ValueError(f"Unvollständige Exportzeile {reader.line_num}")
        severity = row[indices[0]].strip().upper()
        if severity not in counts:
            raise ValueError(f"Unbekannter Schweregrad in Exportzeile {reader.line_num}")
        counts[severity] += 1
    logger.info(f"Geprüfte Probleme: {sum(counts.values())}", also_console=True)
    if counts["SEVERE"] or counts["MAJOR"]:
        raise AssertionError(f"Definitions: {counts['SEVERE']} SEVERE, {counts['MAJOR']} MAJOR")


@library(scope="TEST")
class Magnolia:
    driver = None
    library = None

    @keyword("Bei Magnolia anmelden")
    def login(self):
        robot = BuiltIn()
        self.url, user, password = _settings(CONFIG, robot.get_variable_value("${STUFE}", ""),
                                              robot.get_variable_value("${HOST}", ""))
        target = urlsplit(self.url)
        self.library = robot.get_library_instance("SeleniumLibrary")
        connection = robot.get_library_instance("verbindung")
        before = len(self.library.get_browser_ids())
        try:
            connection.start_session(robot.get_variable_value("${PROFIL}", ""),
                                     downloads=True, auto_screenshots=False)
        finally:
            if len(self.library.get_browser_ids()) > before:
                self.driver = self.library.driver
        self.wait = WebDriverWait(self.driver, 30)
        self.driver.get(self.url)
        username = self.wait.until(EC.visibility_of_element_located((By.NAME, "mgnlUserId")),
                                   "Magnolia-Login fehlt. URL oder SSO prüfen.")
        field = self.driver.find_element(By.NAME, "mgnlUserPSWD")
        if urlsplit(self.driver.current_url)[:2] != target[:2]:
            raise ValueError("Login auf fremdem Host abgebrochen")
        username.send_keys(user)
        try:
            field.send_keys(password, Keys.ENTER)
        except WebDriverException:
            raise RuntimeError("Passworteingabe in Webmate fehlgeschlagen") from None
        self.wait.until(EC.invisibility_of_element_located((By.NAME, "mgnlUserPSWD")),
                        "Magnolia-Anmeldung nicht bestätigt")

    @keyword("Definitions und Probleme öffnen")
    def open_definitions(self):
        self.driver.get(self.url)
        action = (By.XPATH, "//*[normalize-space(.)='Export filtered problems' or "
                  "normalize-space(.)='Gefilterte Probleme exportieren']")
        self.action = self.wait.until(EC.element_to_be_clickable(action),
                                      "Problems-Export fehlt. Link, Berechtigungen und Sprache prüfen.")

    @keyword("Alle Probleme exportieren und Schweregrade prüfen")
    def export(self):
        if not self.driver.capabilities.get("se:downloadsEnabled"):
            raise RuntimeError("Webmate bestätigt se:downloadsEnabled nicht. Problems-Export ungeprüft.")
        initial = set(self.driver.get_downloadable_files())

        def completed(driver):
            names = set(driver.get_downloadable_files()) - initial
            if len(names) == 1:
                name = names.pop()
                if not name.endswith((".crdownload", ".tmp", ".part")):
                    if Path(name).name != name or name in ("", ".", "..") or "\\" in name:
                        raise ValueError("Ungültiger Downloadname")
                    return name

        self.action.click()
        name = self.wait.until(completed, "Kein vollständiger Problems-Download in Webmate erhalten")
        with TemporaryDirectory() as folder:
            self.driver.download_file(name, folder)
            check_export((Path(folder) / name).read_text(encoding="utf-8-sig"))

    @keyword("Magnolia schließen")
    def close(self):
        if self.driver is not None:
            self.library.close_browser()
            self.driver = None
