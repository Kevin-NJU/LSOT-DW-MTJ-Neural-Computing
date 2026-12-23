param(
    [ValidateSet('sync','run','pull','stop-gui')] [string]$Action = 'run',
    [string]$Script = 'sim/common/saf_dwmtj_baseline.mx3',
    [string]$RunId = 'smoke_baseline',
    [switch]$IncludeOvf
)

$ErrorActionPreference = 'Stop'
$SshHost = 'rog'
$RemoteRoot = 'C:\Users\GBTKevin\Mumax3_Workspaces\SAF-DWMTJ-LIF'
$MumaxExe = 'C:\ActiveTcl\Mumax3\mumax3.exe'
$LocalRoot = Split-Path -Parent $PSScriptRoot

function Invoke-RogPs([string]$Code, [switch]$ThrowOnError) {
    $b64 = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($Code))
    ssh $SshHost "powershell -NoProfile -EncodedCommand $b64"
    if ($LASTEXITCODE -ne 0) {
        if ($ThrowOnError) { throw "Remote command failed ($LASTEXITCODE)." }
        exit $LASTEXITCODE
    }
}

function Sync-Rog {
    $archiveName = "mumax-sync-$([guid]::NewGuid()).tar"
    $archive = Join-Path ([IO.Path]::GetTempPath()) $archiveName
    Invoke-RogPs @"
`$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path '$RemoteRoot', '$RemoteRoot\sim', '$RemoteRoot\config', '$RemoteRoot\results' | Out-Null
if (Test-Path -LiteralPath '$RemoteRoot\legacy') { throw 'Remote legacy already exists.' }
"@
    try {
        tar.exe -cf $archive -C $LocalRoot sim config
        if ($LASTEXITCODE -ne 0) { throw "Local tar failed ($LASTEXITCODE)." }
        scp $archive "${SshHost}:$RemoteRoot/$archiveName".Replace('\', '/')
        if ($LASTEXITCODE -ne 0) { throw "Archive upload failed ($LASTEXITCODE)." }
        Invoke-RogPs @"
`$ErrorActionPreference = 'Stop'
try {
    tar.exe -xf '$RemoteRoot\$archiveName' -C '$RemoteRoot'
    if (`$LASTEXITCODE -ne 0) { exit `$LASTEXITCODE }
    foreach (`$file in 'sim\common\saf_dwmtj_baseline.mx3', 'config\baseline_params.json') {
        if (!(Test-Path -LiteralPath (Join-Path '$RemoteRoot' `$file) -PathType Leaf)) { throw "Missing `$file" }
    }
    if (Test-Path -LiteralPath '$RemoteRoot\legacy') { throw 'Remote legacy exists.' }
    Write-Output 'ROG sync verified: sim and config present, legacy absent.'
} finally {
    Remove-Item -LiteralPath '$RemoteRoot\$archiveName'
}
"@
    } finally {
        Remove-Item -LiteralPath $archive -ErrorAction SilentlyContinue
    }
}

function Pull-Rog {
    $localOut = Join-Path $LocalRoot "results\$RunIdRel"
    New-Item -ItemType Directory -Force -Path $localOut | Out-Null
    $archiveName = "mumax-pull-$([guid]::NewGuid()).tar"
    $localTar = Join-Path ([IO.Path]::GetTempPath()) $archiveName
    $remoteTar = "$RemoteRoot\$archiveName"
    try {
        $pack = @"
`$ErrorActionPreference = 'Stop'
if (!(Test-Path -LiteralPath '$remoteOut\table.txt' -PathType Leaf)) { throw 'Remote table.txt is missing.' }
`$files = Get-ChildItem -LiteralPath '$remoteOut' -File | Where-Object {
    `$_.Name -in 'table.txt', 'log.txt', 'run.log' -or ('$($IncludeOvf.IsPresent)' -eq 'True' -and `$_.Name -like 'm*.ovf')
} | Select-Object -ExpandProperty Name
`$files | tar.exe -cf '$remoteTar' -C '$remoteOut' -T -
exit `$LASTEXITCODE
"@
        Invoke-RogPs $pack -ThrowOnError
        scp "${SshHost}:$remoteTar".Replace('\', '/') $localTar
        if ($LASTEXITCODE -ne 0) { throw "Archive download failed ($LASTEXITCODE)." }
        tar.exe -xf $localTar -C $localOut
        if ($LASTEXITCODE -ne 0) { throw "Local extraction failed ($LASTEXITCODE)." }
        if (!(Test-Path -LiteralPath (Join-Path $localOut 'table.txt') -PathType Leaf)) {
            throw 'Local table.txt is missing.'
        }
    } finally {
        Remove-Item -LiteralPath $localTar -ErrorAction SilentlyContinue
        Invoke-RogPs "if (Test-Path -LiteralPath '$remoteTar') { Remove-Item -LiteralPath '$remoteTar' -ErrorAction Stop }" -ThrowOnError
    }
}

if ($Action -in 'run', 'pull') {
    if ($RunId -notmatch '\A[A-Za-z0-9_-]+(?:[/\\][A-Za-z0-9_-]+)*\z') {
        throw 'RunId must be a relative path with letters, digits, underscores, or hyphens in each segment.'
    }
    $RunIdRel = $RunId -replace '/', '\'
    $remoteOut = "$RemoteRoot\results\$RunIdRel"
}

switch ($Action) {
    'sync' { Sync-Rog }
    'run' {
        if ($Script -notmatch '\A[A-Za-z0-9_. -]+(?:[/\\][A-Za-z0-9_. -]+)*\.mx3\z' -or
            ($Script -split '[/\\]') -match '^\.{1,2}$') {
            throw 'Script must be a workspace-relative .mx3 path.'
        }
        Sync-Rog
        $remoteScript = Join-Path $RemoteRoot $Script
        Invoke-RogPs @"
`$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath '$RemoteRoot'
New-Item -ItemType Directory -Force -Path '$remoteOut' | Out-Null
`$log = [IO.Path]::GetTempFileName()
try {
    # The equals form passes an empty HTTP address through Windows PowerShell 5.1.
    `$ErrorActionPreference = 'Continue'
    & '$MumaxExe' -f '-http=' -o '$remoteOut' '$remoteScript' 2>&1 | Tee-Object -FilePath `$log
    `$code = `$LASTEXITCODE
    `$ErrorActionPreference = 'Stop'
    Move-Item -LiteralPath `$log -Destination '$remoteOut\run.log' -Force
    exit `$code
} finally {
    if (Test-Path -LiteralPath `$log) { Remove-Item -LiteralPath `$log }
}
"@
        Pull-Rog
    }
    'pull' { Pull-Rog }
    'stop-gui' { Invoke-RogPs 'Stop-Process -Name mumax3 -Force -ErrorAction SilentlyContinue' }
}
