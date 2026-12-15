param([switch]$WorkspaceReview,[ValidateRange(1024,65535)][int]$IsolatedPort,
      [ValidateRange(1024,65535)][int]$ApiPort)
# Switch only the dedicated classroom frontend, never the main development service.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$src = Join-Path $root 'frontend'
$build = (Get-Content -Raw -LiteralPath (Join-Path $src '.next/BUILD_ID')).Trim()
if ($build -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid local build identifier' }
$legacy = Join-Path $env:LOCALAPPDATA 'TCareer-Classroom-Private\classroom-review-builds'
$buildRoot = if (Test-Path -LiteralPath 'D:\T-Career-Development') {'D:\T-Career-Development\classroom-review-builds'} else {$legacy}
$dir = Join-Path $buildRoot $build
foreach ($pair in @(
    @{src=(Join-Path $src '.next/standalone'); dst=$dir},
    @{src=(Join-Path $src '.next/static'); dst=(Join-Path $dir '.next/static')},
    @{src=(Join-Path $src 'public'); dst=(Join-Path $dir 'public')}
)) {
    robocopy $pair.src $pair.dst /E /XF .env* /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw 'Failed to prepare the isolated local build' }
}
$server = Join-Path $dir 'server.js'
$env:HOSTNAME='127.0.0.1'
$env:PORT=if ($IsolatedPort) {[string]$IsolatedPort} elseif ($WorkspaceReview) {'3468'} else {'3458'}
$env:NODE_ENV='production'
$env:NEXT_PUBLIC_API_URL='/api/v1'
if ($WorkspaceReview) { $env:INTERNAL_API_URL='http://127.0.0.1:8157/api/v1' }
if ($IsolatedPort) {
    if (!$ApiPort) { throw 'Specify the same local Django ApiPort as the preview proxy.' }
    $env:INTERNAL_API_URL="http://127.0.0.1:$ApiPort/api/v1"
    $catalogue=Invoke-RestMethod "$env:INTERNAL_API_URL/courses/" -TimeoutSec 10
    if (!$catalogue.success -or $catalogue.data -isnot [array]) { throw 'Local course API is not ready.' }
}
$listener=Get-NetTCPConnection -State Listen -LocalPort $env:PORT -ErrorAction SilentlyContinue
if ($listener) {
    if ($IsolatedPort) { throw 'The requested isolated preview port is already in use.' }
    $child=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    $parent=Get-CimInstance Win32_Process -Filter "ProcessId=$($child.ParentProcessId)"
    if ($child.Name -ne 'node.exe' -or $listener.LocalAddress -ne '127.0.0.1') { throw 'Unexpected preview listener' }
    if ($child.CommandLine.Contains($server) -and !$WorkspaceReview) { return }
    if (!$WorkspaceReview -and $parent.Name -eq 'node.exe' -and $parent.CommandLine -match 'next dev --webpack -H 127\.0\.0\.1 -p 3458\b' -and $child.CommandLine -match 'next.*start-server') {
        Stop-Process -Id $parent.ProcessId
    } elseif (!$child.CommandLine.Contains($legacy+'\') -and !$child.CommandLine.Contains($buildRoot+'\')) {
        throw 'Refusing to replace an unrecognized service'
    }
    if (Get-Process -Id $child.ProcessId -ErrorAction SilentlyContinue) { Stop-Process -Id $child.ProcessId }
}
Start-Process node -ArgumentList ('"'+$server+'"') -WorkingDirectory $dir -WindowStyle Hidden

# Starting the process does not mean the loopback proxy can serve the new build yet.
$ready = $false
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri ("http://127.0.0.1:" + $env:PORT + "/login") -TimeoutSec 2
        if ($response.StatusCode -eq 200 -and $response.Content.Contains('/_next/static/')) { $ready = $true; break }
    } catch { $ready = $false }
    Start-Sleep -Milliseconds 250
}
if (!$ready) { throw 'The isolated frontend did not become ready on its loopback port.' }
