[CmdletBinding()]
param([switch]$Stop, [int]$GpuLayers = 99)

$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot 'artifacts/local'
$server = Join-Path $runtime 'llama-b12211-cuda12.4/llama-server.exe'
$model = Join-Path $runtime 'Qwen3.5-4B-Q8_0.gguf'
$pidFile = Join-Path $runtime 'server.pid'
$base = 'http://127.0.0.1:18080'
$modelAlias = 'qwen3.5-4b-q8'
$stderr = Join-Path $runtime 'server.stderr.log'
$env:NO_PROXY = (@($env:NO_PROXY, '127.0.0.1', 'localhost') | Where-Object { $_ }) -join ','

function Read-Models {
    try { return Invoke-RestMethod "$base/v1/models" -TimeoutSec 2 }
    catch { return $null }
}

$lock = [System.Threading.Mutex]::new($false, 'Local\ShortTripQwen18080')
$locked = $false
try {
    try { $locked = $lock.WaitOne([TimeSpan]::FromSeconds(190)) }
    catch [System.Threading.AbandonedMutexException] { $locked = $true }
    if (!$locked) { throw 'Another local Qwen startup is still in progress.' }

    if ($Stop) {
        if (Test-Path -LiteralPath $pidFile -PathType Leaf) {
            $savedPid = [int](Get-Content -LiteralPath $pidFile -Raw)
            $process = Get-Process -Id $savedPid -ErrorAction SilentlyContinue
            if ($process) {
                if ($process.Path -ne $server) { throw 'Saved PID belongs to a different executable.' }
                Stop-Process -Id $savedPid
                $process.WaitForExit(10000) | Out-Null
            }
            Remove-Item -LiteralPath $pidFile
        }
        Write-Host 'Packaged Qwen stopped.'
        return
    }

    $existing = Read-Models
    if ($modelAlias -in $existing.data.id) {
        Write-Host "Local Qwen is ready: $base/v1"
        return
    }
    $listen = [Net.Sockets.TcpClient]::new()
    try { $listen.Connect('127.0.0.1', 18080) }
    catch [Net.Sockets.SocketException] { }
    finally { $occupied = $listen.Connected; $listen.Dispose() }
    if ($occupied) { throw 'Port 18080 is in use by a different or unready service.' }
    if (!(Test-Path -LiteralPath $server -PathType Leaf) -or !(Test-Path -LiteralPath $model -PathType Leaf)) {
        throw 'The packaged Qwen runtime or weights are missing.'
    }

    $arguments = @(
        '--model', ('"' + $model + '"'), '--alias', $modelAlias,
        '--host', '127.0.0.1', '--port', '18080',
        '--ctx-size', '16384', '--parallel', '1',
        '--n-gpu-layers', [string]$GpuLayers, '--flash-attn', 'on',
        '--jinja', '--reasoning-budget', '0'
    )
    $processArgs = @{
        FilePath = $server
        ArgumentList = $arguments
        WorkingDirectory = $runtime
        WindowStyle = 'Hidden'
        PassThru = $true
        RedirectStandardOutput = Join-Path $runtime 'server.stdout.log'
        RedirectStandardError = $stderr
    }
    $previousTemplate = $env:LLAMA_ARG_CHAT_TEMPLATE_KWARGS
    try {
        $env:LLAMA_ARG_CHAT_TEMPLATE_KWARGS = '{"enable_thinking":false}'
        $process = Start-Process @processArgs
    } finally { $env:LLAMA_ARG_CHAT_TEMPLATE_KWARGS = $previousTemplate }
    Write-Host 'Loading Qwen3.5-4B Q8 on the GPU...'
    $timer = [Diagnostics.Stopwatch]::StartNew()
    try {
        while ($timer.Elapsed.TotalSeconds -lt 180) {
            if ($process.HasExited) { throw "Model server exited. Read $stderr" }
            $models = Read-Models
            if ($modelAlias -in $models.data.id) {
                $process.Id | Set-Content -LiteralPath $pidFile -Encoding ascii
                Write-Host "Local Qwen is ready: $base/v1"
                return
            }
            Start-Sleep -Milliseconds 750
        }
        throw "Model loading timed out. Read $stderr"
    } catch {
        if (!$process.HasExited) { Stop-Process -InputObject $process }
        throw
    }
} finally {
    if ($locked) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
