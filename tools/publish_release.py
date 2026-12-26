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
            '- **Universal Strata Engine Support (`v0.2.0-beta.48`)**: Added full support for `Niko1221/Strata` (official Strata Terminal and legacy `serve/server.py`) alongside `llama.cpp` and `seppia`, with honest detection, `.json` config picker, global LAN/local-only toggle support, 3-way Dashboard/tray engine switch, process lifecycle coordination, and live `tok/s` / expert-cache metrics.\n'
            '- **Display Power-Off & Restore Fixes (`v0.2.0-beta.47`)**: Switched **Turn off screen** to `SendMessageTimeoutW` (`SMTO_ABORTIFHUNG`, `0.85s` delay) for reliable blanking on Windows 11, added `QDC_ALL_PATHS` fallback when restoring all monitors, and added tray error notifications.\n'
            '- **Monitors Controls (`v0.2.0-beta.46`)**: Renamed **Displays** → **Monitors**, added primary monitor selection, and added **Disable secondary monitors** / **Enable all monitors** in UI and tray with automatic multi-monitor layout backup.\n\n'
            '### Русский\n'
            '- **Универсальная поддержка движка Strata (`v0.2.0-beta.48`)**: добавлен третий независимый движок `Niko1221/Strata` (официальный Strata Terminal и legacy `serve/server.py`) наряду с `llama.cpp` и `seppia` — честное обнаружение, выбор `.json`-конфига, общий переключатель LAN/local-only, 3-позиционный переключатель на Dashboard и в трее, корректная остановка прежнего сервера и живые метрики `tok/s` / кэш экспертов.\n'
            '- **Надёжное гашение экрана и возврат мониторов (`v0.2.0-beta.47`)**: перевод «Погасить экран» на `SendMessageTimeoutW` (`SMTO_ABORTIFHUNG`, задержка `0.85с`) для Windows 11, резервное восстановление мониторов через `QDC_ALL_PATHS` и уведомления об ошибках в трее.\n'
            '- **Раздел «Мониторы» (`v0.2.0-beta.46`)**: переименование «Экраны» → «Мониторы», выбор основного монитора, команды «Отключить вторичные мониторы» и «Включить все мониторы» в UI и трее с автосохранением предыдущей схемы.\n\n'
            '### Українська\n'
            '- **Універсальна підтримка рушія Strata (`v0.2.0-beta.48`)**: додано третій незалежний рушій `Niko1221/Strata` (офіційний Strata Terminal і legacy `serve/server.py`) поруч із `llama.cpp` і `seppia` — чесне виявлення, вибір `.json`-конфігу, спільний перемикач LAN/local-only, 3-позиційний перемикач на Dashboard і в треї, коректна зупинка попереднього сервера та живі метрики.\n'
            '- **Надійне гасіння екрана та відновлення моніторів (`v0.2.0-beta.47`)**: переведено «Погасити екран» на `SendMessageTimeoutW` (`SMTO_ABORTIFHUNG`, затримка `0.85с`), додано резервне відновлення через `QDC_ALL_PATHS` та сповіщення про помилки в треї.\n'
            '- **Розділ «Монітори» (`v0.2.0-beta.46`)**: перейменування «Екрани» → «Монітори», вибір основного монітора, «Вимкнути вторинні монітори» та «Увімкнути всі монітори» у вікні й у треї.'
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
