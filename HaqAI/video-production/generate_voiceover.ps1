$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$audio = Join-Path $root 'audio'
New-Item -ItemType Directory -Force -Path $audio | Out-Null
$lines = Get-Content -Raw (Join-Path $root 'narration-en.json') | ConvertFrom-Json
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $synth.GetInstalledVoices()
$voice = $voices | Where-Object { $_.VoiceInfo.Name -eq 'Microsoft Mark' } | Select-Object -First 1
if (-not $voice) { $voice = $voices | Where-Object { $_.VoiceInfo.Name -eq 'Microsoft Zira Desktop' } | Select-Object -First 1 }
if (-not $voice) { throw 'No local English system voice is available.' }
$synth.SelectVoice($voice.VoiceInfo.Name)
$synth.Rate = -1
$synth.Volume = 94
$index = 0
foreach ($line in $lines) {
  $index++
  $target = Join-Path $audio ('line-{0:D2}.wav' -f $index)
  $synth.SetOutputToWaveFile($target)
  $synth.Speak($line.text)
  $synth.SetOutputToNull()
}
$synth.Dispose()
"Generated $index locally synthesized English voiceover segments with $($voice.VoiceInfo.Name)."
