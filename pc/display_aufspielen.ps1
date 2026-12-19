# Spielt die fertige Display-Datei aufs Display (Aufruf meist ueber Display-aufspielen.cmd).
# Laeuft die PC-App, ist der Anschluss belegt: dann wird nichts geschrieben.
# Die App wird hier nie beendet, das macht der Nutzer ueber das Tray-Symbol.
# Datei mit UTF-8-BOM speichern, sonst zeigt Windows PowerShell 5.1 die Umlaute falsch an.
$ErrorActionPreference = 'Stop'

# Gleiche Pruefung wie in installieren.ps1
$laeuft = Get-CimInstance Win32_Process -Filter "Name='pyw.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*touch_launcher.pyw*' }
if ($laeuft) {
    Write-Host 'Der Touch-Launcher läuft gerade und belegt den Anschluss des Displays.'
    Write-Host 'Bitte erst unten rechts über das Tray-Symbol beenden, dann noch einmal starten.'
    Write-Host 'Es wurde nichts auf das Display geschrieben.'
    exit 1
}

& py -3.12 (Join-Path $PSScriptRoot 'aufspielen.py')
exit $LASTEXITCODE
