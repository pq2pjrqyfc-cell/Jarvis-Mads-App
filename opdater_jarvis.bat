@echo off
REM Geninstallerer Jarvis' afhaengigheder efter en opdatering af filerne.
del "%LOCALAPPDATA%\Jarvis\venv\installed.ok" 2>nul
cd /d "%~dp0"
call start_jarvis.bat --check
