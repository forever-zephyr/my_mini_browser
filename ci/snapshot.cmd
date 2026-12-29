@echo off
setlocal
cd combined
for /L %%I in (0,1,11) do if not exist part%%I.lib exit /b 1
if not exist icudtl.dat exit /b 1
lld-link /nologo /out:mksnapshot.exe /subsystem:console /opt:ref /opt:icf /stack:8388608 /include:main part0.lib part1.lib part2.lib part3.lib part4.lib part5.lib part6.lib part7.lib part8.lib part9.lib part10.lib part11.lib kernel32.lib user32.lib advapi32.lib winmm.lib dbghelp.lib ws2_32.lib shlwapi.lib shell32.lib ole32.lib psapi.lib version.lib ntdll.lib bcrypt.lib || exit /b 1
mksnapshot.exe --startup-blob=snapshot_blob.bin --embedded-src=embedded.S --target-arch=x64 --target-os=win || exit /b 1
for %%F in (snapshot_blob.bin embedded.S) do (
  if not exist %%F exit /b 1
  if %%~zF LSS 1024 exit /b 1
  certutil -hashfile %%F SHA256 || exit /b 1
)
clang -c embedded.S -o embedded.obj || exit /b 1
