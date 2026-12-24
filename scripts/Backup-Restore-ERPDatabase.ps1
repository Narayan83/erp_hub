[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Backup", "Restore")]
    [string]$Mode,
    [string]$BackupFile,
    [string]$SourceEnvFile,
    [string]$BackupDirectory = "D:\backups",
    [string]$SshHost = "88.222.242.192",
    [string]$SshUser = "root",
    [string]$SshKey = (Join-Path $env:USERPROFILE ".ssh\erp_platform_hostinger_ed25519")
)

$ErrorActionPreference = "Stop"

function Find-PostgresTool {
    param([Parameter(Mandatory = $true)][string]$Name)

    $command = Get-Command $Name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command -and $command.Source) {
        return $command.Source
    }

    $roots = @(
        (Join-Path $env:ProgramFiles "PostgreSQL"),
        (Join-Path ${env:ProgramFiles(x86)} "PostgreSQL")
    )
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) {
            continue
        }
        $versions = Get-ChildItem -LiteralPath $root -Directory |
            Sort-Object { if ($_.Name -match "^\d+") { [int]$Matches[0] } else { 0 } } -Descending
        foreach ($version in $versions) {
            $candidate = Join-Path (Join-Path $version.FullName "bin") $Name
            if (Test-Path -LiteralPath $candidate) {
                return $candidate
            }
        }
    }

    throw "$Name was not found. Install PostgreSQL client tools or add them to PATH."
}

function Get-LocalDatabaseTarget {
    if ($env:ERP_SOURCE_DATABASE_URL) {
        $rawUrl = $env:ERP_SOURCE_DATABASE_URL.Trim()
    }
    else {
        if (-not $SourceEnvFile) {
            $SourceEnvFile = Join-Path $PSScriptRoot "..\apps\api\.env"
        }
        if (-not (Test-Path -LiteralPath $SourceEnvFile)) {
            throw "Source environment file not found: $SourceEnvFile. Set ERP_SOURCE_DATABASE_URL or pass -SourceEnvFile."
        }
        $line = Get-Content -LiteralPath $SourceEnvFile |
            Where-Object { $_ -match "^\s*DATABASE_URL\s*=" } |
            Select-Object -First 1
        if (-not $line) {
            throw "DATABASE_URL was not found in $SourceEnvFile."
        }
        $rawUrl = $line -replace "^\s*DATABASE_URL\s*=\s*", ""
        $rawUrl = $rawUrl.Trim().Trim('"').Trim("'")
    }

    $rawUrl = $rawUrl -replace "^postgresql\+asyncpg://", "postgresql://"
    try {
        $uri = [Uri]$rawUrl
        $userInfo = [Uri]::UnescapeDataString($uri.UserInfo)
    }
    catch {
        throw "The local PostgreSQL connection URL is invalid."
    }

    $separator = $userInfo.IndexOf(":")
    if ($separator -lt 1) {
        throw "The local PostgreSQL connection URL must include a username and password."
    }

    $database = [Uri]::UnescapeDataString($uri.AbsolutePath.TrimStart("/"))
    if ($database -ne "erp_platform") {
        throw "Refusing to operate on '$database'; this script is limited to erp_platform."
    }
    if ($uri.Host -notin @("localhost", "127.0.0.1", "::1")) {
        throw "Refusing to back up a non-local database host: $($uri.Host)."
    }

    return @{
        Host = $uri.Host
        Port = if ($uri.Port -gt 0) { $uri.Port } else { 5432 }
        User = $userInfo.Substring(0, $separator)
        Password = $userInfo.Substring($separator + 1)
        Database = $database
    }
}

function Test-BackupArchive {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$PgRestore
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Backup file not found: $Path"
    }
    $null = & $PgRestore -l $Path 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "Backup archive validation failed: $Path"
    }
}

function Invoke-RemoteBash {
    param([Parameter(Mandatory = $true)][string]$Script)

    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Script))
    $remoteCommand = "printf '%s' '$encoded' | base64 -d | bash"
    $destination = "$SshUser@$SshHost"
    $output = & $script:SshPath -i $SshKey `
        -o BatchMode=yes `
        -o IdentitiesOnly=yes `
        -o StrictHostKeyChecking=yes `
        -o ConnectTimeout=10 `
        $destination $remoteCommand 2>&1
    if ($LASTEXITCODE -ne 0) {
        $detail = ($output | ForEach-Object { "$_" }) -join "`n"
        throw "Remote SSH command failed (exit $LASTEXITCODE): $detail"
    }
    return (($output | ForEach-Object { "$_" }) -join "`n").Trim()
}

$pgDump = Find-PostgresTool "pg_dump.exe"
$pgRestore = Join-Path (Split-Path -Parent $pgDump) "pg_restore.exe"
if (-not (Test-Path -LiteralPath $pgRestore)) {
    $pgRestore = Find-PostgresTool "pg_restore.exe"
}

