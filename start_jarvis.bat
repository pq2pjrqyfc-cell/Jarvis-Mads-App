@echo off
REM Starter Jarvis. Foerste gang installeres alt automatisk (tager et par minutter).
REM Programfilerne (venv) ligger i %LOCALAPPDATA%\Jarvis, saa OneDrive ikke skal synkronisere tusindvis af filer.
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\Jarvis\venv"
where py >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python er ikke installeret.
  echo  Hent det fra https://www.python.org/downloads/ og saet flueben i "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)
if not exist "%VENV%\installed.ok" (
  echo Installerer Jarvis foerste gang. Det tager et par minutter...
  py -m venv "%VENV%" || goto fejl
  call "%VENV%\Scripts\activate.bat"
  python -m pip install --upgrade pip
  pip install -e .[dev] || goto fejl
  echo ok> "%VENV%\installed.ok"
) else (
  call "%VENV%\Scripts\activate.bat"
)
python -m jarvis %*
pause
exit /b 0
:fejl
echo.
echo  Installationen fejlede. Tag et skaermbillede af teksten ovenfor og send det til Claude.
pause
exit /b 1
