$ErrorActionPreference='Stop'
$p=Get-NetTCPConnection -LocalPort 3459 -LocalAddress 127.0.0.1 -State Listen
$proc=Get-CimInstance Win32_Process -Filter "ProcessId=$($p.OwningProcess)"
if ($proc.Name -ne 'node.exe' -or $proc.CommandLine -notmatch 'classroom/sync\.mjs\s*$') {throw 'Not the local classroom document service.'}
Stop-Process -Id $proc.ProcessId
Wait-Process -Id $proc.ProcessId -ErrorAction SilentlyContinue
& (Join-Path $PSScriptRoot 'start-sync.ps1')
