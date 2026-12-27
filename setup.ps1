param([switch]$IfNeeded, [switch]$Dev, [switch]$Media, [switch]$Cuda, [switch]$Diagnostics)
. (Join-Path $PSScriptRoot 'scripts\windows.ps1')
Push-Location -LiteralPath $Root
try {
    $node = Get-Command node.exe -ErrorAction SilentlyContinue
    if (-not $node -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Install Node.js 22.12+ with npm, then retry.' }
    & node.exe -e "const [a,b]=process.versions.node.split('.').map(Number); if(a<22 || a===22 && b<12) process.exit(1)"
    if ($LASTEXITCODE) { throw 'Node.js 22.12+ is required.' }

    if (-not (Test-Path -LiteralPath $PythonExe)) {
        $created = $false
        if (Get-Command py.exe -ErrorAction SilentlyContinue) {
            $versions = (& py.exe -0p) -join ' '
            foreach ($version in @('-3.13','-3.14','-3.12')) {
                if ($versions.Contains($version.Substring(1))) {
                    & py.exe $version -m venv .venv
                    if ($LASTEXITCODE) { throw 'Could not create .venv.' }
                    $created = $true
                    break
                }
            }
        }
        if (-not $created) {
            if (-not (Get-Command python.exe -ErrorAction SilentlyContinue)) { throw 'Install Python 3.12-3.14 with the Python launcher.' }
            & python.exe -c 'import sys;sys.exit(0 if (3,12)<=sys.version_info[:2]<=(3,14) else 1)'
            if ($LASTEXITCODE) { throw 'Install Python 3.12-3.14.' }
            & python.exe -m venv .venv
            if ($LASTEXITCODE) { throw 'Could not create .venv.' }
        }
    }
    & $PythonExe -c 'import sys;sys.exit(0 if (3,12)<=sys.version_info[:2]<=(3,14) else 1)'
    if ($LASTEXITCODE) { throw 'Use a Python 3.12-3.14 virtual environment.' }
    New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
    $stamp = Join-Path $Runtime 'build.txt'
    $inputs = @(Get-ChildItem -Path frontend\src,frontend\public -Recurse -File)
    $inputs += @(Get-Item -Path frontend\*.json,frontend\index.html,frontend\vite.config.ts,backend\requirements*.txt)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $digest = ($inputs | Sort-Object FullName | ForEach-Object {
            [Convert]::ToBase64String($sha.ComputeHash([System.IO.File]::ReadAllBytes($_.FullName)))
        }) -join ''
    } finally { $sha.Dispose() }
    $ready = (Test-Path -LiteralPath $stamp) -and ((Get-Content -LiteralPath $stamp -Raw).Trim() -eq $digest)
    if ($IfNeeded -and -not ($Media -or $Cuda -or $Diagnostics -or $Dev) -and $ready -and (Test-Path 'frontend\dist\index.html') -and (Test-Path 'frontend\node_modules\.bin\vite.cmd')) {
        & $PythonExe -c 'import uvicorn,sqlalchemy,fastapi,httpx2,win32cred,tzdata,psutil' 2>$null
        if ($LASTEXITCODE -eq 0) { return }
    }
    $requirements = if ($Dev) { 'backend\requirements-dev.txt' } else { 'backend\requirements.txt' }
    & $PythonExe -m pip install --disable-pip-version-check -r $requirements
    if ($LASTEXITCODE) { throw 'Installing Python packages failed.' }
    & $PythonExe -m pip check
    if ($LASTEXITCODE) { throw 'Python dependency check failed.' }
    & $PythonExe -m backend.main
    if ($LASTEXITCODE) { throw 'SQLite initialization failed.' }
    Push-Location -LiteralPath (Join-Path $Root 'frontend')
    try {
        & npm.cmd ci --no-audit --no-fund --ignore-scripts
        if ($LASTEXITCODE) { throw 'npm ci failed.' }
        & npm.cmd run build
        if ($LASTEXITCODE) { throw 'Frontend build failed.' }
    } finally { Pop-Location }
    Set-Content -LiteralPath $stamp -Value $digest -Encoding Ascii
    Write-Host 'EditScout setup complete.'
    if ($Media -or $Cuda) {
        & $PythonExe -m pip install --disable-pip-version-check --only-binary=:all: -r backend\requirements-media.txt
        if ($LASTEXITCODE) { throw 'Optional media packages were not installed. Base application is available.' }
        & $PythonExe -m scripts.install_media --ffmpeg --models base small
        if ($LASTEXITCODE) { throw 'Check local media tools and models. Base application is available.' }
    }
    if ($Cuda) {
        & $PythonExe -m pip install --disable-pip-version-check --only-binary=:all: --no-cache-dir --timeout 120 -r backend\requirements-cuda.txt
        if ($LASTEXITCODE) { throw 'Optional NVIDIA runtime failed. CPU analysis remains available.' }
    }
    if ($Cuda -or $Media) {
        & $PythonExe -m pip check
        if ($LASTEXITCODE) { throw 'Check optional Python dependencies.' }
    }
    if ($Diagnostics) { & $PythonExe -m scripts.check_tools }
} finally { Pop-Location }
