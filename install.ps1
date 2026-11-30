# Mock Interviewer installer for Windows (PowerShell).
# Easiest: double-click install.bat. Or run:  powershell -ExecutionPolicy Bypass -File install.ps1 [-Small]
#
# What it does, step by step:
#   1. checks Python 3.11+ (offers to install it with winget)
#   2. checks Ollama (offers to install it with winget) and starts it
#   3. picks a model for your memory (qwen3:8b with 16 GB+ RAM, qwen3:4b below) and downloads it
#   4. creates a Python environment in .venv and installs the packages
#   5. downloads the natural interviewer voice (about 120 MB)
param([switch]$Small)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($t) { Write-Host "`n$t" -ForegroundColor White }
function Ok($t) { Write-Host "  OK  $t" -ForegroundColor Green }
function Fail($t) { Write-Host "`n  $t`n" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
function Ask($q) { $a = Read-Host "  $q [Y/n]"; return ($a -eq "" -or $a -match "^[Yy]") }
function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") }

Step "1/5  Python"
function Find-Python {
  foreach ($c in @(@("py", "-3.13"), @("py", "-3.12"), @("py", "-3.11"), @("python"))) {
    try {
      $exe = $c[0]; $rest = $c[1..($c.Length - 1)]
      & $exe @rest -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) { return , $c }
    } catch {}
  }
  return $null
}
$py = Find-Python
if (-not $py) {
  if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask "Python 3.11+ isn't installed. Install Python 3.12 with winget?")) {
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    Refresh-Path
    $py = Find-Python
  }
  if (-not $py) { Fail "Install Python 3.12 from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run install.bat again." }
}
$pyExe = $py[0]; $pyArgs = @(); if ($py.Length -gt 1) { $pyArgs = $py[1..($py.Length - 1)] }
Ok (& $pyExe @pyArgs --version)

Step "2/5  Ollama (runs the AI models on this computer)"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
  if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask "Ollama isn't installed. Install it with winget?")) {
    winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    Refresh-Path
  }
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Fail "Download Ollama from https://ollama.com/download, install it, then run install.bat again." }
}
function Ollama-Up { try { ollama list *> $null; return ($LASTEXITCODE -eq 0) } catch { return $false } }
if (-not (Ollama-Up)) {
  Write-Host "  Starting Ollama..."
  Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
  for ($i = 0; $i -lt 30 -and -not (Ollama-Up); $i++) { Start-Sleep 1 }
  if (-not (Ollama-Up)) { Fail "Ollama didn't start. Open the Ollama app from the Start menu, then run install.bat again." }
}
Ok "Ollama is running"

Step "3/5  AI models"
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$model = "qwen3:8b"
if ($Small -or $ramGb -lt 15) { $model = "qwen3:4b" }
Write-Host "  This computer has $ramGb GB of memory, so the interviewer will use $model."
ollama pull $model
if ($LASTEXITCODE -ne 0) { Fail "Couldn't download $model. Check your internet connection and run install.bat again." }
ollama pull nomic-embed-text
$envLines = @(); if (Test-Path .env) { $envLines = Get-Content .env | Where-Object { $_ -notmatch "^MODEL=" } }
$envLines + "MODEL=$model" | Set-Content .env -Encoding ascii
Ok "Models ready ($model, nomic-embed-text)"

Step "4/5  Python packages (a few minutes the first time)"
if (-not (Test-Path .venv)) { & $pyExe @pyArgs -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --quiet --upgrade pip
.\.venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "Installing the Python packages failed (see the message above)." }
Ok "Packages installed in .venv"

Step "5/5  Interviewer voice"
New-Item -ItemType Directory -Force -Path data\models | Out-Null
$base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
foreach ($f in @("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")) {
  if (Test-Path "data\models\$f") { Write-Host "  have $f" } else {
    Write-Host "  downloading $f..."
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest -Uri "$base/$f" -OutFile "data\models\$f"
  }
}
Ok "Voice ready"

Write-Host "`nAll set. Start the app any time by double-clicking start.bat" -ForegroundColor Green
Write-Host "It opens http://127.0.0.1:8000 in your browser (Chrome or Edge for the microphone).`n"
Read-Host "Press Enter to close"
