<# Quick smoke test for the local 7B evaluator (loopback, authenticated). #>
[CmdletBinding()]
param([int]$Port = 8100)

$key = (Get-Content -LiteralPath (Join-Path $env:USERPROFILE 'courtly-local-eval\evaluator_api_key.txt') -Raw).Trim()
$base = "http://127.0.0.1:$Port"
$auth = @{ Authorization = "Bearer $key" }

Write-Host "1) health ..." -ForegroundColor Cyan
Invoke-RestMethod -Uri "$base/health" -TimeoutSec 5 | ConvertTo-Json -Compress

Write-Host "2) model identity (bearer auth) ..." -ForegroundColor Cyan
(Invoke-RestMethod -Uri "$base/v1/models" -Headers $auth -TimeoutSec 5).data.id

Write-Host "3) bad key must be rejected ..." -ForegroundColor Cyan
try { Invoke-RestMethod -Uri "$base/v1/models" -Headers @{ Authorization = 'Bearer wrong' } -TimeoutSec 5 | Out-Null; "UNEXPECTED: accepted bad key" }
catch { "OK rejected: HTTP $([int]$_.Exception.Response.StatusCode)" }

Write-Host "4) real classification (first call lazy-loads the 7B, ~30-60s) ..." -ForegroundColor Cyan
$body = @{
  model = 'courtly-evaluator-7b'
  messages = @(@{ role = 'user'; content = 'Reply with exactly one word: OK' })
  max_tokens = 8
} | ConvertTo-Json -Depth 6
$sw = [Diagnostics.Stopwatch]::StartNew()
$r = Invoke-RestMethod -Uri "$base/v1/chat/completions" -Method Post -Headers $auth -ContentType 'application/json' -Body $body -TimeoutSec 180
$sw.Stop()
"reply : " + $r.choices[0].message.content.Trim()
"took  : $([math]::Round($sw.Elapsed.TotalSeconds,1))s"
