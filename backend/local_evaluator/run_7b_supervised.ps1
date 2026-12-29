# ============================================================================
# Courtly — supervisor for the local 7B evaluator server.
#
# On a 4 GB GPU the 7B cannot reliably release its VRAM in-process (bitsandbytes
# 4-bit weights + Windows/WDDM), so the server EXITS when idle to guarantee the
# GPU is returned to the OS for the 3B hearing model. This supervisor keeps the
# endpoint available by relaunching a fresh server (which holds ~0 VRAM and
# lazy-loads only on the next evaluation). One restart per eval-then-idle cycle;
# no idle churn, because the server only exits after it actually loaded a model.
#
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File run_7b_supervised.ps1
# ============================================================================
# NOT "Stop": serve_local_7b.py writes its normal INFO logs to stderr, and under
# "Stop" the `2>> $ErrLog` redirection turns the first such line into a terminating
# NativeCommandError that would kill this supervisor loop before the server finishes
# booting. The supervisor must survive the child's stderr and only react to its exit.
$ErrorActionPreference = "Continue"

$EvalDir   = Join-Path $HOME "courtly-local-eval"
$KeyFile   = Join-Path $EvalDir "evaluator_api_key.txt"
$Python    = Join-Path $EvalDir ".venv\Scripts\python.exe"
$Server    = Join-Path $PSScriptRoot "serve_local_7b.py"
$LogDir    = Join-Path $EvalDir "logs"
$OutLog    = Join-Path $LogDir "evaluator_server.log"
$ErrLog    = Join-Path $LogDir "evaluator_server.err.log"

if (-not (Test-Path $KeyFile)) { Write-Error "evaluator API key not found at $KeyFile"; exit 2 }
if (-not (Test-Path $Python))  { Write-Error "evaluator venv python not found at $Python"; exit 2 }
$env:COURTLY_EVALUATOR_API_KEY = (Get-Content -Raw $KeyFile).Trim()

Write-Host "[supervisor] starting 7B evaluator supervisor; log=$OutLog"
while ($true) {
    $ts = (Get-Date).ToString("s")
    Add-Content -Path $ErrLog -Value "[$ts] [supervisor] launching 7B evaluator server" -Encoding utf8
    # -I isolates from PYTHON* env and user site; COURTLY_* env still passes through.
    & $Python -I $Server 1>> $OutLog 2>> $ErrLog
    $code = $LASTEXITCODE
    $ts = (Get-Date).ToString("s")
    Add-Content -Path $ErrLog -Value "[$ts] [supervisor] server exited code=$code; relaunching in 1s" -Encoding utf8
    Start-Sleep -Seconds 1
}
