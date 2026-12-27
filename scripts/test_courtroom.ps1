<# Quick courtroom smoke test: drives the real backend API with a DISPOSABLE
   account and exercises a genuine 3B simulation response (judge).
   Needs the backend running (scripts\start_courtly_local.ps1) + Ollama 3B. #>
[CmdletBinding()]
param(
    [int]$Port = 8001,
    [string]$CaseSlug = 'level2_caldera_medical_supply'
)

$ErrorActionPreference = 'Stop'
$base = "http://127.0.0.1:$Port/api/v1"
$email = "courtroom_test_$([guid]::NewGuid().ToString('N').Substring(0,8))@example.com"
$pass = 'StrongPassword123!'

function Post($path, $body, $token) {
    $h = @{}
    if ($token) { $h['Authorization'] = "Bearer $token" }
    Invoke-RestMethod -Uri "$base$path" -Method Post -Headers $h -ContentType 'application/json' `
        -Body ($body | ConvertTo-Json -Depth 8) -TimeoutSec 120
}

Write-Host "1) register disposable account ($email) ..." -ForegroundColor Cyan
Post '/auth/register' @{ email = $email; password = $pass; full_name = 'Test Advocate' } $null | Out-Null

Write-Host "2) login ..." -ForegroundColor Cyan
$token = (Post '/auth/login' @{ email = $email; password = $pass } $null).access_token
"   got token: $($token.Substring(0,12))..."

Write-Host "3) create session (case: $CaseSlug) ..." -ForegroundColor Cyan
$session = Post '/sessions' @{ case_slug = $CaseSlug } $token
$sid = $session.id
"   session id: $sid"

Write-Host "4) submit a student opening turn ..." -ForegroundColor Cyan
$turn = Post "/sessions/$sid/turns" @{ text = 'May it please the court, the plaintiff is ready for opening statements and will show a deliberate breach of section 4.2.' } $token
"   turn #$($turn.sequence_no) recorded as '$($turn.speaker_type)'"

Write-Host "5) genuine 3B JUDGE response (via Ollama, ~10-25s) ..." -ForegroundColor Cyan
$sw = [Diagnostics.Stopwatch]::StartNew()
$judge = Post "/sessions/$sid/judge/respond" @{} $token
$sw.Stop()
$text = if ($judge.text) { $judge.text } elseif ($judge.content) { $judge.content } else { ($judge | ConvertTo-Json -Compress) }
"   judge: " + $text.Substring(0, [Math]::Min(300, $text.Length))
"   took : $([math]::Round($sw.Elapsed.TotalSeconds,1))s"

Write-Host "`nOK - courtroom API + 3B simulation are working." -ForegroundColor Green
Write-Host "(Disposable account $email; a full 6-stage hearing + 7B evaluation is driven in the browser.)" -ForegroundColor DarkGray
