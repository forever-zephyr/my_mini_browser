#!/usr/bin/env bash
set -euo pipefail
source ci/android-input.sh
so=app/lib/arm64-v8a/libmmb.so
trace=()
if [[ "${MMB_TRACE_MUTEX:-false}" == true ]]; then
  trace=(-DMMB_TRACE_MUTEX -Wl,--wrap=pthread_mutex_init,--wrap=pthread_mutex_destroy,--wrap=pthread_mutex_trylock)
fi
echo '{ global: Java_org_minibrowser_mmb_dev_Browser_*; local: *; };' > app/jni.map
"$cc" -shared -fPIC -std=c++20 -Oz -static-libstdc++ "${trace[@]}" -Wl,--wrap=abort -Wl,-soname,libmmb.so,--no-undefined,--gc-sections,--error-limit=0 \
  -Wl,-z,max-page-size=16384,-z,relro,-z,now,-z,noexecstack,--version-script=app/jni.map \
  -o "$so" app/{host,profile,webdav,site_files}.o ci/android-diagnostic.cpp -Wl,--start-group kernel*.a libminiv8.a fonts/android/libfreetype.a \
  net/lib/lib{curl,ssl,crypto}.a -Wl,--end-group -ljnigraphics -llog -landroid -ldl -lm 2>&1 | tee android-link.log
"$ndk/llvm-readelf" -d "$so" | tee app/dependencies.txt
if grep 'NEEDED' app/dependencies.txt | grep -vE '\[(libc|libm|libdl|liblog|libandroid|libjnigraphics)\.so\]'; then exit 1; fi
"$ndk/llvm-readelf" -lW "$so" | tee app/segments.txt
python3 - <<'PY'
from pathlib import Path
segments = [line.split() for line in Path("app/segments.txt").read_text().splitlines() if line.lstrip().startswith("LOAD ")]
if not segments:
    raise SystemExit("Missing ELF load segments")
for fields in segments:
    offset, address, alignment = (int(fields[i], 0) for i in (1, 2, -1))
    # V8 can require alignment larger than the Android 16 KiB page size.
    if alignment < 16384 or alignment & (alignment - 1) or (address - offset) % alignment:
        raise SystemExit(f"Invalid LOAD alignment: {fields}")
PY
"$ndk/llvm-nm" --numeric-sort --defined-only "$so" > app/native-symbols.txt
"$ndk/llvm-strip" --strip-unneeded "$so"
"$ndk/llvm-nm" -D --defined-only "$so" | awk '{print $NF}' | sort > app/exports.txt
diff -u app/expected-jni.txt app/exports.txt
cd app
(cd dex && zip -q ../base.apk classes.dex)
zip -q -0 base.apk lib/arm64-v8a/libmmb.so
"$bt/zipalign" -P 16 -f 4 base.apk aligned.apk
keytool -genkeypair -keystore "$RUNNER_TEMP/dev.jks" -storepass android -keypass android -alias development \
  -keyalg RSA -keysize 2048 -validity 30 -dname 'CN=Mini Browser temporary CI development'
"$bt/apksigner" sign --ks "$RUNNER_TEMP/dev.jks" --ks-pass pass:android --out MiniBrowser-dev.apk aligned.apk
"$bt/apksigner" verify --verbose MiniBrowser-dev.apk
"$bt/zipalign" -c -P 16 4 MiniBrowser-dev.apk
"$bt/aapt" dump xmltree MiniBrowser-dev.apk AndroidManifest.xml > manifest.txt
grep -F 'package="org.minibrowser.mmb.dev"' manifest.txt
wc -c MiniBrowser-dev.apk
sha256sum MiniBrowser-dev.apk
