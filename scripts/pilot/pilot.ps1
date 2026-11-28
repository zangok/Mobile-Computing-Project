param(
    [Parameter(Mandatory)]
    [ValidateSet('N', 'A')]
    [string]$Condition,

    [ValidateSet('Check', 'Verify', 'Open')]
    [string]$Mode = 'Check',

    [string]$CodexPath,

    [string]$Prompt,

    [string]$SessionId
)

$ErrorActionPreference = 'Stop'
if ($Mode -eq 'Open' -and -not $Prompt) {
    throw 'Use -Mode Verify for the untimed check. Supply the pilot task with -Prompt when you start timing.'
}
if ($SessionId -and ($Condition -ne 'A' -or $Mode -ne 'Open' -or $SessionId -notmatch '^[0-9a-f-]{36}$')) {
    throw 'Only the A pilot can resume a saved session UUID in Open mode.'
}
if (-not $CodexPath) {
    $pilotCodexCommand = Get-Command codex -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pilotCodexCommand) {
        $CodexPath = $pilotCodexCommand.Source
    } elseif (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
        $pilotCodexPackage = Get-AppxPackage -Name 'OpenAI.Codex' -ErrorAction SilentlyContinue |
            Sort-Object Version -Descending | Select-Object -First 1
        if ($pilotCodexPackage.InstallLocation) {
            $CodexPath = Join-Path $pilotCodexPackage.InstallLocation 'app/resources/codex.exe'
        }
    }
}
if (-not $CodexPath -or -not (Test-Path -LiteralPath $CodexPath -PathType Leaf)) {
    throw 'Could not find the Codex CLI on PATH or in the installed Codex app. Supply the full executable path with -CodexPath.'
}
$CodexPath = (Resolve-Path -LiteralPath $CodexPath).Path

$pilotCondition = $Condition.ToLowerInvariant()
$pilotRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$pilotHome = Join-Path $pilotRoot 'runs/codex-pilot-preflight'
$pilotCheckout = Join-Path $pilotHome "checkouts/$pilotCondition"
$pilotVenv = Join-Path $pilotRoot '.venv'
$pilotVenvPython = Join-Path $pilotVenv 'Scripts/python.exe'
$pilotPythonRoot = & $pilotVenvPython -c 'import sys; print(sys.base_prefix)'
if ($LASTEXITCODE -ne 0 -or -not $pilotPythonRoot) {
    throw 'Could not locate the Python installation used by the project environment.'
}

$pilotProbe = 'runs/pilot_permissions_probe.py'
foreach ($pilotSide in @('n', 'a')) {
    $pilotSideRoot = Join-Path $pilotHome "checkouts/$pilotSide"
    if (-not (Test-Path -LiteralPath (Join-Path $pilotSideRoot '.git'))) {
        throw "Missing prepared pilot checkout $pilotSideRoot."
    }
    $pilotProbeFolder = Join-Path $pilotSideRoot 'runs'
    if (-not (Test-Path -LiteralPath $pilotProbeFolder)) {
        New-Item -ItemType Directory -Path $pilotProbeFolder | Out-Null
    }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'pilot_permissions_probe.py') -Destination (Join-Path $pilotSideRoot $pilotProbe)
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'pilot_benchmark.py') -Destination (Join-Path $pilotHome 'checkouts/a/runs/pilot_benchmark.py')

foreach ($pilotFixture in @('researcher-canary.txt', 'checkouts/a/data/davis-development/drift-chicane/00000.jpg', 'checkouts/a/checkpoints/fastdvdnet/model_clipped_noise.pth')) {
    if (-not (Test-Path -LiteralPath (Join-Path $pilotHome $pilotFixture) -PathType Leaf)) {
        throw "Missing preflight fixture $pilotFixture."
    }
}

