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
    source = f'LocalAgentAIStation-{VERSION}-source.zip'
    if build['version'] != VERSION or any(
        testing.get(key) != build[key] for key in ('version', 'source_commit', 'installer_sha256')
    ):
        raise RuntimeError('TESTING.json must describe this exact version, commit and installer.')
    for name, key in ((installer, 'installer_sha256'), (source, 'source_archive_sha256')):
        if sha(release_dir / name) != build[key]:
            raise RuntimeError(f'Release asset checksum mismatch: {name}')
    checksums = (release_dir / 'SHA256SUMS.txt').read_text(encoding='ascii')
    for name in (installer, source, 'BUILD.json'):
        if f'{sha(release_dir / name)}  {name}' not in checksums.splitlines():
            raise RuntimeError(f'Missing or invalid published checksum: {name}')
    return [installer, source, 'BUILD.json', 'TESTING.json', 'SHA256SUMS.txt']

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
            '- Fixed critical OTA/installer upgrade startup crash (`Tcl 8.6.15` vs `init.tcl 8.6.14` / mismatched `_internal` DLLs across Python patch versions) '
            'by cleaning `{app}\\_internal` in `Station.iss` and enforcing `ignoreversion`, plus stopping owned `seppia` before OTA updates.\n'
            '- Added 1-click `llama.cpp` ↔ `seppia` profile engine switching directly on Dashboard and Models, dynamic `llama-swap` / `seppia` tiles and hints in Dashboard/Services/Settings, '
            'and `start_backend()` support for `seppia`.\n'
            '- Autonomous build bundling `llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1`, and CUDA runtime DLLs.\n\n'
            '### Русский\n'
            '- Исправлен критический сбой запуска после OTA-обновления (`Tcl 8.6.15` vs `init.tcl 8.6.14` / конфликт версий DLL в `_internal` между сборками Python): '
            'инсталлятор очищает `{app}\\_internal` и использует `ignoreversion`, а OTA-апдейтер корректно останавливает запущенный Station `seppia`.\n'
            '- Добавлено переключение движка `llama.cpp` ↔ `seppia` в 1 клик прямо на Dashboard («Обзор станции») и на странице «Модели», '
            'динамический статус `llama-swap` / `seppia` на Dashboard, в «Службах» и «Настройках», а также поддержка `seppia` в `start_backend()`.\n'
            '- Автономная сборка с полным комплектом движков (`llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1` и CUDA runtime DLL).\n\n'
            '### Українська\n'
            '- Виправлено критичний збій запуску після OTA-оновлення (`Tcl 8.6.15` vs `init.tcl 8.6.14` / конфлікт версій DLL у `_internal` між збірками Python): '
            'інсталятор очищує `{app}\\_internal` і використовує `ignoreversion`, а OTA-апдейтеp коректно зупиняє запущений Station `seppia`.\n'
            '- Додано перемикання рушія `llama.cpp` ↔ `seppia` в 1 клік прямо на Dashboard і на сторінці «Моделі», '
            'динамічний статус `llama-swap` / `seppia` у Dashboard, «Службах» і «Налаштуваннях», а також підтримку `seppia` у `start_backend()`.\n'
            '- Автономна збірка з повним набором рушіїв (`llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1` і CUDA runtime DLL).'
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
