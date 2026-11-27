#Requires -Version 5.1
<#
.SYNOPSIS
  Безопасная уборка Docker: build cache, остановленные контейнеры, висячие образы.

.PARAMETER BuildCacheDays
  Удалить build cache старше N дней (0 = весь cache).

.PARAMETER Aggressive
  Удалить все образы, не используемые запущенными контейнерами (осторожно, если много проектов).

.PARAMETER PruneVolumes
  docker volume prune — только неиспользуемые тома (именованные привязанные к контейнерам не трогает).

.EXAMPLE
  .\scripts\docker-gc.ps1
  .\scripts\docker-gc.ps1 -BuildCacheDays 7
  .\scripts\docker-gc.ps1 -Aggressive -PruneVolumes
#>
param(
    [int] $BuildCacheDays = 7,
    [switch] $Aggressive,
    [switch] $PruneVolumes
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "docker не найден в PATH"
}

Write-Host "=== Docker до очистки ===" -ForegroundColor Cyan
docker system df

if ($BuildCacheDays -le 0) {
    Write-Host "`n>>> builder prune (весь cache)" -ForegroundColor Yellow
    docker builder prune -a -f
} else {
    $hours = $BuildCacheDays * 24
    $filter = "until=${hours}h"
    Write-Host "`n>>> builder prune (cache старше $BuildCacheDays дн., filter $filter)" -ForegroundColor Yellow
    docker builder prune -a -f --filter $filter 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "    filter не поддержан, полный builder prune" -ForegroundColor DarkYellow
        docker builder prune -a -f
    }
}

Write-Host "`n>>> container prune" -ForegroundColor Yellow
docker container prune -f

Write-Host "`n>>> image prune (dangling)" -ForegroundColor Yellow
docker image prune -f

if ($Aggressive) {
    Write-Host "`n>>> image prune -a (неиспользуемые образы)" -ForegroundColor Yellow
    docker image prune -a -f
}

if ($PruneVolumes) {
    Write-Host "`n>>> volume prune (только неиспользуемые)" -ForegroundColor Yellow
    docker volume prune -f
}

Write-Host "`n>>> network prune" -ForegroundColor Yellow
docker network prune -f 2>$null

Write-Host "`n=== Docker после очистки ===" -ForegroundColor Cyan
docker system df
Write-Host "`nГотово. Именованные тома (ai-wb_qdrant_data, ./data) не удаляются, пока контейнеры их используют." -ForegroundColor Green
