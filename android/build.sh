#!/bin/bash
# 공식 Android SDK(build-tools 35, platform 34)로 APK를 빌드합니다. Gradle 불필요.
#   ANDROID_HOME=/path/to/sdk bash build.sh
set -e
cd "$(dirname "$0")"
SDK=${ANDROID_HOME:-/home/user/android-sdk}
BT=$SDK/build-tools/35.0.0
JAR=$SDK/platforms/android-34/android.jar
rm -rf out && mkdir -p out/classes out/dex
"$BT/aapt2" compile --dir res -o out/res.zip
"$BT/aapt2" link -o out/base.apk -I "$JAR" --manifest AndroidManifest.xml --min-sdk-version 23 --target-sdk-version 34 --java out/gen out/res.zip
javac -nowarn --release 8 -cp "$JAR" -d out/classes $(find src out/gen -name '*.java')
"$BT/d8" --min-api 23 --lib "$JAR" --output out/dex $(find out/classes -name '*.class')
(cd out/dex && zip -q ../base.apk classes.dex)
"$BT/zipalign" -f 4 out/base.apk out/aligned.apk
# 서명 키: 없으면 한 번 만들어 재사용 (같은 키로 서명해야 앱 업데이트 설치가 됩니다)
KS=${KEYSTORE:-keystore.jks}
[ -f "$KS" ] || keytool -genkeypair -keystore "$KS" -storepass aioffice -keypass aioffice -alias aioffice -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=AI Office"
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:aioffice --key-pass pass:aioffice --out ../AI-Office.apk out/aligned.apk
"$BT/apksigner" verify --verbose ../AI-Office.apk | head -5
ls -la ../AI-Office.apk
