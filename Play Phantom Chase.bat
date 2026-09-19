@echo off
rem Phantom Chase: double-click to play.
rem The first time, this finds or installs Python, makes a private environment in
rem .venv-play and installs what the game needs (requirements-play.txt). After
rem that it starts the game straight away.  "Play Phantom Chase.bat" setup-only
rem prepares everything without starting the game.
setlocal
title Phantom Chase
cd /d "%~dp0"

set "VENV=.venv-play"
set "VPY=%VENV%\Scripts\python.exe"
set "MARK=%VENV%\installed-requirements.txt"

if exist "%VPY%" goto have_venv

echo Setting up Phantom Chase for the first time. This takes a minute or two.
echo.
call :find_python
if not defined PY (
    echo Python was not found. Installing Python 3.13 with winget...
    winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements
    call :find_python
)
if not defined PY (
    echo.
    echo Could not find or install Python.
    echo Install Python 3.13 from https://www.python.org/downloads/ , tick "Add python.exe to PATH",
    echo then double-click this file again.
    start "" https://www.python.org/downloads/
    pause
    exit /b 1
)
echo Using %PY%
%PY% -m venv "%VENV%"
if errorlevel 1 (
    echo Could not create the game environment in %VENV%.
    pause
    exit /b 1
)

:have_venv
rem Install, or update when requirements-play.txt has changed since last time
fc /b "requirements-play.txt" "%MARK%" >nul 2>&1
if errorlevel 1 (
    echo Installing what the game needs...
    "%VPY%" -m pip install --disable-pip-version-check --quiet --upgrade pip
    "%VPY%" -m pip install --disable-pip-version-check --quiet -r requirements-play.txt
    if errorlevel 1 (
        echo.
        echo Installing failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
    copy /y "requirements-play.txt" "%MARK%" >nul
    echo Ready.
)

if /i "%~1"=="setup-only" exit /b 0

echo Starting Phantom Chase...
"%VPY%" phantoms_assasin.py
if errorlevel 1 (
    echo.
    echo The game stopped with an error. The message above says what went wrong.
    pause
)
exit /b 0

:find_python
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3" && exit /b 0
python --version >nul 2>&1 && set "PY=python" && exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python313\python.exe""
exit /b 0
