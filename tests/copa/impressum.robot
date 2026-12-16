*** Settings ***
Resource    ../../resources/webmate.resource

*** Test Cases ***
Impressum prüfen
    [Teardown]    Close All Browsers
    Öffne Seite    /impressum
    Wait Until Page Contains    Impressum    15s
    Location Should Be    https://${HOST}/impressum
    Capture Page Screenshot

Impressum visuell vergleichen
    [Tags]    visual
    Vergleiche Seite    /impressum
