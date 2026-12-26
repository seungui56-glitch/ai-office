#!/bin/bash
# Fairy phone app (Ultron's app, Fairy blue, package com.fairy.ultron), two builds:
#   fairy-ultron-<ver>-arm64.apk        every Ultron feature, Pilot included (Accessibility)
#   fairy-ultron-safe-<ver>-arm64.apk   the same without Pilot and without the in-app installer:
#                                        bank apps (monimo...) flag apps that hold those two
# Both are signed with Fairy's own key (KEYSTORE, default ~/.fairy-android/keystore.jks, never
# committed), so each installs over the last one of the same build.
#
#   ANDROID_HOME=~/android-sdk NDK_HOME=~/android-sdk/ndk/27.3.13750724 bash android/build-fairy.sh
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(pwd)/..
SDK=${ANDROID_HOME:?set ANDROID_HOME}
BT=$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)
KS=${KEYSTORE:-$HOME/.fairy-android/keystore.jks}
PW=${KEYSTORE_PASS:-fairy-android}
VER=$(sed -n 's/.*"version": "\([^"]*\)".*/\1/p' src-tauri/tauri.conf.json | head -1)
OUT=$ROOT/dist/android
MAN=src-tauri/gen/android/app/src/main/AndroidManifest.xml
APK_DIR=src-tauri/gen/android/app/build/outputs/apk/universal/release
mkdir -p "$OUT"

(cd "$ROOT/frontend" && npm run build:tauri >/dev/null)

build() {  # $1 = output name
  ../frontend/node_modules/.bin/tauri android build --apk --target aarch64
  local unsigned
  unsigned=$(ls "$APK_DIR"/*.apk | head -1)
  "$BT/zipalign" -f 4 "$unsigned" "$OUT/aligned.apk"
  "$BT/apksigner" sign --ks "$KS" --ks-pass "pass:$PW" --key-pass "pass:$PW" --out "$OUT/$1" "$OUT/aligned.apk"
  rm -f "$OUT/aligned.apk" "$OUT/$1.idsig"
  "$BT/apksigner" verify "$OUT/$1"
  echo "built $OUT/$1"
}

build "fairy-ultron-$VER-arm64.apk"

# The safe build: same app, no Accessibility service, no install-packages permission.
cp "$MAN" "$MAN.full"
trap 'mv "$MAN.full" "$MAN"' EXIT
python3 - "$MAN" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
s = re.sub(r'\s*<uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />', "", s)
s = re.sub(r'\s*<!-- Pilot:[^>]*-->\s*<service\s+android:name="\.PilotService".*?</service>', "", s, flags=re.S)
assert "PilotService" not in s and "REQUEST_INSTALL_PACKAGES" not in s
open(p, "w", encoding="utf-8").write(s)
PY
build "fairy-ultron-safe-$VER-arm64.apk"
(cd "$OUT" && sha256sum ./*.apk)
