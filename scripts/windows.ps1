$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Runtime = Join-Path $Root '.runtime'
$PythonExe = Join-Path $Root '.venv\Scripts\python.exe'
$ServerFile = Join-Path $Runtime 'server.json'

function Get-EditScoutInstance {
    if (-not (Test-Path -LiteralPath $ServerFile)) { return }
    try {
        $state = Get-Content -LiteralPath $ServerFile -Raw | ConvertFrom-Json
        if ($state.run -notmatch '^[a-f0-9]{32}$' -or $state.port -lt 1 -or $state.port -gt 65535) { return }
        $process = Get-Process -Id ([int]$state.pid) -ErrorAction Stop
        if ($process.ProcessName -ne 'python') { return }
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$($state.port)/api/health" -TimeoutSec 2
        if ($health.app -eq 'EditScout' -and $health.mode -eq 'demo') { return $state }
    } catch { return }
}

function Get-EditScoutPort {
    $port = '8765'
    $file = Join-Path $Root '.env'
    if (Test-Path -LiteralPath $file) {
        foreach ($line in (Get-Content -LiteralPath $file)) {
            if ($line -match '^\s*EDITSCOUT_PORT\s*=\s*(\d+)\s*$') { $port = $Matches[1] }
        }
    }
    if ($env:EDITSCOUT_PORT) { $port = $env:EDITSCOUT_PORT }
    if ($port -notmatch '^\d+$' -or [int]$port -lt 1024 -or [int]$port -gt 65535) { throw 'EDITSCOUT_PORT must be between 1024 and 65535.' }
    return [int]$port
}
