*** Settings ***
Resource    ../../resources/webmate.resource
Suite Setup    Teststufen wählen

*** Test Cases ***
Impressum prüfen
    [Teardown]    Close All Browsers
    ${url}=    Öffne Seite    /impressum
    Wait Until Page Contains    Impressum    15s
    Location Should Be    ${url}
    Capture Page Screenshot

Impressum visuell vergleichen
    [Tags]    visual
    Vergleiche Seite    /impressum
