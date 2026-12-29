param(
 [Parameter(Mandatory=$true,Position=0)][ValidateSet("start","check","test","init","build","replay")][string]$Task,
 [switch]$Portable,
 [switch]$NoBrowser,
 [switch]$Full,
 [int]$Port=0
)
$ErrorActionPreference="Stop"
try {
    [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
    $env:PYTHONUTF8="1"
    $env:PYTHONNOUSERSITE="1"
    $env:PYTHONDONTWRITEBYTECODE="1"
    $env:PYTHONPATH=$null
    $env:PYTHONHOME=$null
    $env:VIRTUAL_ENV=$null
    if (![Environment]::Is64BitOperatingSystem -or ![Environment]::Is64BitProcess) { throw '请使用 64 位 Windows 和 64 位 PowerShell。' }
    $root=Split-Path -Parent $PSScriptRoot
    Set-Location -LiteralPath $root
    $env:SCA_TEAM_HOME=if ($env:SCA_TEAM_HOME) { [IO.Path]::GetFullPath($env:SCA_TEAM_HOME) } else {Join-Path $env:LOCALAPPDATA 'SCAStudio-Team'}
    $archive=Join-Path $PSScriptRoot 'runtime.zip'
    $digest=(Get-Content -LiteralPath (Join-Path $PSScriptRoot 'baseline.json') -Encoding UTF8 -Raw | ConvertFrom-Json).sha256_runtime
    if ($digest -notmatch '^[a-f0-9]{64}$') { throw '环境校验清单格式不正确。请重新解压。' }
    $pyRoot=Join-Path $env:SCA_TEAM_HOME ('py-'+$digest.Substring(0,14))
    $mark=Join-Path $pyRoot 'ready.sha256'
    if (!(Test-Path -LiteralPath $archive)) { throw '没有找到 environment\runtime.zip。请完整解压开发包后再运行。' }
    if (!(Test-Path -LiteralPath $mark)) {
        Write-Host '首次启动，正在本机准备 Python 和 SimpleCAD。无需联网，请稍候。'
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $digest) { throw '运行包校验失败，请重新获取开发包。' }
        if (Test-Path -LiteralPath $pyRoot) { throw "运行目录不完整，请先将该目录改名再重试 $pyRoot" }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Directory]::CreateDirectory($env:SCA_TEAM_HOME) | Out-Null
        $stage=Join-Path $env:SCA_TEAM_HOME ('unpack-'+[guid]::NewGuid().ToString('N').Substring(0,10))
        if ((Split-Path -Parent $stage) -ne (Split-Path -Parent $pyRoot) -or (Test-Path -LiteralPath $stage)) {throw '临时目录不可用。'}
        [IO.Compression.ZipFile]::ExtractToDirectory($archive,$stage)
        [IO.File]::WriteAllText((Join-Path $stage 'ready.sha256'),$digest,[Text.Encoding]::ASCII)
        [IO.Directory]::Move($stage,$pyRoot)
    }
    if ([IO.File]::ReadAllText($mark) -ne $digest) { throw "运行版本校验失败，请将该目录改名后重试 $pyRoot" }
    $base=Join-Path $pyRoot 'python.exe'
    $python=$base
    $venv=Join-Path $root '.venv-sca'
    $isVenv=Test-Path -LiteralPath (Join-Path $venv 'team.ready')
    if ($Task -eq 'init') {
        & $base -B -s (Join-Path $PSScriptRoot 'venv_init.py')
        if ($LASTEXITCODE -ne 0) { throw '初始化未完成。仍可用启动开发版命令的 -Portable 选项直接使用内置运行环境。' }
        exit 0
    }
    if ($isVenv -and !$Portable) {
        $python=Join-Path $venv 'Scripts\python.exe'
        if (!(Test-Path -LiteralPath $python)) { throw '虚拟环境不完整。请改用 -Portable 模式或重新初始化。' }
    }
    $env:SCA_TEAM_BASE=$pyRoot
    $params=@($Task,'--port',"$Port")
    if($NoBrowser) { $params+='--no-browser' }
    if($Full) { $params+='--full' }
    & $python -B -s -u (Join-Path $PSScriptRoot 'team.py') @params
    exit $LASTEXITCODE
} catch {
    Write-Host "启动未完成。$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
