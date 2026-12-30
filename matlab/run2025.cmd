@echo off
setlocal
cd /d "%~dp0"
set "EXE=matlab.exe"
if exist "%ProgramFiles%\MATLAB\R2025a\bin\matlab.exe" set "EXE=%ProgramFiles%\MATLAB\R2025a\bin\matlab.exe"
if exist "%ProgramFiles%\MATLAB\R2025b\bin\matlab.exe" set "EXE=%ProgramFiles%\MATLAB\R2025b\bin\matlab.exe"
"%EXE%" -wait -sd "%CD%" -batch "verify_control"
pause
