#!/usr/bin/env bash
set -euo pipefail
# Invoked under MSYS2 from a vcvarsall environment. Keep the MSVC tools first.
cd upstream/third_party/ffmpeg
chmod +x configure compat/windows/mslink version.sh
# Use the compiler's own intrinsic instead of the upstream reversed bit-count shim.
sed -i '/^unsigned __int64 _tzcnt_u64(/,/^}/d' libavutil/mathematics.c
sed -i 's/^#if defined(_WIN32) && defined(_M_X64)$/#if defined(_MSC_VER) \&\& _MSC_VER == 1800 \&\& defined(_M_X64)/' libavutil/log.c
arch=x86_64
if [[ "$VSCMD_ARG_TGT_ARCH" == x86 ]]; then arch=x86; fi
bash configure --toolchain=msvc --arch="$arch" --disable-everything --disable-all --enable-static --disable-shared \
  --disable-asm --disable-doc --disable-programs --disable-network --disable-zlib --disable-bzlib \
  --disable-iconv --disable-schannel --disable-dxva2 --disable-d3d11va --disable-debug \
  --enable-avcodec --enable-avformat --enable-avutil --enable-fft --enable-rdft \
  --enable-decoder=vorbis,pcm_u8,pcm_s16le,pcm_s24le,pcm_s32le,pcm_f32le,pcm_s16be,pcm_s24be,pcm_mulaw,pcm_alaw,theora,vp8,aac,h264,mp3 \
  --enable-demuxer=ogg,matroska,wav,aac,mp3,mov --enable-parser=opus,vorbis,vp3,vp8,aac,h264,mpegaudio \
  --extra-cflags='-MT -D_CRT_SECURE_NO_WARNINGS' || { tail -70 config.log; exit 1; }
make -j4 > build.log 2>&1 || { grep -E -i 'fatal error|error C|Error [0-9]' build.log | head -20; tail -30 build.log; exit 1; }
for lib in avcodec avformat avutil; do
  cp "lib$lib/lib$lib.a" "../../../out/$lib.lib"
done
cp COPYING.LGPLv2.1 config.h ../../../out/
