@echo off
rem Touch-Launcher: fertige Display-Datei aufs Display spielen (Doppelklick genuegt).
rem Vorher die PC-App ueber das Tray-Symbol beenden.
cd /d "%~dp0"
echo.
echo  Display-Programm wird aufgespielt ...
echo  Die gespeicherten Kacheln auf dem Display bleiben erhalten.
echo.

py -3.12 --version >nul 2>nul
if errorlevel 1 (
  echo  Auf diesem PC fehlt Python 3.12. Bitte zuerst Installieren.cmd starten.
  goto ende
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0display_aufspielen.ps1"
if errorlevel 1 goto fehler

if not exist "%USERPROFILE%\Touch-Launcher\touch_launcher.pyw" goto keineapp
echo.
echo  PC-App wird gestartet ...
start "" /d "%USERPROFILE%\Touch-Launcher" pyw.exe -3.12 "%USERPROFILE%\Touch-Launcher\touch_launcher.pyw"
echo.
echo  Fertig. Das Display verbindet sich von selbst.
goto ende

:keineapp
echo.
echo  Das Display ist aufgespielt. Die PC-App ist auf diesem PC noch nicht
echo  installiert: bitte Installieren.cmd doppelklicken.
goto ende

:fehler
echo.
echo  Das Display wurde nicht aufgespielt, siehe Meldung oben.
:ende
echo.
pause
