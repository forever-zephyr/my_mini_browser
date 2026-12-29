#!/usr/bin/env bash
set -euo pipefail
rev=37515cf56ba3349656049edbed89ffc6f6466f2d
mkdir freetype fonts
curl -fsSL --retry 3 --max-time 120 "https://codeload.github.com/freetype/freetype/tar.gz/$rev" |
  tar -xz --strip-components=1 -C freetype --exclude='*.lib' --exclude='*.a' --exclude='*.o'
cp freetype/docs/FTL.TXT fonts/
printf '%s\n' "$rev" > fonts/source.txt
for target in linux android; do
  cc=clang
  opts=()
  tls=()
  if [[ "$target" == android ]]; then
    cc="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang"
    tls=(-fno-emulated-tls -ftls-model=local-exec)
    opts+=(-DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake"
           -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26)
  fi
  build=ft-$target
  CC="$cc" cmake -S freetype -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=MinSizeRel \
    -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DFT_DISABLE_ZLIB=ON \
    -DFT_DISABLE_BZIP2=ON -DFT_DISABLE_PNG=ON -DFT_DISABLE_HARFBUZZ=ON -DFT_DISABLE_BROTLI=ON \
    -DFT_DISABLE_HVF=ON "${opts[@]}"
  cmake --build "$build" --target freetype --parallel 4
  mkdir "fonts/$target"
  cp "$build/libfreetype.a" "fonts/$target/"
  "$cc" -Os -static -fuse-ld=lld "${tls[@]}" -I"$build/include" -Ifreetype/include tests/font.c \
    "fonts/$target/libfreetype.a" -lm -o "fonts/$target/font-check"
  if readelf -d "fonts/$target/font-check" | grep NEEDED; then exit 1; fi
done
readelf -h fonts/android/font-check | grep AArch64
readelf -lW fonts/android/font-check | grep TLS
fonts/linux/font-check /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
cd fonts
sha256sum */libfreetype.a */font-check > SHA256SUMS
