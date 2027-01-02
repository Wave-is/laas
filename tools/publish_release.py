"""Publish official GitHub Release with binary assets."""
import os
import json
from pathlib import Path
import subprocess
import urllib.request
import urllib.error

import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from src.version import VERSION
from prepare_release import sha


def release_assets(release_dir):
    build = json.loads((release_dir / 'BUILD.json').read_text(encoding='utf-8'))
    testing = json.loads((release_dir / 'TESTING.json').read_text(encoding='utf-8-sig'))
    installer = f'LocalAgentAIStation-{VERSION}-Setup-x64.exe'
    compact = f'LocalAgentAIStation-{VERSION}-Update-x64.exe'
    source = f'LocalAgentAIStation-{VERSION}-source.zip'
    if build['version'] != VERSION or any(
        testing.get(key) != build[key] for key in ('version', 'source_commit', 'installer_sha256')
    ):
        raise RuntimeError('TESTING.json must describe this exact version, commit and installer.')
    checks = [(installer, 'installer_sha256'), (source, 'source_archive_sha256')]
    extra_assets = []
    if build.get('update_installer_sha256'):
        checks.append((compact, 'update_installer_sha256'))
        extra_assets.append(compact)
    for name, key in checks:
        if sha(release_dir / name) != build[key]:
            raise RuntimeError(f'Release asset checksum mismatch: {name}')
    checksums = (release_dir / 'SHA256SUMS.txt').read_text(encoding='ascii')
    for name in (installer, source, 'BUILD.json', *extra_assets):
        if f'{sha(release_dir / name)}  {name}' not in checksums.splitlines():
            raise RuntimeError(f'Missing or invalid published checksum: {name}')
    return [installer, *extra_assets, source, 'BUILD.json', 'TESTING.json', 'SHA256SUMS.txt']

