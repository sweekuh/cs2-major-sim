# Idempotent supervisor for the local match-event listener.
$ErrorActionPreference = 'Stop'
if ([DateTimeOffset]::UtcNow -ge [DateTimeOffset]::Parse('2026-12-14T08:00:00Z')) { return }

$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$healthUrl = 'http://127.0.0.1:18762/health'
function Get-WatchHealth {
    try { Invoke-RestMethod -Uri $healthUrl -TimeoutSec 3 } catch { return $null }
}
$state = Get-WatchHealth
if (-not $state) {
    $startedAt = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $python = Join-Path $project '.venv\Scripts\pythonw.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Missing project Python environment' }
    Start-Process -FilePath $python -ArgumentList @('-m','analysis.singapore_kalshi.watch','--execute') -WorkingDirectory $project -WindowStyle Hidden
    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 1
        $state = Get-WatchHealth
        if ($state -and [double]$state.poll -ge $startedAt) { break }
    }
}
if ($state.service -ne 'singapore-live-watch' -or $state.mode -ne 'live') { throw 'Singapore live watch unavailable' }
if (([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - [double]$state.poll) -gt 210) { throw 'Singapore live scoreboard polling is stale' }
$state | ConvertTo-Json -Compress
