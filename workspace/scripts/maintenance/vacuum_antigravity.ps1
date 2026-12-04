# scripts/maintenance/vacuum_antigravity.ps1
# Maintenance utility for Antigravity conversation databases and WAL bloat.
# Run this script with Antigravity closed.

param (
    [switch]$Force = $false
)

Write-Host "=== Antigravity Maintenance & Database Optimization ===" -ForegroundColor Cyan

# 1. Check for running Antigravity processes
$running = Get-Process -Name "language_server*", "antigravity*" -ErrorAction SilentlyContinue
if ($running -and -not $Force) {
    Write-Warning "Antigravity or language_server is currently running (PIDs: $($running.Id -join ', '))."
    Write-Warning "Please close Antigravity before running VACUUM to prevent database lock collisions."
    Write-Host "To bypass this check, run with -Force." -ForegroundColor Yellow
    exit 1
}

$geminiRoot = "$env:USERPROFILE\.gemini\antigravity"
$ideRoot = "$env:USERPROFILE\.gemini\antigravity-ide"

# 2. Archive stale conversation databases (>20MB or >14 days old)
$convDirs = @(
    "$geminiRoot\conversations",
    "$ideRoot\conversations"
) | Where-Object { Test-Path $_ }

foreach ($dir in $convDirs) {
    $archiveDir = Join-Path $dir "archive"
    if (-not (Test-Path $archiveDir)) {
        New-Item -Path $archiveDir -ItemType Directory -Force | Out-Null
    }

    $staleDbs = Get-ChildItem -Path $dir -Filter "*.db" -File | Where-Object {
        ($_.Length -gt 20MB) -or ($_.LastWriteTime -lt (Get-Date).AddDays(-14))
    }

    foreach ($db in $staleDbs) {
        $baseName = $db.BaseName
        Write-Host "Archiving stale database: $($db.Name) ($([math]::Round($db.Length / 1MB, 2)) MB)" -ForegroundColor Yellow
        Move-Item -Path $db.FullName -Destination $archiveDir -Force
        
        # Also move matching WAL / SHM files if present
        Get-ChildItem -Path $dir -Filter "$baseName.db-*" | ForEach-Object {
            Move-Item -Path $_.FullName -Destination $archiveDir -Force
        }
    }
}

# 3. Clean stale daemon hub registrations
$daemonDir = "$geminiRoot\daemon"
if (Test-Path $daemonDir) {
    $staleHubs = Get-ChildItem -Path $daemonDir -Filter "hub_*.json" | Where-Object {
        $_.LastWriteTime -lt (Get-Date).AddHours(-1)
    }
    if ($staleHubs) {
        Write-Host "Purging $($staleHubs.Count) stale daemon hub descriptors..." -ForegroundColor Gray
        $staleHubs | Remove-Item -Force
    }
}

# 4. Clean 0-byte crash files
$crashDir = "$geminiRoot\crashes"
if (Test-Path $crashDir) {
    $emptyCrashes = Get-ChildItem -Path $crashDir -Filter "crash_*.log" | Where-Object { $_.Length -eq 0 }
    if ($emptyCrashes) {
        Write-Host "Removing $($emptyCrashes.Count) 0-byte crash artifacts..." -ForegroundColor Gray
        $emptyCrashes | Remove-Item -Force
    }
}

# 5. VACUUM conversation_summaries.db using Python's built-in sqlite3
$summaryDb = "$geminiRoot\conversation_summaries.db"
if (Test-Path $summaryDb) {
    Write-Host "Executing VACUUM on $summaryDb..." -ForegroundColor Green
    $pyScript = "import sqlite3; con = sqlite3.connect(r'$summaryDb'); con.execute('VACUUM;'); con.close(); print('VACUUM complete.')"
    python -c $pyScript
}

Write-Host "=== Antigravity Maintenance Complete ===" -ForegroundColor Cyan
