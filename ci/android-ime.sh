#!/usr/bin/env bash
# Build a separate test-only keyboard. Never include it in the browser APK.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$ANDROID_SERIAL" = emulator-5554
test "$(adb -s "$ANDROID_SERIAL" shell getprop ro.kernel.qemu | tr -d '\r')" = 1
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
work=$(mktemp -d "$RUNNER_TEMP/mmb-ime.XXXXXXXX")
mkdir "$work/classes" "$work/dex"
javac --release 17 -encoding UTF-8 -classpath "$sdk" -d "$work/classes" ci/ime/TestKeyboard.java
"$bt/d8" --lib "$sdk" --min-api 26 --output "$work/dex" "$work"/classes/org/minibrowser/mmb/testime/*.class
"$bt/aapt2" compile --dir ci/ime/res -o "$work/res.zip"
"$bt/aapt2" link -I "$sdk" --manifest ci/ime/AndroidManifest.xml -o "$work/base.apk" "$work/res.zip"
(cd "$work/dex" && zip -q ../base.apk classes.dex)
"$bt/zipalign" -f 4 "$work/base.apk" "$work/aligned.apk"
keytool -genkeypair -keystore "$work/test.jks" -storepass android -keypass android -alias test \
  -keyalg RSA -keysize 2048 -validity 1 -dname 'CN=Disposable emulator input'
"$bt/apksigner" sign --ks "$work/test.jks" --ks-pass pass:android --out "$RUNNER_TEMP/keyboard.apk" "$work/aligned.apk"
"$bt/apksigner" verify "$RUNNER_TEMP/keyboard.apk"
