@echo off
chcp 65001 >nul
cd /d "%~dp0"
title CleanVC installieren
echo ==================================================
echo   CleanVC - Installation
echo   (dauert ein paar Minuten, Fenster offen lassen)
echo ==================================================
echo.

REM ---------- 1) Python 3.14 ----------
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
if exist "%PY%" goto havepy
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if exist "%PY%" goto havepy
echo [1/4] Installiere Python 3.14 ...
where py >nul 2>nul && (py install 3.14 < nul)
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe"
if exist "%PY%" goto havepy
winget install -e --id Python.Python.3.14 --scope user --silent --accept-package-agreements --accept-source-agreements
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if exist "%PY%" goto havepy
echo.
echo FEHLER: Python 3.14 konnte nicht installiert werden.
echo Bitte von python.org Python 3.14 installieren und dann nochmal starten.
pause
exit /b 1
:havepy
echo [1/4] Python OK

REM ---------- 2) Pakete ----------
echo [2/4] Installiere Pakete (kann 2-5 Minuten dauern) ...
"%PY%" -m pip install --upgrade pip -q --disable-pip-version-check
"%PY%" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo FEHLER bei der Paket-Installation. Internet pruefen und nochmal starten.
  pause
  exit /b 1
)
echo [2/4] Pakete OK

REM ---------- 3) VB-Audio Virtual Cable ----------
powershell -NoProfile -Command "if (Get-CimInstance Win32_SoundDevice | Where-Object { $_.Name -like '*VB-Audio*' }) { exit 0 } else { exit 1 }"
if %errorlevel%==0 (
  echo [3/4] VB-Cable ist schon installiert
  set "REBOOT="
  goto shortcut
)
echo [3/4] Lade VB-Audio Virtual Cable von vb-audio.com ...
set "VBDIR=%TEMP%\vbcable"
powershell -NoProfile -Command "$ProgressPreference='SilentlyContinue'; New-Item -ItemType Directory -Force '%VBDIR%' | Out-Null; Invoke-WebRequest 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack45.zip' -OutFile '%VBDIR%\vbcable.zip'; Expand-Archive -Force '%VBDIR%\vbcable.zip' '%VBDIR%'"
if not exist "%VBDIR%\VBCABLE_Setup_x64.exe" (
  echo FEHLER: VB-Cable konnte nicht geladen werden. Bitte selbst von vb-audio.com/Cable installieren.
  goto shortcut
)
echo.
echo  ^>^>^> Gleich kommt eine Windows-Abfrage. Bitte auf JA klicken! ^<^<^<
echo  Falls ein VB-Cable-Fenster aufgeht: auf "Install Driver" klicken.
powershell -NoProfile -Command "Start-Process '%VBDIR%\VBCABLE_Setup_x64.exe' -ArgumentList '-i','-h' -Verb RunAs -Wait"
set "REBOOT=1"

:shortcut
REM ---------- 4) Verknuepfung ----------
echo [4/4] Erstelle Desktop-Verknuepfung ...
> python_pfad.txt echo %PY%
set "PW=%PY:python.exe=pythonw.exe%"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell); foreach($p in @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))){ $l=$s.CreateShortcut((Join-Path $p 'CleanVC.lnk')); $l.TargetPath='%PW%'; $l.Arguments='\"%~dp0cleanvc.py\"'; $l.WorkingDirectory='%~dp0'; $l.IconLocation='%~dp0CleanVC.ico'; $l.Save() }"
echo.
echo ==================================================
echo   FERTIG!  CleanVC ist jetzt auf dem Desktop.
if defined REBOOT echo   WICHTIG: Bitte jetzt den PC NEU STARTEN (wegen VB-Cable).
echo ==================================================
echo.
echo Danach: In Roblox/Discord als Mikrofon "CABLE Output" waehlen.
pause
