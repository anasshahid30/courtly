<#
.SYNOPSIS
  One-command local Courtly launch: Ollama (3B simulation) + local 7B evaluator
  (loopback, authenticated, lazy-loaded) + the presentation web stack.

.DESCRIPTION
  Composes the existing, tested scripts rather than duplicating their logic:
    1. Ensures `ollama serve` is running and the simulation 3B model is present.
    2. Starts the local 7B evaluator via start_local_evaluator.ps1
       (the 7B model itself lazy-loads on the first evaluation request and
       idle-unloads afterwards, so the 3B keeps the GPU during hearings).
    3. Starts the backend + frontend via start_courtly_presentation.ps1,
       which reads backend/.env (EVALUATOR_MODE=criterion_7b + evaluator wiring).

  Fully offline: no Kaggle, Hugging Face, or cloud calls. The evaluator API key
  lives outside the repo and is never printed. This launcher does NOT modify the
  protected presentation launcher; it only calls it.

.PARAMETER BackendPort   Backend port (default 8001).
.PARAMETER FrontendPort  Frontend port (default 3000).
.PARAMETER EvaluatorPort Local evaluator loopback port (default 8100).
.PARAMETER Build         Force a fresh production build of the frontend.
#>
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)][int]$BackendPort = 8001,
    [ValidateRange(1, 65535)][int]$FrontendPort = 3000,
    [ValidateRange(1, 65535)][int]$EvaluatorPort = 8100,
    [switch]$Build
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot

Write-Host '=== Courtly local stack ===' -ForegroundColor Cyan

# --- 1. Ollama (3B simulation model) ---------------------------------------
$ollamaUp = $false
try { Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $ollamaUp = $true } catch {}
if (-not $ollamaUp) {
    $ollama = Get-Command ollama.exe -ErrorAction SilentlyContinue
    if (-not $ollama) { Write-Error 'Ollama is not installed / not on PATH. Install Ollama, then re-run.'; exit 2 }
    Write-Host 'Starting ollama serve ...'
    Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Hidden | Out-Null
    for ($i = 0; $i -lt 40; $i++) {
        try { Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $ollamaUp = $true; break } catch {}
        Start-Sleep -Milliseconds 500
    }
}
if (-not $ollamaUp) { Write-Error 'Ollama did not become reachable on 11434.'; exit 1 }

$tags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5
$models = @($tags.models | ForEach-Object { $_.name })
$has3b = @($models | Where-Object { $_ -like 'courtly-simulation-3b*' -or $_ -like 'qwen2.5:3b*' }).Count -gt 0
if (-not $has3b) {
    Write-Error "The simulation 3B model is not installed in Ollama. Present models: $($models -join ', ')"
    exit 2
}
Write-Host "Ollama is UP; simulation 3B present." -ForegroundColor Green

# --- 2. Local 7B evaluator (lazy) ------------------------------------------
# Do NOT trust $LASTEXITCODE after a .ps1 call: PowerShell leaves it at the exit
# code of the last *native* command, so a child script whose success path runs no
# native exe (and historically did not `exit 0`) leaves a stale, possibly non-zero
# value behind. That is the reported "evaluator healthy, then startup error" bug.
# Reset it, then confirm the evaluator by probing its health endpoint directly.
$global:LASTEXITCODE = 0
& (Join-Path $PSScriptRoot 'start_local_evaluator.ps1') -Port $EvaluatorPort
$evaluatorStartExit = $LASTEXITCODE
$evaluatorUp = $false
for ($i = 0; $i -lt 10; $i++) {
    try { $er = Invoke-RestMethod -Uri "http://127.0.0.1:$EvaluatorPort/health" -TimeoutSec 3; if ($er.status -eq 'ok') { $evaluatorUp = $true; break } } catch {}
    Start-Sleep -Milliseconds 500
}
if (-not $evaluatorUp) {
    Write-Error "Local evaluator did not report healthy on http://127.0.0.1:$EvaluatorPort (start-script exit code: $evaluatorStartExit)."
    exit 1
}
Write-Host "Local 7B evaluator is UP on http://127.0.0.1:$EvaluatorPort (model lazy-loads on first evaluation)." -ForegroundColor Green

# --- 3. Presentation web stack (backend + frontend) ------------------------
$presArgs = @{ BackendPort = $BackendPort; FrontendPort = $FrontendPort }
if ($Build) { $presArgs['Build'] = $true }
& (Join-Path $PSScriptRoot 'start_courtly_presentation.ps1') @presArgs

Write-Host ''
Write-Host "Courtly is live:  http://127.0.0.1:$FrontendPort" -ForegroundColor Green
Write-Host "Backend API:      http://127.0.0.1:$BackendPort" -ForegroundColor Green
Write-Host "Evaluator (7B):   http://127.0.0.1:$EvaluatorPort  (model lazy-loads on first evaluation)" -ForegroundColor Green
Write-Host "Shut down with:   scripts\stop_courtly_local.ps1" -ForegroundColor DarkGray

# Return a deterministic success code so the .bat wrapper's ERRORLEVEL is reliable
# (a leaked native exit code from a composed script must not look like failure).
exit 0
