#!/usr/bin/env bash
set -euo pipefail
tls=938b2b47eb2a7c2d12fd0f23aa14b560249883ca
http=e84766b621302deca6061aa5687a24e73bfaabbe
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
cp openssl-src/LICENSE.txt net/licenses/OpenSSL.txt
cp curl-src/COPYING net/licenses/curl.txt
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
(
  cd openssl-src
  ./Configure "${ssl_options[@]}" --prefix="$prefix" --libdir=lib --openssldir=/etc/ssl \
    no-shared no-module no-tests no-apps no-legacy no-autoload-config no-dso no-engine \
    -fPIC -Os -ffunction-sections -fdata-sections
  make -j4 build_libs > ../openssl.log 2>&1 || { tail -60 ../openssl.log; exit 1; }
  make install_dev > ../install.log 2>&1 || { tail -60 ../install.log; exit 1; }
)
cmake -S curl-src -B curl-build -G Ninja "${cmake_options[@]}" \
  -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_BUILD_TYPE=MinSizeRel \
  -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF -DBUILD_STATIC_LIBS=ON \
  -DBUILD_CURL_EXE=OFF -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF -DBUILD_LIBCURL_DOCS=OFF \
  -DBUILD_MISC_DOCS=OFF -DENABLE_CURL_MANUAL=OFF -DCURL_USE_PKGCONFIG=OFF -DHTTP_ONLY=ON \
  -DCURL_USE_OPENSSL=ON -DOPENSSL_ROOT_DIR="$prefix" -DOPENSSL_USE_STATIC_LIBS=TRUE \
  -DOPENSSL_INCLUDE_DIR="$prefix/include" -DOPENSSL_SSL_LIBRARY="$prefix/lib/libssl.a" \
  -DOPENSSL_CRYPTO_LIBRARY="$prefix/lib/libcrypto.a" -DCURL_USE_LIBPSL=OFF -DUSE_LIBIDN2=OFF \
  -DCURL_USE_LIBSSH2=OFF -DUSE_NGHTTP2=OFF -DCURL_ZLIB=OFF -DCURL_BROTLI=OFF -DCURL_ZSTD=OFF \
  -DCURL_DISABLE_LDAP=ON -DCURL_DISABLE_LDAPS=ON -DCURL_USE_GSSAPI=OFF -DCURL_DISABLE_NTLM=ON
cmake --build curl-build --parallel 4
cmake --install curl-build
cd net
sha256sum lib/lib{ssl,crypto,curl}.a > SHA256SUMS
cat sources.txt SHA256SUMS
