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
            '- **Latest Inference Engines**:\n'
            '  - **seppia**: upgraded to **`sfumato-ai/seppia v0.8.1` (`cu134`)**.\n'
            '  - **llama.cpp**: upgraded to **`b13545` (`CUDA 13.5`)** + matching `cudart` DLLs.\n'
            '  - **llama-swap**: upgraded to **`v285`**.\n'
            '- **Permanent Authoritative TCC/WDDM Overlay**: Even when fast in-process NVML is used for temps/VRAM/load, `driver_mode`, `pending_driver_mode`, and `display_active` are now overlaid from a cached lightweight `nvidia-smi` check (15s TTL, invalidated on reset), so stale NVML can never show `WDDM` when a GPU is actually in `TCC`.\n'
            '- **New «Displays» Tab & Tray Submenu**: Save named Windows monitor layouts (positions, rotation `0°/90°/180°/270°`, primary monitor) using pure Win32 CCD (`QueryDisplayConfig`/`SetDisplayConfig`) and restore them in 1 click after moving cables between Intel and NVIDIA. Matches monitors by device path, EDID key (distinguishing identical monitor models), and friendly name.\n'
            '- **Compact, Wrapped Per-GPU Monitor Display**: Dashboard tiles stay compact (`WDDM · 🖥 U3277WB` / `3 monitors`), and Hardware GPU cards now wrap long text properly with a dedicated friendly-name monitor line (`U3277WB 3840×2160 · P185FPC 1080×1920 ↻270°`).\n\n'
            '### Русский\n'
            '- **Актуальные движки**:\n'
            '  - **seppia**: обновлена до **`sfumato-ai/seppia v0.8.1` (`cu134`)**.\n'
            '  - **llama.cpp**: обновлена до **`b13545` (`CUDA 13.5`)** + свежие `cudart` DLL.\n'
            '  - **llama-swap**: обновлена до **`v285`**.\n'
            '- **Постоянная авторитетная сверка TCC/WDDM**: даже при быстром опросе температур/VRAM через NVML поля `driver_mode`, `pending_driver_mode` и `display_active` теперь накладываются из лёгкого `nvidia-smi` (кэш 15 с, сброс при `reinit()`), поэтому устаревший NVML больше не покажет `WDDM` на карте, реально работающей в `TCC`.\n'
            '- **Новая вкладка «Экраны» и подменю в трее**: сохранение и восстановление в 1 клик схем расположения, ориентации (`0°/90°/180°/270°`) и основного монитора через Windows CCD (`QueryDisplayConfig`/`SetDisplayConfig`). Сопоставление по `device_path`, EDID (различает два одинаковых монитора!) и имени сохраняется даже после перетыкания кабелей между Intel и NVIDIA.\n'
            '- **Компактные и переносимые карточки мониторов**: плитки Dashboard показывают краткий статус (`U3277WB` / `3 монитора`), а на вкладке «Оборудование» мониторы выведены отдельной строкой с переносом текста и понятными именами (`U3277WB 3840×2160 · P185FPC 1080×1920 ↻270°`).\n\n'
            '### Українська\n'
            '- **Актуальні рушії**:\n'
            '  - **seppia**: оновлено до **`sfumato-ai/seppia v0.8.1` (`cu134`)**.\n'
            '  - **llama.cpp**: оновлено до **`b13545` (`CUDA 13.5`)** + свіжі `cudart` DLL.\n'
            '  - **llama-swap**: оновлено до **`v285`**.\n'
            '- **Постійна авторитетна звірка TCC/WDDM**: навіть при швидкому опитуванні через NVML поля `driver_mode`, `pending_driver_mode` та `display_active` накладаються з легкого `nvidia-smi` (кеш 15 с, скидання при `reinit()`).\n'
            '- **Нова вкладка «Екрани» та підменю у треї**: збереження та відновлення в 1 клік схем розташування, орієнтації (`0°/90°/180°/270°`) та основного монітора через Windows CCD.\n'
            '- **Компактні й читабельні картки моніторів**: плитки Dashboard показують стислий статус, а у розділі «Обладнання» монітори виведено окремим рядком із перенесенням тексту та зрозумілими назвами.'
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
