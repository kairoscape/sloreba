#!/usr/bin/env bash
# dist/Sloreba (from PyInstaller) -> dist/Sloreba-<version>-x86_64.AppImage and .tar.gz
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION="$1"
TOOL_URL=https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
TOOL_SHA=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
RUNTIME_SHA=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

DIR=build/Sloreba.AppDir
rm -rf "$DIR" && mkdir -p "$DIR/usr/lib" "$DIR/usr/share/applications" "$DIR/usr/share/icons/hicolor/scalable/apps"
cp -a dist/Sloreba "$DIR/usr/lib/sloreba"
cp packaging/sloreba.desktop "$DIR/sloreba.desktop"
cp packaging/sloreba.desktop "$DIR/usr/share/applications/"
cp assets/sloreba.svg "$DIR/sloreba.svg"
cp assets/sloreba.svg "$DIR/usr/share/icons/hicolor/scalable/apps/"
printf '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/lib/sloreba/sloreba" "$@"\n' > "$DIR/AppRun"
chmod +x "$DIR/AppRun"

fetch() { curl -fsSL --retry 3 -o "$1" "$2"; echo "$3  $1" | sha256sum -c -; }
fetch build/appimagetool "$TOOL_URL" "$TOOL_SHA"
fetch build/runtime "$RUNTIME_URL" "$RUNTIME_SHA"
chmod +x build/appimagetool
ARCH=x86_64 build/appimagetool --appimage-extract-and-run --runtime-file build/runtime \
  "$DIR" "dist/Sloreba-$VERSION-x86_64.AppImage"
cp install.sh packaging/sloreba.desktop assets/sloreba.svg dist/Sloreba/
tar -C dist --transform "s/^Sloreba/Sloreba-$VERSION/" -czf "dist/Sloreba-$VERSION-linux-x86_64.tar.gz" Sloreba
