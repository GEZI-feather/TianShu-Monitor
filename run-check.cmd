@echo off
setlocal
cd /d "%~dp0"
call run-demo.cmd --test || exit /b 1
call run-relay.cmd --test || exit /b 1
set "PY=.ground\Scripts\python.exe"
"%PY%" -c "import cv2" 2>nul && goto decode
if exist "wheels\" (
  "%PY%" -m pip install --no-index --find-links wheels -r requirements.txt || exit /b 1
) else (
  "%PY%" -m pip install -r requirements.txt || exit /b 1
)
:decode
"%PY%" -m tests.check_b02 || exit /b 1
"%PY%" -m tests.check_relay || exit /b 1
if defined VSCMD_VER goto cpp
if exist "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" goto cpp
echo Native bridge tests UNKNOWN - VS 2022 C++ build tools not found
exit /b 2
:cpp
call tests\bridge.cmd || exit /b 1
echo PASS local software checks. Radio and flight status UNKNOWN.
exit /b 0
