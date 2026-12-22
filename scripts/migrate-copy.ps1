param(
    [Parameter(Mandatory = $true)]
    [string]$BackupPath,
    [Parameter(Mandatory = $true)]
    [string]$UsdRate
)

$ErrorActionPreference = "Stop"

function Assert-SafeDatabasePath {
    param([string]$Path)

    $resolvedPath = [System.IO.Path]::GetFullPath($Path)
    $fileName = [System.IO.Path]::GetFileName($resolvedPath)
    if ($fileName -ieq "finku.db") {
        throw "Refusing to use the real finku.db path."
    }

    $segments = $resolvedPath -split "[\\/]+"
    if ($segments | Where-Object { $_ -ieq "data" }) {
        throw "Refusing to use a database path under a data directory."
    }
}

Assert-SafeDatabasePath -Path $BackupPath
$sourcePath = (Resolve-Path -LiteralPath $BackupPath).Path
if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
    throw "BackupPath must refer to an existing backup file."
}
$sourceItem = Get-Item -LiteralPath $sourcePath -Force
if (($sourceItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "Refusing a backup file that is a symbolic link or reparse point."
}

$parsedRate = [decimal]::Zero
if (-not [decimal]::TryParse(
        $UsdRate,
        [System.Globalization.NumberStyles]::Number,
        [System.Globalization.CultureInfo]::InvariantCulture,
        [ref]$parsedRate
    ) -or $parsedRate -le 0) {
    throw "UsdRate must be a positive decimal value."
}

$tempDirectory = [System.IO.Path]::GetTempPath()
$copyPath = Join-Path $tempDirectory ("finku-migration-copy-" +
    [guid]::NewGuid().ToString("N") + ".db")
Assert-SafeDatabasePath -Path $copyPath

$backendPath = Join-Path $PSScriptRoot "..\backend"
$previousDatabaseUrl = $env:DATABASE_URL
$uvCommand = Get-Command uv -ErrorAction SilentlyContinue
if ($uvCommand) {
    $uvPath = $uvCommand.Source
}
else {
    $packageRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    $uvPath = Get-ChildItem -Path $packageRoot -Directory -Filter "astral-sh.uv*" `
        -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName "uv.exe" } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
}
if (-not $uvPath) {
    throw "uv is required but was not found on PATH or in the WinGet package directory."
}

try {
    Copy-Item -LiteralPath $sourcePath -Destination $copyPath
    $databaseUrl = "sqlite:///" + ($copyPath -replace "\\", "/")
    $env:DATABASE_URL = $databaseUrl

    Push-Location $backendPath
    try {
        & $uvPath run alembic upgrade head
        if ($LASTEXITCODE -ne 0) {
            throw "Alembic migration failed with exit code $LASTEXITCODE."
        }

        & $uvPath run python scripts/verify_ledger_migration.py `
            --before-db $sourcePath `
            --after-db $copyPath `
            --usd-rate $UsdRate
        if ($LASTEXITCODE -ne 0) {
            throw "Migration verification failed with exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }
}
finally {
    $env:DATABASE_URL = $previousDatabaseUrl
    if (Test-Path -LiteralPath $copyPath) {
        Remove-Item -LiteralPath $copyPath
    }
}
