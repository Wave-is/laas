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
            '- **Bugfixes & Engine Parity**: Fixed `SchedulesPage` idle auto-unload and GPU profile method reference, added full `seppia` support in `ModelServerWatchdog` (`starting` state recovery), fixed `ClusterDiscovery` telemetry port & in-process GPU query, fixed `ClusterManager` `llama_server` polling and removed hardcoded model/GPU strings, switched `TelemetryServer` to in-process `hardware.query_all_gpus()`, and added `seppia` updates in Maintenance.\n'
            '- **Power, Hotkeys & Remote Control**: Added **Keep PC awake** mode (`auto`/`always`/`off`), **Wake-on-LAN** for sleeping cluster nodes, Windows global hotkeys (`Ctrl+Alt+Shift+D` display off, `Ctrl+Alt+Shift+U` unload model), and authenticated HTTP `/api/control/*` endpoints (Bearer token via `secret_store`).\n'
            '- **Compact OTA Updater**: Added `*-Update-x64.exe` (~80–120 MB core-only OTA package) alongside the full autonomous `*-Setup-x64.exe` bundle (`llama.cpp`, `llama-swap`, `seppia`, CUDA runtime DLLs). Existing installations automatically download the compact updater while fresh installs receive the full autonomous bundle.\n'
            '- **Workflow, UI & New Agents**: Added **Thin Client Mode**, **Presets** quick selector on Dashboard & Tray, live inference telemetry (`tok/s` / `in_flight`), optional LAN `--api-key` auth, **Smart VRAM Advisor** (`Auto-fit params`), **First-Run Setup Wizard**, and optional adapters for **Claude Code**, **OpenAI Codex CLI**, and **OpenCode**.\n\n'
            '### Русский\n'
            '- **Исправления и полный паритет `seppia`**: исправлен авто-выгруз при простое и переключение GPU в расписаниях, добавлена поддержка `seppia` (`starting`) в watchdog и автообновлениях движка, исправлены порт/GPU-телеметрия в `ClusterDiscovery`, опрос `llama_server` в `ClusterManager` (убраны хардкодные названия), сбор GPU-метрик переведён на in-process NVML/DXGI.\n'
            '- **Питание, хоткеи и удалённое управление**: добавлен режим **«Не давать ПК уснуть»** (`Авто` / `Всегда` / `Выкл`), **Wake-on-LAN** для спящих узлов кластера, глобальные горячие клавиши (`Ctrl+Alt+Shift+D` — погасить экран, `Ctrl+Alt+Shift+U` — выгрузить модель) и защищённое Bearer-токеном API `/api/control/*`.\n'
            '- **Компактное OTA-обновление**: рядом с полным автономным установщиком `*-Setup-x64.exe` (включающим `llama.cpp`, `llama-swap`, `seppia` и CUDA DLL) теперь собирается компактный пакет `*-Update-x64.exe` (~80–120 МБ без движков) для быстрых обновлений установленной Station.\n'
            '- **Удобство, ИИ-помощники и новые агенты**: добавлены **Режим лёгкого клиента**, выбор **Сценариев** на Dashboard и в трее, живая телеметрия (`tok/s` и `in_flight`), опциональный LAN `--api-key`, **Умный советник VRAM** («Подобрать оптимально»), **Мастер первичной настройки** и адаптеры для **Claude Code**, **OpenAI Codex CLI** и **OpenCode**.\n\n'
            '### Українська\n'
            '- **Виправлення та паритет `seppia`**: виправлено автовивантаження при простої та перемикання GPU в розкладах, додано підтримку `seppia` (`starting`) у watchdog і оновленнях рушія, виправлено порт/GPU-телеметрію в `ClusterDiscovery`, опитування `llama_server` у `ClusterManager`, збір GPU-метрик переведено на in-process NVML/DXGI.\n'
            '- **Живлення, гарячі клавіші та віддалене керування**: додано режим **«Не давати ПК заснути»** (`Авто` / `Завжди` / `Вимк`), **Wake-on-LAN** для сплячих вузлів кластера, глобальні гарячі клавіші (`Ctrl+Alt+Shift+D` — вимкнути екран, `Ctrl+Alt+Shift+U` — вивантажити модель) та захищене Bearer-токеном API `/api/control/*`.\n'
            '- **Компактне OTA-оновлення**: поруч із повним автономним інсталятором `*-Setup-x64.exe` (містить `llama.cpp`, `llama-swap`, `seppia` і CUDA DLL) тепер збирається компактний пакет `*-Update-x64.exe` (~80–120 МБ без рушіїв) для швидких оновлень.\n'
            '- **Зручність, розумний підбір і нові агенти**: додано **Режим легкого клієнта**, швидкі **Сценарії** на Dashboard та у треї, живу телеметрію (`tok/s` і `in_flight`), опціональний LAN `--api-key`, **Розумний радник VRAM** («Підібрати оптимально»), **Майстер початкового налаштування** й адаптери для **Claude Code**, **OpenAI Codex CLI** та **OpenCode**.'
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
