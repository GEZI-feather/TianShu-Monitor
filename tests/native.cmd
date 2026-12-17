@echo off
setlocal
if not defined VSCMD_VER call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
if not exist "%~dp0..\build\native" mkdir "%~dp0..\build\native" || exit /b 1
pushd "%~dp0..\build\native" || exit /b 1
set "TEMP=%CD%"
set "TMP=%CD%"
cl /nologo /EHsc /std:c++17 "%~dp0decoder.cpp" /Fe:ts-monitor-decoder.exe || exit /b 1
ts-monitor-decoder.exe
set rc=%errorlevel%
popd
exit /b %rc%
