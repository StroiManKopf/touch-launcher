@echo off
rem Touch-Launcher: PC-App installieren (Doppelklick genuegt).
cd /d "%~dp0"
echo.
echo  Touch-Launcher wird installiert ...
echo.

rem Aus einer nicht entpackten ZIP-Datei heraus fehlen die anderen Dateien.
if not exist "%~dp0installieren.ps1" goto nicht_entpackt

py -3.12 --version >nul 2>nul
if errorlevel 1 goto keinpython

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installieren.ps1" -Autostart -Verknuepfungen
if errorlevel 1 (
  echo.
  echo  Da ist etwas schiefgegangen, siehe Meldung oben.
  echo.
  pause
  exit /b 1
)

echo.
echo  Die PC-App ist installiert. Jetzt kann das Programm fuers Display
echo  aufgespielt werden (Display per USB anstecken). Beim ersten Mal ist
echo  das noetig, spaeter nur nach einem Update.
echo.
set FLASH=uebersprungen
choice /c JN /m " Display jetzt aufspielen"
if errorlevel 2 goto starten
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0display_aufspielen.ps1"
if errorlevel 1 (set FLASH=fehler) else (set FLASH=ok)

:starten
echo.
echo  PC-App wird gestartet ...
start "" /d "%USERPROFILE%\Touch-Launcher" pyw.exe -3.12 "%USERPROFILE%\Touch-Launcher\touch_launcher.pyw"
echo.
if "%FLASH%"=="ok" goto meldung_ok
if "%FLASH%"=="fehler" goto meldung_fehler
echo  Das Display wurde nicht aufgespielt. Ist es schon bespielt (zum Beispiel
echo  von einem frueheren Mal), verbindet es sich von selbst, sobald es per USB
echo  angesteckt ist. Sonst: Display anstecken und Display-aufspielen.cmd
echo  doppelklicken. Vorher die PC-App ueber das Tray-Symbol unten rechts
echo  beenden (Beenden).
goto meldung_ende

:meldung_fehler
echo  Das Display wurde nicht aufgespielt, siehe Meldung oben. Spaeter noch
echo  einmal versuchen: Display anstecken und Display-aufspielen.cmd
echo  doppelklicken. Vorher die PC-App ueber das Tray-Symbol unten rechts
echo  beenden (Beenden).
goto meldung_ende

:meldung_ok
echo  Fertig. Das Display verbindet sich von selbst.

:meldung_ende
echo.
pause
exit /b

:keinpython
echo  Auf diesem PC fehlt Python 3.12, das die App braucht.
echo.
choice /c JN /m " Jetzt automatisch installieren (ueber winget)"
if errorlevel 2 goto ende
where winget >nul 2>nul
if errorlevel 1 goto python_von_hand
rem winget meldet Fehler als negative Zahl, die "if errorlevel 1" uebersieht.
winget install -e --id Python.Python.3.12 --scope user
if not "%errorlevel%"=="0" goto python_von_hand
echo.
echo  Python ist installiert. Bitte dieses Fenster schliessen
echo  und Installieren.cmd noch einmal doppelklicken.
goto ende

:python_von_hand
echo.
echo  Python konnte nicht automatisch installiert werden.
echo  Bitte Python 3.12 von https://www.python.org/downloads/ holen und
echo  installieren, dann Installieren.cmd noch einmal doppelklicken.
goto ende

:nicht_entpackt
echo  Bitte die ZIP-Datei zuerst entpacken: Rechtsklick auf die ZIP-Datei,
echo  "Alle extrahieren", dann im entpackten Ordner pc\Installieren.cmd
echo  doppelklicken.
:ende
echo.
pause
