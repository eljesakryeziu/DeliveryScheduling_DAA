[CmdletBinding()]
param(
    [ValidateRange(0, 2147483647)]
    [int]$Seed = 42,

    [ValidateRange(0.01, 86400)]
    [double]$TimeLimit = 10,

    [ValidateRange(0, 100000)]
    [int]$Trials = 100,

    [string]$Python = 'python',

    [switch]$InstallDependencies
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($InstallDependencies) {
        & $Python -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) {
            throw "Installing dependencies failed (exit $LASTEXITCODE)."
        }
    }

    $seconds = $TimeLimit.ToString('G17', [Globalization.CultureInfo]::InvariantCulture)
    & $Python -B -u src/run_pipeline.py --seed $Seed --time-limit $seconds --trials $Trials
    if ($LASTEXITCODE -ne 0) {
        throw "The scheduling pipeline failed (exit $LASTEXITCODE)."
    }
}
finally {
    Pop-Location
}

