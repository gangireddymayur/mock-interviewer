# Start Mock Interviewer on Windows: makes sure Ollama is running, starts the server and opens the browser.
# Easiest: double-click start.bat.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$port = if ($env:PORT) { $env:PORT } else { "8000" }

if (-not (Test-Path .\.venv\Scripts\uvicorn.exe)) { Write-Host "Not installed yet. Double-click install.bat first."; Read-Host "Press Enter to close"; exit 1 }

function Ollama-Up { try { ollama list *> $null; return ($LASTEXITCODE -eq 0) } catch { return $false } }
if (-not (Ollama-Up)) {
  Write-Host "Starting Ollama..."
  Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
  for ($i = 0; $i -lt 30 -and -not (Ollama-Up); $i++) { Start-Sleep 1 }
}

$url = "http://127.0.0.1:$port"
Write-Host "Mock Interviewer: $url   (close this window to stop)"
Start-Job -ScriptBlock { param($u) Start-Sleep 4; Start-Process $u } -ArgumentList $url | Out-Null
.\.venv\Scripts\uvicorn.exe app.api:app --host 127.0.0.1 --port $port
