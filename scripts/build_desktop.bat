@echo off
REM Bygger Jarvis som rigtigt skrivebordsprogram (Jarvis.exe + Jarvis-Setup.exe) og installerer det.
REM Dobbeltklik denne fil. Det tager et par minutter foerste gang.
REM Resultat: "Jarvis" i Start-menuen og paa skrivebordet, eget vindue og ikon ved uret.
setlocal
cd /d "%~dp0.."
set "ROOT=%CD%"
set "VENV=%LOCALAPPDATA%\Jarvis\venv"
set "BUILD=%LOCALAPPDATA%\Jarvis\build"
if not exist "%VENV%\Scripts\python.exe" (
  echo.
  echo  Jarvis er ikke installeret endnu. Koer start_jarvis.bat foerst, og proev saa igen.
  pause
  exit /b 1
)
call "%VENV%\Scripts\activate.bat"

echo [1/4] Henter vindue-, bakke- og byggevaerktoej (pywebview, pystray, PyInstaller)...
python -m pip install --quiet --upgrade "pywebview>=5" "pystray>=0.19" "pillow>=10" "pyinstaller>=6" || goto fejl

echo [2/4] Tester Jarvis foer bygning...
python -m pytest -q tests\test_desktopapp.py || goto fejl

echo [3/4] Bygger Jarvis.exe...
python -m PyInstaller --noconfirm --clean --windowed --name Jarvis ^
  --icon "%ROOT%\ui\assets\jarvis.ico" --paths "%ROOT%" ^
  --distpath "%BUILD%\dist" --workpath "%BUILD%\work" --specpath "%BUILD%" ^
  --exclude-module fastapi --exclude-module uvicorn --exclude-module torch --exclude-module numpy ^
  "%ROOT%\scripts\jarvis_desktop_entry.py" || goto fejl
copy /Y "%ROOT%\ui\assets\jarvis.ico" "%BUILD%\dist\Jarvis\jarvis.ico" >nul
> "%BUILD%\dist\Jarvis\jarvis_path.txt" echo %ROOT%

echo [4/4] Laver installationsprogram og installerer...
set "ISCC="
for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe") do if exist %%P set "ISCC=%%~P"
if not defined ISCC (
  where winget >nul 2>nul && winget install -e --id JRSoftware.InnoSetup --scope user --silent --accept-package-agreements --accept-source-agreements >nul 2>nul
  for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe") do if exist %%P set "ISCC=%%~P"
)
if defined ISCC (
  "%ISCC%" /Q "/DSrc=%BUILD%\dist\Jarvis" "/DOut=%ROOT%\dist" "%ROOT%\scripts\installer\jarvis.iss" || goto fejl
  "%ROOT%\dist\Jarvis-Setup.exe" /SILENT /SUPPRESSMSGBOXES /TASKS="desktopicon,autostart" || goto fejl
  echo.
  echo  Faerdig. Installationsprogrammet ligger ogsaa her: %ROOT%\dist\Jarvis-Setup.exe
) else (
  echo  Inno Setup kunne ikke hentes. Installerer direkte i stedet...
  robocopy "%BUILD%\dist\Jarvis" "%LOCALAPPDATA%\Programs\Jarvis" /E /NFL /NDL /NJH /NJS >nul
  powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$s=New-Object -ComObject WScript.Shell; $t=\"$env:LOCALAPPDATA\Programs\Jarvis\Jarvis.exe\";" ^
    "foreach($p in @([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('Desktop'))){$l=$s.CreateShortcut(\"$p\Jarvis.lnk\");$l.TargetPath=$t;$l.IconLocation=$t;$l.Save()};" ^
    "$l=$s.CreateShortcut([Environment]::GetFolderPath('Startup')+'\Jarvis.lnk');$l.TargetPath=$t;$l.Arguments='--hidden';$l.Save()" || goto fejl
  echo.
  echo  Faerdig.
)
echo  Jarvis ligger nu i Start-menuen og paa skrivebordet. Klik paa ikonet for at starte.
echo  Krydset skjuler vinduet; Jarvis koerer videre ved uret (hoejreklik for at afslutte helt).
start "" "%LOCALAPPDATA%\Programs\Jarvis\Jarvis.exe"
pause
exit /b 0
:fejl
echo.
echo  Noget gik galt. Tag et skaermbillede af teksten ovenfor og send det til Claude.
pause
exit /b 1
