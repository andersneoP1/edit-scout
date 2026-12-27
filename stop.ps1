. (Join-Path $PSScriptRoot 'scripts\windows.ps1')
$instance = Get-EditScoutInstance
if (-not $instance) {
    Write-Host 'No responding EditScout instance for this folder.'
    return
}
# The server consumes only its own run marker. No PID or process tree is killed.
$stop = Join-Path $Runtime ($instance.run + '.stop')
[System.IO.File]::WriteAllText($stop, '')
# Allow subprocesses owned by an active analysis to close on slow disks.
for ($i = 0; $i -lt 150; $i++) {
    Start-Sleep -Milliseconds 200
    if (-not (Test-Path -LiteralPath $ServerFile)) {
        Write-Host 'EditScout stopped.'
        return
    }
}
throw 'Shutdown not confirmed. Check .runtime\server-error.log.'
