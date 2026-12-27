<#
.SYNOPSIS
  Stop the local 7B evaluator service (frees its VRAM/RAM). Safe to run anytime.
#>
[CmdletBinding()]
param([int]$Port = 8100)
$ErrorActionPreference = 'SilentlyContinue'
$root = Join-Path $env:USERPROFILE 'courtly-local-eval'
$pidFile = Join-Path $root 'evaluator_server.pid'

$stopped = $false
if (Test-Path $pidFile) {
  $procId = (Get-Content -LiteralPath $pidFile -Raw).Trim()
  if ($procId -match '^\d+$') {
    $p = Get-Process -Id ([int]$procId) -ErrorAction SilentlyContinue
    if ($p) { Stop-Process -Id $p.Id -Force; $stopped = $true }
  }
  Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}
# Fallback: any python process bound to the port.
try {
  $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  foreach ($c in $conns) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue; $stopped = $true }
} catch {}
if ($stopped) { Write-Host "Local evaluator stopped." } else { Write-Host "No local evaluator was running on port $Port." }
