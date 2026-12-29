@echo off
setlocal
cd combined || exit /b 1
python ..\ci\generate.py
