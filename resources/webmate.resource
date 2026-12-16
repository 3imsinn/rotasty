*** Settings ***
Library    SeleniumLibrary
Library    ${CURDIR}/../lib/verbindung.py

*** Variables ***
${PROFIL}       ${EMPTY}
${VERGLEICH}    ${EMPTY}
${VISUAL}       aus
${ZIELHOSTS}    ${EMPTY}

*** Keywords ***
Öffne Seite
    [Arguments]    ${pfad}
    Variable Should Exist    \${HOST}    Bitte -v HOST:www.example.org angeben.
    ${server}=    Zielhost    ${HOST}
    Starte Webmate    ${PROFIL}
    ${url}=    Set Variable    https://${server}${pfad}
    Go To    ${url}
    RETURN    ${url}

Vergleiche Seite
    [Arguments]    ${pfad}
    Skip If    $VISUAL == 'aus'    Bildvergleich deaktiviert
    Should Be Equal    ${VISUAL}    an
    Import Library    ${CURDIR}/../lib/vergleich.py
    ${server}=    Zielhost    ${HOST}
    Webmate Vergleich    https://${server}${pfad}    ${PROFIL}    ${VERGLEICH}    ${ZIELHOSTS}
