param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('prepare', 'check', 'verify', 'run', 'status', 'score')]
    [string]$Action,

    [Parameter(Position = 1)]
    [string]$Session
)

$ErrorActionPreference = 'Stop'
$studyPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$studyArguments = @((Join-Path $PSScriptRoot 'study.py'), $Action)
if ($Session) {
    $studyArguments += $Session
}
$env:PYTHONUTF8 = '1'
& $studyPython -B @studyArguments
if ($LASTEXITCODE -ne 0) {
    throw "Study command failed with exit code $LASTEXITCODE. Keep the printed log for review."
}
