@echo off
setlocal
set "platformName=x64"
if "%VSCMD_ARG_TGT_ARCH%"=="x86" set "platformName=Win32"
set "root=%CD%\upstream"
for %%P in (build\zlib\zlib node\openssl\openssl build\libcurl\libcurl) do (
  echo Building %%P
  msbuild "%root%\%%P.vcxproj" /nologo /v:quiet /clp:ErrorsOnly /p:Configuration=Release /p:Platform=%platformName% /p:PlatformToolset=v143 /p:WindowsTargetPlatformVersion=10.0 /p:SolutionDir=%root%\build\ /p:OutDir=%CD%\out\ /p:IntDir=%CD%\tmp\%%~nP\ || exit /b 1
)
cl /nologo /MT /O1 /DCURL_STATICLIB /Iupstream\third_party\libcurl\include tests\curl.c out\libcurl.lib out\openssl.lib out\zlib.lib ws2_32.lib wldap32.lib crypt32.lib advapi32.lib user32.lib iphlpapi.lib normaliz.lib /Fe:curl-check.exe || exit /b 1
curl-check.exe || exit /b 1
dumpbin /dependents curl-check.exe > out\imports.txt
type out\imports.txt
findstr /i "libcurl.dll libcrypto.dll libssl.dll zlib1.dll" out\imports.txt >nul && exit /b 1
exit /b 0
