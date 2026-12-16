"""Local Robot defaults for individual tests, suites and debug runs."""
from configparser import ConfigParser
from pathlib import Path


def get_variables():
    cfg = ConfigParser(interpolation=None)
    cfg.read(Path(__file__).resolve().parents[1] / "config/environments.ini", encoding="utf-8-sig")
    start = cfg["start"] if cfg.has_section("start") else {}
    return {
        "HOST": start.get("host", ""),
        "ZIELHOSTS": start.get("zielhosts", ""),
        "PROFIL": start.get("profil", ""),
        "VERGLEICH": start.get("vergleich", ""),
        "VISUAL": start.get("visual", "aus").lower(),
    }
