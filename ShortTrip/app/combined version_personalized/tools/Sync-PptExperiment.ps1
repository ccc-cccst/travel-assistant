[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$Destination,
    [Parameter(Mandatory)][int]$ExperimentProcessId
)

$ErrorActionPreference = 'Stop'
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$destinationPath = (Resolve-Path -LiteralPath $Destination).Path
if ($sourcePath -eq $destinationPath -or $destinationPath.StartsWith($sourcePath + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use a destination outside the source directory.'
}

do {
    & (Join-Path $env:SystemRoot 'System32/robocopy.exe') $sourcePath $destinationPath /E /R:1 /W:1 /NP /NFL /NDL /NJH /NJS
    $copyCode = $LASTEXITCODE
    $running = [bool](Get-Process -Id $ExperimentProcessId -ErrorAction SilentlyContinue)
    @{ copied_at = (Get-Date -Format o); copy_exit_code = $copyCode; experiment_running = $running } |
        ConvertTo-Json -Compress | Set-Content -LiteralPath (Join-Path $destinationPath 'SYNC_STATUS.json') -Encoding utf8
    if ($copyCode -gt 7) { Write-Warning "Copy reported exit code $copyCode." }
    if ($running) { Start-Sleep -Seconds 15 }
} while ($running)

