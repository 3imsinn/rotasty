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
- In VS Code denselben Python-Interpreter für RobotCode auswählen. Den Host ohne Protokoll und Pfad angeben. Die Teststufen müssen für Webmate erreichbar sein.

## VS Code und RobotCode

Kopiere einmal `config/environments.ini.example` nach `config/environments.ini` und ersetze die Beispieladressen durch Eure Hosts. Wenn die Datei bereits existiert, ergänze dort unter `[hosts]` die Namen `abnahme`, `staging` und `prod`. Die Datei bleibt lokal.

```ini
[hosts]
abnahme = abnahme.example.org
staging = staging.example.org
prod = www.example.org
integration = int.example.org
qa = qa.example.org

[start]
host = @abnahme
zielhosts = @integration
profil = chrome
visual = an
vergleich =
```

1. Öffne den Ordner mit `robot.toml` in VS Code. Rechtsklick im Testexplorer auf **Impressum** oder einen seiner Tests → **Execute Using Profile…** → **Run auswahl**.
2. Wähle Teststufe und Browser. Für einen Bildvergleich markiere weitere Teststufen oder wähle einen zweiten Browser. Beispiel für einen Stufenvergleich mit Chrome ausgehend von Prod → Abnahme und Staging. Ohne Vergleichsziel wird der visuelle Test übersprungen.
3. **Impressum prüfen** öffnet nur die Referenz. **Impressum visuell vergleichen** führt nur den Bildvergleich aus. Die gesamte Suite führt beide Tests mit derselben Auswahl aus. Abbrechen überspringt die Suite vor dem Browserstart.
4. Über den Pfeil neben **Run Tests** → **Select Default Profile** kannst Du **Run auswahl** als Standard setzen. Für Debug separat einstellen. Der Dialog verwendet das Tkinter-Modul von Python und erscheint einmal pro aktivierter Suite. Weitere Suites binden dafür `webmate.resource` ein und setzen `Suite Setup    Teststufen wählen`.

Die Direktprofile **abnahme**, **staging** und **prod** starten ohne Dialog auf genau einer Stufe und verwenden die Browser aus `config/webmate.ini` (standard und beim visuellen Test vergleich). Das Profil **auswahl** liest auch zusätzliche Hostnamen automatisch ein. Die Auswahl gilt nur für den Lauf.

Ohne ausgewähltes Profil gelten die optionalen Werte in `[start]`. Die Pipeline mit `python -m robot` bleibt ohne Dialog. Für zwei Ziele verwende `zielhosts = @integration,@qa`. Für den Browservergleich lasse `zielhosts =` leer und setze `vergleich = firefox,edge`. Mit `visual = aus` wird der visuelle Test übersprungen.

Ausdrücklich gesetzte Robot-Variablen haben einzeln Vorrang vor den INI-Werten. Entferne frühere feste Werte für HOST, PROFIL, VISUAL, ZIELHOSTS und VERGLEICH aus Deinen lokalen Robot-Dateien und Startoptionen, wenn die INI gelten soll. Bei einem Wechsel der Vergleichsart über die Kommandozeile den jeweils anderen Wert mit `-v ZIELHOSTS:` bzw. `-v VERGLEICH:` leeren.

## Funktionstest

```powershell
python -m robot -d results -v HOST:www.example.org tests/copa
```

Der Test prüft den Text „Impressum“ und die genaue HTTPS-Adresse, inklusive Pfad. Eine Weiterleitung auf einen Pfad mit zusätzlichem Schrägstrich führt zum Fehler. Das lokale Bildschirmfoto ist in `results/log.html` verlinkt. Mit `auto_screenshots = true` werden zusätzlich automatische Webmate-Screenshots angefordert. Für einen reinen Funktionstest auch bei aktivem Vergleich in der INI zusätzlich `-e visual` vor dem Testpfad angeben.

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
