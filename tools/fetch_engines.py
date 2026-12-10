"""Fetch latest upstream inference engine binaries (seppia) into EngineDir for autonomous builds."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

SEPPIA_RELEASES_API = 'https://api.github.com/repos/empatraai/seppia/releases'
DEFAULT_ENGINE_DIR = Path(os.environ.get('STATION_ENGINE_DIR') or r'D:\AI\QWEN_LOCAL_STACK_2026')


def _github_json(url, timeout=20):
    req = urllib.request.Request(
        url,
        headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'LAAS-Engine-Fetcher/1.0'},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _select_seppia_release(releases):
    for rel in releases:
        if rel.get('draft'):
            continue
        for asset in rel.get('assets', []):
            name = (asset.get('name') or '').lower()
            if 'windows' in name and 'x64' in name and name.endswith('.zip'):
                return rel, asset
    raise RuntimeError('No Windows x64 zip release found in empatraai/seppia')


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def ensure_seppia(engine_dir: Path, force: bool = False) -> dict:
    seppia_dir = engine_dir / 'seppia'
    manifest_path = seppia_dir / 'seppia-version.json'
    exe_path = seppia_dir / 'seppia.exe'

    releases = _github_json(SEPPIA_RELEASES_API)
    rel, asset = _select_seppia_release(releases)
    tag = rel['tag_name']
    asset_name = asset['name']
    download_url = asset['browser_download_url']

    if not force and exe_path.is_file() and manifest_path.is_file():
        try:
            current = json.loads(manifest_path.read_text(encoding='utf-8'))
            if current.get('tag') == tag and current.get('asset') == asset_name:
                print(f'seppia is already up to date: {tag} ({exe_path})')
                return current
        except Exception:
            pass

    print(f'Downloading {asset_name} ({tag}) from {download_url}...')
    seppia_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='laas-seppia-') as tmp:
        zip_path = Path(tmp) / asset_name
        req = urllib.request.Request(download_url, headers={'User-Agent': 'LAAS-Engine-Fetcher/1.0'})
        with urllib.request.urlopen(req, timeout=300) as resp, open(zip_path, 'wb') as out:
            shutil.copyfileobj(resp, out, length=1024 * 1024)
        zip_sha = _sha256_file(zip_path)

        extracted = []
        with zipfile.ZipFile(zip_path, 'r') as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                base = Path(member.filename).name
                low = base.lower()
                if not (low == 'seppia.exe' or low.endswith('.dll') or low.startswith('license') or low.startswith('readme')):
                    continue
                target = seppia_dir / base
                with zf.open(member) as src, open(target, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                extracted.append(base)

    if not exe_path.is_file():
        raise RuntimeError(f'seppia.exe was not found in archive {asset_name}')

    info = {
        'repo': 'empatraai/seppia',
        'tag': tag,
        'asset': asset_name,
        'url': download_url,
        'sha256': zip_sha,
        'files': sorted(set(extracted)),
    }
    manifest_path.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    print(f'Extracted seppia {tag} into {seppia_dir} ({len(info["files"])} files)')
    return info


def main():
    parser = argparse.ArgumentParser(description='Fetch latest inference engines into EngineDir.')
    parser.add_argument('--engine-dir', type=Path, default=DEFAULT_ENGINE_DIR)
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    ensure_seppia(args.engine_dir, force=args.force)


if __name__ == '__main__':
    main()
