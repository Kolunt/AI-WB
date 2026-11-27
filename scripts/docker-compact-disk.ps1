#Requires -Version 5.1
#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Сжимает docker_data.vhdx на диске C: после prune (Windows + Docker Desktop WSL2).

  Optimize-VHD — если установлен модуль Hyper-V; иначе diskpart compact.

.EXAMPLE
  # PowerShell от администратора:
  cd C:\Users\TBG\Documents\AI-WB
  .\scripts\docker-compact-disk.ps1
#>
$ErrorActionPreference = "Stop"

$vhdx = Join-Path $env:LOCALAPPDATA "Docker\wsl\disk\docker_data.vhdx"
if (-not (Test-Path $vhdx)) {
    Write-Error "Не найден: $vhdx"
}

$before = (Get-Item $vhdx).Length
Write-Host "VHDX до: $([math]::Round($before / 1GB, 2)) GB" -ForegroundColor Cyan

if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "Останавливаем Docker Desktop..." -ForegroundColor Yellow
    docker desktop stop 2>$null
    Start-Sleep -Seconds 5
}

Write-Host "wsl --shutdown" -ForegroundColor Yellow
wsl --shutdown 2>$null
Start-Sleep -Seconds 3

function Compact-WithOptimizeVhd {
    param([string] $Path)
    Import-Module Hyper-V -ErrorAction Stop
    Optimize-VHD -Path $Path -Mode Full
}

function Compact-WithDiskpart {
    param([string] $Path)
    $script = @"
select vdisk file="$Path"
attach vdisk readonly
compact vdisk
detach vdisk
"@
    $script | diskpart
}

$usedOptimize = $false
if (Get-Module -ListAvailable -Name Hyper-V) {
    try {
        Write-Host "Сжатие: Optimize-VHD (Hyper-V)..." -ForegroundColor Yellow
        Compact-WithOptimizeVhd -Path $vhdx
        $usedOptimize = $true
    } catch {
        Write-Warning "Optimize-VHD не удался: $_"
    }
}

if (-not $usedOptimize) {
    Write-Host "Сжатие: diskpart compact..." -ForegroundColor Yellow
    Compact-WithDiskpart -Path $vhdx
}

$after = (Get-Item $vhdx).Length
$saved = $before - $after
Write-Host "VHDX после: $([math]::Round($after / 1GB, 2)) GB (освобождено ~$([math]::Round($saved / 1GB, 2)) GB на диске)" -ForegroundColor Green

if (Get-Command docker -ErrorAction SilentlyContinue) {
    Write-Host "Запускаем Docker Desktop..." -ForegroundColor Yellow
    docker desktop start
}

Write-Host "Готово. Проверьте: docker ps" -ForegroundColor Green
