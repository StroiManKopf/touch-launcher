# Legt für die bereits installierte PC-App Verknüpfungen auf dem Desktop und im Startmenü an,
# ohne die App neu zu installieren (die laufende App bleibt unberührt).
$ErrorActionPreference = 'Stop'
$ziel = Join-Path $env:USERPROFILE 'Touch-Launcher'
Copy-Item (Join-Path $PSScriptRoot '..\pc\touch_launcher.ico') $ziel -Force
$pyw = (Get-Command pyw.exe -ErrorAction Stop).Source
foreach ($ordner in [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $ordner 'Touch-Launcher.lnk'))
    $lnk.TargetPath = $pyw
    $lnk.Arguments = "-3.12 `"$ziel\touch_launcher.pyw`""
    $lnk.WorkingDirectory = $ziel
    $lnk.IconLocation = "$ziel\touch_launcher.ico,0"
    $lnk.Description = 'Touch-Launcher (PC-Seite)'
    $lnk.Save()
    "Angelegt: $ordner\Touch-Launcher.lnk"
}
