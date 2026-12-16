# Dot-source in a dedicated T-Career PowerShell session before starting local jobs.
if ($MyInvocation.InvocationName -ne '.') {
    throw 'Dot-source this script in a dedicated project shell so its settings reach child processes.'
}
& {
    $ErrorActionPreference = 'Stop'
    $root = 'D:\T-Career-Development'
    if (-not (Test-Path -LiteralPath $root -PathType Container)) {
        throw 'Development storage is unavailable. No settings were changed.'
    }
    $free = (Get-PSDrive C).Free
    if ($free -lt 20GB) { throw 'C: below 20 GiB. Pause nonessential development.' }
    if ($free -lt 40GB) { Write-Warning 'C: below 40 GiB. Review storage before running jobs.' }
    $run = [guid]::NewGuid().ToString('N')
    $tmp = Join-Path $root "classroom-qa-temp\$run"
    $evidence = Join-Path $root "evidence\$run"
    $logs = Join-Path $root "logs\$run"
    $settings = @{
        NPM_CONFIG_CACHE = (Join-Path $root 'cache\npm')
        PIP_CACHE_DIR = (Join-Path $root 'cache\pip')
        TEMP = $tmp; TMP = $tmp; TMPDIR = $tmp
        TCAREER_EVIDENCE_DIR = $evidence; TCAREER_TEST_SCREENSHOTS = $evidence
        TCAREER_BATCH2_EVIDENCE = $evidence; TCAREER_DEV_LOG_DIR = $logs
    }
    [Environment]::SetEnvironmentVariable('PYTHONDONTWRITEBYTECODE','1','Process')
    foreach ($path in ($settings.Values | Sort-Object -Unique)) {
        [void][IO.Directory]::CreateDirectory($path)
    }
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
    }
}
