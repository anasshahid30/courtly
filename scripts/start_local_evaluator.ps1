<#
.SYNOPSIS
  Start the LOCAL 7B evaluator service (loopback, authenticated) using the
  separate evaluator venv. Replaces the Kaggle tunnel for the evaluator.

.DESCRIPTION
  * Generates a strong local API key on first run (stored outside the repo,
    never committed), reused thereafter.
  * Launches serve_local_7b.py bound to 127.0.0.1 with the evaluator venv.
  * Waits for /health. The model itself is LAZY-loaded on the first evaluation
    request and unloaded when idle, so the local 3B keeps the GPU during hearings.

.PARAMETER Port
  Loopback port (default 8100).
#>
[CmdletBinding()]
param([int]$Port = 8100)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$root = Join-Path $env:USERPROFILE 'courtly-local-eval'
$venvPy = Join-Path $root '.venv\Scripts\python.exe'
$serve = Join-Path $repo 'backend\local_evaluator\serve_local_7b.py'
$keyFile = Join-Path $root 'evaluator_api_key.txt'
$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

if (-not (Test-Path $venvPy)) { Write-Error "evaluator venv not found at $venvPy (run the dependency install first)."; exit 2 }
if (-not (Test-Path $serve))  { Write-Error "serve_local_7b.py not found at $serve"; exit 2 }

# Local-only API key (generate once; never printed, never committed).
if (-not (Test-Path $keyFile)) {
  $bytes = New-Object 'System.Byte[]' 32
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  ($bytes | ForEach-Object { $_.ToString('x2') }) -join '' | Set-Content -LiteralPath $keyFile -NoNewline -Encoding ascii
  Write-Host "Generated a new local evaluator API key (stored outside the repo; not shown)."
}
$key = (Get-Content -LiteralPath $keyFile -Raw).Trim()

$env:COURTLY_EVALUATOR_API_KEY = $key
$env:COURTLY_EVALUATOR_PORT = "$Port"
$env:COURTLY_LOCAL_EVAL_DIR = $root
# Evaluation jobs hold and renew a server-side lease, so the model stays resident
# across slow sequential criterion calls. Once the worker releases its lease, a
# short idle window returns GPU memory to the courtroom model promptly. Overridable.
if (-not $env:COURTLY_7B_IDLE_UNLOAD_S) { $env:COURTLY_7B_IDLE_UNLOAD_S = '60' }

# Stop a prior instance on this port, then start fresh.
& (Join-Path $PSScriptRoot 'stop_local_evaluator.ps1') -Port $Port 2>$null | Out-Null

$outLog = Join-Path $logDir 'evaluator_server.log'
# Launch the server UNDER ITS SUPERVISOR (run_7b_supervised.ps1), not directly.
# When idle, serve_local_7b.py intentionally exits to return VRAM to the 3B and
# relies on the supervisor to relaunch a fresh (near-0 VRAM) server that lazy-loads
# on the next evaluation. Launching serve_local_7b.py directly left port $Port dead
# after the first evaluation's idle window, which broke every later evaluation.
$supervisor = Join-Path $repo 'backend\local_evaluator\run_7b_supervised.ps1'
if (-not (Test-Path $supervisor)) { Write-Error "supervisor not found at $supervisor"; exit 2 }
$supOut = Join-Path $logDir 'evaluator_supervisor.out.log'
$supErr = Join-Path $logDir 'evaluator_supervisor.err.log'
Write-Host "Starting local 7B evaluator (supervised) on http://127.0.0.1:$Port (log: $outLog) ..."
$p = Start-Process -FilePath 'powershell.exe' `
     -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$supervisor`"") `
     -PassThru -WindowStyle Hidden `
     -RedirectStandardOutput $supOut -RedirectStandardError $supErr
# Record the SUPERVISOR pid: stop_local_evaluator.ps1 stops this pid first (so no
# relaunch happens) and then kills whatever is bound to the port.
$p.Id | Set-Content -LiteralPath (Join-Path $root 'evaluator_server.pid') -Encoding ascii

# Wait for health.
$ok = $false
for ($i = 0; $i -lt 40; $i++) {
  try { $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3; if ($r.status -eq 'ok') { $ok = $true; break } } catch {}
  Start-Sleep -Milliseconds 500
}
if ($ok) { Write-Host "Local evaluator is UP (model lazy-loads on first request)." -ForegroundColor Green; exit 0 }
else { Write-Warning "Server did not report healthy yet; check $outLog"; exit 1 }
