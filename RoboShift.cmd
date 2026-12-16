@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -B -I -c "import sys; sys.exit(not ((3,10) <= sys.version_info[:2] <= (3,13)))" >nul 2>&1
    if not errorlevel 1 goto local
)
where.exe /q py.exe
if not errorlevel 1 goto launcher
where.exe /q python.exe
if not errorlevel 1 goto pathpython
echo RoboShift requires Python 3.10-3.13. Download Python from https://www.python.org/downloads/
set "rc=1"
goto finish

:local
".venv\Scripts\python.exe" -B -E -X utf8 bootstrap.py %*
goto result

:launcher
py -3 -B -E -X utf8 bootstrap.py %*
goto result

:pathpython
python -B -E -X utf8 bootstrap.py %*

:result
set "rc=%errorlevel%"
:finish
popd
if not "%rc%"=="0" if not defined ROBOSHIFT_NO_PAUSE pause
exit /b %rc%
