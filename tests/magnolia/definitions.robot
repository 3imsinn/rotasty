*** Settings ***
Documentation    MAGNOLIA_URL = vollständiger HTTPS-Link zu Definitions > Problems ohne Filter.
...              MAGNOLIA_USER und MAGNOLIA_PASSWORD als Umgebungsvariablen setzen.
Library          ../../lib/Magnolia.py
Test Teardown    Magnolia schließen

*** Test Cases ***
Definitions enthalten weder SEVERE noch MAJOR
    [Tags]    magnolia    definitions
    Bei Magnolia anmelden
    Definitions und Probleme öffnen
    Alle Probleme exportieren und Schweregrade prüfen
