param([Parameter(Mandatory)][string]$Out,[Parameter(Mandatory)][string]$Campaign)
$ErrorActionPreference='Stop'
$e5PreviousKey=$env:DEEPSEEK_API_KEY
try {
  if (!$e5PreviousKey) {
    $e5KeyFile=Join-Path $PSScriptRoot '../../.secrets/deepseek.dpapi'
    $e5Sealed=ConvertTo-SecureString -String (Get-Content -LiteralPath $e5KeyFile -Raw).Trim()
    $env:DEEPSEEK_API_KEY=[Net.NetworkCredential]::new('', $e5Sealed).Password
  }
  $e5Python=Join-Path $PSScriptRoot '../../../ChinaTravel/.venv/Scripts/python.exe'
  & $e5Python -u -B -X utf8 (Join-Path $PSScriptRoot 'run_ppt_e5_v2.py') run $Out --campaign $Campaign --wait-e1
  $e5Exit=$LASTEXITCODE
} finally { $env:DEEPSEEK_API_KEY=$e5PreviousKey }
exit $e5Exit
