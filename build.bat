@echo off
echo Building Auto Click TLBB executable...
echo.

REM Check if PyInstaller is installed
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
    echo.
)

REM Clean previous builds
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"

REM Build the executable
echo Building executable with PyInstaller...
pyinstaller autoclick.spec

if errorlevel 1 (
    echo.
    echo Build failed! Please check the error messages above.
    pause
    exit /b 1
)

echo.
echo Build completed successfully!
echo Executable location: dist\AutoClickTLBB.exe
echo.

REM Copy additional files to dist folder
if exist "readme.md" copy "readme.md" "dist\"
if exist "config.example.json" copy "config.example.json" "dist\"

echo Additional files copied to dist folder.
echo.
echo You can now run: dist\AutoClickTLBB.exe
pause
