@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call :install
set "result=%errorlevel%"
if not "%result%"=="0" echo Setup failed. See README.md and the error above.
if /i not "%~1"=="--no-pause" pause
exit /b %result%

:install
set "python_exe=.venv\Scripts\python.exe"
where uv.exe >nul 2>nul
if not errorlevel 1 (
    if not exist "%python_exe%" uv.exe venv --python 3.11 .venv
    if not exist "%python_exe%" exit /b 1
    uv.exe pip install --python "%python_exe%" --only-binary :all: -r requirements.txt || exit /b 1
) else (
    if not exist "%python_exe%" (
        where py.exe >nul 2>nul
        if not errorlevel 1 (
            py.exe -3 -m venv .venv || exit /b 1
        ) else (
            python.exe -m venv .venv || exit /b 1
        )
    )
    "%python_exe%" -I -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt || exit /b 1
)
"%python_exe%" -I -B check.py
exit /b %errorlevel%
