"""Interactive RobotCode profile. No GUI during discovery or unattended runs."""
from configparser import ConfigParser
from pathlib import Path

from robot.api.deco import keyword
from robot.libraries.BuiltIn import BuiltIn

ROBOT_AUTO_KEYWORDS = False
ROOT = Path(__file__).resolve().parents[1] / "config"


@keyword("Teststufen wählen")
def select_stages():
    robot = BuiltIn()
    if robot.get_variable_value("${AUSWAHL}", "aus") != "an" or robot.get_variable_value("${WEBMATE_RUN_ID}"):
        return
    env = ConfigParser(interpolation=None)
    env.read(ROOT / "environments.ini", encoding="utf-8-sig")
    hosts = ["@" + key for key in env["hosts"]] if "hosts" in env else []
    wm = ConfigParser(interpolation=None)
    wm.read(ROOT / "webmate.ini", encoding="utf-8-sig")
    browsers = [key for key in wm.sections() if "browser" in wm[key]]
    if not hosts or not browsers:
        raise ValueError("Bitte [hosts] in config/environments.ini und Browserprofile in config/webmate.ini anlegen.")
    choice = _choose(hosts, browsers, robot.get_variable_value("${HOST}"),
                     robot.get_variable_value("${PROFIL}") or wm["webmate"]["standard"])
    if not choice:
        robot.skip("Auswahl abgebrochen")
    host, browser, targets, comparison = choice
    for name, value in dict(HOST=host, PROFIL=browser, ZIELHOSTS=",".join(targets),
                            VERGLEICH=comparison, VISUAL="an" if targets or comparison else "aus").items():
        robot.set_suite_variable("$" + name, value)


def _choose(hosts, browsers, host, browser):
    import tkinter as tk
    from tkinter import ttk

    win = tk.Tk()
    win.title("rotasty · Testlauf")
    win.attributes("-topmost", True)
    panel = ttk.Frame(win, padding=18)
    panel.pack()
    result = None

    def dropdown(title, options, initial):
        ttk.Label(panel, text=title).pack(anchor="w")
        box = ttk.Combobox(panel, values=options, state="readonly", width=34)
        box.set(initial if initial in options else options[0])
        box.pack(fill="x", pady=(3, 10))
        return box

    source = dropdown("Teststufe / Referenz", hosts, host)
    profile = dropdown("Browser", browsers, browser)
    ttk.Label(panel, text="Visueller Vergleich mit").pack(anchor="w")
    checks = {}
    for alias in hosts:
        flag = tk.BooleanVar()
        button = ttk.Checkbutton(panel, text=alias, variable=flag)
        button.pack(anchor="w")
        checks[alias] = (flag, button)
    other = dropdown("Oder anderer Browser auf der Referenz", ["–", *browsers], "–")

    def refresh(*_):
        for alias, (flag, button) in checks.items():
            if alias == source.get():
                flag.set(False)
            button.configure(state="disabled" if alias == source.get() else "normal")
        other.configure(values=["–", *[b for b in browsers if b != profile.get()]])
        if other.get() == profile.get() or any(v.get() for v, _ in checks.values()):
            other.set("–")
        other.configure(state="disabled" if any(v.get() for v, _ in checks.values()) else "readonly")

    def start():
        nonlocal result
        targets = [a for a, (v, _) in checks.items() if v.get()]
        result = source.get(), profile.get(), targets, "" if other.get() == "–" else other.get()
        win.destroy()

    for _, button in checks.values():
        button.configure(command=refresh)
    for box in (source, profile):
        box.bind("<<ComboboxSelected>>", refresh)
    refresh()
    ttk.Label(panel, text="Ohne Ziel entfällt der Bildvergleich.").pack(pady=(0, 12))
    ttk.Button(panel, text="Abbrechen", command=win.destroy).pack(side="left")
    ttk.Button(panel, text="Starten", command=start).pack(side="right")
    win.bind("<Escape>", lambda _: win.destroy())
    win.mainloop()
    return result
