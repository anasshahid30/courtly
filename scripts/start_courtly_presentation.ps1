param(
    [ValidateRange(1, 65535)]
    [int]$BackendPort = 8001,
    [ValidateRange(1, 65535)]
    [int]$FrontendPort = 3000,
    [string]$DatabaseUrl,
    [string]$RagDatabasePath,
    [switch]$Build
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $repositoryRoot 'backend'
$pythonPath = Join-Path $backendRoot '.venv\Scripts\python.exe'
$nextCli = Join-Path $repositoryRoot 'node_modules\next\dist\bin\next'
$distDirectoryName = '.next-courtly-presentation'
$distDirectory = Join-Path $repositoryRoot $distDirectoryName
$buildMarker = Join-Path $distDirectory '.courtly-owned-build.json'
$supportRoot = Join-Path $env:TEMP 'Courtly\presentation'
$logRoot = Join-Path $supportRoot 'logs'
$statePath = Join-Path $supportRoot 'owned-processes.json'

if (-not (Test-Path (Join-Path $backendRoot 'app\main.py') -PathType Leaf)) {
    throw 'This launcher must remain under the authoritative courtly-main-merged checkout.'
}
if (-not (Test-Path $pythonPath -PathType Leaf)) {
    throw "The merged checkout backend interpreter was not found at $pythonPath."
}
if (-not (Test-Path $nextCli -PathType Leaf)) {
    throw 'Frontend dependencies are missing. Restore the checkout dependencies with npm ci before launch.'
}
if ($BackendPort -eq $FrontendPort) {
    throw 'Backend and frontend ports must be different.'
}

New-Item -ItemType Directory -Force -Path $logRoot | Out-Null
if (Test-Path $statePath -PathType Leaf) {
    $oldState = Get-Content -Raw $statePath | ConvertFrom-Json
    if ($oldState.repositoryRoot -ne $repositoryRoot) {
        throw "A Courtly process state file belongs to another checkout: $statePath. No process was stopped."
    }
    throw "A launcher state already exists at $statePath. Run scripts\stop_courtly_presentation.ps1 and inspect its result first."
}

function Get-PortOwnerIds([int]$Port) {
    try {
        return @((Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique))
    }
    catch {
        $matches = @(netstat -ano -p tcp 2>$null | Select-String -Pattern ":$Port\s+.*LISTENING")
        $ids = @()
        foreach ($match in $matches) {
            if ($match.Line -match '\s+(\d+)\s*$') { $ids += [int]$Matches[1] }
        }
        return @($ids | Select-Object -Unique)
    }
}

foreach ($port in @($BackendPort, $FrontendPort)) {
    $owners = @(Get-PortOwnerIds $port)
    if ($owners.Count -gt 0) {
        throw "Port $port is already in use by PID(s) $($owners -join ', '). No process was stopped."
    }
}

$node = Get-Command node.exe -ErrorAction SilentlyContinue
$npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $node -or -not $npm) {
    throw 'Node.js and npm.cmd must be available on PATH.'
}
& $node.Source --version | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Node.js did not start successfully.' }
& $pythonPath -c 'import fastapi, pydantic_settings, sqlalchemy, uvicorn' 2>$null
if ($LASTEXITCODE -ne 0) { throw 'Backend runtime dependencies are incomplete in backend\.venv.' }
& $pythonPath -m pip check
if ($LASTEXITCODE -ne 0) { throw 'The backend virtual environment has incompatible dependencies.' }
& $npm.Source ls --depth=0 --omit=optional 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Frontend dependencies failed npm ls --depth=0.' }

