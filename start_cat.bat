@echo off
setlocal
cd /d "%~dp0"
title Typing Cat
if not exist typing_cat.py goto nofile
rem PySide6 has no build for free-threaded Python (3.13t), 32-bit Python or versions below 3.10.
set "CHECK=import sys,sysconfig; sys.exit(bool(sysconfig.get_config_var('Py_GIL_DISABLED')) or sys.maxsize<2**32 or sys.version_info<(3,10))"
set "FOUND="
set "PYW="
call :scan ready
if not defined PYW call :scan install
if defined PYW goto run
if defined FOUND goto failed
goto nopython

:run
start "" %PYW% typing_cat.py
if exist cat.ico if not exist "Typing Cat.lnk" call :shortcut
exit /b 0

rem A .bat file cannot have its own icon, so make a shortcut that does. The cat runs fine without it.
:shortcut
powershell -NoProfile -Command "$d=[Environment]::CurrentDirectory; $f=[IO.Path]::Combine($d,'Typing Cat.lnk'); try { [IO.File]::WriteAllBytes($f,[byte[]]@()); $k=(New-Object -ComObject Shell.Application).NameSpace($d).ParseName('Typing Cat.lnk').GetLink; $k.Path=[IO.Path]::Combine($d,'start_cat.bat'); $k.WorkingDirectory=$d; $k.SetIconLocation([IO.Path]::Combine($d,'cat.ico'),0); $k.Save() } catch { [IO.File]::Delete($f) }" >nul 2>&1
exit /b

:nopython
echo No usable Python found. Install the normal 64-bit version from
echo https://www.python.org/downloads/ and tick "Add python.exe to PATH",
echo then run this file again. The "free-threaded" version (3.13t) does not work.
pause
exit /b 1

:nofile
echo typing_cat.py is not next to this file.
echo Please extract the whole TypingCat.zip first ^(right-click it, Extract All^),
echo then run start_cat.bat from the extracted folder.
pause
exit /b 1

:failed
echo Install failed. Please screenshot this window.
pause
exit /b 1

rem The cat runs on PySide6 or PyQt6. Only download (about 83 MB) if no Python has either one.
rem Try every Python on this computer: first the py launcher's list, then PATH.
:scan
for /f "tokens=1 delims=[ " %%V in ('py -0 2^>nul') do call :try %1 "py %%V" "pyw %%V"
call :try %1 "python" "pythonw"
exit /b

rem :try ready|install "console command" "windowed command"  -  sets PYW if it works
:try
if defined PYW exit /b
%~2 -c "%CHECK%" >nul 2>&1 || exit /b
set "FOUND=1"
if "%1"=="install" (
    echo First run: installing PySide6 ^(about 83 MB^) with "%~2", please wait...
    %~2 -m pip install PySide6-Essentials
)
%~2 -c "import PySide6.QtWidgets" >nul 2>&1 || %~2 -c "import PyQt6.QtWidgets" >nul 2>&1 || exit /b
set "PYW=%~3"
exit /b
