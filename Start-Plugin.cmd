@echo off
setlocal
set "PROJECT_PYTHON=%~dp0..\..\.venv\Scripts\python.exe"
if exist "%PROJECT_PYTHON%" (
  "%PROJECT_PYTHON%" "%~dp0start_plugin.py" %*
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python "%~dp0start_plugin.py" %*
  ) else (
    py -3 "%~dp0start_plugin.py" %*
  )
)
if errorlevel 1 pause
