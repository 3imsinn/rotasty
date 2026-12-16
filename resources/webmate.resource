*** Settings ***
Library    SeleniumLibrary
Library    ${CURDIR}/../lib/auswahl.py
Library    ${CURDIR}/../lib/verbindung.py
Variables    ${CURDIR}/../lib/startwerte.py

*** Keywords ***
Öffne Seite
    [Arguments]    ${pfad}
    Should Not Be Empty    ${HOST}    In config/environments.ini unter [start] host setzen oder HOST übergeben.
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
    Should Not Be Empty    ${HOST}    In config/environments.ini unter [start] host setzen oder HOST übergeben.
    ${server}=    Zielhost    ${HOST}
    Webmate Vergleich    https://${server}${pfad}    ${PROFIL}    ${VERGLEICH}    ${ZIELHOSTS}
