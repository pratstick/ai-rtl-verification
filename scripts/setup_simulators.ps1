# Environment and Simulator Setup Script for Windows
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " Setting up Icarus Verilog and Simulation Environment" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Check if iverilog already exists
$iverilogPath = Get-Command iverilog -ErrorAction SilentlyContinue
if ($iverilogPath) {
    Write-Host "[OK] iverilog is already in PATH: $($iverilogPath.Source)" -ForegroundColor Green
    exit 0
}

# 2. Check MSYS2
$msysPacman = "C:\msys64\usr\bin\pacman.exe"
$msysBash   = "C:\msys64\usr\bin\bash.exe"

if (Test-Path $msysPacman) {
    Write-Host "[MSYS2 Found] Installing mingw-w64-ucrt-x86_64-iverilog..." -ForegroundColor Yellow
    & $msysBash -lc "pacman -S --noconfirm --needed mingw-w64-ucrt-x86_64-iverilog mingw-w64-ucrt-x86_64-verilator"
    
    if (Test-Path "C:\msys64\ucrt64\bin\iverilog.exe") {
        Write-Host "[OK] iverilog installed successfully in C:\msys64\ucrt64\bin!" -ForegroundColor Green
        Write-Host "To add to current session PATH, run:" -ForegroundColor Yellow
        Write-Host '$env:Path += ";C:\msys64\ucrt64\bin"' -ForegroundColor White
    }
} else {
    Write-Host "[INFO] MSYS2 not detected at C:\msys64." -ForegroundColor Yellow
    Write-Host "You can install Icarus Verilog via winget or chocolatey:" -ForegroundColor Yellow
    Write-Host "  winget install IcarusVerilog" -ForegroundColor White
}
