@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=%~dp0src
set "PY="
for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY set "PY=%%P"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python314\python.exe" set "PY=%LocalAppData%\Programs\Python\Python314\python.exe"
if not defined PY if exist "C:\Python314\python.exe" set "PY=C:\Python314\python.exe"
if not defined PY set "PY=py"
"%PY%" -m loq_screen_rgb --tray --preview %*
if errorlevel 1 pause
