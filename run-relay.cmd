@echo off
setlocal
cd /d "%~dp0"
if exist ".ground\Scripts\python.exe" goto ready
if defined TS_PYTHON (
  "%TS_PYTHON%" -m venv .ground
) else (
  py -3.12 -m venv .ground 2>nul || python -m venv .ground
)
:ready
set "PY=.ground\Scripts\python.exe"
if not exist "%PY%" exit /b 2
"%PY%" -c "from importlib.metadata import version;assert version('pyserial')=='3.5' and version('pymavlink')=='2.4.50' and version('lxml')=='6.2.1' and version('fastcrc')=='0.5.0'" 2>nul && goto start
if exist "wheels\" (
  "%PY%" -m pip install --no-index --find-links wheels -r requirements-openhd.txt || exit /b 1
) else (
  "%PY%" -m pip install -r requirements-openhd.txt || exit /b 1
)
:start
if "%~1"=="" (
  "%PY%" -m relay --demo --open
) else if /i "%~1"=="--test" (
  "%PY%" -m unittest -v tests.test_openhd tests.test_relay tests.test_hop
) else (
  "%PY%" -m relay %*
)
exit /b %errorlevel%
