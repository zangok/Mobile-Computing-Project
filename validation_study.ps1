param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('prepare', 'check', 'verify', 'run', 'status', 'score', 'summarize')]
    [string]$Action,

    [Parameter(Position = 1)]
    [ValidateSet('frequent-01', 'staged-01')]
    [string]$Session
)

$ErrorActionPreference = 'Stop'
$validationPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$validationArguments = @('-B', (Join-Path $PSScriptRoot 'validation_study.py'), $Action)
if ($Session) { $validationArguments += $Session }
$env:PYTHONUTF8 = '1'
& $validationPython @validationArguments
if ($LASTEXITCODE -ne 0) {
    throw "Validation follow-up failed with exit code $LASTEXITCODE. Preserve the printed log for review."
}
