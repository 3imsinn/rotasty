import os
import re
from configparser import ConfigParser, Error
from pathlib import Path
from robot.api import logger
from robot.libraries.BuiltIn import BuiltIn
from selenium import webdriver

ROOT = Path(__file__).resolve().parent.parent / "config"
ROBOT_AUTO_KEYWORDS = False
from robot.api.deco import keyword


def config():
    cfg = ConfigParser(interpolation=None)
    with (ROOT / 'webmate.ini').open(encoding='utf-8-sig') as file:
        cfg.read_file(file)
    login = ConfigParser(interpolation=None)
    try:
        login.read(ROOT / 'zugang.ini', encoding='utf-8-sig')
    except Error:
        raise ValueError('Syntax in zugang.ini prüfen') from None
    local = dict(login['webmate']) if 'webmate' in login else {}
    for key in ('api_key', 'project_id', 'email'):
        value = os.getenv('WEBMATE_' + key.upper()) or local.get(key, '')
        if not value and key != 'email':
            raise ValueError(f'{key} in zugang.ini fehlt')
        cfg['webmate'][key] = value
    for key in ('grid', 'api'):
        if not cfg['webmate'][key].startswith('https://'):
            raise ValueError(f'Für {key} ist HTTPS erforderlich')
    return cfg


def profil(cfg, name):
    name = name or cfg['webmate']['standard']
    if name not in cfg or name in ('webmate', 'DEFAULT'):
        raise ValueError(f'Unbekanntes Profil: {name}')
    p = cfg[name]
    p['browser'] = p['browser'].strip().upper()
    p['plattform'] = p['plattform'].strip().upper()
    if not re.fullmatch(r'[0-9]+(?:[.][0-9]+)*', p['version']):
        raise ValueError(f'Feste Versionsnummer für {name} erforderlich')
    if p['browser'] not in ('CHROME', 'FIREFOX', 'EDGE'):
        raise ValueError(f'Browser in {name} prüfen')
    logger.info(f"{name}: {p['browser']} {p['version']} / {p['plattform']}", also_console=True)
    return p


@keyword('Starte Webmate')
def starte_webmate(name=''):
    start_session(name)


def start_session(name, *, downloads=False, auto_screenshots=None):
    cfg = config()
    wm, p = cfg['webmate'], profil(cfg, name)
    options = {'CHROME': webdriver.ChromeOptions, 'FIREFOX': webdriver.FirefoxOptions,
               'EDGE': webdriver.EdgeOptions}[p['browser']]()
    options.set_capability('browserVersion', p['version'])
    options.set_capability('platformName', p['plattform'])
    options.set_capability('wm:project', wm['project_id'])
    if auto_screenshots is None:
        auto_screenshots = wm.getboolean('auto_screenshots', fallback=True)
    options.set_capability('wm:autoScreenshots', auto_screenshots)
    if downloads:
        options.enable_downloads = True
    options.set_capability('wm:apikey', wm['api_key'])
    if wm['email']:
        options.set_capability('wm:email', wm['email'])
    lib = BuiltIn().get_library_instance('SeleniumLibrary')
    try:
        driver = webdriver.Remote(command_executor=wm['grid'], options=options)
    except Exception as exc:
        detail = str(exc)
        for secret in (wm.get('api_key', ''), wm.get('email', '')):
            if secret:
                detail = detail.replace(secret, '***')
        detail = ' '.join(detail.split())[:1000] or 'keine Detailmeldung'
        raise RuntimeError(
            f'Webmate-Start fehlgeschlagen ({type(exc).__name__}) für '
            f"{p['browser']} {p['version']} / {p['plattform']}: {detail}"
        ) from None
    try:
        lib.register_driver(driver, 'simpletest')
    except Exception:
        driver.quit()
        raise
    actual = driver.capabilities.get('browserVersion')
    if actual and actual != p['version'] and not actual.startswith(p['version'] + '.'):
        raise AssertionError(f"Webmate lieferte {actual} statt {p['version']}")


@keyword("Zielhost")
def zielhost(value):
    """Resolve an explicit @alias or a bare DNS host with optional port."""
    from urllib.parse import urlsplit

    host = value.strip().lower()
    if host.startswith("@"):
        hosts = ConfigParser(interpolation=None)
        hosts.read(ROOT / "environments.ini", encoding="utf-8-sig")
        if not hosts.has_option("hosts", host[1:]):
            raise ValueError(f"Unbekannte Teststufe {host} in config/environments.ini")
        host = hosts["hosts"][host[1:]].strip().lower()
    if not re.fullmatch(r"[a-z0-9.-]+(:[0-9]+)?", host):
        raise ValueError("Host ohne Schema, Pfad oder Zugangsdaten angeben")
    parts = urlsplit("https://" + host)
    if not parts.hostname or any(
        not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in parts.hostname.split(".")
    ) or parts.port == 0:
        raise ValueError("Ungültiger Hostname oder Port")
    return parts.hostname if parts.port in (None, 443) else f"{parts.hostname}:{parts.port}"