if (Test-Path $distDirectory -PathType Container) {
    if (-not (Test-Path $buildMarker -PathType Leaf)) {
        throw "The dedicated presentation build directory already exists without this launcher's ownership marker: $distDirectory. It was preserved."
    }
}
if ($Build -or -not (Test-Path (Join-Path $distDirectory 'BUILD_ID') -PathType Leaf)) {
    if ((Test-Path $distDirectory) -and -not (Test-Path $buildMarker -PathType Leaf)) {
        throw "Refusing to replace an unowned build directory: $distDirectory."
    }
    Write-Host "Building production frontend into $distDirectoryName..."
    $oldDist = $env:COURTLY_NEXT_DIST_DIR
    try {
        $env:COURTLY_NEXT_DIST_DIR = $distDirectoryName
        & $node.Source (Join-Path $repositoryRoot 'scripts\copy-mediapipe-assets.mjs')
        if ($LASTEXITCODE -ne 0) { throw 'Could not prepare local MediaPipe runtime assets.' }
        & $npm.Source run build
        if ($LASTEXITCODE -ne 0) { throw 'The production frontend build failed; no server was started.' }
    }
    finally {
        if ($null -eq $oldDist) { Remove-Item Env:\COURTLY_NEXT_DIST_DIR -ErrorAction SilentlyContinue }
        else { $env:COURTLY_NEXT_DIST_DIR = $oldDist }
    }
    if (-not (Test-Path (Join-Path $distDirectory 'BUILD_ID') -PathType Leaf)) {
        throw 'Next.js reported build success but the dedicated production build is incomplete.'
    }
    @{ repositoryRoot = $repositoryRoot; createdUtc = [DateTime]::UtcNow.ToString('o') } |
        ConvertTo-Json | Set-Content -Path $buildMarker -Encoding utf8
}

