#!/usr/bin/env bash
set -euo pipefail
tls=938b2b47eb2a7c2d12fd0f23aa14b560249883ca
http=e84766b621302deca6061aa5687a24e73bfaabbe
zlib=99623ef7097352da7993ba614161fd6a311e046e
brotli=db24a98aed38a16de78cc05ca15cdd8dc2a0d92d
prefix="$PWD/net"
mkdir -p "$prefix/licenses"
fetch_source() {
  mkdir "$3"
  curl -fsSL --retry 3 --retry-all-errors --max-time 180 "https://codeload.github.com/$1/tar.gz/$2" |
    tar -xz -C "$3" --strip-components=1 --exclude='*.lib' --exclude='*.dll' --exclude='*.o' --exclude='*.a' --exclude='*.exe'
  echo "$1 $2" >> net/sources.txt
}
fetch_source openssl/openssl "$tls" openssl-src
fetch_source curl/curl "$http" curl-src
fetch_source madler/zlib "$zlib" zlib-src
fetch_source google/brotli "$brotli" brotli-src
cp openssl-src/LICENSE.txt net/licenses/OpenSSL.txt
cp curl-src/COPYING net/licenses/curl.txt
cp zlib-src/LICENSE net/licenses/zlib.txt
cp brotli-src/LICENSE net/licenses/brotli.txt
cmake_options=()
case "$TARGET" in
  linux)
    ssl_options=(linux-x86_64)
    export CC=clang
    cmake_options+=(-DCURL_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt -DCURL_CA_PATH=/etc/ssl/certs)
    ;;
  android)
    export ANDROID_NDK_ROOT="$ANDROID_NDK_HOME"
    export PATH="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH"
    ssl_options=(android-arm64 -D__ANDROID_API__=26)
    cmake_options+=(-DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake"
                    -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26
                    -DCURL_CA_BUNDLE=none -DCURL_CA_PATH=none)
    ;;
  *) exit 2 ;;
esac
codec_flags=(-G Ninja "${cmake_options[@]}" -DCMAKE_INSTALL_PREFIX="$prefix"
             -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_BUILD_TYPE=MinSizeRel
             -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF)
cmake -S zlib-src -B zlib-build "${codec_flags[@]}" -DZLIB_BUILD_SHARED=OFF \
    -DZLIB_BUILD_STATIC=ON -DZLIB_BUILD_TESTING=OFF
cmake --build zlib-build --target zlibstatic --parallel 4
cmake --install zlib-build
cmake -S brotli-src -B brotli-build "${codec_flags[@]}"
cmake --build brotli-build --target brotlidec brotlicommon --parallel 4
cp -r brotli-src/c/include/brotli net/include/
cp brotli-build/libbrotli{dec,common}.a net/lib/
test -s net/lib/libz.a
(
  cd openssl-src
  ./Configure "${ssl_options[@]}" --prefix="$prefix" --libdir=lib --openssldir=/etc/ssl \
    no-shared no-module no-tests no-apps no-legacy no-autoload-config no-dso no-engine \
    -fPIC -Os -ffunction-sections -fdata-sections
  make -j4 build_libs > ../openssl.log 2>&1 || { tail -60 ../openssl.log; exit 1; }
  make install_dev > ../install.log 2>&1 || { tail -60 ../install.log; exit 1; }
)
while read -r protocol; do
  [[ "$protocol" =~ ^[A-Z0-9]+$ ]]
  cmake_options+=("-DCURL_DISABLE_${protocol}=ON")
done < ci/curl-disabled-protocols.txt
cmake -S curl-src -B curl-build -G Ninja "${cmake_options[@]}" \
  -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_BUILD_TYPE=MinSizeRel \
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF -DBUILD_STATIC_LIBS=ON \
  -DBUILD_CURL_EXE=OFF -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF -DBUILD_LIBCURL_DOCS=OFF \
  -DBUILD_MISC_DOCS=OFF -DENABLE_CURL_MANUAL=OFF -DCURL_USE_PKGCONFIG=OFF \
  -DCURL_USE_OPENSSL=ON -DOPENSSL_ROOT_DIR="$prefix" -DOPENSSL_USE_STATIC_LIBS=TRUE \
  -DOPENSSL_INCLUDE_DIR="$prefix/include" -DOPENSSL_SSL_LIBRARY="$prefix/lib/libssl.a" \
  -DOPENSSL_CRYPTO_LIBRARY="$prefix/lib/libcrypto.a" -DCURL_USE_LIBPSL=OFF -DUSE_LIBIDN2=OFF \
  -DCURL_USE_LIBSSH2=OFF -DUSE_NGHTTP2=OFF -DCURL_ZLIB=ON -DCURL_BROTLI=ON -DCURL_ZSTD=OFF \
  -DZLIB_INCLUDE_DIR="$prefix/include" -DZLIB_LIBRARY="$prefix/lib/libz.a" \
  -DBROTLI_INCLUDE_DIR="$prefix/include" -DBROTLIDEC_LIBRARY="$prefix/lib/libbrotlidec.a" \
  -DBROTLICOMMON_LIBRARY="$prefix/lib/libbrotlicommon.a" -DBROTLI_USE_STATIC_LIBS=ON \
  -DCURL_USE_GSSAPI=OFF -DCURL_DISABLE_NTLM=ON
cmake --build curl-build --parallel 4
cmake --install curl-build
cd net
# V8 and Blink have their own codec revisions. Keep libcurl's copies private
# and rewrite references in libcurl and the two decoder libraries together.
nm=nm
objcopy=objcopy
ar=ar
if [[ "$TARGET" == android ]]; then
  nm=llvm-nm
  objcopy=llvm-objcopy
  ar=llvm-ar
fi
codecs=(lib/lib{z,brotlidec,brotlicommon}.a)
"$nm" -g --defined-only -P "${codecs[@]}" |
  awk '$2 ~ /^[A-Za-z]$/ && $1 ~ /^[A-Za-z_][A-Za-z_0-9]*$/ {print $1, "mmb_net_"$1}' |
  sort -u > codec-symbols.txt
grep -q '^inflate ' codec-symbols.txt
grep -q '^BrotliDecoderDecompressStream ' codec-symbols.txt
for archive in lib/libcurl.a "${codecs[@]}"; do
  "$objcopy" --redefine-syms=codec-symbols.txt "$archive"
done
"$nm" -u lib/libcurl.a > references.txt
grep -q 'mmb_net_inflate' references.txt
grep -q 'mmb_net_BrotliDecoderDecompressStream' references.txt
{
  echo 'create lib/complete.a'
  for archive in lib/libcurl.a "${codecs[@]}"; do echo "addlib $archive"; done
  echo save
  echo end
} | "$ar" -M
mv lib/complete.a lib/libcurl.a
mkdir -p ../codec-intermediates
mv "${codecs[@]}" ../codec-intermediates/
sha256sum lib/lib{ssl,crypto,curl}.a > SHA256SUMS
cat sources.txt SHA256SUMS
cc=clang
if [[ "$TARGET" == android ]]; then cc=aarch64-linux-android26-clang; fi
"$cc" -std=c11 -Os -static -fuse-ld=lld -Wl,--gc-sections -Iinclude ../tests/network.c \
    lib/lib{curl,ssl,crypto}.a -pthread -ldl -lm -o ../network-check
if readelf -d ../network-check | grep NEEDED; then exit 1; fi
