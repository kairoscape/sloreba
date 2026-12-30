#!/usr/bin/env bash
# Build Sloreba for the Play Store. The first time, it makes the key every upload is signed with.
set -euo pipefail
cd "$(dirname "$0")"
if [ -z "${JAVA_HOME:-}" ]; then
  for j in /opt/android-studio/jbr "$HOME/android-studio/jbr" /snap/android-studio/current/jbr "/Applications/Android Studio.app/Contents/jbr/Contents/Home"; do
    if [ -x "$j/bin/java" ]; then export JAVA_HOME="$j"; break; fi
  done
fi
if [ -z "${ANDROID_HOME:-}" ] && [ -d "$HOME/Android/Sdk" ]; then export ANDROID_HOME="$HOME/Android/Sdk"; fi

if [ ! -f keystore.properties ]; then
  folder="$HOME/keys/sloreba"
  jks="$folder/upload.jks"
  if [ -e "$jks" ]; then echo "$jks is there, but keystore.properties is not. Write that file again: see README.md." >&2; exit 1; fi
  echo "This makes the upload key: $jks"
  echo "Choose a password (at least 6 letters or numbers) and keep it in your password manager."
  read -rsp "Password: " KEY_PASSWORD; echo
  read -rsp "Once more: " again; echo
  if [ "$KEY_PASSWORD" != "$again" ] || [ "${#KEY_PASSWORD}" -lt 6 ]; then echo "The two differ, or it is too short. Nothing was made." >&2; exit 1; fi
  case "$KEY_PASSWORD" in *[!A-Za-z0-9._-]*) echo "Please use only letters, numbers, dot, dash and underscore. Nothing was made." >&2; exit 1;; esac
  umask 077
  mkdir -p "$folder"
  export KEY_PASSWORD
  "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$jks" -storetype PKCS12 -alias upload -keyalg RSA -keysize 4096 -validity 10950 \
    -dname "CN=Kairoscape Innovations, O=Kairoscape Innovations" -storepass:env KEY_PASSWORD -keypass:env KEY_PASSWORD
  printf 'storeFile=%s\nstorePassword=%s\nkeyAlias=upload\n' "$jks" "$KEY_PASSWORD" > keystore.properties
  unset KEY_PASSWORD
  echo "Made. Copy $jks to a second safe place now."
fi

./gradlew bundleRelease -Pstore --console=plain
echo "Done. Upload this file in the Play Console: $PWD/app/build/outputs/bundle/release/app-release.aab"
