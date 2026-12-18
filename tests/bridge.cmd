@echo off
setlocal
if not defined VSCMD_VER call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
if not exist "%~dp0..\build\bridge-tests" mkdir "%~dp0..\build\bridge-tests" || exit /b 1
pushd "%~dp0..\build\bridge-tests"
set "TEMP=%CD%"
set "TMP=%CD%"
cl /nologo /EHsc /std:c++17 "%~dp0guard.cpp" /Fe:guard.exe || exit /b 1
guard.exe || exit /b 1
cl /nologo /EHsc /std:c++17 /I"%~dp0mock" "%~dp0sketch.cpp" /Fe:sketch.exe || exit /b 1
sketch.exe || exit /b 1
popd
exit /b 0
