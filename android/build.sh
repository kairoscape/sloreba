#!/usr/bin/env bash
# Build Sloreba for Android from source. README.md says what you need.
set -euo pipefail
cd "$(dirname "$0")"
if [ -z "${JAVA_HOME:-}" ]; then
  for j in /opt/android-studio/jbr "$HOME/android-studio/jbr" /snap/android-studio/current/jbr "/Applications/Android Studio.app/Contents/jbr/Contents/Home"; do
    if [ -x "$j/bin/java" ]; then export JAVA_HOME="$j"; break; fi
  done
fi
if [ -z "${ANDROID_HOME:-}" ]; then
  for s in "$HOME/Android/Sdk" "$HOME/Library/Android/sdk"; do
    if [ -d "$s" ]; then export ANDROID_HOME="$s"; break; fi
  done
fi
if [ -z "${ANDROID_HOME:-}" ]; then echo "No Android SDK found. Open Android Studio once, or set ANDROID_HOME." >&2; exit 1; fi
./gradlew assembleRelease --console=plain
echo "Done: $PWD/app/build/outputs/apk/release/app-release.apk"
