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
            '- **Engine Stack Upgraded to Latest Upstream**:\n'
            '  - **seppia**: switched from the legacy `empatraai/seppia v0.5.0-empatra.1` fork to official **`sfumato-ai/seppia v0.8.0` (`cu134`)** with native GPU Q2_K/Q3_K support, improved speculative decoding, and `--vision-path` compatibility fix.\n'
            '  - **llama.cpp**: upgraded from `b10869` to **`b13501` (`CUDA 13.5`, Clang 22.1.8)** + matching `cudart` DLLs.\n'
            '  - **llama-swap**: upgraded from `v255` to **`v284`**.\n'
            '- **Automatic Upstream Engine Fetching**: `tools/fetch_engines.py` now keeps all three engines (`seppia`, `llama.cpp`, `llama-swap`) automatically updated with version manifests (`*-version.json`), and the in-app updater (`engine_updates.py`) now tracks `sfumato-ai/seppia` (`cu134`/`cu128`).\n'
            '- **Python Dependencies**: upgraded `PyYAML` (`6.0.3` → `6.0.5`) and `json5` (`0.15.0` → `0.17.3`).\n\n'
            '### Русский\n'
            '- **Обновлены все встроенные движки до последних версий**:\n'
            '  - **seppia**: переход со старого форка `empatraai/seppia v0.5.0-empatra.1` на официальный **`sfumato-ai/seppia v0.8.0` (`cu134`)** с нативной поддержкой Q2_K/Q3_K, ускоренным speculative decoding и исправлением совместимости флага `--vision-path`.\n'
            '  - **llama.cpp**: обновление с `b10869` до **`b13501` (`CUDA 13.5`, Clang 22.1.8)** + актуальные `cudart` DLL.\n'
            '  - **llama-swap**: обновление с `v255` до **`v284`**.\n'
            '- **Автообновление движков при сборке и в приложении**: `tools/fetch_engines.py` теперь автоматически обновляет все три движка (`seppia`, `llama.cpp`, `llama-swap`) с манифестами версий (`*-version.json`), а встроенный апдейтер (`engine_updates.py`) переведён на `sfumato-ai/seppia` (`cu134`/`cu128`).\n'
            '- **Python-зависимости**: обновлены `PyYAML` (`6.0.3` → `6.0.5`) и `json5` (`0.15.0` → `0.17.3`).\n\n'
            '### Українська\n'
            '- **Оновлено всі вбудовані рушії до останніх версій**:\n'
            '  - **seppia**: перехід зі старого форку `empatraai/seppia v0.5.0-empatra.1` на офіційний **`sfumato-ai/seppia v0.8.0` (`cu134`)** із нативною підтримкою Q2_K/Q3_K, прискореним speculative decoding та виправленням сумісності прапорця `--vision-path`.\n'
            '  - **llama.cpp**: оновлення з `b10869` до **`b13501` (`CUDA 13.5`, Clang 22.1.8)** + актуальні `cudart` DLL.\n'
            '  - **llama-swap**: оновлення з `v255` до **`v284`**.\n'
            '- **Автооновлення рушіїв**: `tools/fetch_engines.py` тепер автоматично оновлює всі три рушії (`seppia`, `llama.cpp`, `llama-swap`) з маніфестами версій (`*-version.json`), а вбудований апдейтер (`engine_updates.py`) переведено на `sfumato-ai/seppia` (`cu134`/`cu128`).\n'
            '- **Python-залежності**: оновлено `PyYAML` (`6.0.3` → `6.0.5`) та `json5` (`0.15.0` → `0.17.3`).'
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
