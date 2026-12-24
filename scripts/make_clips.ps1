# Generates the benchmark voice clips with the offline Windows voice (16 kHz mono PCM).
# Usage: powershell -File scripts/make_clips.ps1
Add-Type -AssemblyName System.Speech
$root = Split-Path $PSScriptRoot
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
foreach ($line in Get-Content (Join-Path $root 'clips\clips.txt')) {
  if (-not $line.Trim()) { continue }
  $name, $text = $line -split '\|', 2
  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
  $s.SelectVoice('Microsoft Zira Desktop')
  $s.SetOutputToWaveFile((Join-Path $root "clips\$name.wav"), $fmt)
  $s.Speak($text)
  $s.Dispose()
}
