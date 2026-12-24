<#
.SYNOPSIS
    Applies SQLite-compatible least-privilege filesystem permissions to the Courtly
    database file and its WAL/SHM sidecars on Windows.

.DESCRIPTION
    SQLite is an embedded, file-based engine. It has NO database server, NO network
    listener, and NO SQL GRANT / REVOKE or per-user database accounts. "Least privilege"
    for SQLite is therefore enforced at the filesystem layer plus a single application
    identity. This script:

      1. Disables ACL inheritance on the database file (and -wal / -shm sidecars),
         converting inherited entries to explicit ones first so nothing is silently lost.
      2. Removes broad inherited grants (Authenticated Users, BUILTIN\Users, and any
         sandbox/other group passed via -ExtraPrincipalsToRemove).
      3. Grants Modify to ONLY the application identity (-AppIdentity, default: the
         current user) and Full to SYSTEM and Administrators (for backup/maintenance).

    It is deliberately NOT run automatically and NOT part of application startup. Run it
    at deployment time, as the account that will own the Courtly service, and while the
    backend is STOPPED (SQLite holds the file open while running).

.PARAMETER DatabasePath
    Path to the SQLite database file (e.g. backend\courtly_demo.db). The matching
    -wal and -shm files are hardened too when present.

.PARAMETER AppIdentity
    The Windows account the Courtly backend runs as. Defaults to the current user.

.PARAMETER ExtraPrincipalsToRemove
    Additional principals (groups/SIDs) whose access should be stripped, e.g. a CI
    sandbox group that appears in the inherited ACL on a shared build machine.

.PARAMETER WhatIf
    Show the icacls commands without applying them.

.EXAMPLE
    # Preview on the demo database
    .\harden_db_permissions.ps1 -DatabasePath ..\courtly_demo.db -WhatIf

.EXAMPLE
    # Apply for a dedicated service account (run while the backend is stopped)
    .\harden_db_permissions.ps1 -DatabasePath C:\courtly\data\courtly.db -AppIdentity "COURTLY\svc_courtly"
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)]
    [string]$DatabasePath,
    [string]$AppIdentity = "$env:USERDOMAIN\$env:USERNAME",
    [string[]]$ExtraPrincipalsToRemove = @('Authenticated Users', 'BUILTIN\Users')
)

$ErrorActionPreference = 'Stop'

$dbFull = (Resolve-Path -LiteralPath $DatabasePath).Path
$targets = @($dbFull)
foreach ($suffix in '-wal', '-shm') {
    $sidecar = "$dbFull$suffix"
    if (Test-Path -LiteralPath $sidecar) { $targets += (Resolve-Path -LiteralPath $sidecar).Path }
}

Write-Host "Application identity (Modify):      $AppIdentity"
Write-Host "Full control (maintenance/backup):  NT AUTHORITY\SYSTEM, BUILTIN\Administrators"
Write-Host "Targets:"
$targets | ForEach-Object { Write-Host "  $_" }
Write-Host ''

foreach ($target in $targets) {
    if ($PSCmdlet.ShouldProcess($target, 'Harden ACL (disable inheritance; restrict to app identity)')) {
        # 1. Convert inherited ACEs to explicit so we can prune them without losing structure.
        & icacls $target /inheritance:d | Out-Null
        # 2. Remove broad principals.
        foreach ($principal in $ExtraPrincipalsToRemove) {
            & icacls $target /remove:g "$principal" | Out-Null
        }
        # 3. Grant least-privilege explicit access.
        & icacls $target /grant:r "${AppIdentity}:(M)" "NT AUTHORITY\SYSTEM:(F)" "BUILTIN\Administrators:(F)" | Out-Null
        Write-Host "Hardened: $target"
    }
    else {
        Write-Host "[WhatIf] icacls `"$target`" /inheritance:d"
        foreach ($principal in $ExtraPrincipalsToRemove) {
            Write-Host "[WhatIf] icacls `"$target`" /remove:g `"$principal`""
        }
        Write-Host "[WhatIf] icacls `"$target`" /grant:r `"${AppIdentity}:(M)`" `"NT AUTHORITY\SYSTEM:(F)`" `"BUILTIN\Administrators:(F)`""
    }
}

Write-Host ''
Write-Host 'Verify with:  icacls "<database path>"'
Write-Host 'Expected: no inherited (I) entries, only the application identity (M) plus SYSTEM/Administrators (F).'
