[CmdletBinding()]
param(
    [ValidateSet('Status','Snapshot','Close','Restore','Listen','Send','SelfTest')]
    [string]$Action = 'Status',
    [string]$StatePath = 'scripts\.comsol_session_state.json',
    [string]$ComsolExe = 'C:\Program Files\COMSOL\COMSOL64\Multiphysics\bin\win64\comsol.exe',
    [string]$WorkspaceRoot = 'c:\Users\28960\COMSOL_Workspaces\Micromagnetics',
    [string[]]$ExtraFiles = @(),
    [int]$CloseTimeoutSec = 15,
    [switch]$ForceKill,
    [ValidateSet('Status','Snapshot','Close','Restore')]
    [string]$RemoteAction = 'Status',
    [ValidateSet('Minimized','Normal')]
    [string]$WindowStyle = 'Minimized',
    [ValidateRange(1,2147483647)]
    [int]$PollMs = 500,
    [ValidateRange(1,2147483647)]
    [int]$WaitSec = 30,
    [ValidateRange(0,2147483647)]
    [int]$MaxRequests = 0,
    [string]$BridgeDir = 'scripts'
)

$ErrorActionPreference = 'Stop'
$processNames = 'comsol', 'ComsolUI'
if (-not [IO.Path]::IsPathRooted($StatePath)) {
    $StatePath = Join-Path $WorkspaceRoot $StatePath
}

function Get-TitleInfo([string]$Title) {
    $label = ($Title -replace '\s+-\s+COMSOL.*$', '').Trim()
    $filename = $label.Trim('*').Trim()
    [pscustomobject]@{
        filename = $filename
        isDirty = $label.StartsWith('*') -or $label.EndsWith('*')
    }
}

function Get-ExistingMph([string]$Path) {
    if ($Path -like '*.mph' -and (Test-Path -LiteralPath $Path -PathType Leaf)) {
        (Get-Item -LiteralPath $Path).FullName
    }
}

function Resolve-ModelPath([string]$CommandLine, [string]$Filename) {
    # Try each argument boundary so unquoted paths containing spaces also work.
    $pattern = '(?:^|\s)(?="([^"]+\.mph)"(?=\s|$)|([^"\s][^"]*?\.mph)(?=\s|$))'
    foreach ($match in [regex]::Matches($CommandLine, $pattern, 'IgnoreCase')) {
        $candidate = $match.Groups[1].Value + $match.Groups[2].Value
        $path = Get-ExistingMph $candidate
        if ($path) { return $path }
    }
    if ($Filename -notlike '*.mph') { return }

    $recentDir = Join-Path $env:USERPROFILE '.comsol\v64\recent\applications'
    $recent = foreach ($file in Get-ChildItem -LiteralPath $recentDir -Filter 'recent*.xml' -File -ErrorAction SilentlyContinue) {
        try {
            $xml = [xml][IO.File]::ReadAllText($file.FullName)
            foreach ($entry in $xml.SelectNodes('//*[@modelLocation]')) {
                if ($entry.filename -eq $Filename -or $entry.modelTitle -eq $Filename) {
                    $time = 0L
                    if ([long]::TryParse($entry.time, [ref]$time)) {
                        [pscustomobject]@{ time = $time; path = [string]$entry.modelLocation }
                    }
                }
            }
        } catch {
            Write-Verbose "Skipping recent entry '$($file.FullName)': $($_.Exception.Message)"
        }
    }
    foreach ($entry in $recent | Sort-Object -Property @{Expression = 'time'; Descending = $true}, path) {
        $path = Get-ExistingMph $entry.path
        if ($path) { return $path }
    }

    $matches = @(Get-ChildItem -LiteralPath $WorkspaceRoot -Recurse -File -Filter '*.mph' |
        Where-Object { $_.Name -eq $Filename } | Select-Object -First 2)
    if ($matches.Count -eq 1) { return $matches[0].FullName }
}

function Get-UniqueMphFiles([string[]]$Paths) {
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($candidate in $Paths) {
        $path = Get-ExistingMph $candidate
        if ($path -and $seen.Add($path)) { $path }
    }
}

function Get-Session([System.Diagnostics.Process[]]$Processes) {
    $windows = @(foreach ($proc in $Processes) {
        $title = $proc.MainWindowTitle
        $info = Get-TitleInfo $title
        $commandLine = ''
        try {
            $commandLine = (Get-CimInstance Win32_Process -Filter "ProcessId = $($proc.Id)").CommandLine
        } catch {
            Write-Verbose "Command line unavailable for PID $($proc.Id): $($_.Exception.Message)"
        }
        $path = Resolve-ModelPath $commandLine $info.filename
        [pscustomobject]@{
            pid = $proc.Id
            processName = $proc.ProcessName
            windowVisible = ($proc.MainWindowHandle -ne [IntPtr]::Zero)
            title = $title
            path = $path
            resolved = [bool]$path
            isDirty = $info.isDirty
        }
    })
    [pscustomobject]@{
        windows = $windows
        files = @(Get-UniqueMphFiles $windows.path)
    }
}

