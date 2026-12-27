$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$statePath = Join-Path (Join-Path $env:TEMP 'Courtly\presentation') 'owned-processes.json'

if (-not (Test-Path $statePath -PathType Leaf)) {
    Write-Host 'No Courtly presentation launcher state was found. No process was stopped.'
    exit 0
}
$state = Get-Content -Raw $statePath | ConvertFrom-Json
if ($state.repositoryRoot -ne $repositoryRoot) {
    throw 'The launcher state belongs to another checkout. No process was stopped.'
}

$backendParents = @($state.processes | Where-Object name -eq 'backend-parent')
foreach ($parent in $backendParents) {
    if ($parent.adopted -eq $true) { continue }
    if (@($state.processes | Where-Object { $_.name -eq 'backend-worker' -and [int]$_.parentPid -eq [int]$parent.pid }).Count -eq 0) {
        $logPath = Join-Path (Join-Path $env:TEMP 'Courtly\presentation\logs') "backend-$($parent.port).stderr.log"
        if (Test-Path $logPath) {
            $workerLine = Get-Content $logPath | Where-Object { $_ -match 'Started server process \[(\d+)\]' } | Select-Object -Last 1
            if ($workerLine -and $workerLine -match 'Started server process \[(\d+)\]') {
                $worker = Get-Process -Id ([int]$Matches[1]) -ErrorAction SilentlyContinue
                if ($worker) {
                    $parentProcess = Get-Process -Id ([int]$parent.pid) -ErrorAction SilentlyContinue
                    if ($parentProcess -and $worker.StartTime -ge $parentProcess.StartTime -and $worker.StartTime -le $parentProcess.StartTime.AddSeconds(10)) {
                        $state.processes += [pscustomobject]@{ name='backend-worker'; pid=$worker.Id; parentPid=[int]$parent.pid; port=[int]$parent.port; path=$worker.Path; startUtcTicks=$worker.StartTime.ToUniversalTime().Ticks }
                    }
                }
            }
        }
    }
}
$blocked = @()
$rank = @{ frontend = 0; 'backend-worker' = 1; 'backend-parent' = 2 }
foreach ($entry in @($state.processes | Sort-Object { $rank[$_.name] })) {
    if ($entry.adopted -eq $true) {
        # Adopted services were started by someone else (e.g. a backend already
        # running on the port). The launcher only borrowed them, so it must never
        # stop them — doing so could terminate an unrelated process or interrupt
        # an active evaluation.
        Write-Host "Left adopted $($entry.name) PID $($entry.pid) running (not launcher-started; not stopped)."
        continue
    }
    $process = Get-Process -Id ([int]$entry.pid) -ErrorAction SilentlyContinue
    if (-not $process) { continue }
    try { $actualPath = $process.Path } catch { $actualPath = $null }
    if (-not $actualPath -or $actualPath -ne $entry.path -or $process.StartTime.ToUniversalTime().Ticks -ne [long]$entry.startUtcTicks) {
        $blocked += "PID $($entry.pid) no longer matches the recorded process identity"
        continue
    }
    $owners = @()
    try { $owners = @(Get-NetTCPConnection -LocalPort ([int]$entry.port) -State Listen -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique) }
    catch {
        $matches = @(netstat -ano -p tcp 2>$null | Select-String -Pattern ":$([int]$entry.port)\s+.*LISTENING")
        foreach ($match in $matches) { if ($match.Line -match '\s+(\d+)\s*$') { $owners += [int]$Matches[1] } }
    }
    if ($entry.name -eq 'backend-parent') {
        $childRecorded = @($state.processes | Where-Object { $_.name -eq 'backend-worker' -and [int]$_.parentPid -eq [int]$entry.pid }).Count -gt 0
        if (-not $childRecorded -and $owners -notcontains [int]$entry.pid) {
            $blocked += "PID $($entry.pid) does not own the port and has no verified backend worker; left running"
            continue
        }
    }
    elseif ($owners -notcontains [int]$entry.pid) {
        $blocked += "PID $($entry.pid) is alive but does not own port $($entry.port); left running"
        continue
    }
    Stop-Process -Id ([int]$entry.pid) -ErrorAction Stop
    for ($attempt = 0; $attempt -lt 10 -and (Get-Process -Id ([int]$entry.pid) -ErrorAction SilentlyContinue); $attempt++) { Start-Sleep -Milliseconds 300 }
    if (Get-Process -Id ([int]$entry.pid) -ErrorAction SilentlyContinue) { $blocked += "PID $($entry.pid) did not exit after the stop request" }
    else { Write-Host "Stopped launcher-owned $($entry.name) PID $($entry.pid) on port $($entry.port)." }
}

if ($blocked.Count -gt 0) {
    throw "Some processes were preserved because ownership could not be verified: $($blocked -join '; '). State retained at $statePath."
}
Remove-Item -LiteralPath $statePath -Force
Write-Host 'Courtly presentation launcher-owned services are stopped. No unidentified process was touched.'
