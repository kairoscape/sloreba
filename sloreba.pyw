"""Sloreba launcher: what PyInstaller builds into Sloreba.exe (see packaging/).

The .pyw ending means double-clicking it on Windows opens no console window.
"""

from src.main import main

raise SystemExit(main())
