@echo off
REM Saetter Jarvis til at starte af sig selv i baggrunden, naar du logger ind,
REM og saetter PC'en til aldrig at gaa i dvale paa stroem (skaermen slukker stadig efter 10 min).
cd /d "%~dp0"
schtasks /Create /F /TN "Jarvis" /SC ONLOGON /RL LIMITED /DELAY 0000:30 /TR "wscript.exe \"%~dp0jarvis_baggrund.vbs\"" || goto fejl
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 10
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0 2>nul
powercfg /setactive SCHEME_CURRENT
echo.
echo  Faerdig: Jarvis starter nu selv, naar du logger ind, og PC'en gaar ikke i dvale.
echo  Fjern igen med:  schtasks /Delete /TN "Jarvis" /F
exit /b 0
:fejl
echo Kunne ikke oprette autostart.
exit /b 1
