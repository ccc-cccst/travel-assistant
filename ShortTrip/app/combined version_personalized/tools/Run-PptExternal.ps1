param(
  [Parameter(Mandatory)][string]$Out,
  [switch]$Smoke,
  [ValidateSet('deepseek','qwen')][string]$SmokeProvider,
  [ValidateSet('direct','react','nesy','shorttrip')][string]$SmokeMethod
)
$ErrorActionPreference = 'Stop'
$p073PreviousKey = $env:DEEPSEEK_API_KEY
try {
  if (!$p073PreviousKey -and $SmokeProvider -ne 'qwen') {
    $p073KeyFile = Join-Path $PSScriptRoot '../../.secrets/deepseek.dpapi'
    $p073Sealed = ConvertTo-SecureString -String (Get-Content -LiteralPath $p073KeyFile -Raw).Trim()
    $env:DEEPSEEK_API_KEY = [Net.NetworkCredential]::new('', $p073Sealed).Password
  }
  $p073Python = Join-Path $PSScriptRoot '../../../ChinaTravel/.venv/Scripts/python.exe'
  $p073Arguments = @((Join-Path $PSScriptRoot 'run_ppt_external.py'), $Out)
  if ($Smoke) { $p073Arguments += '--smoke' }
  if ($SmokeProvider) { $p073Arguments += @('--smoke-provider', $SmokeProvider) }
  if ($SmokeMethod) { $p073Arguments += @('--smoke-method', $SmokeMethod) }
  & $p073Python -u -B -X utf8 @p073Arguments
  $p073Exit = $LASTEXITCODE
} finally {
  $env:DEEPSEEK_API_KEY = $p073PreviousKey
}
exit $p073Exit