if ($Mode -eq "Backup") {
    $target = Get-LocalDatabaseTarget
    if (-not $BackupFile) {
        if (-not (Test-Path -LiteralPath $BackupDirectory)) {
            New-Item -ItemType Directory -Path $BackupDirectory | Out-Null
        }
        $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $BackupFile = Join-Path $BackupDirectory "erp_platform_$stamp.dump"
    }
    $BackupFile = [IO.Path]::GetFullPath($BackupFile)
    if (Test-Path -LiteralPath $BackupFile) {
        throw "Refusing to overwrite an existing backup: $BackupFile"
    }
    $parent = Split-Path -Parent $BackupFile
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent | Out-Null
    }

    $oldPassword = $env:PGPASSWORD
    try {
        $env:PGPASSWORD = $target.Password
        $output = & $pgDump `
            --host $target.Host `
            --port $target.Port `
            --username $target.User `
            --dbname $target.Database `
            --format=custom `
            --no-owner `
            --no-privileges `
            --file $BackupFile 2>&1
        if ($LASTEXITCODE -ne 0) {
            $detail = ($output | ForEach-Object { "$_" }) -join "`n"
            throw "pg_dump failed: $detail"
        }
    }
    finally {
        if ($null -eq $oldPassword) {
            Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
        }
        else {
            $env:PGPASSWORD = $oldPassword
        }
    }

    Test-BackupArchive -Path $BackupFile -PgRestore $pgRestore
    Write-Output "Backup validated: $BackupFile"
    Write-Output "Bytes: $((Get-Item -LiteralPath $BackupFile).Length)"
    return
}

if (-not $BackupFile) {
    throw "Pass -BackupFile when using -Mode Restore."
}
$BackupFile = [IO.Path]::GetFullPath($BackupFile)
Test-BackupArchive -Path $BackupFile -PgRestore $pgRestore

if ($SshHost -notmatch "^[A-Za-z0-9.-]+$" -or $SshUser -notmatch "^[A-Za-z0-9._-]+$") {
    throw "SSH host or username contains unsupported characters."
}
if (-not (Test-Path -LiteralPath $SshKey -PathType Leaf)) {
    throw "SSH private key not found: $SshKey"
}
$sshCommand = Get-Command "ssh.exe" -ErrorAction Stop
$scpCommand = Get-Command "scp.exe" -ErrorAction Stop
$script:SshPath = $sshCommand.Source
$preflight = @'
set -eu
command -v pg_restore >/dev/null
sudo -n -u postgres psql -AtX -v ON_ERROR_STOP=1 -d postgres -c "SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_database WHERE datname='erp_platform') THEN 'EXISTS' ELSE 'ABSENT' END"
'@
$status = Invoke-RemoteBash -Script $preflight
if ($status -eq "EXISTS") {
    throw "Remote database erp_platform already exists. Refusing to modify any existing database."
}
if ($status -ne "ABSENT") {
    throw "Unexpected VPS database preflight result: $status"
}

$remoteDump = "/tmp/erp_platform_$([Guid]::NewGuid().ToString('N')).dump"
$destination = "$SshUser@$SshHost`:$remoteDump"
$copyOutput = & $scpCommand.Source -i $SshKey `
    -o BatchMode=yes `
    -o IdentitiesOnly=yes `
    -o StrictHostKeyChecking=yes `
    -o ConnectTimeout=10 `
    $BackupFile $destination 2>&1
if ($LASTEXITCODE -ne 0) {
    $detail = ($copyOutput | ForEach-Object { "$_" }) -join "`n"
    throw "Could not upload backup to the VPS: $detail"
}

$restoreScript = @'
set -eu
dump="__DUMP_PATH__"
trap 'rm -f -- "$dump"' EXIT
status=$(sudo -n -u postgres psql -AtX -v ON_ERROR_STOP=1 -d postgres -c "SELECT CASE WHEN EXISTS (SELECT 1 FROM pg_database WHERE datname='erp_platform') THEN 'EXISTS' ELSE 'ABSENT' END")
if [ "$status" != "ABSENT" ]; then
    echo "Remote database erp_platform appeared before restore; refusing to modify it." >&2
    exit 1
fi
sudo -n -u postgres createdb --owner=postgres --template=template0 erp_platform
sudo -n -u postgres pg_restore --exit-on-error --no-owner --no-privileges --dbname=erp_platform "$dump"
'@
$restoreScript = $restoreScript.Replace("__DUMP_PATH__", $remoteDump)
$null = Invoke-RemoteBash -Script $restoreScript
Write-Output "Restore completed into a newly created VPS database: erp_platform"
Write-Output "The database is owned by PostgreSQL's local postgres role. No existing database was modified."
