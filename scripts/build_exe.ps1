$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
python -m pip install "pywebview>=5" pyinstaller
python -m PyInstaller `
    --noconfirm `
    --onefile `
    --windowed `
    --name pss-sim `
    --collect-all webview `
    --paths src `
    --add-data "$root/src/pss_sim/desktop.html;pss_sim" `
    --add-data "$root/scenarios;scenarios" `
    --add-data "$root/data/cache;data/cache" `
    --distpath dist `
    --workpath build/pyinstaller `
    --specpath build/pyinstaller `
    scripts/gui_launcher.py
Write-Host "Built: $root/dist/pss-sim.exe"
