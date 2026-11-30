@echo off
cd /d "%~dp0"
set "PY_EXE=python3"
where python3 >nul 2>&1
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Python\bin\python3.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Python\bin\python3.exe"
  ) else (
    set "PY_EXE=python"
  )
)
"%PY_EXE%" app.py
if errorlevel 1 (
  echo.
  echo Nie udalo sie uruchomic aplikacji. Upewnij sie, ze Python 3.10+ jest zainstalowany
  echo i wykonaj: pip install -r requirements.txt
  pause
)
