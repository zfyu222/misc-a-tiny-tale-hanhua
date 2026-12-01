param([Parameter(Mandatory)][ValidateSet('install','uninstall')][string] $Action)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$state = Join-Path $root '.zfy-localization'
$installPlan = '.zfy-localization/cutscene-install.json'
$planPath = Join-Path $root $installPlan

function Get-Sha256([string] $Path) {
    $stream = [IO.File]::OpenRead($Path)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '').ToLowerInvariant()
    } finally {
        $algorithm.Dispose()
        $stream.Dispose()
    }
}

function Read-Json([string] $Path) {
    return Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
}

function Find-FormatTool($path, $source) {
    $programs = @(Get-ChildItem -LiteralPath $path -Filter 'ffmpeg-*.exe' -Recurse -File)
    if ($programs.Count -ne 1 -or (Get-Sha256 $programs[0].FullName) -ne $source.ffmpeg_sha256) {
        throw '视频处理工具校验失败。'
    }
    return $programs[0].FullName
}

try {
    $config = Read-Json (Join-Path $PSScriptRoot 'config.json')
    if ((Get-Sha256 (Join-Path $root $config.exe)) -ne $config.exe_sha256) {
        throw '请将补丁解压到受支持版本的游戏目录。'
    }
    if (Get-Process 'MiscATinyTale','MiscATinyTale-Win64-Shipping' -ErrorAction SilentlyContinue) {
        throw '请先退出游戏。'
    }
    $null = New-Item -ItemType Directory -Path $state -Force
    $lock = [IO.File]::Open((Join-Path $state 'cutscene-operation.lock'), 'OpenOrCreate', 'Write', 'None')
    $manifest = Read-Json (Join-Path $root 'PATCH_MANIFEST.json')
    $common = Join-Path $PSScriptRoot 'patch.ps1'
    if ($Action -eq 'uninstall') {
        & $common -Action uninstall
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
        if (Test-Path -LiteralPath $planPath) { Remove-Item -LiteralPath $planPath }
        exit 0
    }

    foreach ($item in $manifest.auxiliary) {
        if ((Get-Sha256 (Join-Path $root $item.path)) -ne $item.sha256) {
            throw '补丁工具校验失败，请重新解压。'
        }
    }
    foreach ($item in $manifest.files) {
        if ((Get-Sha256 (Join-Path $root $item.archive_path)) -ne $item.sha256) {
            throw '补丁文件校验失败，请重新解压。'
        }
    }
    $current = if (Test-Path -LiteralPath $planPath) { Read-Json $planPath }
    if ($current -and $current.archive -eq $manifest.archive) {
        $ready = $true
        foreach ($file in $current.files) {
            $target = Join-Path $root $file.path
            if (!(Test-Path -LiteralPath $target) -or (Get-Sha256 $target) -ne $file.sha256) {
                $ready = $false
                break
            }
        }
        if ($ready) {
            Write-Host '当前版本汉化已安装，可以启动游戏。'
            exit 0
        }
    }

    $work = Join-Path $state ('render-' + [guid]::NewGuid().ToString('N'))
    $inputs = Join-Path $work 'original'
    $null = New-Item -ItemType Directory -Path $inputs -Force
    foreach ($file in $config.originals) {
        $pristine = Join-Path $root $file.path
        $backup = Join-Path $state ('original/' + $file.path)
        if (Test-Path -LiteralPath $backup) { $pristine = $backup }
        $name = Split-Path -Leaf $file.path
        if ((Get-Sha256 $pristine) -ne $file.sha256) {
            throw "游戏原视频校验失败：$name"
        }
        Copy-Item -LiteralPath $pristine -Destination (Join-Path $inputs $name)
    }
    $source = Read-Json (Join-Path $PSScriptRoot 'format-tools.json')
    $formatZip = Join-Path $state 'format-tools.zip'
    $formatRoot = Join-Path $work 'format-tools'
    if (!(Test-Path -LiteralPath $formatZip) -or (Get-Sha256 $formatZip) -ne $source.sha256) {
        $partial = Join-Path $state 'format-tools.partial'
        Write-Host '正在获取视频处理工具。'
        for ($attempt = 0; $attempt -lt 4; $attempt++) {
            & curl.exe --fail --location --silent --show-error --continue-at - --connect-timeout 15 --max-time 90 --output $partial $source.url
            if ((Test-Path -LiteralPath $partial) -and (Get-Sha256 $partial) -eq $source.sha256) {
                Move-Item -LiteralPath $partial -Destination $formatZip -Force
                break
            }
            if ($LASTEXITCODE -in @(0, 33)) { Remove-Item -LiteralPath $partial -ErrorAction SilentlyContinue }
        }
        if (!(Test-Path -LiteralPath $formatZip) -or (Get-Sha256 $formatZip) -ne $source.sha256) {
            throw '视频处理工具下载或校验失败，请重新运行安装。'
        }
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($formatZip, $formatRoot)
    $ffmpeg = Find-FormatTool $formatRoot $source
    $render = Join-Path $work 'localized'
    & (Join-Path $PSScriptRoot 'RenderCaptions/RenderCaptions.exe') --data (Join-Path $PSScriptRoot 'caption-data.zip') --movies $inputs --out $render --ffmpeg $ffmpeg
    if ($LASTEXITCODE) { throw '生成中文字幕视频失败。' }
    $rendered = Read-Json (Join-Path $render 'manifest.json')
    if ($rendered.status -ne 'verified' -or $rendered.files.Count -ne $config.originals.Count) {
        throw '中文字幕视频校验未完成。'
    }
    $rows = @($manifest.files)
    foreach ($file in $rendered.files) {
        $expected = @($config.originals | Where-Object { (Split-Path -Leaf $_.path) -ceq $file.file })
        $output = Join-Path $render $file.file
        if ($expected.Count -ne 1 -or $file.source_sha256 -ne $expected[0].sha256 -or
            (Get-Sha256 $output) -ne $file.output_sha256) {
            throw '中文字幕视频与原文件清单不匹配。'
        }
        $rows += @{
            path = $expected[0].path
            archive_path = $output.Substring($root.Length + 1).Replace('\','/')
            sha256 = $file.output_sha256
        }
    }
    $pending = Join-Path $work 'install.json'
    @{archive=$manifest.archive;files=@($rows)} | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $pending -Encoding UTF8
    & $common -Action install -ManifestPath ($pending.Substring($root.Length + 1))
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    Copy-Item -LiteralPath $pending -Destination $planPath -Force
} catch {
    Write-Host $_.Exception.Message
    exit 1
} finally {
    if ($lock) { $lock.Dispose() }
    if ($work -and [IO.Directory]::Exists($work) -and (Split-Path -Parent $work) -eq $state) {
        Remove-Item -LiteralPath $work -Recurse -Force
    }
}
