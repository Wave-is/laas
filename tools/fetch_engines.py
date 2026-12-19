"""Fetch latest upstream inference engine binaries (seppia, llama.cpp, llama-swap) into EngineDir."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import urllib.request
import zipfile

SEPPIA_REPO = 'sfumato-ai/seppia'
SEPPIA_RELEASES_API = f'https://api.github.com/repos/{SEPPIA_REPO}/releases?per_page=15'
LLAMA_REPO = 'ggml-org/llama.cpp'
LLAMA_RELEASES_API = f'https://api.github.com/repos/{LLAMA_REPO}/releases?per_page=15'
SWAP_REPO = 'mostlygeek/llama-swap'
SWAP_RELEASES_API = f'https://api.github.com/repos/{SWAP_REPO}/releases?per_page=15'

DEFAULT_ENGINE_DIR = Path(os.environ.get('STATION_ENGINE_DIR') or r'D:\AI\QWEN_LOCAL_STACK_2026')
USER_AGENT = 'LAAS-Engine-Fetcher/1.1'


def _github_json(url, timeout=25):
    req = urllib.request.Request(
        url,
        headers={'Accept': 'application/vnd.github+json', 'User-Agent': USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _download_file(url: str, dest: Path) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=600) as resp, open(dest, 'wb') as out:
        shutil.copyfileobj(resp, out, length=1024 * 1024)
    return _sha256_file(dest)


def _clean_binaries(target_dir: Path, remove_dlls: bool = True) -> None:
    if not target_dir.is_dir():
        return
    for item in target_dir.iterdir():
        if not item.is_file():
            continue
        low = item.name.lower()
        if low.endswith('.exe') or (remove_dlls and low.endswith('.dll')):
            item.unlink()


def _select_seppia_release(releases, cuda_major: int = 13):
    for rel in releases:
        if rel.get('draft'):
            continue
        assets = rel.get('assets') or []
        by_name = {(a.get('name') or '').lower(): a for a in assets}
        preferred = (
            ['seppia-windows-x86_64-cu134.zip', 'seppia-windows-x86_64-cu128.zip', 'seppia-windows-x86_64.zip']
            if cuda_major >= 13
            else ['seppia-windows-x86_64-cu128.zip', 'seppia-windows-x86_64.zip']
        )
        for name in preferred:
            if name in by_name:
                return rel, by_name[name]
        for asset in assets:
            name = (asset.get('name') or '').lower()
            if 'windows' in name and ('x86_64' in name or 'x64' in name) and name.endswith('.zip'):
                return rel, asset
    raise RuntimeError(f'No Windows x64 zip release found in {SEPPIA_REPO}')


def _select_llama_release(releases, cuda_major: int = 13):
    majors = [cuda_major, 12] if cuda_major >= 13 else [cuda_major]
    for rel in releases:
        if rel.get('draft'):
            continue
        tag = rel.get('tag_name') or ''
        if not re.fullmatch(r'b\d+', tag):
            continue
        assets = rel.get('assets') or []
        for major in majors:
            llama_pat = re.compile(rf'^llama-b\d+-bin-win-cuda-{major}(\.\d+)*-x64\.zip$', re.I)
            cudart_pat = re.compile(rf'^cudart-llama-bin-win-cuda-{major}(\.\d+)*-x64\.zip$', re.I)
            llama_asset = next((a for a in assets if llama_pat.match(a.get('name') or '')), None)
            cudart_asset = next((a for a in assets if cudart_pat.match(a.get('name') or '')), None)
            if llama_asset and cudart_asset:
                return rel, llama_asset, cudart_asset
    raise RuntimeError(f'No Windows CUDA x64 zip release found in {LLAMA_REPO}')


def _select_swap_release(releases):
    pattern = re.compile(r'^llama-swap_\d+_windows_amd64\.zip$', re.I)
    for rel in releases:
        if rel.get('draft'):
            continue
        for asset in rel.get('assets') or []:
            if pattern.match(asset.get('name') or ''):
                return rel, asset
    raise RuntimeError(f'No Windows amd64 zip release found in {SWAP_REPO}')


def ensure_seppia(engine_dir: Path, force: bool = False, cuda_major: int = 13) -> dict:
    seppia_dir = engine_dir / 'seppia'
    manifest_path = seppia_dir / 'seppia-version.json'
    exe_path = seppia_dir / 'seppia.exe'

    releases = _github_json(SEPPIA_RELEASES_API)
    rel, asset = _select_seppia_release(releases, cuda_major=cuda_major)
    tag = rel['tag_name']
    asset_name = asset['name']
    download_url = asset['browser_download_url']

    if not force and exe_path.is_file() and manifest_path.is_file():
        try:
            current = json.loads(manifest_path.read_text(encoding='utf-8'))
            if (
                current.get('repo') == SEPPIA_REPO
                and current.get('tag') == tag
                and current.get('asset') == asset_name
            ):
                print(f'seppia is already up to date: {tag} ({asset_name})')
                return current
        except Exception:
            pass

    print(f'Downloading {asset_name} ({tag}) from {download_url}...')
    seppia_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='laas-seppia-') as tmp:
        zip_path = Path(tmp) / asset_name
        zip_sha = _download_file(download_url, zip_path)
        _clean_binaries(seppia_dir, remove_dlls=True)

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
        'repo': SEPPIA_REPO,
        'tag': tag,
        'asset': asset_name,
        'url': download_url,
        'sha256': zip_sha,
        'files': sorted(set(extracted)),
    }
    manifest_path.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    print(f'Extracted seppia {tag} into {seppia_dir} ({len(info["files"])} files)')
    return info


def ensure_llama_cpp(engine_dir: Path, force: bool = False, cuda_major: int = 13) -> dict:
    llama_dir = engine_dir / 'llama.cpp'
    manifest_path = llama_dir / 'llama-version.json'
    exe_path = llama_dir / 'llama-server.exe'

    releases = _github_json(LLAMA_RELEASES_API)
    rel, llama_asset, cudart_asset = _select_llama_release(releases, cuda_major=cuda_major)
    tag = rel['tag_name']
    llama_name = llama_asset['name']
    cudart_name = cudart_asset['name']

    if not force and exe_path.is_file() and manifest_path.is_file():
        try:
            current = json.loads(manifest_path.read_text(encoding='utf-8'))
            if (
                current.get('repo') == LLAMA_REPO
                and current.get('tag') == tag
                and current.get('asset') == llama_name
            ):
                print(f'llama.cpp is already up to date: {tag} ({llama_name})')
                return current
        except Exception:
            pass

    print(f'Downloading {llama_name} + {cudart_name} ({tag})...')
    llama_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='laas-llama-') as tmp:
        llama_zip = Path(tmp) / llama_name
        cudart_zip = Path(tmp) / cudart_name
        llama_sha = _download_file(llama_asset['browser_download_url'], llama_zip)
        cudart_sha = _download_file(cudart_asset['browser_download_url'], cudart_zip)
        _clean_binaries(llama_dir, remove_dlls=True)

        extracted = []
        keep_exes = {'llama-server.exe', 'llama-cli.exe', 'llama-bench.exe'}
        for zip_path in (cudart_zip, llama_zip):
            with zipfile.ZipFile(zip_path, 'r') as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    base = Path(member.filename).name
                    low = base.lower()
                    if not (low in keep_exes or low.endswith('.dll') or low.startswith('license') or low == 'readme.md'):
                        continue
                    target = llama_dir / base
                    with zf.open(member) as src, open(target, 'wb') as dst:
                        shutil.copyfileobj(src, dst)
                    extracted.append(base)

    if not exe_path.is_file():
        raise RuntimeError(f'llama-server.exe was not found in archive {llama_name}')

    info = {
        'repo': LLAMA_REPO,
        'tag': tag,
        'asset': llama_name,
        'url': llama_asset['browser_download_url'],
        'sha256': llama_sha,
        'cudart_asset': cudart_name,
        'cudart_url': cudart_asset['browser_download_url'],
        'cudart_sha256': cudart_sha,
        'files': sorted(set(extracted)),
    }
    manifest_path.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    print(f'Extracted llama.cpp {tag} into {llama_dir} ({len(info["files"])} files)')
    return info


def ensure_llama_swap(engine_dir: Path, force: bool = False) -> dict:
    swap_dir = engine_dir / 'llama-swap'
    manifest_path = swap_dir / 'swap-version.json'
    exe_path = swap_dir / 'llama-swap.exe'

    releases = _github_json(SWAP_RELEASES_API)
    rel, asset = _select_swap_release(releases)
    tag = rel['tag_name']
    asset_name = asset['name']
    download_url = asset['browser_download_url']

    if not force and exe_path.is_file() and manifest_path.is_file():
        try:
            current = json.loads(manifest_path.read_text(encoding='utf-8'))
            if (
                current.get('repo') == SWAP_REPO
                and current.get('tag') == tag
                and current.get('asset') == asset_name
            ):
                print(f'llama-swap is already up to date: {tag} ({asset_name})')
                return current
        except Exception:
            pass

    print(f'Downloading {asset_name} ({tag}) from {download_url}...')
    swap_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='laas-swap-') as tmp:
        zip_path = Path(tmp) / asset_name
        zip_sha = _download_file(download_url, zip_path)
        _clean_binaries(swap_dir, remove_dlls=False)

        extracted = []
        with zipfile.ZipFile(zip_path, 'r') as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                base = Path(member.filename).name
                low = base.lower()
                if not (low == 'llama-swap.exe' or low.startswith('license') or low == 'readme.md'):
                    continue
                target = swap_dir / base
                with zf.open(member) as src, open(target, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                extracted.append(base)

    if not exe_path.is_file():
        raise RuntimeError(f'llama-swap.exe was not found in archive {asset_name}')

    info = {
        'repo': SWAP_REPO,
        'tag': tag,
        'asset': asset_name,
        'url': download_url,
        'sha256': zip_sha,
        'files': sorted(set(extracted)),
    }
    manifest_path.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    print(f'Extracted llama-swap {tag} into {swap_dir} ({len(info["files"])} files)')
    return info


def main():
    parser = argparse.ArgumentParser(description='Fetch latest inference engines into EngineDir.')
    parser.add_argument('--engine-dir', type=Path, default=DEFAULT_ENGINE_DIR)
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--cuda-major', type=int, default=13)
    args = parser.parse_args()
    ensure_seppia(args.engine_dir, force=args.force, cuda_major=args.cuda_major)
    ensure_llama_cpp(args.engine_dir, force=args.force, cuda_major=args.cuda_major)
    ensure_llama_swap(args.engine_dir, force=args.force)


if __name__ == '__main__':
    main()
