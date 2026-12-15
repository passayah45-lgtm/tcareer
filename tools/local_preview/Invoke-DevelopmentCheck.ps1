# Run from the same working directory as the underlying build or test command.
param([Parameter(Mandatory)][ValidateSet('node','npm.cmd','python')][string]$Tool,
      [Parameter(Mandatory)][string[]]$ToolArgs)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'Use-DevelopmentStorage.ps1')
function Sample([string]$Stage) {
    $memory=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $processes=Get-Process -Name node,python,chrome,msedge,vmmemWSL -ErrorAction SilentlyContinue |
        Group-Object ProcessName | ForEach-Object {
            [pscustomobject]@{name=$_.Name;privateBytes=($_.Group | Measure-Object PrivateMemorySize64 -Sum).Sum}
        }
    [pscustomobject]@{stage=$Stage;utc=[DateTime]::UtcNow.ToString('o');cFree=(Get-PSDrive C).Free;
        dFree=(Get-PSDrive D).Free;pagefileBytes=(Get-Item -LiteralPath 'C:\pagefile.sys' -Force).Length;
        commitBytes=$memory.CommittedBytes;availableMiB=$memory.AvailableMBytes;processes=@($processes)} |
        ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $env:TCAREER_DEV_LOG_DIR ($Stage+'.json'))
}
Sample before
try { & $Tool @ToolArgs; $result=$LASTEXITCODE } finally { Sample after }
exit $result
