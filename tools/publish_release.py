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
            '- **Latest Inference Engines (Bundled in Full `Setup-x64.exe`)**:\n'
            '  - **seppia**: upgraded from `v0.8.1` to **`sfumato-ai/seppia v0.8.3` (`cu134`)** — includes upstream fixes for Qwen4, DFlash2, SealKV checkpoints, elastic VMM `kv-grow`, MoE cache, and `pruned_unembed` head stability (addressing `invalid_logits` errors on long contexts).\n'
            '  - **llama.cpp**: upgraded from `b13545` to **`b13644` (`CUDA 13.5`)** + matching `cudart` DLLs.\n'
            '  - **llama-swap**: upgraded from `v285` to **`v286`**.\n\n'
            '### Русский\n'
            '- **Актуальные движки (входят в полный `Setup-x64.exe`)**:\n'
            '  - **seppia**: обновлена с `v0.8.1` до **`sfumato-ai/seppia v0.8.3` (`cu134`)** — содержит исправления Qwen4, DFlash2, чекпойнтов SealKV, эластичного VMM `kv-grow`, MoE-кэша и ядра `pruned_unembed` (в том числе для устранения `invalid_logits` на длинном контексте).\n'
            '  - **llama.cpp**: обновлена с `b13545` до **`b13644` (`CUDA 13.5`)** + свежие `cudart` DLL.\n'
            '  - **llama-swap**: обновлена с `v285` до **`v286`**.\n\n'
            '### Українська\n'
            '- **Актуальні рушії (входять до повного `Setup-x64.exe`)**:\n'
            '  - **seppia**: оновлено з `v0.8.1` до **`sfumato-ai/seppia v0.8.3` (`cu134`)** — виправлення Qwen4, DFlash2, SealKV, VMM `kv-grow`, MoE-кешу та `pruned_unembed`.\n'
            '  - **llama.cpp**: оновлено з `b13545` до **`b13644` (`CUDA 13.5`)** + свіжі `cudart` DLL.\n'
            '  - **llama-swap**: оновлено з `v285` до **`v286`**.'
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
