@echo off
cd /d "%~dp0"
if not exist .venv (
  py -m venv .venv
  call .venv\Scripts\activate
  pip install -e .[dev]
) else (
  call .venv\Scripts\activate
)
python -m jarvis