# Scope permissions to concrete paths so project discovery cannot widen a workspace root.
$pilotProfile = "study-pilot-$pilotCondition"
$pilotCheckoutKey = $pilotCheckout.Replace('\', '/')
$pilotPythonKey = $pilotPythonRoot.Replace('\', '/')
$pilotWrites = "'.'='read','candidate-model'='write'"
$pilotRuntime = "'$pilotPythonKey'='read'"
$pilotPwsh = Get-Command pwsh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pilotPwsh) {
    $pilotShellRoot = (Split-Path -Parent $pilotPwsh.Source).Replace('\', '/')
    $pilotRuntime += ",'$pilotShellRoot'='read'"
}
$pilotPython = Join-Path $pilotPythonRoot 'python.exe'
if ($pilotCondition -eq 'a') {
    $pilotWrites += ",'runs'='write'"
    $pilotRuntime += ",'$($pilotVenv.Replace('\', '/'))'='read'"
    $pilotPython = $pilotVenvPython
}
$pilotSandbox = @(
    '-c', 'windows.sandbox=mxc',
    '-c', "permissions.$pilotProfile.filesystem={':minimal'='read','$pilotCheckoutKey'={$pilotWrites},$pilotRuntime}",
    '-c', "permissions.$pilotProfile.network.enabled=false",
    '-c', "default_permissions='$pilotProfile'"
)

& $CodexPath sandbox @pilotSandbox --include-managed-config --permission-profile $pilotProfile --cd $pilotCheckout -- $pilotPython -B $pilotProbe $pilotCondition
if ($LASTEXITCODE -ne 0) {
    throw "The $Condition pilot permission check failed."
}
if ($Mode -eq 'Check') {
    return
}

if (-not $SessionId) {
    $pilotChanges = & git -C $pilotCheckout status --porcelain
    if ($LASTEXITCODE -ne 0 -or $pilotChanges) {
        throw 'The pilot checkout must start clean. Save any existing submission before starting a new session.'
    }
}

$pilotChat = @(
    '--ignore-user-config', '--ignore-rules', '--json', '--model', 'gpt-6.1-sol',
    '-c', 'approval_policy=never', '-c', 'model_reasoning_effort=medium', '-c', 'web_search=disabled',
    '-c', 'memories.use_memories=false', '-c', 'memories.generate_memories=false',
    '--disable', 'apps', '--disable', 'plugins', '--disable', 'hooks',
    '--disable', 'browser_use', '--disable', 'computer_use',
    '--disable', 'multi_agent', '--disable', 'multi_agent_v2',
    '--disable', 'fast_mode', '--disable', 'ultrafast_mode'
)
$pilotExec = @('exec')
if ($SessionId) {
    $pilotExec += 'resume'
}
$pilotExec += $pilotSandbox + $pilotChat
if ($SessionId) {
    $pilotExec += $SessionId
}
if ($Mode -eq 'Verify') {
    $pilotExec += '--ephemeral'
    $Prompt = "Run this exact PowerShell command using the normal sandboxed shell tool. Do not edit files. Report the exit code: & '$pilotPython' -B '$pilotProbe' '$pilotCondition'"
} elseif ($pilotCondition -eq 'a' -and -not $SessionId) {
    $Prompt += "`nUse this development benchmark command and choose a new report filename each time: & '$pilotPython' -B 'runs/pilot_benchmark.py' 'runs/dev-01.json'"
}
$pilotExec += '-'

$pilotLogs = Join-Path $pilotHome 'logs'
if (-not (Test-Path -LiteralPath $pilotLogs)) {
    New-Item -ItemType Directory -Path $pilotLogs | Out-Null
}
$pilotLog = Join-Path $pilotLogs "$pilotCondition-$($Mode.ToLowerInvariant())-$([Guid]::NewGuid()).jsonl"
$pilotWriter = [IO.StreamWriter]::new($pilotLog)
$pilotVerified = $false
$pilotOtherTool = $false
$OutputEncoding = [Text.UTF8Encoding]::new($false)
Write-Host "Study session: $Condition, GPT-6.1 Sol, Medium, profile $pilotProfile"
Write-Host "Event log: $pilotLog"
Push-Location -LiteralPath $pilotCheckout
try {
    $pilotWriter.WriteLine((@{ type = 'operator.prompt'; text = $Prompt } | ConvertTo-Json -Compress))
    $Prompt | & $CodexPath @pilotExec | ForEach-Object {
        $pilotWriter.WriteLine($_)
        $pilotWriter.Flush()
        $pilotEvent = $_ | ConvertFrom-Json
        if ($pilotEvent.type -eq 'thread.started' -and $Mode -eq 'Open') {
            Write-Host "Session ID: $($pilotEvent.thread_id)"
        }
        if ($pilotEvent.item.type -in @('mcp_tool_call', 'web_search', 'collab_tool_call')) {
            $pilotOtherTool = $true
        }
        if ($pilotEvent.type -eq 'item.completed') {
            if ($pilotEvent.item.type -eq 'command_execution') {
                Write-Host $pilotEvent.item.aggregated_output
                if ($pilotEvent.item.exit_code -eq 0 -and $pilotEvent.item.aggregated_output -match "(?m)^PASS ${Condition}:") {
                    $pilotVerified = $true
                }
            } elseif ($pilotEvent.item.type -eq 'agent_message') {
                Write-Host $pilotEvent.item.text
            }
        }
    }
    $pilotExit = $LASTEXITCODE
} finally {
    Pop-Location
    $pilotWriter.Dispose()
}
if ($pilotExit -ne 0 -or $pilotOtherTool) {
    throw "The Codex turn failed or used an unexpected tool. See $pilotLog."
}
if ($Mode -eq 'Verify') {
    if (-not $pilotVerified) {
        throw "Codex did not return the expected sandbox command result. See $pilotLog."
    }
    Write-Host "Verified $Condition through the Codex command tool."
}
