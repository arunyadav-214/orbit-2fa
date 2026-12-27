@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYRUN="
py -3 -I -S -B -c "import sys,tkinter;assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PYRUN=py -3"
if defined PYRUN goto ready
python -I -S -B -c "import sys,tkinter;assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 set "PYRUN=python"
if defined PYRUN goto ready
echo Orbit needs Python 3.10 or newer, including Tcl/Tk.
echo Get Python for Windows from https://www.python.org/downloads/windows/
echo Include the Python launcher or add Python to PATH, then try again.
popd
pause
exit /b 1
:ready
if /i "%~1"=="--test" goto test
%PYRUN% -B -E -s -S -c "import pathlib,subprocess,sys; p=pathlib.Path(sys.executable).with_name('pythonw.exe'); subprocess.Popen([str(p) if p.exists() else sys.executable, '-B','-E','-s','-S',str(pathlib.Path('orbit.py').resolve())],creationflags=subprocess.CREATE_NO_WINDOW)"
if not errorlevel 1 goto success
echo Could not start Orbit. Open this folder in a terminal and run python orbit.py
pause
popd
exit /b 1
:test
%PYRUN% -B -E -s -S -m unittest discover -s tests -v
set "RESULT=%errorlevel%"
popd
exit /b %RESULT%
:success
popd
exit /b 0
