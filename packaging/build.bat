@echo off
REM Build plotSPE into a standalone .exe (Windows). Launches the modern PySide6
REM GUI (the only GUI; the classic tkinter UI was removed and tkinter is not
REM bundled).
REM Usage: double-click this file, or run packaging\build.bat from anywhere.
setlocal
REM %~dp0 is this script's folder (…\packaging\) with a trailing backslash, so
REM the .spec is addressed absolutely and found no matter the current directory.
cd /d "%~dp0.."

python -m pip install --upgrade pyinstaller
python -m PyInstaller --clean --noconfirm "%~dp0plotspe.spec"
if errorlevel 1 (
    echo Build FAILED.
    exit /b 1
)

echo.
echo Done. Output: dist\plotSPE.exe  (windowed, no console)
echo.
echo To bundle gnuplot into the exe, put a gnuplot\ folder with
echo bin\gnuplot.exe in the repo root BEFORE building; the spec picks it up.
endlocal
