"""Indgang til PyInstaller (Jarvis.exe). Selve koden ligger i jarvis/desktopapp/app.py."""
import sys

from jarvis.desktopapp.app import main

if __name__ == "__main__":
    sys.exit(main())
