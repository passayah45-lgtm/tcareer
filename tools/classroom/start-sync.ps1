$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$dir=Join-Path $root 'frontend'
$env:CLASSROOM_ENV_FILE=Join-Path $env:LOCALAPPDATA 'TCareer-Classroom-Private/media.env'
if (!(Test-Path -LiteralPath $env:CLASSROOM_ENV_FILE)) {throw 'Initialize the local classroom preview first.'}
if (Get-NetTCPConnection -LocalPort 3459 -State Listen -ErrorAction SilentlyContinue) {throw 'Document service port is in use.'}
Start-Process node -ArgumentList 'classroom/sync.mjs' -WorkingDirectory $dir -WindowStyle Hidden
