@echo off
REM Build plotSPE (Windows): PyInstaller makes the folder dist\plotSPE\ with
REM the window plotSPE.exe and the command line plotspe-cli.exe; it is then
REM packed as dist\plotSPE-<version>-windows.zip and its self-test runs (A050).
REM tkinter is not bundled.
REM Usage: double-click this file, or run packaging\build.bat from anywhere.
REM Exit code: 1 when the build fails, otherwise the self-test's (0 = green).
setlocal
REM %~dp0 is this script's folder (...\packaging\) with a trailing backslash, so
REM the .spec is addressed absolutely and found no matter the current directory.
cd /d "%~dp0.."

REM gnuplot is optional and not bundled unless a gnuplot\ folder with
REM bin\gnuplot.exe is in the repo root (A056): the spec then takes it along.
REM To bundle it, copy an installed gnuplot first, e.g.
REM     xcopy /e /i "C:\Program Files\gnuplot" gnuplot
python packaging\collect_licenses.py --gnuplot

REM Help - Documentation: the HTML handbook goes into the build when it is built
python -c "import sphinx" 2>NUL
if errorlevel 1 (
    echo NOTE: Sphinx is not installed ^(requirements-docs.txt^) - building without the HTML handbook.
) else (
    python docs\handbuch\bauen.py
    if errorlevel 1 echo NOTE: the handbook did not build - the program will say how to build it.
)

python -m pip install --upgrade pyinstaller
python -m PyInstaller --clean --noconfirm "%~dp0plotspe.spec"
if errorlevel 1 (
    echo Build FAILED.
    exit /b 1
)
REM every binary in the program folder has its licence in licenses\README.txt
python packaging\collect_licenses.py --check dist\plotSPE
if errorlevel 1 (
    echo Build FAILED: licences incomplete ^(see above^).
    exit /b 1
)

REM the folder as one zip (a portable program folder once unpacked)
set "PACKAGE="
for /f "delims=" %%z in ('python packaging\make_package.py zip') do set "PACKAGE=%%z"
if not defined PACKAGE (
    echo Packing the zip FAILED.
    exit /b 1
)

echo.
echo Self-test:  dist\plotSPE\plotspe-cli.exe --selftest
dist\plotSPE\plotspe-cli.exe --selftest
set "RESULT=%ERRORLEVEL%"

echo.
echo Done: %PACKAGE%
echo The same program unpacked: dist\plotSPE\  (plotSPE.exe windowed, plotspe-cli.exe with a console)
python packaging\collect_licenses.py --gnuplot
if not "%RESULT%"=="0" echo The self-test found a problem (MISSING above) - the package is built, but check that first.
endlocal & exit /b %RESULT%
