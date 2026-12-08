#!/bin/bash
# Fairy 휴대폰 앱(APK) 빌드. 공식 Android SDK(build-tools 35, platform 34)만 쓰고 Gradle은 필요 없다.
#   ANDROID_HOME=/path/to/sdk bash android/build.sh   → web/fairy.apk (본체가 /fairy.apk 로 내려 준다)
# 서명 키는 저장소에 넣지 않는다 (KEYSTORE, 기본 ~/.fairy-android/keystore.jks). 같은 키로 서명해야 앱 위에 덮어 설치된다.
set -e
cd "$(dirname "$0")"
SDK=${ANDROID_HOME:-$HOME/android-sdk}
BT=$SDK/build-tools/35.0.0
JAR=$SDK/platforms/android-34/android.jar
rm -rf out && mkdir -p out/classes out/dex
"$BT/aapt2" compile --dir res -o out/res.zip
"$BT/aapt2" link -o out/base.apk -I "$JAR" --manifest AndroidManifest.xml -A assets --min-sdk-version 23 --target-sdk-version 34 --java out/gen out/res.zip
javac -nowarn -encoding UTF-8 --release 8 -cp "$JAR" -d out/classes $(find src out/gen -name '*.java')
"$BT/d8" --min-api 23 --lib "$JAR" --output out/dex $(find out/classes -name '*.class')
(cd out/dex && zip -q ../base.apk classes.dex)
"$BT/zipalign" -f 4 out/base.apk out/aligned.apk
KS=${KEYSTORE:-$HOME/.fairy-android/keystore.jks}
PW=${KEYSTORE_PASS:-fairy-android}
mkdir -p "$(dirname "$KS")"
[ -f "$KS" ] || keytool -genkeypair -keystore "$KS" -storepass "$PW" -keypass "$PW" -alias fairy -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Fairy"
"$BT/apksigner" sign --ks "$KS" --ks-pass "pass:$PW" --key-pass "pass:$PW" --out ../web/fairy.apk out/aligned.apk
"$BT/apksigner" verify ../web/fairy.apk && ls -la ../web/fairy.apk
