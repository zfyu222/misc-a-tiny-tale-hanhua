[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Patch,
    [Parameter(Mandatory)] [ValidatePattern('^[0-9a-fA-F]{64}$')] [string] $Sha256
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$link = Get-Item -LiteralPath (Join-Path $project 'Game')
$game = (Resolve-Path -LiteralPath $link.Target).ProviderPath
$steamApps = Split-Path -Parent (Split-Path -Parent $game)
$manifest = Get-Content -LiteralPath (Join-Path $steamApps 'appmanifest_1308940.acf') -Raw
if ($manifest -notmatch '(?m)^\s*"buildid"\s+"19456627"\s*$') {
    throw 'This patch targets Steam build 19456627.'
}

$source = (Resolve-Path -LiteralPath $Patch).ProviderPath
if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $Sha256) {
    throw 'Patch checksum differs from the verified build.'
}
$running = Get-Process 'MiscATinyTale', 'MiscATinyTale-Win64-Shipping' -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith("$game\", [StringComparison]::OrdinalIgnoreCase) }
if ($running) {
    throw 'Exit Misc. A Tiny Tale before installing the patch.'
}

$destination = Join-Path $game 'MiscATinyTale/Content/Paks/MiscATinyTale_SC_P.pak'
if ((Test-Path -LiteralPath $destination) -and
    (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -eq $Sha256) {
    [pscustomobject]@{ Path = $destination; Sha256 = $Sha256; Status = 'already_current' }
    return
}

$incoming = "$destination.$([guid]::NewGuid().ToString('N')).tmp"
$backup = $null
try {
    Copy-Item -LiteralPath $source -Destination $incoming
    if ((Get-FileHash -LiteralPath $incoming -Algorithm SHA256).Hash -ne $Sha256) {
        throw 'Patch checksum differs after copying.'
    }
    if (Test-Path -LiteralPath $destination) {
        $backups = Join-Path $project 'Work/InstallBackup'
        New-Item -Path $backups -ItemType Directory -Force | Out-Null
        $backup = Join-Path $backups "MiscATinyTale_SC_P.$([guid]::NewGuid().ToString('N')).pak"
        [IO.File]::Replace($incoming, $destination, $backup)
    } else {
        [IO.File]::Move($incoming, $destination)
    }
    if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $Sha256) {
        throw 'Installed patch checksum differs.'
    }
} finally {
    if (Test-Path -LiteralPath $incoming) {
        Remove-Item -LiteralPath $incoming
    }
}

[pscustomobject]@{ Path = $destination; Sha256 = $Sha256; Backup = $backup; Status = 'installed' }
