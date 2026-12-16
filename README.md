# rotasty

Robot Framework prüft die Seite `/impressum` in einem Webmate-Browser.
Der optionale visuelle Test vergleicht nacheinander erstellte Aufnahmen mit dem nativen Webmate-Vergleich.

## Einrichtung unter Windows

Im Projektordner eine vorhandene Python-Umgebung verwenden oder eine eigene einrichten. Für eine neue Umgebung in PowerShell mit Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-webmate.txt
if (!(Test-Path config/zugang.ini)) { Copy-Item config/zugang.ini.example config/zugang.ini }
```

- In `config/zugang.ini` den API-Key und die Projekt-UUID eintragen, bei Bedarf auch die E-Mail-Adresse. Die lokale Datei enthält Klartext und wird von Git ignoriert. Für CI können WEBMATE_API_KEY, WEBMATE_PROJECT_ID und WEBMATE_EMAIL die Werte einzeln überschreiben.
- In `config/webmate.ini` die verfügbaren Browserversionen, Plattformen und die Vergleichsvorlage prüfen. Nur vertrauenswürdige Grid- und API-Adressen verwenden. Die Voreinstellung vergleicht Chrome mit Firefox. Edge ist ein zusätzliches Profil. Pro Browser können mehrere Profile angelegt werden.
- In VS Code denselben Python-Interpreter für RobotCode auswählen. HOST muss beim Start als Robot-Variable gesetzt sein, ohne Protokoll und Pfad. Die Beispieladresse durch einen von Webmate erreichbaren Host ersetzen.

## Funktionstest

```powershell
python -m robot -d results -v HOST:www.example.org tests/copa
```

Der Test prüft den Text „Impressum“ und die genaue HTTPS-Adresse, inklusive Pfad. Eine Weiterleitung auf einen Pfad mit zusätzlichem Schrägstrich führt zum Fehler. Das lokale Bildschirmfoto ist in `results/log.html` verlinkt. Mit `auto_screenshots = true` werden zusätzlich automatische Webmate-Screenshots angefordert. Der visuelle Test wird standardmäßig übersprungen.

## Teststufen vergleichen

`HOST` ist die Referenz. Mit `ZIELHOSTS` vergleicht Webmate jedes Ziel mit dieser Referenz, jeweils auf demselben Browserprofil und mit demselben Prüfpunkt. Die reguläre Browserliste aus der INI bleibt dabei unberücksichtigt. Für einen zweiten Browser den Lauf mit einem anderen PROFIL wiederholen. Die folgenden Beispiele sind PowerShell-Befehle.

```powershell
python -m robot -d results -i visual -v VISUAL:an -v PROFIL:chrome -v HOST:abnahme.example.org -v ZIELHOSTS:int.example.org tests/copa
```

Für wiederkehrende Läufe eine lokale, von Git ignorierte Hostliste anlegen:

```powershell
if (!(Test-Path config/environments.ini)) { Copy-Item config/environments.ini.example config/environments.ini }
```

In `config/environments.ini` die Beispielhosts durch erreichbare Adressen ersetzen, ohne Schema oder Pfad. HTTPS und der Pfad `/impressum` sind vorgegeben. Ein optionaler Port ist möglich.

```ini
[hosts]
abnahme = abnahme.example.org
integration = int.example.org
qa = qa.example.org
```

```powershell
python -m robot -d results -i visual -v VISUAL:an -v PROFIL:chrome -v HOST:@abnahme -v "ZIELHOSTS:@integration,@qa" tests/copa
```

Das @ kennzeichnet einen lokalen Alias. In der Pipeline können direkt die Hostnamen übergeben werden. Alle Hosts müssen von Webmate aus erreichbar sein. Hostnamen erscheinen in Robot-Berichten und in Webmate. Eine Weiterleitung auf eine andere Teststufe verletzt die URL-Prüfung. Ein fehlgeschlagener Abruf stoppt den Vergleich.

`VERGLEICH` wählt Zielbrowser für den Browservergleich. `ZIELHOSTS` wählt Zielumgebungen. Beide Parameter gleichzeitig führen zu einer Fehlermeldung. Ohne `-i visual` läuft zusätzlich der separate Funktionstest auf der Referenz.

## Browser vergleichen

```powershell
python -m robot -d results -v HOST:www.example.org -v VISUAL:an -v PROFIL:chrome -v VERGLEICH:firefox,edge -i visual tests/copa
```

Ohne PROFIL und VERGLEICH gelten standard und vergleich aus der INI. Ohne `-i visual` läuft zusätzlich der Funktionstest. Die Aufnahmen brauchen einen Live-Zugang. „Offline“ bezieht sich auf den Vergleich abgeschlossener Sitzungen.

1. Pro Browserprofil eine Sitzung öffnen, Seite prüfen, den Zustand „impressum“ aufzeichnen und den Aufnahmelauf abschließen.
2. Browser schließen und pro Sitzung bis zu 60 Sekunden auf die Bestätigung von Webmate warten.
3. Einen gemeinsamen Vergleich starten. Die Konsole zeigt den TestLab-Link, die Lauf-ID und den Status an.

## Vorhandenen Lauf prüfen

Bei einem Abbruch zuerst die TestLab-Ansicht prüfen. Aus der Adresse die UUID hinter `/testruns/` übernehmen und LAUF-ID ersetzen:

```powershell
python lib/vergleich.py LAUF-ID
```

Dieser Befehl liest nur den Status und wartet etwa 15 Sekunden. Im Robot-Test kann mit `-i visual -v VISUAL:an -v WEBMATE_RUN_ID:LAUF-ID` und dem Host ein vorhandener Vergleich bis zu 180 Sekunden beobachtet werden. Drei 404-Antworten beenden die Abfrage. Eine laufende Webmate-Ausführung kann nach einem lokalen Abbruch weiterlaufen. Die Zeitlimits gelten je Phase. Verbindungsaufbau und Seitenaufrufe benötigen zusätzliche Zeit.

## Prüfung ohne Firmenzugang

```powershell
python -m robot --dryrun -d results -v HOST:example.org tests/copa
python -m unittest discover -s checks
```

Die automatisierten Tests simulieren WebDriver und die Webmate-API. Der visuelle Ablauf ist auf das Impressum zugeschnitten und muss im eigenen Webmate-Projekt live verifiziert werden. Die HTTP-Zeitbegrenzung nutzt ein internes Feld des Python-SDK 0.1.3. Bei einem SDK-Upgrade die Tests wiederholen.
