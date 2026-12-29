#!/usr/bin/env bash
set -euo pipefail
# MiniBlink 132 vendors ICU 71.1 without source/data. Use the matching Unicode source tree.
rev=c205e7ee49a7086a28b9c275fcfdac9ca3dc815d
mkdir -p icu out
case "${ICU_PROFILE:-full}" in
  full) ;;
  compact) export ICU_DATA_FILTER_FILE="$PWD/ci/icu-compact.json" ;;
  *) exit 2 ;;
esac
echo "${ICU_PROFILE:-full}" > out/profile.txt
curl -fsSL --retry 3 "https://codeload.github.com/unicode-org/icu/tar.gz/$rev" |
  tar xz -C icu --strip-components=2 --exclude='*.dat' --exclude='*.lib' --exclude='*.dll' --exclude='*.exe' --wildcards '*/icu4c/source/*' '*/icu4c/LICENSE'
cd icu/source
chmod +x configure runConfigureICU
CFLAGS='-O1' CXXFLAGS='-O1' ./runConfigureICU Linux --disable-tests --disable-samples --with-data-packaging=archive
make -j4 > "$RUNNER_TEMP/icu.log" 2>&1 || { tail -80 "$RUNNER_TEMP/icu.log"; exit 1; }
export LD_LIBRARY_PATH="$PWD/lib:$PWD/stubdata:$PWD/tools/ctestfw:${LD_LIBRARY_PATH:-}"
cp data/out/icudt71l.dat ../../out/icudtl.dat
cp ../LICENSE ../../out/LICENSE.icu
bin/icupkg -l data/out/icudt71l.dat > ../../out/entries.txt
grep -qx 'zh.res' ../../out/entries.txt
grep -qx 'en.res' ../../out/entries.txt
if [[ ${ICU_PROFILE:-full} == compact ]] && grep -qx 'fr.res' ../../out/entries.txt; then
  echo "The locale filter did not apply" >&2
  exit 1
fi
cd ../../out
echo "$rev" > source.txt
wc -c icudtl.dat
sha256sum icudtl.dat | tee SHA256SUMS
