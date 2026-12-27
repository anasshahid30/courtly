<#
.SYNOPSIS
  One-command wiring of the Kaggle-served 7B evaluator endpoint into Courtly.

.DESCRIPTION
  After you start the Kaggle interactive GPU session and it prints the cloudflared
  tunnel URL, run this with that URL. It:
    1. Upserts the four LLM_EVALUATOR_* / EVALUATOR_MODE keys in backend/.env
       (never touching or printing LLM_EVALUATOR_API_KEY), keeping a timestamped backup.
    2. Restarts the backend so it picks up the new endpoint.
    3. Runs the live acceptance probe (verify_evaluator_endpoint.py).
    4. Only flips EVALUATOR_MODE=criterion_7b when -Activate is passed AND the probe passes.

  This removes the manual .env editing that had to be repeated every session
  (the quick-tunnel URL changes on every Kaggle relaunch).

.PARAMETER Url
  The cloudflared tunnel base URL printed by the serving notebook, with or without /v1.

.PARAMETER Activate
  Set EVALUATOR_MODE=criterion_7b (only applied if the live probe passes). Omit to keep
  the current mode and just refresh the endpoint (safe, no activation).

.PARAMETER NoRestart
  Skip the backend restart (use if the backend is not currently running).

.EXAMPLE
  .\scripts\configure-evaluator-endpoint.ps1 -Url https://abc-def.trycloudflare.com -Activate
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string]$Url,
  [switch]$Activate,
  [switch]$NoRestart
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $repo 'backend\.env'
if (-not (Test-Path $envPath)) { Write-Error "backend/.env not found at $envPath"; exit 2 }

# Normalise URL -> .../v1
$base = $Url.Trim().TrimEnd('/')
if ($base -notmatch '^https://') { Write-Error "Endpoint must be https:// (got '$base')"; exit 2 }
if ($base -notmatch '/v1$') { $base = "$base/v1" }

# Backup
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item $envPath "$envPath.bak.$stamp"
Write-Host "Backed up backend/.env -> .env.bak.$stamp"

# Idempotent upsert (preserves every other line, including the API key, verbatim)
$desired = [ordered]@{
  'LLM_EVALUATOR_PROVIDER' = 'openai_compatible'
  'LLM_EVALUATOR_BASE_URL' = $base
  'LLM_EVALUATOR_MODEL'    = 'courtly-evaluator-7b'
}
if ($Activate) { $desired['EVALUATOR_MODE'] = 'criterion_7b' }

$lines = [System.Collections.Generic.List[string]]::new()
Get-Content -LiteralPath $envPath | ForEach-Object { $lines.Add($_) }
foreach ($k in $desired.Keys) {
  $v = $desired[$k]; $found = $false
  for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match "^\s*$([regex]::Escape($k))\s*=") { $lines[$i] = "$k=$v"; $found = $true; break }
  }
  if (-not $found) { $lines.Add("$k=$v") }
}
Set-Content -LiteralPath $envPath -Value $lines -Encoding utf8
# Report keys set WITHOUT echoing the base URL token-by-token is fine; URL is not a secret.
Write-Host "Updated: $($desired.Keys -join ', ')  (API key left untouched)"

# Restart backend
if (-not $NoRestart) {
  $stop  = Join-Path $repo 'scripts\stop_courtly_presentation.ps1'
  $start = Join-Path $repo 'scripts\start_courtly_presentation.ps1'
  if ((Test-Path $stop) -and (Test-Path $start)) {
    Write-Host "Restarting presentation stack..."
    & powershell -NoProfile -ExecutionPolicy Bypass -File $stop  | Out-Null
    & powershell -NoProfile -ExecutionPolicy Bypass -File $start | Out-Null
    Start-Sleep -Seconds 6
  } else {
    Write-Warning "Launcher scripts not found; skipping restart."
  }
}

# Live acceptance probe
$probe = Join-Path $repo 'scripts\verify_evaluator_endpoint.py'
Write-Host "`nRunning live acceptance probe against $base ..."
& python -I $probe $base
$probeExit = $LASTEXITCODE

if ($Activate -and $probeExit -ne 0) {
  Write-Warning "Probe FAILED - reverting EVALUATOR_MODE to legacy (not activating 7B)."
  $lines2 = Get-Content -LiteralPath $envPath
  for ($i = 0; $i -lt $lines2.Count; $i++) {
    if ($lines2[$i] -match '^\s*EVALUATOR_MODE\s*=') { $lines2[$i] = 'EVALUATOR_MODE=legacy' }
  }
  Set-Content -LiteralPath $envPath -Value $lines2 -Encoding utf8
  if (-not $NoRestart) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'scripts\stop_courtly_presentation.ps1')  | Out-Null
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'scripts\start_courtly_presentation.ps1') | Out-Null
  }
}

if ($probeExit -eq 0) {
  Write-Host "`nENDPOINT READY." -ForegroundColor Green
  if ($Activate) { Write-Host "7B evaluator ACTIVE (EVALUATOR_MODE=criterion_7b)." }
  else { Write-Host "Endpoint refreshed. Re-run with -Activate to switch EVALUATOR_MODE=criterion_7b." }
} else {
  Write-Host "`nENDPOINT NOT READY - see probe output above. 7B NOT activated." -ForegroundColor Yellow
}
exit $probeExit
