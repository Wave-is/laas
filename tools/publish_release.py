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
            '- **LAN Access Enabled by Default for Both `llama.cpp` (`llama-swap`) and `seppia`**:\n'
            '  - `llama_swap_lan_access` now defaults to `true` and controls both engines from **Settings → Network** (uncheck to switch both back to local-only `127.0.0.1`).\n'
            '  - `seppia_bind_host()` binds `0.0.0.0` when LAN is enabled and `127.0.0.1` when local-only (preserving any explicit non-loopback IP), while local health checks and agent endpoints (`effective_endpoint`) always use `127.0.0.1`.\n'
            '  - `seppia_info()` now populates `lan_urls` and startup notifications display reachable network URLs.\n'
            '  - `launch_signature()` now includes the LAN toggle so toggling LAN vs local-only properly restarts the server.\n\n'
            '### Русский\n'
            '- **Доступ по локальной сети включён по умолчанию для `llama.cpp` (`llama-swap`) и `seppia`**:\n'
            '  - Настройка `llama_swap_lan_access` теперь по умолчанию `true` и управляет обоими движками из **«Настройки → Сеть»** (снимите галочку, чтобы перевести оба на `127.0.0.1` — только этот ПК).\n'
            '  - `seppia` слушает `0.0.0.0` при включённой локалке и `127.0.0.1` в локальном режиме (явно указанный IP сохраняется), а локальные проверки и `effective_endpoint` для агентов всегда используют `127.0.0.1`.\n'
            '  - `seppia_info()` теперь заполняет `lan_urls` и показывает доступные адреса сети при запуске.\n'
            '  - `launch_signature()` учитывает флаг LAN, поэтому переключение режима корректно перезапускает сервер.\n\n'
            '### Українська\n'
            '- **Доступ по локальній мережі увімкнено за замовчуванням для `llama.cpp` (`llama-swap`) і `seppia`**:\n'
            '  - Єдиний перемикач у **«Налаштування → Мережа»** (`llama_swap_lan_access`, за замовчуванням `true`) перемикає обидва рушії між `0.0.0.0` (локальна мережа) і `127.0.0.1` (лише цей ПК).\n'
            '  - Локальні перевірки та `effective_endpoint` для агентів завжди використовують `127.0.0.1`, а `seppia_info()` тепер повертає `lan_urls`.'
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
