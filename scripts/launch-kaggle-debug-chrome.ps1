<#
Launches a DEDICATED, debuggable Chrome instance for Chrome DevTools MCP automation.
- Uses a separate user-data-dir so it never touches your normal browsing profile.
- Opens the Courtly 7B serving notebook so you only need to log into Kaggle once in it.
- Idempotent: if the debug endpoint is already up, it does nothing.
This must be RUNNING before you (re)start the Claude Code session, so the MCP server can attach.
#>
param([int]$Port = 9222)

$ErrorActionPreference = 'Stop'
$chrome = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
if (-not (Test-Path $chrome)) { throw "Chrome not found at $chrome" }
$profileDir = Join-Path $env:USERPROFILE '.claude\chrome-kaggle-profile'
$notebook = 'https://www.kaggle.com/code/hajrashahbaz/serve-7b-adapter'

# Idempotent: already running?
try {
    $v = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/version" -TimeoutSec 3
    Write-Host "Debug Chrome already live on :$Port  ($($v.Browser))" -ForegroundColor Green
    exit 0
} catch { }

New-Item -ItemType Directory -Force -Path $profileDir | Out-Null

# Single-string ArgumentList is passed verbatim, so embedded quotes survive the space in the path.
$argline = "--remote-debugging-port=$Port --user-data-dir=`"$profileDir`" --no-first-run --no-default-browser-check --new-window `"$notebook`""
Start-Process -FilePath $chrome -ArgumentList $argline | Out-Null

# Wait for the CDP endpoint to come up.
$ok = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 700
    try {
        $v = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/version" -TimeoutSec 2
        Write-Host "Debug Chrome is live on :$Port  ($($v.Browser))" -ForegroundColor Green
        $ok = $true; break
    } catch { }
}
if (-not $ok) { throw "Debug Chrome did not expose the CDP endpoint on :$Port. Close ALL Chrome windows and run this again." }
Write-Host "Profile: $profileDir"
Write-Host "Now log into Kaggle in that window, then (re)start the Claude Code session."
