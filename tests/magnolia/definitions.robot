*** Settings ***
Documentation    config/zugang.ini [magnolia] mit username, password und optional url.
...              Alternativ Stufen in config/environments.ini [magnolia] über STUFE, HOST oder [start] host.
...              MAGNOLIA_URL, MAGNOLIA_USER und MAGNOLIA_PASSWORD haben Vorrang.
Library          SeleniumLibrary
Library          ${CURDIR}/../../lib/verbindung.py
Library          ${CURDIR}/../../lib/Magnolia.py
Test Teardown    Magnolia schließen

*** Test Cases ***
Definitions enthalten weder SEVERE noch MAJOR
    [Tags]    magnolia    definitions
    Bei Magnolia anmelden
    Definitions und Probleme öffnen
    Alle Probleme exportieren und Schweregrade prüfen
