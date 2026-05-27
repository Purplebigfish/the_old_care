@echo off
setlocal EnableExtensions

rem Prefer project virtualenv if present, allow override via env var.
rem This script can be run from anywhere; paths are resolved relative to this file.

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..") do set "PROJECT_ROOT=%%~fI"

rem Optional override: set OPENBAYES_PYTHON to a full path of python.exe
if defined OPENBAYES_PYTHON (
  if exist "%OPENBAYES_PYTHON%" (
    "%OPENBAYES_PYTHON%" "%SCRIPT_DIR%launch_openbayes.py" %*
    goto :eof
  ) else (
    echo [warn] OPENBAYES_PYTHON is set but not found: "%OPENBAYES_PYTHON%"
  )
)

set "VENV_PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
if exist "%VENV_PYTHON%" (
  "%VENV_PYTHON%" "%SCRIPT_DIR%launch_openbayes.py" %*
  goto :eof
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  rem Note: 'py -3' may bypass any active venv; we only use it as a fallback.
  py -3 "%SCRIPT_DIR%launch_openbayes.py" %*
  goto :eof
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%SCRIPT_DIR%launch_openbayes.py" %*
  goto :eof
)

echo [error] No Python found. Install Python 3 or set OPENBAYES_PYTHON.
exit /b 9009