function Read-State {
    if (Test-Path -LiteralPath $StatePath -PathType Leaf) {
        ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($StatePath))
    }
}

function Show-Status($Session) {
    "COMSOL GUI processes: $($Session.windows.Count)"
    foreach ($window in $Session.windows) {
        "PID $($window.pid) [$($window.processName)] visible=$($window.windowVisible) dirty=$($window.isDirty) resolved=$($window.resolved) path='$($window.path)' title='$($window.title)'"
    }
    $state = Read-State
    if ($null -eq $state) {
        "State file absent: $StatePath"
    } else {
        "State file: $StatePath ($($state.windows.Count) window(s), $($state.files.Count) file(s))"
    }
}

function Get-ComsolProcesses {
    Get-Process -Name $processNames -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessName -eq 'ComsolUI' -or $_.MainWindowHandle -ne [IntPtr]::Zero } |
        Sort-Object Id
}

function Write-JsonAtomic($Path, $Object) {
    $temp = "$Path.tmp.$PID"
    try {
        $json = ConvertTo-Json -InputObject $Object -Depth 6
        [IO.File]::WriteAllText($temp, $json, [Text.UTF8Encoding]::new($false))
        if ([IO.File]::Exists($Path)) {
            [IO.File]::Replace($temp, $Path, [NullString]::Value)
        } else {
            [IO.File]::Move($temp, $Path)
        }
    } finally {
        [IO.File]::Delete($temp)
    }
}

function Read-Json($Path) {
    # Allow atomic replacement while a reader holds the previous version.
    $share = [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete
    $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, $share)
    try {
        $reader = [IO.StreamReader]::new($stream)
        ConvertFrom-Json -InputObject ($reader.ReadToEnd())
    } finally {
        $stream.Dispose()
    }
}

function Invoke-ComsolAction {
    param(
        [ValidateSet('Status','Snapshot','Close','Restore')][string]$Action,
        [string[]]$ExtraFiles,
        [switch]$ForceKill,
        [int]$CloseTimeoutSec,
        [ValidateSet('Minimized','Normal')][string]$WindowStyle,
        $Result
    )

    if ($Action -eq 'Restore') {
        $state = Read-State
        $files = @(Get-UniqueMphFiles (@($state.files) + $ExtraFiles))
        if ($files.Count -eq 0) {
            'No existing .mph files to restore.'
            return
        }
        for ($i = 0; $i -lt $files.Count; $i++) {
            if ($i -gt 0) { Start-Sleep -Milliseconds 1500 }
            $file = $files[$i]
            $proc = Start-Process -FilePath $ComsolExe -ArgumentList ('"' + $file + '"') -WindowStyle $WindowStyle -PassThru
            $Result.launched += [pscustomobject]@{ pid = $proc.Id; path = $file }
            "Launched PID $($proc.Id): $file"
        }
        return
    }

    $processes = @(Get-ComsolProcesses)
    $session = Get-Session $processes
    $Result.session = $session
    if ($Action -eq 'Status') {
        Show-Status $session
        return
    }

    Write-JsonAtomic $StatePath $session
    "Snapshot saved: $StatePath ($($session.windows.Count) window(s), $($session.files.Count) file(s))"
    if ($Action -eq 'Snapshot') { return }

    $dirty = @($session.windows | Where-Object { $_.isDirty })
    if ($dirty.Count -gt 0 -and -not $ForceKill) {
        throw "Unsaved COMSOL windows. Press Ctrl+S in each window, then retry: $($dirty.title -join '; ')"
    }
    foreach ($proc in $processes) {
        if (-not $proc.HasExited) { [void]$proc.CloseMainWindow() }
    }

    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        $remaining = @(Get-ComsolProcesses)
        if ($remaining.Count -eq 0 -or $timer.Elapsed.TotalSeconds -ge $CloseTimeoutSec) { break }
        Start-Sleep -Milliseconds 200
    }
    if ($remaining.Count -gt 0) {
        if (-not $ForceKill) { throw "COMSOL close timed out. Remaining PIDs: $($remaining.Id -join ', ')" }
        $remaining | Stop-Process -Force
    }
}

