param([Parameter(Mandatory=$true)][string]$Directory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'ru-RU' } | Select-Object -First 1
    if (-not $voice) { throw 'Install a local Russian Windows desktop voice to reproduce the speech samples.' }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $lines = Get-Content -LiteralPath (Join-Path $Directory 'sample.json') -Encoding UTF8 -Raw | ConvertFrom-Json
    $index = 0
    foreach ($line in $lines) {
        $file = Join-Path $Directory ("speech-$index.wav")
        if (Test-Path -LiteralPath $file) { throw 'Existing sample file.' }
        $speaker.SetOutputToWaveFile($file)
        $speaker.Speak([string]$line)
        $speaker.SetOutputToNull()
        $index++
    }
} finally { $speaker.Dispose() }
