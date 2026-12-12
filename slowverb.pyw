"""Slowverb launcher: what PyInstaller builds into Slowverb.exe (see install.ps1).

The .pyw ending means double-clicking it on Windows opens no console window.
"""

from src.main import main

raise SystemExit(main())
