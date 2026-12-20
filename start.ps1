# Khet Rakhwala: sets up on the first run, then starts the app.
#   powershell -ExecutionPolicy Bypass -File .\start.ps1          tonight's real forecast
#   powershell -ExecutionPolicy Bypass -File .\start.ps1 -Demo    replay of the January 2023 frost
param([switch]$Demo)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$model = if ($env:PAALA_MODEL) { $env:PAALA_MODEL } else { 'gemma4:e2b' }
$python = '.\.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host 'First run: creating the Python environment...'
    # A registered Python can be missing from disk, so test each one by running it.
    $made = $false
    foreach ($try in @('py -3.11', 'py -3.12', 'py -3.13', 'python')) {
        $exe, $arg = $try -split ' '
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $extra = @($arg | Where-Object { $_ })
        try { & $exe @extra -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>$null } catch { continue }
        if ($LASTEXITCODE -ne 0) { continue }
        & $exe @extra -m venv .venv
        if ($LASTEXITCODE -eq 0) { $made = $true; break }
    }
    if (-not $made) { throw 'Python 3.10 or newer is needed: https://www.python.org/downloads/' }
}
& $python -c 'import strands, ollama, fastapi, uvicorn, tzdata' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing packages...'
    & $python -m pip install -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
}

if (Get-Command ollama -ErrorAction SilentlyContinue) {
    try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 }
    catch {
        Write-Host 'Starting Ollama...'
        Start-Process ollama -ArgumentList 'serve' -WindowStyle Hidden
        for ($i = 0; $i -lt 30; $i++) {
            try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; break } catch { Start-Sleep 1 }
        }
    }
    $names = (Invoke-RestMethod 'http://127.0.0.1:11434/api/tags').models.name
    if ($names -notcontains $model) {
        Write-Host "Downloading the model $model (once)..."
        ollama pull $model
    }
} else {
    Write-Warning 'Ollama is not installed (https://ollama.com/download). The app will understand keywords only.'
}

$port = if ($env:PORT) { $env:PORT } else { '8000' }
$url = "http://localhost:$port/?demo=$([int][bool]$Demo)"
Write-Host ''
Write-Host "Open in Microsoft Edge:  $url" -ForegroundColor Green
Write-Host 'Wait for "Model ... ready" below before you speak. Stop with Ctrl+C.'
$env:PYTHONUTF8 = '1'
& $python -m paala.server