function Start-BridgeListener {
    [void][IO.Directory]::CreateDirectory($BridgeDir)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $hash = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($BridgeDir.ToUpperInvariant())))
    } finally {
        $sha.Dispose()
    }
    $mutex = [Threading.Mutex]::new($false, "Local\MicromagneticsComsolBridge_$hash")
    $ownsMutex = $false
    try {
        try {
            $ownsMutex = $mutex.WaitOne(0)
        } catch [Threading.AbandonedMutexException] {
            $ownsMutex = $true
        }
        if (-not $ownsMutex) { throw "COMSOL desktop bridge already listening on $BridgeDir." }

        $alive = @{
            pid = $PID
            sessionId = [Diagnostics.Process]::GetCurrentProcess().SessionId
            startedUtc = [DateTime]::UtcNow.ToString('o')
        }
        "COMSOL Desktop Bridge listening in Session $($alive.sessionId), BridgeDir=$BridgeDir. Press Ctrl+C to stop."
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $nextBeat = 0L
        $nextPoll = 0L
        $handled = 0
        while ($true) {
            if ($clock.ElapsedMilliseconds -ge $nextBeat) {
                $alive.lastBeatUtc = [DateTime]::UtcNow.ToString('o')
                Write-JsonAtomic $alivePath $alive
                $nextBeat = $clock.ElapsedMilliseconds + 1000
            }
            if ($clock.ElapsedMilliseconds -ge $nextPoll) {
                if ([IO.File]::Exists($requestPath)) {
                    $res = @{ id = $null; action = $null; ok = $false; output = @(); session = $null; launched = @() }
                    try {
                        try {
                            $request = Read-Json $requestPath
                        } finally {
                            [IO.File]::Delete($requestPath)
                        }
                        $res.id = $request.id
                        $res.action = $request.action
                        if (-not $request.id) { throw 'COMSOL bridge request is missing an id.' }
                        $actionParams = @{
                            Action = $request.action
                            ExtraFiles = $request.extraFiles
                            ForceKill = [bool]$request.forceKill
                            CloseTimeoutSec = $request.closeTimeoutSec
                            WindowStyle = $request.windowStyle
                            Result = $res
                        }
                        Invoke-ComsolAction @actionParams |
                            ForEach-Object { $res.output += $_ }
                        $res.ok = $true
                        $res.message = "COMSOL $($res.action) completed."
                    } catch {
                        $res.message = $_.Exception.Message
                    }
                    $res.timestampUtc = [DateTime]::UtcNow.ToString('o')
                    Write-JsonAtomic $responsePath $res
                    "COMSOL bridge request $($res.id): $($res.action), ok=$($res.ok)"
                    $handled++
                    if ($MaxRequests -gt 0 -and $handled -ge $MaxRequests) { break }
                }
                $nextPoll = $clock.ElapsedMilliseconds + $PollMs
            }
            $delay = [Math]::Min($nextBeat, $nextPoll) - $clock.ElapsedMilliseconds
            Start-Sleep -Milliseconds ([Math]::Max(0, $delay))
        }
    } finally {
        if ($ownsMutex) {
            try {
                if ([IO.File]::Exists($alivePath) -and (Read-Json $alivePath).pid -eq $PID) {
                    [IO.File]::Delete($alivePath)
                }
            } finally {
                $mutex.ReleaseMutex()
                $mutex.Dispose()
            }
        } else {
            $mutex.Dispose()
        }
    }
}

function Send-BridgeRequest {
    $age = [double]::PositiveInfinity
    try {
        $beat = [DateTimeOffset]::Parse((Read-Json $alivePath).lastBeatUtc)
        $age = [Math]::Abs(([DateTimeOffset]::UtcNow - $beat).TotalSeconds)
    } catch {
        Write-Verbose "Bridge heartbeat unavailable: $($_.Exception.Message)"
    }
    if ($age -gt 10) {
        throw 'COMSOL desktop bridge is not running. Start scripts\archive\start_comsol_bridge.cmd on desktop first.'
    }

    $id = [guid]::NewGuid().ToString('N')
    Write-JsonAtomic $requestPath @{
        id = $id
        action = $RemoteAction
        extraFiles = @($ExtraFiles)
        forceKill = [bool]$ForceKill
        closeTimeoutSec = $CloseTimeoutSec
        windowStyle = $WindowStyle
    }

    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        if ([IO.File]::Exists($responsePath)) {
            $res = Read-Json $responsePath
            if ($res.id -eq $id) {
                if ($res.output) { $res.output } else { $res.message }
                if ($res.ok -ne $true) { throw $res.message }
                return
            }
        }
        $remainingMs = $WaitSec * 1000L - $timer.ElapsedMilliseconds
        if ($remainingMs -gt 0) { Start-Sleep -Milliseconds ([Math]::Min($PollMs, $remainingMs)) }
    } while ($timer.Elapsed.TotalSeconds -lt $WaitSec)
    throw "Timed out after $WaitSec seconds waiting for COMSOL bridge request $id ($RemoteAction)."
}

