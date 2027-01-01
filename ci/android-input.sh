#!/usr/bin/env bash
set -euo pipefail
ndk="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
cc="$ndk/aarch64-linux-android26-clang++"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
mkdir -p app/{classes,dex,jni,lib/arm64-v8a}
javac --release 17 -encoding UTF-8 -classpath "$sdk" -h app/jni -d app/classes android/{AttachmentTransfer,Browser,DavCertificate,Pages,PageService,UploadSelection}.java
printf 'Java_org_minibrowser_mmb_dev_Browser_%s\n' address attachment copy createPageProbe dispatch frame readPageProbe receiveUpload serveCookies serveStorage settings shareReadOnly siteData start status version > app/expected-jni.txt
grep -hoE 'Java_[A-Za-z0-9_]+' app/jni/*.h | sort | diff -u app/expected-jni.txt -
"$bt/d8" --lib "$sdk" --min-api 26 --output app/dex app/classes/org/minibrowser/mmb/dev/*.class
"$bt/aapt2" link -I "$sdk" --manifest android/AndroidManifest.xml -o app/base.apk
revision=191f82c33fc0ff9ddaeedab90e6406a54a8e76c6
for name in mbvip/core/mb.h linux/windows.h; do
  curl --create-dirs -fsSL --retry 3 --max-time 60 -o "headers/$name" "https://raw.githubusercontent.com/weolar/miniblink132/$revision/$name"
done
flags=(-std=c++20 -Oz -fPIC -fvisibility=hidden -fdata-sections -ffunction-sections -Inet/include)
"$cc" "${flags[@]}" -fms-extensions -DENABLE_MB=1 -Iheaders -Iheaders/linux -Wno-ignored-attributes \
  -include app/jni/org_minibrowser_mmb_dev_Browser.h -c android/host.cpp -o app/host.o
"$ndk/llvm-nm" --defined-only app/host.o | awk '$NF ~ /^Java_/ {print $NF}' | sort | diff -u app/expected-jni.txt -
for unit in profile webdav site_files; do
  "$cc" "${flags[@]}" -c "core/$unit.cpp" -o "app/$unit.o"
done
