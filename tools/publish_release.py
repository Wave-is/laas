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
            '- Fixed 3-second UI button twitching/flickering on Dashboard (`llama.cpp | seppia` engine switcher and action buttons) '
            'by replacing `CTkSegmentedButton` with a fixed-width, state-cached `EngineSwitch` and short-circuiting unchanged `configure(state=...)` calls.\n'
            '- Includes 1-click `llama.cpp` ↔ `seppia` switching, OTA `_internal`/Tcl upgrade fix, and the full autonomous engine bundle (`llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1`, CUDA DLLs).\n\n'
            '### Русский\n'
            '- Устранено передёргивание/мерцание кнопок на Dashboard (`llama.cpp | seppia` и кнопок управления) каждые 3 секунды: '
            'сегментированный переключатель заменён на фиксированный `EngineSwitch` с кэшем состояния, а холостые `configure(state=...)` у `StationButton` и `AgentControls` отсекаются без перерисовки.\n'
            '- Включает переключение `llama.cpp` ↔ `seppia` в 1 клик, исправление OTA-обновления (`_internal`/Tcl) и полный автономный набор движков (`llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1`, CUDA DLL).\n\n'
            '### Українська\n'
            '- Усунено смикання/мерехтіння кнопок на Dashboard (`llama.cpp | seppia` та кнопок керування) кожні 3 секунди: '
            'сегментований перемикач замінено на фіксований `EngineSwitch` із кешем стану, а холості `configure(state=...)` у `StationButton` та `AgentControls` відсікаються без перемальовування.\n'
            '- Містить перемикання `llama.cpp` ↔ `seppia` в 1 клік, виправлення OTA-оновлення (`_internal`/Tcl) і повний автономний набір рушіїв (`llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1`, CUDA DLL).'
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
