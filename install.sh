#!/usr/bin/env bash
# Add Sloreba to this user's app menu. Works from the downloaded Sloreba folder and from the source.
#
#   ./install.sh            install or update
#   ./install.sh --remove   uninstall (saved songs are kept)
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/sloreba"
BIN="$HOME/.local/bin/sloreba"
DESKTOP="$DATA/applications/sloreba.desktop"
ICON="$DATA/icons/hicolor/scalable/apps/sloreba.svg"

refresh() {
  update-desktop-database -q "$DATA/applications" 2>/dev/null || true
  gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true
}

# A running copy (perhaps only in the tray) must not have its files replaced underneath it.
stop_running() {
  [ -x "$BIN" ] || return 0
  local code=0
  "$BIN" --quit || code=$?
  if [ "$code" = 3 ]; then
    echo "Sloreba is still saving a song, or isn't answering. Quit it, then run this again." >&2
    exit 1
  fi
}

if [ "$SRC" = "$APP" ]; then
  echo "This folder ($APP) is where Sloreba gets installed. Move it somewhere else first, such as Downloads." >&2
  exit 1
fi
stop_running

if [ "${1:-}" = "--remove" ]; then
  rm -rf "$APP"
  rm -f "$BIN" "$DESKTOP" "$ICON" "$DATA"/icons/hicolor/*/apps/sloreba.png
  refresh
  echo "Sloreba removed. Songs you saved are kept."
  exit 0
fi

echo "Installing Sloreba to $APP"
mkdir -p "$APP" "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"

if [ -x "$SRC/sloreba" ] && [ -d "$SRC/_internal" ]; then
  # The downloaded, ready-made app. Copied completely before the old one goes.
  if [ "$SRC" != "$APP/app" ]; then
    rm -rf "$APP/app.new"
    cp -a "$SRC" "$APP/app.new"
    rm -rf "$APP/app"
    mv "$APP/app.new" "$APP/app"
  fi
  ENTRY="$SRC/sloreba.desktop"; SVG="$SRC/sloreba.svg"
  printf '#!/bin/sh\nexec "%s" "$@"\n' "$APP/app/sloreba" > "$BIN"
else
  # From source: its own Python environment and its own Rubber Band.
  need() { echo "Missing: $1. On Ubuntu or Debian:  sudo apt install $2" >&2; exit 1; }
  python3 -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
    || need "Python 3.11 or newer with venv" "python3 python3-venv"
  LIBS="$(PATH="$PATH:/usr/sbin:/sbin" ldconfig -p)"
  [[ "$LIBS" == *libportaudio.so.2* ]] || need "PortAudio" libportaudio2
  [[ "$LIBS" == *libxcb-cursor.so.0* ]] || need "xcb-cursor (for the window)" libxcb-cursor0
  rm -rf "$APP/src" "$APP/assets"
  cp -r "$SRC/src" "$SRC/assets" "$SRC/requirements.txt" "$SRC/LICENSE" "$APP/"
  if [ ! -x "$APP/.venv/bin/python" ] || ! cmp -s "$APP/requirements.txt" "$APP/.venv/requirements.installed"; then
    python3 -m venv "$APP/.venv"
    "$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
    cp "$APP/requirements.txt" "$APP/.venv/requirements.installed"
  fi
  if [ ! -f "$SRC/lib/librubberband.so" ] || [ ! -f "$SRC/lib/libbiquads.so" ]; then
    command -v g++ >/dev/null || command -v clang++ >/dev/null || need "a C++ compiler" g++
    "$APP/.venv/bin/python" "$SRC/tools/build_rubberband.py"
  fi
  mkdir -p "$APP/lib" && cp "$SRC"/lib/* "$APP/lib/"
  ENTRY="$SRC/packaging/sloreba.desktop"; SVG="$SRC/assets/sloreba.svg"
  printf '#!/bin/sh\nPYTHONPATH="%s" exec "%s" -m src.main "$@"\n' "$APP" "$APP/.venv/bin/python" > "$BIN"
fi

chmod +x "$BIN"
cp "$SVG" "$ICON"
sed "s|^Exec=.*|Exec=\"$BIN\" %f|" "$ENTRY" > "$DESKTOP"
refresh
echo "Done. Open Sloreba from your app menu."
