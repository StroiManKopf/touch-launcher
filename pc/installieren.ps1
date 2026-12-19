# Installiert die PC-App des Touch-Launchers nach %USERPROFILE%\Touch-Launcher.
# Am einfachsten per Doppelklick auf Installieren.cmd (macht alles in einem Rutsch).
# Aufruf von Hand:  powershell -ExecutionPolicy Bypass -File installieren.ps1 [-Autostart] [-Verknuepfungen] [-Starten]
#   -Autostart       startet die App mit Windows (Verknüpfung im Autostart-Ordner).
#   -Verknuepfungen  legt Verknüpfungen auf dem Desktop und im Startmenü an.
#   -Starten         startet die installierte App gleich danach.
# Datei mit UTF-8-BOM speichern, sonst zeigt Windows PowerShell 5.1 die Umlaute falsch an.
param([switch]$Autostart, [switch]$Verknuepfungen, [switch]$Starten)
$ErrorActionPreference = 'Stop'

$quelle = $PSScriptRoot
$ziel = Join-Path $env:USERPROFILE 'Touch-Launcher'

# Läuft die App schon, sind ihre Dateien gesperrt und pip kann sie nicht ersetzen.
$laeuft = Get-CimInstance Win32_Process -Filter "Name='pyw.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*touch_launcher.pyw*' }
if ($laeuft) {
    throw 'Der Touch-Launcher läuft gerade. Bitte erst unten rechts über das Tray-Symbol beenden, dann noch einmal starten.'
}

New-Item -ItemType Directory -Force -Path $ziel | Out-Null
Copy-Item (Join-Path $quelle 'touch_launcher.pyw') $ziel -Force
Copy-Item (Join-Path $quelle 'touch_launcher.ico') $ziel -Force
# Weitere Programmteile (alle .py im Ordner, ohne den Unterordner tests) und das Hilfsskript fürs Symbol-Holen
Get-ChildItem -Path $quelle -File | Where-Object { $_.Extension -eq '.py' } | Copy-Item -Destination $ziel -Force
Copy-Item (Join-Path $quelle 'symbol_holen.ps1') $ziel -Force
# Ordner für die Kachel-Symbole; vorhandene Bilder bleiben unberührt
New-Item -ItemType Directory -Force -Path (Join-Path $ziel 'icons') | Out-Null
# Eigene Einstellungen nicht überschreiben
if (-not (Test-Path (Join-Path $ziel 'config.json'))) {
    Copy-Item (Join-Path $quelle 'config.json') $ziel
}

# Benötigte Pakete in den Unterordner lib (unabhängig von anderen Python-Installationen)
'Lade benötigte Pakete (beim ersten Mal 1 bis 2 Minuten) ...'
& py -3.12 -m pip install --disable-pip-version-check --quiet --upgrade --target (Join-Path $ziel 'lib') `
    pyserial psutil pycaw comtypes pystray pillow esptool==5.3.1 `
    winrt-runtime winrt-Windows.Media.Control winrt-Windows.Storage.Streams winrt-Windows.Foundation winrt-Windows.Foundation.Collections
if ($LASTEXITCODE -ne 0) { throw 'pip konnte die Pakete nicht installieren.' }

$pyw = (Get-Command pyw.exe -ErrorAction Stop).Source

function Verknuepfung-Anlegen([string]$ordner) {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $ordner 'Touch-Launcher.lnk'))
    $lnk.TargetPath = $pyw
    $lnk.Arguments = "-3.12 `"$ziel\touch_launcher.pyw`""
    $lnk.WorkingDirectory = $ziel
    $lnk.IconLocation = "$ziel\touch_launcher.ico,0"
    $lnk.Description = 'Touch-Launcher (PC-Seite)'
    $lnk.Save()
    "Verknüpfung angelegt: $ordner\Touch-Launcher.lnk"
}

if ($Autostart) { Verknuepfung-Anlegen ([Environment]::GetFolderPath('Startup')) }
if ($Verknuepfungen) {
    Verknuepfung-Anlegen ([Environment]::GetFolderPath('Desktop'))
    Verknuepfung-Anlegen ([Environment]::GetFolderPath('Programs'))
}
"Installiert in $ziel"
if ($Starten) {
    Start-Process -FilePath $pyw -ArgumentList '-3.12', "`"$ziel\touch_launcher.pyw`"" -WorkingDirectory $ziel
    'Gestartet. Das Symbol erscheint unten rechts in der Taskleiste.'
}
