#!/usr/bin/env bash
set -euo pipefail
rev=191f82c33fc0ff9ddaeedab90e6406a54a8e76c6
mkdir upstream
curl -fsSL --retry 3 --retry-all-errors --connect-timeout 20 --max-time 240 -o source.tar.gz "https://codeload.github.com/weolar/miniblink132/tar.gz/$rev"
tar -xzf source.tar.gz -C upstream --strip-components=1 --exclude='*.lib' --exclude='*.obj' --exclude='*.dll' --exclude='*.exe' --exclude='*.a' --exclude='*.o' --exclude='*.bin' --exclude='*.dat' --exclude='*/content/resources/*' --exclude='*/gen/v8*/embedded.*' --exclude='*.pyc'