def main():
    release_dir = Path(ROOT) / 'dist' / 'release'
    target_files = release_assets(release_dir)
    commit = json.loads((release_dir / 'BUILD.json').read_text(encoding='utf-8'))['source_commit']
    input_data = 'protocol=https\nhost=github.com\n\n'
    res = subprocess.run(['git', 'credential', 'fill'], input=input_data, capture_output=True, text=True, check=True)
    token = None
    for line in res.stdout.splitlines():
        if line.startswith('password='):
            token = line.split('=', 1)[1]

    if not token:
        raise RuntimeError('No token found in git credential manager')

    url = 'https://api.github.com/repos/Wave-is/laas/releases'
    headers = {
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'LAAS-Release-Publisher/1.0',
        'Content-Type': 'application/json'
    }

    body = {
        'tag_name': f'v{VERSION}',
        'target_commitish': commit,
        'name': f'Local Agent AI Station {VERSION}',
        'body': (
            '### English\n'
            '- **Start Minimized to Tray by Default (`v0.2.0-beta.53`)**: Windows startup launches (`--startup`) now start minimized to the system tray by default (`DEFAULT_STARTUP["minimized"] = True`) with early window withdrawal to prevent startup flash and suppress the first-run wizard when minimized. Manual launches still open the window normally.\n'
            '- **Background Auto-Update for Engines by Default (`v0.2.0-beta.52`)**: Enabled `engine_update_auto_install: true` by default so updates for installed engines (`llama.cpp`, `llama-swap`, `seppia`, `Strata`) install automatically in the background into a new versioned `active-*` folder without interrupting a running server. Added a toggle switch in **Maintenance → Engines**.\n'
            '- **Fix Repeated `seppia` OTA Update Loop (`v0.2.0-beta.51`)**: `find_seppia_executable()` now checks `model_server.runtime_dir()` (managed `active-*` folder) before `bundled_runtime_dir()`, so installed builds immediately recognize and launch newly updated `seppia` releases instead of reverting to the bundled version.\n'
            '- **Safe GPU Mode Switch on Reboot (`v0.2.0-beta.50`)**: One-shot boot-time switching in `LocalAgentGpuModeHelper` (runs as `SYSTEM` before user apps attach to GPUs, consumed immediately to prevent boot loops), pre-flight active `C`/`G`/`C+G` process guard before live `nvidia-smi -dm`, dialog buttons (**On reboot**, **Reboot now**, **Now (no reboot)**), and CLI flags `--on-reboot`, `--reboot`, `--force-live`.\n'
            '- **Unified OTA Engine Manager (`v0.2.0-beta.49`)**: Automatic background engine update checks on startup (`engine_update_check: true`), amber sidebar badge (`⚡ Engines (N)`), and per-engine 1-click **Install / Update / Update all** cards in **Maintenance** for `llama.cpp`, `llama-swap`, `seppia`, and `Strata` (official signed `install.ps1`), plus fixed rollback preview labels.\n'
            '- **Universal Strata Engine Support (`v0.2.0-beta.48`)**: Full support for `Niko1221/Strata` (official Strata Terminal and legacy `serve/server.py`) alongside `llama.cpp` and `seppia`, with honest detection, `.json` config picker, global LAN/local-only toggle, 3-way Dashboard/tray switch, lifecycle coordination, and live `tok/s` / expert-cache metrics.\n'
            '- **Display Power-Off & Restore Fixes (`v0.2.0-beta.47`)**: Switched **Turn off screen** to `SendMessageTimeoutW` (`SMTO_ABORTIFHUNG`, `0.85s` delay), added `QDC_ALL_PATHS` fallback when restoring monitors, and added tray error notifications.\n'
            '- **Monitors Controls (`v0.2.0-beta.46`)**: Renamed **Displays** → **Monitors**, added primary monitor selection, and added **Disable secondary monitors** / **Enable all monitors** in UI and tray with automatic layout backup.\n\n'
            '### Русский\n'
            '- **Запуск свёрнутым в трей по умолчанию (`v0.2.0-beta.53`)**: при старте Windows (`--startup`) Station теперь по умолчанию запускается свёрнутой в трей (`DEFAULT_STARTUP["minimized"] = True`) с ранним скрытием окна (без мигания) и без всплытия мастера первого запуска. Ручной запуск ярлыком по-прежнему открывает окно.\n'
            '- **Фоновое автообновление движков по умолчанию (`v0.2.0-beta.52`)**: включён `engine_update_auto_install: true` — обновления установленных движков (`llama.cpp`, `llama-swap`, `seppia`, `Strata`) ставятся автоматически в фоне в новую папку `engines\\active-*` без перезапуска работающего сервера. В «Обслуживание → Движки» добавлен переключатель.\n'
            '- **Исправление цикла обновления `seppia` (`v0.2.0-beta.51`)**: `find_seppia_executable()` теперь проверяет `model_server.runtime_dir()` (папку `active-*` с обновлениями) раньше `bundled_runtime_dir()`, поэтому установленная программа сразу видит и запускает обновлённый `seppia` вместо старого встроенного.\n'
            '- **Безопасное переключение GPU при перезагрузке (`v0.2.0-beta.50`)**: одноразовый отложенный план в службе `LocalAgentGpuModeHelper` (применяется до входа пользователя и сразу удаляется во избежание цикла ребутов), проверка активных процессов (`C`/`G`/`C+G`) перед живым `nvidia-smi -dm`, кнопки **«При перезагрузке» / «Перезагрузить сейчас» / «Сейчас (без ребута)»** и флаги CLI `--on-reboot`, `--reboot`, `--force-live`.\n'
            '- **Единый OTA-менеджер движков (`v0.2.0-beta.49`)**: фоновая проверка обновлений движков при запуске, бейдж **`⚡ Движки (N)`** в сайдбаре и карточки с кнопками **«Установить» / «Обновить» / «Обновить все»** в разделе **«Обслуживание»** для `llama.cpp`, `llama-swap`, `seppia` и `Strata` (официальный подписанный `install.ps1`), а также исправлен диалог отката.\n'
            '- **Универсальная поддержка движка Strata (`v0.2.0-beta.48`)**: добавлен третий независимый движок `Niko1221/Strata` наряду с `llama.cpp` и `seppia` — честное обнаружение, выбор `.json`-конфига, общий переключатель LAN/local-only, 3-позиционный переключатель на Dashboard и в трее, живые метрики.\n'
            '- **Надёжное гашение экрана и возврат мониторов (`v0.2.0-beta.47`)**: перевод «Погасить экран» на `SendMessageTimeoutW` (`SMTO_ABORTIFHUNG`, `0.85с`), резервное восстановление мониторов через `QDC_ALL_PATHS` и уведомления в трее.\n'
            '- **Раздел «Мониторы» (`v0.2.0-beta.46`)**: переименование «Экраны» → «Мониторы», выбор основного монитора, команды «Отключить вторичные мониторы» и «Включить все мониторы» в UI и трее.\n\n'
            '### Українська\n'
            '- **Запуск згорнутою в трей за замовчуванням (`v0.2.0-beta.53`)**: під час старту Windows (`--startup`) Station тепер за замовчуванням запускається згорнутою в трей (`DEFAULT_STARTUP["minimized"] = True`) з раннім приховуванням вікна та без спливання майстра першого запуску. Ручний запуск ярликом, як і раніше, відкриває вікно.\n'
            '- **Фонове автооновлення рушіїв за замовчуванням (`v0.2.0-beta.52`)**: увімкнено `engine_update_auto_install: true` — оновлення встановлених рушіїв (`llama.cpp`, `llama-swap`, `seppia`, `Strata`) встановлюються автоматично у фоні без перезапуску активного сервера. Додано перемикач в «Обслуговування → Рушії».\n'
            '- **Виправлення циклу оновлення `seppia` (`v0.2.0-beta.51`)**: `find_seppia_executable()` тепер перевіряє `model_server.runtime_dir()` (папку `active-*`) раніше `bundled_runtime_dir()`, тому встановлена програма одразу бачить і запускає оновлений `seppia`.\n'
            '- **Безпечне перемикання GPU під час перезавантаження (`v0.2.0-beta.50`)**: одноразовий відкладений план у службі `LocalAgentGpuModeHelper`, перевірка активних процесів (`C`/`G`/`C+G`) перед живим `nvidia-smi -dm`, кнопки **«Під час перезавантаження» / «Перезавантажити зараз» / «Зараз (без ребуту)»** та прапорці CLI `--on-reboot`, `--reboot`, `--force-live`.\n'
            '- **Єдиний OTA-менеджер рушіїв (`v0.2.0-beta.49`)**: фонова перевірка оновлень рушіїв при старті, бейдж **`⚡ Рушії (N)`** у сайдбарі та картки з кнопками **«Встановити» / «Оновити» / «Оновити все»** для `llama.cpp`, `llama-swap`, `seppia` та `Strata`, виправлений діалог відкату.\n'
            '- **Універсальна підтримка рушія Strata (`v0.2.0-beta.48`)**: додано третій незалежний рушій `Niko1221/Strata` поруч із `llama.cpp` і `seppia`.\n'
            '- **Надійне гасіння екрана та відновлення моніторів (`v0.2.0-beta.47`)**: переведено «Погасити екран» на `SendMessageTimeoutW` (`0.85с`), резервне відновлення через `QDC_ALL_PATHS`.\n'
            '- **Розділ «Монітори» (`v0.2.0-beta.46`)**: перейменування «Екрани» → «Монітори», вибір основного монітора, «Вимкнути вторинні монітори» та «Увімкнути всі монітори».'
        ),
        'draft': False,
        'prerelease': False,
        'make_latest': 'true'
    }

    req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req) as resp:
            rel_data = json.loads(resp.read().decode('utf-8'))
            print('Created release ID:', rel_data['id'])
            upload_url_template = rel_data['upload_url']
    except urllib.error.HTTPError as exc:
        print('HTTP Error creating release:', exc.code, exc.read().decode('utf-8'))
        raise

    upload_base = upload_url_template.split('{')[0]
    for fname in target_files:
        fpath = release_dir / fname
        upload_url = f'{upload_base}?name={fname}'
        with open(fpath, 'rb') as f:
            file_bytes = f.read()
        print(f'Uploading {fname} ({len(file_bytes)} bytes)...')
        up_headers = {
            'Authorization': f'Bearer {token}',
            'Accept': 'application/vnd.github+json',
            'User-Agent': 'LAAS-Release-Publisher/1.0',
            'Content-Type': 'application/octet-stream'
        }
        up_req = urllib.request.Request(upload_url, data=file_bytes, headers=up_headers, method='POST')
        with urllib.request.urlopen(up_req) as up_resp:
            asset_info = json.loads(up_resp.read().decode('utf-8'))
            print(f"Uploaded {fname} successfully! Asset ID: {asset_info['id']}")

    print(f'Uploaded all assets for {VERSION}.')



if __name__ == '__main__':
    main()
