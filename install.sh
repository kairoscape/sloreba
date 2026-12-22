#!/usr/bin/env bash
# Install Sloreba for this user: copies the app to ~/.local/share/sloreba, sets up its own
# Python environment, and adds it (with its icon) to the app menu.
#
#   ./install.sh            install or update
#   ./install.sh --remove   uninstall
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/sloreba"
BIN="$HOME/.local/bin/sloreba"
DESKTOP="$DATA/applications/sloreba.desktop"
ICON_DIR="$DATA/icons/hicolor"

refresh() {
  update-desktop-database -q "$DATA/applications" 2>/dev/null || true
  gtk-update-icon-cache -q -t "$ICON_DIR" 2>/dev/null || true
}

if [ "${1:-}" = "--remove" ]; then
  rm -rf "$APP" "$BIN" "$DESKTOP" "$ICON_DIR"/*/apps/sloreba.{svg,png}
  refresh
  echo "Sloreba removed. (Songs you saved in ~/Music/Sloreba are kept.)"
  exit 0
fi

echo "Installing Sloreba to $APP"
mkdir -p "$APP" "$(dirname "$BIN")" "$DATA/applications"
rm -rf "$APP/src" "$APP/assets"
cp -r "$SRC/src" "$SRC/assets" "$SRC/requirements.txt" "$APP/"
find "$APP/src" -name __pycache__ -prune -exec rm -rf {} +

# Python environment — only rebuilt when requirements change.
if [ ! -x "$APP/.venv/bin/python" ] || ! cmp -s "$APP/requirements.txt" "$APP/.venv/requirements.installed"; then
  python3 -m venv "$APP/.venv"
  "$APP/.venv/bin/pip" install -q --upgrade pip
  "$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
  cp "$APP/requirements.txt" "$APP/.venv/requirements.installed"
fi

cat > "$BIN" <<LAUNCH
#!/usr/bin/env bash
PYTHONPATH="$APP" exec "$APP/.venv/bin/python" -m src.main "\$@"
LAUNCH
chmod +x "$BIN"

# Icon: scalable SVG plus PNGs for docks/switchers that want bitmaps.
mkdir -p "$ICON_DIR/scalable/apps"
cp "$SRC/assets/sloreba.svg" "$ICON_DIR/scalable/apps/sloreba.svg"
for size in 48 64 128 256 512; do
  mkdir -p "$ICON_DIR/${size}x${size}/apps"
  QT_QPA_PLATFORM=offscreen "$APP/.venv/bin/python" - "$SRC/assets/sloreba.svg" "$size" \
    "$ICON_DIR/${size}x${size}/apps/sloreba.png" <<'PY'
import sys
from PySide6 import QtCore, QtGui, QtSvg
app = QtGui.QGuiApplication([])
svg, size, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
img = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
img.fill(0)
p = QtGui.QPainter(img)
p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
QtSvg.QSvgRenderer(svg).render(p, QtCore.QRectF(0, 0, size, size))
p.end()
img.save(out)
PY
done

cat > "$DESKTOP" <<ENTRY
[Desktop Entry]
Type=Application
Name=Sloreba
GenericName=Slowed + Reverb Maker
Comment=Make slowed + reverb, bass boosted and nightcore versions of your songs
Exec=$BIN %f
TryExec=$BIN
Icon=sloreba
Terminal=false
Categories=AudioVideo;Audio;Music;
Keywords=slowed;reverb;bass;boost;nightcore;8d;remix;music;
MimeType=audio/mpeg;audio/flac;audio/x-flac;audio/wav;audio/x-wav;audio/ogg;audio/x-vorbis+ogg;audio/opus;audio/mp4;audio/x-m4a;audio/aac;
StartupNotify=true
StartupWMClass=sloreba
ENTRY

refresh
echo "Done. Open “Sloreba” from your app menu (or run: sloreba)."
