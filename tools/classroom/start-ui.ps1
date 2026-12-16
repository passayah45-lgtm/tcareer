# Start a separate copy: do not reuse or stop the owner's normal Next dev instance.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$src = Join-Path $root 'frontend'
$private = Join-Path $env:LOCALAPPDATA 'TCareer-Classroom-Private'
$dst = Join-Path $private 'frontend-preview'
foreach ($port in 3457,3458) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port already in use. If this is the existing classroom preview, use it."
    }
}
robocopy $src $dst /E /XD node_modules .next /XF .env* *.tsbuildinfo /NFL /NDL /NJH /NJS /NP
if ($LASTEXITCODE -ge 8) { throw 'Preview source copy failed' }
if (-not (Test-Path (Join-Path $dst 'node_modules'))) {
    New-Item -ItemType Junction -Path (Join-Path $dst 'node_modules') -Target (Join-Path $src 'node_modules') | Out-Null
}
$env:NEXT_PUBLIC_API_URL='/api/v1'
node (Join-Path $dst 'classroom/assets.mjs')
if ($LASTEXITCODE) {throw 'Classroom local font preparation failed'}
Start-Process node -ArgumentList 'node_modules/next/dist/bin/next','dev','--webpack','-H','127.0.0.1','-p','3458' -WorkingDirectory $dst -WindowStyle Hidden
Start-Process node -ArgumentList 'tools/classroom/origin.mjs' -WorkingDirectory $root -WindowStyle Hidden
