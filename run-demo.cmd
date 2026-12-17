@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto ready
if defined TS_PYTHON (
  "%TS_PYTHON%" -m venv .venv
) else (
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
)
:ready
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto missing
"%PY%" -c "import sys,struct;sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)" || goto missing
"%PY%" -c "import serial, numpy, cv2, lupa.lua52;from importlib.metadata import version;assert all(version(k)==v for k,v in [('pyserial','3.5'),('lupa','2.8'),('numpy','2.5.5'),('opencv-python-headless','5.1.0.95')])" 2>nul && goto run
if exist "wheels\" (
  "%PY%" -m pip install --no-index --find-links wheels -r requirements.txt || exit /b 1
) else (
  "%PY%" -m pip install -r requirements.txt || exit /b 1
)
:run
if /i "%~1"=="--test" (
  "%PY%" -m unittest -v tests.test_bridge elrs_demo.test_exhibit tests.test_forwarding
) else (
  "%PY%" -m elrs_demo --open %*
)
exit /b %errorlevel%
:missing
echo Python 3.12 x64 required. Set TS_PYTHON to its full path and retry in a fresh folder.
exit /b 2
