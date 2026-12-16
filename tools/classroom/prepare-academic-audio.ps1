# Optional local-only fixture. No microphone, external speech provider, or payment.
$ErrorActionPreference='Stop'
$dir='D:\T-Career-Development\academic-demo-assets\english-practice'
$null=New-Item -ItemType Directory -Force -Path $dir
$asset=Join-Path $dir 'qa-seminar-invitation.wav'
if(Test-Path -LiteralPath $asset){return}
Add-Type -AssemblyName System.Speech
$voice=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice.SetOutputToWaveFile($asset)
    $voice.Speak('Our seminar starts at ten. Please arrive at nine thirty if you need help setting up the projector.')
} finally {$voice.Dispose()}
