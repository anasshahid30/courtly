<#
.SYNOPSIS
  Stop the local Courtly stack started by start_courtly_local.ps1.

.DESCRIPTION
  Stops the presentation web stack (backend + frontend) and the local 7B
  evaluator, using the existing stop scripts. Ollama (`ollama serve`) is left
  running by default because it is a shared, long-lived service and may be in
  use elsewhere; pass -StopOllama to stop it too.

.PARAMETER EvaluatorPort Local evaluator loopback port (default 8100).
.PARAMETER StopOllama    Also stop the Ollama server.
#>
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)][int]$EvaluatorPort = 8100,
    [switch]$StopOllama
)

$ErrorActionPreference = 'Continue'

Write-Host '=== Stopping Courtly local stack ===' -ForegroundColor Cyan

# Presentation stack (backend + frontend) — honors its own owned-process state.
try { & (Join-Path $PSScriptRoot 'stop_courtly_presentation.ps1') } catch { Write-Warning $_ }

# Local 7B evaluator.
try { & (Join-Path $PSScriptRoot 'stop_local_evaluator.ps1') -Port $EvaluatorPort } catch { Write-Warning $_ }

if ($StopOllama) {
    Write-Host 'Stopping ollama serve ...'
    Get-Process -Name 'ollama' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

Write-Host 'Local stack stopped.' -ForegroundColor Green
