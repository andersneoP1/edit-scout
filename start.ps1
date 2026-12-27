param([switch]$NoBrowser, [switch]$Diagnostics)
. (Join-Path $PSScriptRoot 'scripts\windows.ps1')
$instance = Get-EditScoutInstance
if (-not $instance) {
    $port = Get-EditScoutPort
    & (Join-Path $Root 'setup.ps1') -IfNeeded
    $server = Start-Process -FilePath $PythonExe -ArgumentList '-m','scripts.serve',$port -WorkingDirectory $Root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $Runtime 'server.log') -RedirectStandardError (Join-Path $Runtime 'server-error.log')
    for ($i = 0; $i -lt 100; $i++) {
        Start-Sleep -Milliseconds 200
        $instance = Get-EditScoutInstance
        if ($instance) { break }
        if ($server.HasExited) { break }
    }
    if (-not $instance) { throw 'EditScout did not start. Check .runtime\server-error.log.' }
    if ($port -ne $instance.port) { Write-Host "Port $port was busy. Using $($instance.port)." }
}
$url = "http://127.0.0.1:$($instance.port)/"
Write-Host "EditScout v0.3.2 - $url"
if ($Diagnostics) {
    Push-Location -LiteralPath $Root
    try { & $PythonExe -m scripts.check_tools } finally { Pop-Location }
}
if (-not $NoBrowser) { Start-Process -FilePath $url }
