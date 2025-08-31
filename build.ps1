Write-Host "Building Auto Click TLBB executable..." -ForegroundColor Green
Write-Host ""

# Check if PyInstaller is installed
try {
    python -c "import PyInstaller" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Installing PyInstaller..." -ForegroundColor Yellow
        pip install pyinstaller
        Write-Host ""
    }
} catch {
    Write-Host "Installing PyInstaller..." -ForegroundColor Yellow
    pip install pyinstaller
    Write-Host ""
}

# Clean previous builds
if (Test-Path "dist") {
    Remove-Item -Recurse -Force "dist"
}
if (Test-Path "build") {
    Remove-Item -Recurse -Force "build"
}

# Build the executable
Write-Host "Building executable with PyInstaller..." -ForegroundColor Yellow
pyinstaller autoclick.spec

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Build failed! Please check the error messages above." -ForegroundColor Red
    Read-Host "Press Enter to continue"
    exit 1
}

Write-Host ""
Write-Host "Build completed successfully!" -ForegroundColor Green
Write-Host "Executable location: dist\AutoClickTLBB.exe" -ForegroundColor Cyan
Write-Host ""

# Copy additional files to dist folder
if (Test-Path "readme.md") {
    Copy-Item "readme.md" "dist\"
}
if (Test-Path "config.example.json") {
    Copy-Item "config.example.json" "dist\"
}

Write-Host "Additional files copied to dist folder." -ForegroundColor Green
Write-Host ""
Write-Host "You can now run: dist\AutoClickTLBB.exe" -ForegroundColor Cyan
Read-Host "Press Enter to continue"