function Test-BridgeRoundTrip {
    $testDir = Join-Path ([IO.Path]::GetTempPath()) ('comsol_bridge_test_' + [guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($testDir)
    $child = $null
    $powershell = Join-Path $PSHOME 'powershell.exe'
    try {
        $arguments = "-NoProfile -ExecutionPolicy Bypass -File ""$PSCommandPath"" -Action Listen -BridgeDir ""$testDir"" -MaxRequests 1 -PollMs 100"
        $child = Start-Process -FilePath $powershell -ArgumentList $arguments -WindowStyle Hidden -PassThru
        $testAlive = Join-Path $testDir '.comsol_bridge_alive.json'
        $timer = [Diagnostics.Stopwatch]::StartNew()
        while (-not [IO.File]::Exists($testAlive)) {
            if ($child.HasExited -or $timer.Elapsed.TotalSeconds -ge 10) {
                throw 'SelfTest failed: bridge listener did not publish its heartbeat.'
            }
            Start-Sleep -Milliseconds 100
        }

        $output = @(& $powershell -NoProfile -ExecutionPolicy Bypass -File $PSCommandPath -Action Send -RemoteAction Status -BridgeDir $testDir -WaitSec 15)
        if ($LASTEXITCODE -ne 0 -or -not ($output -match '^COMSOL GUI processes:')) {
            throw 'SelfTest failed: bridge Status round-trip.'
        }
        if (-not $child.WaitForExit(10000) -or $child.ExitCode -ne 0 -or [IO.File]::Exists($testAlive)) {
            throw 'SelfTest failed: bridge listener did not exit cleanly.'
        }
        'PASS: Bridge Status round-trip.'
    } finally {
        if ($child) {
            if (-not $child.HasExited) {
                $child.Kill()
                $child.WaitForExit()
            }
            $child.Dispose()
        }
        Get-ChildItem -LiteralPath $testDir -Force -File | Remove-Item -Force
        Remove-Item -LiteralPath $testDir
    }
}

if (-not [IO.Path]::IsPathRooted($BridgeDir)) {
    $BridgeDir = Join-Path $WorkspaceRoot $BridgeDir
}
$BridgeDir = [IO.Path]::GetFullPath($BridgeDir)
if ($BridgeDir -ne [IO.Path]::GetPathRoot($BridgeDir)) {
    $BridgeDir = $BridgeDir.TrimEnd('\', '/')
}
$alivePath = Join-Path $BridgeDir '.comsol_bridge_alive.json'
$requestPath = Join-Path $BridgeDir '.comsol_bridge_req.json'
$responsePath = Join-Path $BridgeDir '.comsol_bridge_res.json'

if ($Action -eq 'SelfTest') {
    $name = 'Local-SOT-DWMTJ-Kevin(cover Lingchen)_renamed.mph'
    $title = "$name - COMSOL Multiphysics 6.4"
    $clean = Get-TitleInfo $title
    $leading = Get-TitleInfo "*$title"
    $trailing = Get-TitleInfo "$name* - COMSOL Multiphysics 6.4"
    if ($clean.isDirty -or -not $leading.isDirty -or -not $trailing.isDirty -or
        $clean.filename -cne $name -or $leading.filename -cne $name -or $trailing.filename -cne $name) {
        throw 'SelfTest failed: title parsing or dirty detection.'
    }
    "PASS: Title parsing (clean=$($clean.isDirty), leading star=$($leading.isDirty), trailing star=$($trailing.isDirty))."

    $expected = Get-ExistingMph (Join-Path $WorkspaceRoot "models\templates\$name")
    $resolved = Resolve-ModelPath '' $clean.filename
    if (-not $expected -or $resolved -ne $expected) {
        throw "SelfTest failed: expected '$expected', resolved '$resolved'."
    }
    "PASS: Tier 2 / Tier 3 resolved $resolved"

    $status = @(Show-Status (Get-Session -Processes @()))
    if ($status[0] -cne 'COMSOL GUI processes: 0' -or $status.Count -ne 2) {
        throw 'SelfTest failed: Status with zero GUI processes.'
    }
    $status
    'PASS: Status with zero GUI processes.'
    Test-BridgeRoundTrip
    'SelfTest passed.'
    exit 0
}

switch ($Action) {
    'Listen' { Start-BridgeListener }
    'Send' { Send-BridgeRequest }
    default {
        $actionParams = @{
            Action = $Action
            ExtraFiles = $ExtraFiles
            ForceKill = $ForceKill
            CloseTimeoutSec = $CloseTimeoutSec
            WindowStyle = $WindowStyle
            Result = @{ session = $null; launched = @() }
        }
        Invoke-ComsolAction @actionParams
    }
}
