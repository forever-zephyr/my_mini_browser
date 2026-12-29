@echo off
setlocal
python ci\inventory.py || exit /b 1
set "hb=upstream\third_party\harfbuzz-ng\src\src"
clang-cl /nologo /std:c++20 /MT /O1 /bigobj /DNDEBUG /DWIN32 /DNOMINMAX /D_CRT_SECURE_NO_WARNINGS /DSUPPORT_XP_CODE /I%hb% /c %hb%\harfbuzz-subset.cc /Fo:hb.obj || exit /b 1
lib /nologo /out:out\harfbuzz.lib hb.obj || exit /b 1
clang-cl /nologo /MT /I%hb% tests\hb.c out\harfbuzz.lib /Fe:hb-check.exe || exit /b 1
hb-check.exe
