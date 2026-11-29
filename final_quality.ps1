param()

$ErrorActionPreference = 'Stop'
$finalPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$finalHome = Join-Path $PSScriptRoot 'runs/final-selection'
$finalSelection = Get-Content -LiteralPath (Join-Path $finalHome 'selection.json') -Raw | ConvertFrom-Json
$finalEvaluator = Join-Path (Split-Path -Parent $PSScriptRoot) '6301 held-out evaluation/evaluator/evaluate_set8.py'
$finalLockPath = Join-Path $PSScriptRoot 'runs/formal/runner.lock'
$finalLock = [IO.File]::Open($finalLockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)

try {
    & $finalPython -B $finalEvaluator --verify-only
    if ($LASTEXITCODE -ne 0) {
        throw 'The held-out evaluator or dataset failed its integrity check.'
    }
    $finalBaseline = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'b1-manifest.json') -Raw | ConvertFrom-Json
    $finalModels = @([pscustomobject]@{
        Name = 'B1'
        Upstream = Join-Path $PSScriptRoot 'checkpoints/fastdvdnet'
        Hashes = $finalBaseline.fastdvdnet_files_sha256
    })
    foreach ($finalCandidate in $finalSelection.candidates) {
        $finalModels += [pscustomobject]@{
            Name = $finalCandidate.session
            Upstream = Join-Path $PSScriptRoot $finalCandidate.upstream
            Hashes = $finalCandidate.files_sha256
        }
    }
    foreach ($finalModel in $finalModels) {
        foreach ($finalFile in $finalModel.Hashes.PSObject.Properties) {
            $finalHash = (Get-FileHash -LiteralPath (Join-Path $finalModel.Upstream $finalFile.Name) -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($finalHash -ne $finalFile.Value) {
                throw "Selected model source changed for $($finalModel.Name). Preserve it for review."
            }
        }
        $finalReport = Join-Path $finalHome "set8-$($finalModel.Name).json"
        if (Test-Path -LiteralPath $finalReport) {
            $finalSaved = Get-Content -LiteralPath $finalReport -Raw | ConvertFrom-Json
            foreach ($finalFile in $finalModel.Hashes.PSObject.Properties) {
                if ($finalSaved.candidate_fastdvdnet_files_sha256.($finalFile.Name) -ne $finalFile.Value) {
                    throw "Existing Set8 report uses different model files for $($finalModel.Name)."
                }
            }
            if ($finalSaved.cases.Count -ne 24 -or $finalSaved.candidate -ne $finalSelection.configuration -or
                $finalSaved.width -ne 640 -or $finalSaved.height -ne 360) {
                throw "Existing Set8 report has an unexpected workload for $($finalModel.Name)."
            }
            foreach ($finalCase in $finalSaved.cases) {
                if (($finalCase.seeds.seed -join ',') -ne '0,1,2' -or $finalCase.input_frames -gt 85) {
                    throw "Existing Set8 report has an unexpected seed or frame selection for $($finalModel.Name)."
                }
            }
            Write-Host "$($finalModel.Name) Set8 report already saved. Passed: $($finalSaved.passed)"
            continue
        }
        Write-Host "Scoring held-out Set8 for $($finalModel.Name)"
        & $finalPython -B $finalEvaluator --configuration $finalSelection.configuration --candidate-upstream $finalModel.Upstream --report $finalReport
        if ($LASTEXITCODE -notin @(0, 2)) {
            throw "Set8 evaluation failed for $($finalModel.Name). Keep the output for review."
        }
    }
    Write-Host 'Completed Set8 evaluation for B1 and both frozen formal candidates.'
} finally {
    $finalLock.Dispose()
}
