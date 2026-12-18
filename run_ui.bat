@echo off
setlocal
cd /d "%~dp0"
set "PYW="
for /f "delims=" %%P in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%P"
if not defined PYW if exist "%LocalAppData%\Programs\Python\Python314\pythonw.exe" set "PYW=%LocalAppData%\Programs\Python\Python314\pythonw.exe"
if not defined PYW if exist "C:\Python314\pythonw.exe" set "PYW=C:\Python314\pythonw.exe"
if not defined PYW set "PYW=pyw"
start "" /B "%PYW%" "%~dp0launch_tray.pyw" --tray --gui %*