$oldEnvironment = @{}
$overrideValues = @{
    DATABASE_URL = $DatabaseUrl
    VECTOR_STORE_PATH = $RagDatabasePath
    COURTLY_NEXT_DIST_DIR = $distDirectoryName
    NEXT_PUBLIC_COURTLY_API_PORT = "$BackendPort"
    CORS_ORIGINS = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort"
}
foreach ($name in $overrideValues.Keys) {
    $oldEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    if ($null -eq $overrideValues[$name] -or $overrideValues[$name] -eq '') {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    else {
        [Environment]::SetEnvironmentVariable($name, $overrideValues[$name], 'Process')
    }
}

try {
    Push-Location $backendRoot
    try {
        & $pythonPath (Join-Path $backendRoot 'scripts\check_courtly_dev_config.py')
        if ($LASTEXITCODE -ne 0) { throw 'Ollama or the configured qwen2.5:3b application settings failed preflight.' }

        $databaseProbe = @'
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.rag.config import get_rag_settings


def check_sqlite(label: str, raw_path: str) -> None:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.is_file():
        raise SystemExit(f"{label} database file is missing at {path}.")
    connection = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit(f"{label} database integrity check failed.")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise SystemExit(f"{label} database has foreign-key violations.")
    finally:
        connection.close()
    print(f"{label} database preflight: PASS")


settings = get_settings()
database_url = make_url(settings.DATABASE_URL)
if database_url.drivername.startswith("sqlite"):
    check_sqlite("Application", database_url.database or "courtly_demo.db")
else:
    with create_engine(settings.DATABASE_URL).connect() as connection:
        connection.execute(text("SELECT 1"))
    print("Application database preflight: PASS")

rag_settings = get_rag_settings()
if rag_settings.RAG_ENABLED:
    check_sqlite("RAG", rag_settings.VECTOR_STORE_PATH)
'@
        $databaseProbe | & $pythonPath -
        if ($LASTEXITCODE -ne 0) { throw 'Configured application or RAG database preflight failed. No server was started.' }
    }
    finally { Pop-Location }

    $startedUtc = [DateTime]::UtcNow.ToString('o')
    $backendStdout = Join-Path $logRoot "backend-$BackendPort.stdout.log"
    $backendStderr = Join-Path $logRoot "backend-$BackendPort.stderr.log"
    $backendProcess = Start-Process -FilePath $pythonPath -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort --no-server-header --no-proxy-headers" -WorkingDirectory $backendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $backendStdout -RedirectStandardError $backendStderr
    Start-Sleep -Milliseconds 500
    $backendIdentity = Get-Process -Id $backendProcess.Id -ErrorAction Stop
    $state = [ordered]@{
        repositoryRoot = $repositoryRoot
        createdUtc = $startedUtc
        backendPort = $BackendPort
        frontendPort = $FrontendPort
        distDirectory = $distDirectoryName
        processes = @(
        [ordered]@{ name='backend-parent'; pid=$backendProcess.Id; port=$BackendPort; path=$backendIdentity.Path; startUtcTicks=$backendIdentity.StartTime.ToUniversalTime().Ticks }
        )
    }
    $state | ConvertTo-Json -Depth 6 | Set-Content -Path $statePath -Encoding utf8

    $backendReady = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/api/v1/health" -TimeoutSec 2
            if ($health.status -eq 'ok') { $backendReady = $true; break }
        }
        catch { }
        if (-not (Get-Process -Id $backendProcess.Id -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Seconds 1
    }
    if (-not $backendReady) { throw "Backend did not become ready. See $backendStderr. No existing process was touched." }

    $workerIds = @()
    foreach ($logPath in @($backendStdout, $backendStderr)) {
        if (Test-Path $logPath) {
            $workerIds += @(Get-Content $logPath | ForEach-Object {
                if ($_ -match 'Started server process \[(\d+)\]') { [int]$Matches[1] }
            })
        }
    }
    $workerId = $workerIds | Select-Object -Last 1
    if ($workerId -and [int]$workerId -ne $backendProcess.Id) {
        $workerIdentity = Get-Process -Id ([int]$workerId) -ErrorAction Stop
        $parentTicks = $backendIdentity.StartTime.ToUniversalTime().Ticks
        $workerTicks = $workerIdentity.StartTime.ToUniversalTime().Ticks
        if ($workerTicks -lt $parentTicks -or $workerTicks -gt [DateTime]::UtcNow.AddSeconds(10).Ticks) {
            throw 'Backend worker identity could not be tied to this launch. The verified state was retained for manual review.'
        }
        $state.processes += [ordered]@{ name='backend-worker'; pid=$workerIdentity.Id; parentPid=$backendProcess.Id; port=$BackendPort; path=$workerIdentity.Path; startUtcTicks=$workerTicks }
        $state | ConvertTo-Json -Depth 6 | Set-Content -Path $statePath -Encoding utf8
    }

    $frontendStdout = Join-Path $logRoot "frontend-$FrontendPort.stdout.log"
    $frontendStderr = Join-Path $logRoot "frontend-$FrontendPort.stderr.log"
    $nextArguments = "`"$nextCli`" start --hostname 127.0.0.1 --port $FrontendPort"
    $frontendProcess = Start-Process -FilePath $node.Source -ArgumentList $nextArguments -WorkingDirectory $repositoryRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $frontendStdout -RedirectStandardError $frontendStderr
    Start-Sleep -Milliseconds 500
    $frontendIdentity = Get-Process -Id $frontendProcess.Id -ErrorAction Stop
    $state.processes += [ordered]@{ name='frontend'; pid=$frontendProcess.Id; port=$FrontendPort; path=$frontendIdentity.Path; startUtcTicks=$frontendIdentity.StartTime.ToUniversalTime().Ticks }
    $state | ConvertTo-Json -Depth 6 | Set-Content -Path $statePath -Encoding utf8

    $frontendReady = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        try {
            $response = Invoke-WebRequest -Uri "http://127.0.0.1:$FrontendPort/" -TimeoutSec 2 -UseBasicParsing
            if ($response.StatusCode -eq 200 -and $response.Content -match 'Courtly|courtly') { $frontendReady = $true; break }
        }
        catch { }
        if (-not (Get-Process -Id $frontendProcess.Id -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Seconds 1
    }
    if (-not $frontendReady) { throw "Frontend did not return the Courtly page. See $frontendStderr. Use the paired stop script after reviewing the owned state." }

    Write-Host ''
    Write-Host 'Courtly presentation services are ready.' -ForegroundColor Green
    Write-Host "Website:       http://127.0.0.1:$FrontendPort"
    Write-Host "API:           http://127.0.0.1:$BackendPort"
    Write-Host "API docs:      http://127.0.0.1:$BackendPort/docs"
    Write-Host "Backend PID:   $($backendProcess.Id)"
    Write-Host "Frontend PID:  $($frontendProcess.Id)"
    Write-Host "Logs:          $logRoot"
    Write-Host 'Stop only these launcher-owned services with: .\scripts\stop_courtly_presentation.ps1'
}
finally {
    foreach ($name in $overrideValues.Keys) {
        [Environment]::SetEnvironmentVariable($name, $oldEnvironment[$name], 'Process')
    }
}
