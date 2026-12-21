param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8001,
    [string]$PythonExecutable = $env:COURTLY_PYTHON,
    [switch]$Reload
)

$ErrorActionPreference = 'Stop'
$backendRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

if (-not (Test-Path (Join-Path $backendRoot 'app\main.py'))) {
    throw 'This script must remain under the active Courtly backend/scripts directory.'
}

if (-not $PythonExecutable) {
    $checkoutVenv = Join-Path $backendRoot '.venv\Scripts\python.exe'
    if (Test-Path $checkoutVenv) {
        $PythonExecutable = $checkoutVenv
    }
    else {
        throw 'The merged checkout has no backend virtual environment. From backend, run python -m venv .venv and then .\.venv\Scripts\python.exe -m pip install -r requirements.txt.'
    }
}

if (-not (Test-Path $PythonExecutable -PathType Leaf)) {
    throw "The configured Python executable does not exist at $PythonExecutable. Set COURTLY_PYTHON to an interpreter in the merged checkout."
}

$PythonExecutable = (Resolve-Path $PythonExecutable).Path
$pythonVersion = & $PythonExecutable -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "The selected Python interpreter could not run: $PythonExecutable"
}

$versionParts = $pythonVersion.Trim().Split('.')
if ([int]$versionParts[0] -lt 3 -or ([int]$versionParts[0] -eq 3 -and [int]$versionParts[1] -lt 12)) {
    throw "Python 3.12 or newer is required. The selected interpreter is $pythonVersion."
}

& $PythonExecutable -c 'import fastapi, pydantic_settings, sqlalchemy, uvicorn' 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Backend runtime packages are missing from $PythonExecutable. Run .\.venv\Scripts\python.exe -m pip install -r requirements.txt from backend."
}

$listeners = @()
try {
    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop)
}
catch {
    # Get-NetTCPConnection can be unavailable in restricted PowerShell sessions.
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

Set-Location $backendRoot
$checkScript = Join-Path $PSScriptRoot 'check_courtly_dev_config.py'
if (-not (Test-Path $checkScript)) {
    throw 'The Courtly configuration checker is missing. No backend was started.'
}

& $PythonExecutable $checkScript
if ($LASTEXITCODE -ne 0) {
    throw 'Courtly runtime configuration check failed. No backend was started.'
}

$uvicornArguments = @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port")
if ($Reload) {
    $uvicornArguments += @('--reload', '--reload-dir', (Join-Path $backendRoot 'app'))
}

Write-Host "Starting active checkout backend on 127.0.0.1:$Port. Press Ctrl+C in this terminal for a graceful stop."
if ($Reload) {
    Write-Host 'Auto-reload is enabled.'
}
else {
    Write-Host 'Auto-reload is disabled for stable Windows startup.'
}
& $PythonExecutable @uvicornArguments
exit $LASTEXITCODE
