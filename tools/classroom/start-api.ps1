param([switch]$EarlyEntryFixture,[switch]$ReviewClock)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$listener = Get-NetTCPConnection -State Listen -LocalPort 8157 -ErrorAction SilentlyContinue
if ($listener) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if ($proc.Name -notmatch '^python(w)?\.exe$' -or $proc.CommandLine -notmatch 'manage.py runserver 127\.0\.0\.1:8157 --noreload') {
        throw 'Another application owns port 8157. No process was stopped.'
    }
    Stop-Process -Id $proc.ProcessId
}
# Testing an accepted move >24h before start cannot use the ordinary ten-minute entry window.
$env:CLASSROOM_EARLY_LEARNER = if ($EarlyEntryFixture) { '4320' } else { '10' }
$env:CLASSROOM_EARLY_TEACHER = $env:CLASSROOM_EARLY_LEARNER
$env:TCAREER_LOCAL_QA_CLOCK = if ($ReviewClock) { '1' } else { '0' }
Start-Process python -ArgumentList 'tools/classroom/local.py','django','runserver','127.0.0.1:8157','--noreload' -WorkingDirectory $root -WindowStyle Hidden
