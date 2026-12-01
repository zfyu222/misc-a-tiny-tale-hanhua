[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Manifest
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$link = Get-Item -LiteralPath (Join-Path $project 'Game')
$game = (Resolve-Path -LiteralPath $link.Target).ProviderPath
$steamApps = Split-Path -Parent (Split-Path -Parent $game)
$build = Get-Content -LiteralPath (Join-Path $steamApps 'appmanifest_1308940.acf') -Raw
if ($build -notmatch '(?m)^\s*"buildid"\s+"19456627"\s*$') {
    throw 'These cutscenes target Steam build 19456627.'
}
$running = Get-Process 'MiscATinyTale', 'MiscATinyTale-Win64-Shipping' -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith("$game\", [StringComparison]::OrdinalIgnoreCase) }
if ($running) {
    throw 'Exit Misc. A Tiny Tale before installing the cutscenes.'
}

function Get-Sha256([string] $Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}

$manifestPath = (Resolve-Path -LiteralPath $Manifest).ProviderPath
$payloadRoot = Split-Path -Parent $manifestPath
$plan = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($plan.status -ne 'verified' -or $plan.files.Count -eq 0) {
    throw 'A verified cutscene manifest is required.'
}
$movieDirectory = Join-Path $game 'MiscATinyTale/Content/Movies'
$backupDirectory = Join-Path $project 'Work/InstallBackup/Movies'
$transaction = [guid]::NewGuid().ToString('N')
$queued = [Collections.Generic.List[object]]::new()
$replaced = [Collections.Generic.List[object]]::new()
$seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)

foreach ($file in $plan.files) {
    $name = [string] $file.file
    if ($name -cnotmatch '^Cinematic_(?:C[1-58]|C6[AB]|C7|Credits)\.mp4$' -or
        -not $seen.Add($name) -or $file.source_sha256 -notmatch '^[a-f0-9]{64}$' -or
        $file.output_sha256 -notmatch '^[a-f0-9]{64}$') {
        throw "Invalid cutscene manifest entry $name."
    }
    $source = Join-Path $payloadRoot $name
    $target = Join-Path $movieDirectory $name
    $backup = Join-Path $backupDirectory $name
    if ((Get-Sha256 $source) -ne $file.output_sha256) {
        throw "Cutscene payload hash mismatch for $name."
    }
    $current = Get-Sha256 $target
    $hasBackup = Test-Path -LiteralPath $backup
    if ($hasBackup -and (Get-Sha256 $backup) -ne $file.source_sha256) {
        throw "Original cutscene backup hash mismatch for $name."
    }
    if ($current -eq $file.output_sha256 -and $hasBackup) {
        continue
    }
    if ($current -ne $file.source_sha256) {
        throw "Unexpected installed cutscene edition for $name."
    }
    $queued.Add([pscustomobject]@{
        Source = $source
        Target = $target
        Incoming = "$target.$transaction.tmp"
        Rollback = "$target.$transaction.rollback"
        Backup = $backup
        Original = $file.source_sha256
        Localized = $file.output_sha256
        HadBackup = $hasBackup
    })
}

New-Item -Path $backupDirectory -ItemType Directory -Force | Out-Null
try {
    foreach ($asset in $queued) {
        Copy-Item -LiteralPath $asset.Source -Destination $asset.Incoming
        if ((Get-Sha256 $asset.Incoming) -ne $asset.Localized) {
            throw "Cutscene copy hash mismatch for $($asset.Target)."
        }
    }
    foreach ($asset in $queued) {
        if ((Get-Sha256 $asset.Target) -ne $asset.Original) {
            throw "Cutscene changed during installation at $($asset.Target)."
        }
        [IO.File]::Replace($asset.Incoming, $asset.Target, $asset.Rollback)
        $replaced.Add($asset)
        if ((Get-Sha256 $asset.Target) -ne $asset.Localized -or
            (Get-Sha256 $asset.Rollback) -ne $asset.Original) {
            throw "Cutscene installation hash mismatch at $($asset.Target)."
        }
        if (-not $asset.HadBackup) {
            Copy-Item -LiteralPath $asset.Rollback -Destination $asset.Backup
            if ((Get-Sha256 $asset.Backup) -ne $asset.Original) {
                throw "Cutscene backup copy failed at $($asset.Backup)."
            }
        }
    }
} catch {
    foreach ($asset in $replaced) {
        [IO.File]::Replace($asset.Rollback, $asset.Target, $null)
    }
    throw
} finally {
    foreach ($asset in $queued) {
        if (Test-Path -LiteralPath $asset.Incoming) {
            Remove-Item -LiteralPath $asset.Incoming
        }
    }
}
foreach ($asset in $replaced) {
    Remove-Item -LiteralPath $asset.Rollback
}
[pscustomobject]@{
    Status = 'installed'
    Movies = $plan.files.Count
    Updated = $replaced.Count
    OriginalBackups = $backupDirectory
}
