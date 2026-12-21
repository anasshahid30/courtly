param(
    [ValidateRange(1, 65535)]
    [int]$Port = 3000
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$nextPackagePath = Join-Path $repositoryRoot 'node_modules\next\package.json'

if (-not (Test-Path $nextPackagePath -PathType Leaf)) {
    throw 'Frontend dependencies are missing. From the merged checkout root, run npm ci.'
}

$nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $nodeCommand -or -not $npmCommand) {
    throw 'Node.js and npm.cmd must be available on PATH.'
}

$nodeVersion = & $nodeCommand.Source --version
if ($LASTEXITCODE -ne 0) {
    throw 'Node.js could not report its version.'
}

$mockMode = ''
if ($env:NEXT_PUBLIC_USE_MOCKS) {
    $mockMode = $env:NEXT_PUBLIC_USE_MOCKS.Trim().ToLowerInvariant()
}
if ($mockMode -eq 'true') {
    throw 'NEXT_PUBLIC_USE_MOCKS=true enables mock services. Unset it before starting the real application.'
}

$listeners = @()
try {
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop)
}
catch {
    # netstat is used below when the TCP connection cmdlet is unavailable.
}

if ($listeners.Count -gt 0) {
    $owners = foreach ($processId in ($listeners.OwningProcess | Sort-Object -Unique)) {
        try {
            $owner = Get-Process -Id $processId -ErrorAction Stop
            "PID $processId ($($owner.ProcessName)) $($owner.Path)"
        }
        catch {
            "PID $processId (process details unavailable)"
        }
    }
    throw "Port $Port is already listening. Owners: $($owners -join ', '). No process was stopped."
}

$netstatMatch = netstat -ano -p tcp 2>$null | Select-String -Pattern ":$Port\s+.*LISTENING"
if ($netstatMatch) {
    $netstatOwners = foreach ($match in $netstatMatch) {
        if ($match.Line -match '\s+(\d+)\s*$') {
            $processId = [int]$Matches[1]
            try {
                $owner = Get-Process -Id $processId -ErrorAction Stop
                "PID $processId ($($owner.ProcessName)) $($owner.Path)"
            }
            catch {
                "PID $processId (process details unavailable)"
            }
        }
    }
    throw "Port $Port is already listening. Owners: $($netstatOwners -join ', '). No process was stopped."
}

try {
    $backendHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/health' -TimeoutSec 5
}
catch {
    throw 'The backend health check failed. Start backend\scripts\start_courtly_dev.ps1 from another terminal first.'
}
if ($backendHealth.status -ne 'ok') {
    throw 'The backend health endpoint returned a non-healthy status. Frontend was not started.'
}

$nextPackage = Get-Content -Raw $nextPackagePath | ConvertFrom-Json
Write-Host "Starting Courtly frontend with Node $nodeVersion and Next.js $($nextPackage.version) on 127.0.0.1:$Port."
$env:NEXT_PUBLIC_COURTLY_API_PORT = '8001'

Push-Location $repositoryRoot
try {
    & $npmCommand.Source run dev -- --hostname 127.0.0.1 --port $Port
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
