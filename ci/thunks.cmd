@echo off
setlocal
cl /nologo /EHsc /std:c++17 /MT /O1 /DUNICODE /D_UNICODE /D_CRT_SECURE_NO_WARNINGS /FIWindows.h /Gy /Gw /ICppHelper LibMaker\LibMaker\LibMaker.cpp CppHelper\BaseFunction.cpp /Fe:LibMaker.exe /link /OPT:REF oleaut32.lib uuid.lib gdi32.lib comdlg32.lib shlwapi.lib advapi32.lib shell32.lib ole32.lib user32.lib || exit /b 1
set "PATH=%CD%;%PATH%"
pushd YY-Thunks
msbuild src\YY-Thunks.UnitTest\YY-Thunks.UnitTest.vcxproj -t:Build_YY_Thunks_List_hpp /p:Platform=x64 /p:PlatformToolset=v143 /nologo || exit /b 1
set "INCLUDE=%CD%\src\Thunks;%CD%\src\Shared;%CD%\src;%INCLUDE%"
cl /nologo /O1 /Os /Oi /GS- /std:c++17 /execution-charset:utf-8 /guard:ehcont /Zc:sizedDealloc- /Zc:tlsGuards- /Zc:alignedNew- /MT /FoYY_Thunks_x64.obj /Zl /c /DNDEBUG /DYY_Thunks_Target=__WindowsNT5_2_SP1 src\Thunks\YY_Thunks.cpp || exit /b 1
LibMaker.exe FixObj YY_Thunks_x64.obj /WeakExternFix:__security_cookie=8 /WeakExternFix:__acrt_atexit_table=8 /WeakExternFix:__pfnDllMainCRTStartupForYY_Thunks=8 /WeakExternFix:__YY_Thunks_Disable_Rreload_Dlls=4 /WeakExternFix:__pfnYY_Thunks_CustomLoadLibrary=8 || exit /b 1
for %%D in (PSAPI2Kernel32 esent) do (
  LibMaker.exe AppendWeak /MACHINE:x64 /DEF:src\def\x64\%%D.def /OUT:YY_Thunks_x64.obj || exit /b 1
)
copy YY_Thunks_x64.obj ..\out\ || exit /b 1
popd
cl /nologo /MT tests\thunks.c out\YY_Thunks_x64.obj /Fe:thunk-check.exe || exit /b 1
thunk-check.exe
