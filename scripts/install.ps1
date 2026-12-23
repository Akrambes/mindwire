# Installs a private Python with everything the app needs into the "runtime"
# folder, and prepares the settings.
# Nothing needs administrator rights. Safe to run again: existing settings are kept.
#
#   install.cmd                      normal install
#   install.cmd -Cpu                 ignore the graphics card
#   install.cmd -Model medium.en     download another speech model
param(
    [switch]$Cpu,
    [string]$Model
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Write-Step($text) { Write-Host "`n== $text" -ForegroundColor Green }
function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }

# --- Private Python ------------------------------------------------------------
# Packages go straight into this copy instead of a virtual environment: Smart App
# Control blocks the unsigned python.exe that uv creates in virtual environments.
Write-Step 'Python'
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
    throw "uv was not found. Run 'winget install astral-sh.uv', open a new window, and run install.cmd again."
}
function Find-Python {
    Get-ChildItem -Path (Join-Path $root 'runtime') -Directory -Filter 'cpython-*' -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName 'python.exe' } | Where-Object { Test-Path $_ } | Select-Object -First 1
}
$python = Find-Python
if (-not $python) {
    & $uv python install 3.11 --install-dir runtime --no-bin --no-registry; Assert-Ok 'Installing Python'
    $python = Find-Python
}
if (-not $python) { throw 'Python was installed but could not be found in the runtime folder.' }

# --- Packages -----------------------------------------------------------------
$gpu = -not $Cpu -and [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
$packages = @('-e', '.')
if ($gpu) { $packages += 'nvidia-cuda-runtime-cu12', 'nvidia-cublas-cu12', 'nvidia-cudnn-cu12' }
Write-Step ('Packages' + $(if ($gpu) { ' (with NVIDIA support, about 1.2 GB)' } else { ' (processor only)' }))
& $uv pip install --python $python --break-system-packages @packages
Assert-Ok 'Installing packages'

# --- Speech model -------------------------------------------------------------
if (-not $Model) { $Model = if ($gpu) { 'large-v3-turbo' } else { 'small.en' } }
Write-Step "Speech model: $Model"
& $python -c "import sys; from faster_whisper import download_model; download_model(sys.argv[1])" $Model
Assert-Ok 'Downloading the speech model'

# --- Self-corrections (optional, needs Ollama) --------------------------------
Write-Step 'Self-corrections (optional)'
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if ($ollama) {
    & $ollama pull llama3.2:3b
    if ($LASTEXITCODE -ne 0) { $ollama = $null; Write-Host 'Could not get the Ollama model; self-corrections stay off.' }
} else {
    Write-Host 'Ollama is not installed, so "Monday, sorry, Tuesday" is typed as spoken.'
    Write-Host 'To add it later: install Ollama from https://ollama.com and run install.cmd again.'
}

# --- Settings -----------------------------------------------------------------
Write-Step 'Settings'
$folder = Join-Path $env:APPDATA 'whisperkey'
$settings = Join-Path $folder 'user_settings.yaml'
if (Test-Path $settings) {
    Write-Host "Kept your existing settings: $settings"
    # Ollama was added after the first install: switch self-corrections on.
    $text = [IO.File]::ReadAllText($settings)
    if ($ollama -and $text -match 'enabled: false(\s+# self-corrections)') {
        [IO.File]::WriteAllText($settings, ($text -replace 'enabled: false(\s+# self-corrections)', 'enabled: true$1'))
        Write-Host 'Self-corrections are now on.'
    }
} else {
    New-Item -ItemType Directory -Force $folder | Out-Null
    $text = [IO.File]::ReadAllText((Join-Path $root 'config\settings.example.yaml'))
    $text = $text.Replace('model: large-v3-turbo', "model: $Model")
    if (-not $gpu) { $text = $text.Replace('device: cuda', 'device: cpu').Replace('gpu: complete', 'gpu: skipped') }
    if (-not $ollama) { $text = $text.Replace('enabled: true  # self-corrections', 'enabled: false  # self-corrections') }
    [IO.File]::WriteAllText($settings, $text)
    Write-Host "Created: $settings"
}

Write-Host "`nDone. Double-click start.cmd to begin." -ForegroundColor Green
