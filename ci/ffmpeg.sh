#!/usr/bin/env bash
set -euo pipefail
arch=$1
prefix=$arch-w64-mingw32
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends "gcc-mingw-w64-${arch/_/-}-posix"
mkdir -p upstream out
rev=60e9e0e3d2d2bec8e4625dd1252d9e5ec1125ad7
curl -fsSL --retry 3 "https://codeload.github.com/weolar/miniblink49/tar.gz/$rev" |
  tar -xz -C upstream --strip-components=3 --exclude='*.o' --exclude='*.a' --exclude='*.lib' --wildcards "*/third_party/ffmpeg/*"
cd upstream
chmod +x configure version.sh
bash configure --enable-cross-compile --target-os=mingw32 --arch="$arch" --cross-prefix="$prefix-" \
  --disable-everything --disable-all --enable-static --disable-shared --disable-asm --disable-doc \
  --disable-programs --disable-network --disable-zlib --disable-bzlib --disable-iconv --disable-schannel \
  --enable-avcodec --enable-avformat --enable-avutil --enable-fft --enable-rdft \
  --enable-decoder=vorbis,pcm_u8,pcm_s16le,pcm_s24le,pcm_s32le,pcm_f32le,pcm_s16be,pcm_s24be,pcm_mulaw,pcm_alaw,theora,vp8,aac,h264,mp3 \
  --enable-demuxer=ogg,matroska,wav,aac,mp3,mov --enable-parser=opus,vorbis,vp3,vp8,aac,h264,mpegaudio \
  --extra-cflags='-fcommon -Wno-error=incompatible-pointer-types' || { tail -70 config.log; exit 1; }
make -j4 V=0
cp libav{codec,format,util}/*.a ../out/
cp COPYING.LGPLv2.1 config.h ../out/
"$prefix-gcc" -static -I. ../tests/media.c -L../out -lavformat -lavcodec -lavutil -lws2_32 -lsecur32 -lbcrypt -o media-check.exe
"$prefix-objdump" -p media-check.exe | grep 'DLL Name' | tee ../out/imports.txt
! grep -Eqi 'avcodec|avformat|avutil|ffmpeg' ../out/imports.txt
echo "weolar/miniblink49@$rev $arch" > ../out/source.txt
