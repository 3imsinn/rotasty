*** Settings ***
Library    SeleniumLibrary
Library    ${CURDIR}/../lib/verbindung.py

*** Variables ***
${PROFIL}       ${EMPTY}
${VERGLEICH}    ${EMPTY}
${VISUAL}       aus

*** Keywords ***
Öffne Seite
    [Arguments]    ${pfad}
    Variable Should Exist    \${HOST}    Bitte -v HOST:www.example.org angeben.
    Starte Webmate    ${PROFIL}
    Go To    https://${HOST}${pfad}

Vergleiche Seite
    [Arguments]    ${pfad}
    Skip If    $VISUAL == 'aus'    Bildvergleich deaktiviert
    Should Be Equal    ${VISUAL}    an
    Import Library    ${CURDIR}/../lib/vergleich.py
    Webmate Vergleich    https://${HOST}${pfad}    ${PROFIL}    ${VERGLEICH}
