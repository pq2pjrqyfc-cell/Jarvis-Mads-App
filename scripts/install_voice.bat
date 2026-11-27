@echo off
REM Installerer Jarvis' lokale stemmeserver (gratis): Roest (dansk Chatterbox), Whisper og stemme-ID.
REM Kraever et NVIDIA-grafikkort. Fylder ca. 6 GB (PyTorch + modeller). Tager 10-20 minutter.
setlocal
set VENV=%LOCALAPPDATA%\Jarvis\voice-venv
where py >nul 2>nul && (set PY=py -3.12) || (set PY=python)
if not exist "%VENV%\Scripts\python.exe" %PY% -m venv "%VENV%"
set VP="%VENV%\Scripts\python.exe"
%VP% -m pip install --upgrade pip
%VP% -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
%VP% -m pip install chatterbox-tts huggingface_hub faster-whisper "av<15" --only-binary av webrtcvad-wheels librosa scipy
%VP% -m pip install resemblyzer --no-deps
%VP% -c "import torch;print('GPU:', torch.cuda.is_available())"
echo.
echo Faerdig. Genstart Jarvis, saa starter stemmeserveren automatisk.
endlocal
