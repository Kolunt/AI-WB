# Docker: место на диске и автоочистка

Docker Desktop на Windows держит данные в **`%LOCALAPPDATA%\Docker\wsl\disk\docker_data.vhdx`**. После `docker builder prune` файл **сам не уменьшается** — нужно периодически **сжимать VHDX** (раз в 1–4 недели или после крупной чистки).

Внизу Docker Desktop «Disk: X GB used» — логический объём **внутри** диска; размер `.vhdx` в проводнике может быть намного больше.

## Что раздувается чаще всего

| Источник | Что делать |
|----------|------------|
| **Build cache** | `docker builder prune` — главный виновник (~десятки GB при частых `--build`) |
| Старые образы других проектов | `docker image prune -a` после удаления контейнеров |
| Остановленные контейнеры | `docker container prune` |
| Неиспользуемые тома | `docker volume prune` (именованные тома **активных** контейнеров не трогает) |

Для **ai-wb** данные SQLite — в `./data` на хосте; в Docker-томе в основном **Qdrant** (`ai-wb_qdrant_data`).

## Скрипты в репозитории

Из корня проекта (Docker должен быть запущен для `docker-gc`):

```powershell
# Безопасная уборка (по умолчанию cache старше 7 дней)
.\scripts\docker-gc.ps1

# Жёстче: весь build cache + неиспользуемые образы
.\scripts\docker-gc.ps1 -BuildCacheDays 0 -Aggressive

# Раз в месяц — сжать vhdx (PowerShell от администратора, Docker остановится на пару минут)
.\scripts\docker-compact-disk.ps1
```

### Планировщик Windows (автоматизация)

1. **Еженедельно** — очистка без `-Aggressive` (чтобы не сносить образы других проектов, если они снова появятся):

   - Действие: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Users\TBG\Documents\AI-WB\scripts\docker-gc.ps1"`

   - Триггер: например воскресенье 03:00, «выполнять при пропуске».

2. **Ежемесячно** — compact (задача **с наивысшими правами**):

   - `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Users\TBG\Documents\AI-WB\scripts\docker-compact-disk.ps1"`

Создать задачу: `taskschd.msc` → Create Task… или `schtasks /Create` (см. документацию Windows).

## Ограничить рост build cache (Docker Engine)

Docker Desktop → **Settings** → **Docker Engine** — добавьте/объедините JSON (не дублируйте ключи):

```json
{
  "builder": {
    "gc": {
      "enabled": true,
      "defaultKeepStorage": "10GB"
    }
  }
}
```

Apply & restart. BuildKit будет сам подрезать cache сверх лимита (точное поведение зависит от версии Docker).

## Меньше мусора при разработке ai-wb

- После правок Python/SPA на хосте: `npm run build` и `docker compose restart ai-wb` — **без** `docker compose build`, если образ уже есть.
- Полный `--build` — только при смене `Dockerfile` / зависимостей.
- Не копить десятки остановленных стеков: `docker compose down` в старых проектах или `docker-gc.ps1`.

## Optimize-VHD (Hyper-V) — установить или нет

Команда **`Optimize-VHD`** живёт в модуле **Hyper-V** (Windows Pro/Enterprise/Education). На **Windows Home** полный Hyper-V недоступен — используйте **`docker-compact-disk.ps1`**: он падает на **diskpart compact**, Hyper-V не обязателен.

### Установка Hyper-V (если нужен Optimize-VHD)

1. **Компоненты Windows**: Win+R → `optionalfeatures` → включить **Hyper-V** (и при необходимости средства управления) → перезагрузка.

   Или PowerShell **от администратора**:

   ```powershell
   Enable-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V -All
   ```

2. После перезагрузки:

   ```powershell
   Import-Module Hyper-V
   Get-Command Optimize-VHD
   ```

Docker Desktop с **WSL2 backend** обычно нормально сосуществует с Hyper-V на Windows 11. Если после включения что-то ломается — compact через **diskpart** в том же скрипте.

## Ручной compact (без скрипта)

```powershell
# Админ, Docker полностью выключен
wsl --shutdown
diskpart
# select vdisk file="C:\Users\TBG\AppData\Local\Docker\wsl\disk\docker_data.vhdx"
# attach vdisk readonly
# compact vdisk
# detach vdisk
```

## Когда не помогает prune

- **Reset Docker Desktop** (Troubleshoot) — удалит все образы и тома, включая Qdrant; SQLite в `./data` на хосте сохранится.
- Перенос **Disk image location** (Settings → Resources → Advanced) на другой диск — не уменьшает vhdx, но разгружает C:.

См. также [deployment.md](deployment.md).
