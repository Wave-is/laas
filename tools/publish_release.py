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
            '- **Fix GPU Mode Switch Hang (WDDM ↔ TCC)**:\n'
            '  - Eliminated in-process `nvml.dll` deadlock during driver reset (`hardware.reinit()` no longer calls `nvmlShutdown()`, `gpu_details.query_via_nvml()` takes `hardware._lock` and skips stale NVML, Hardware poll hook pauses while `SWITCHING`).\n'
            '  - Increased `LocalAgentGpuModeHelper.cs` `nvidia-smi -dm` timeout from 10s to 45s (and verification window to 45s), added Python logging and 20s post-timeout driver verification in `gpu_modes.py`.\n'
            '- **Fix Engine Profile Save Error on Dashboard**:\n'
            '  - Fixed `ControlCenter._on_model_profile_saved(self, *_args)` signature mismatch (`takes 1 positional argument but 2 were given`).\n'
            '- **Fix `seppia` GPU Selection & VRAM Handling**:\n'
            '  - `largest_vram_gpu` now prefers compute/TCC GPUs without an active display over WDDM display GPUs when VRAM totals match.\n'
            '  - `build_seppia_command()` pins `evaluation.assigned_gpus` via `CUDA_VISIBLE_DEVICES` and `--device 0`.\n'
            '  - When `seppia` offload (`--vram-budget` / `--embed-host`) is enabled and at least 2048 MiB is free, `min_free_vram_per_gpu_mib` warns instead of hard-blocking launch.\n'
            '  - `apply_gpu_choice(..., GPU_ONE)` preserves `explicit_uuid_list` when UUIDs are configured.\n\n'
            '### Русский\n'
            '- **Исправлено зависание переключения режимов GPU (WDDM ↔ TCC)**:\n'
            '  - Устранён deadlock в `nvml.dll` при сбросе драйвера (`hardware.reinit()` больше не вызывает `nvmlShutdown()`, `gpu_details.query_via_nvml()` берёт `hardware._lock` и пропускает устаревший NVML, опрос на вкладке «Оборудование» ставится на паузу во время `SWITCHING`).\n'
            '  - Таймаут `nvidia-smi -dm` в `LocalAgentGpuModeHelper.cs` увеличен с 10 с до 45 с (окно проверки — до 45 с); добавлено логирование и 20-секундная повторная сверка драйвера после таймаута в `gpu_modes.py`.\n'
            '- **Исправлено сохранение настроек профиля движка на Dashboard**:\n'
            '  - Исправлена сигнатура `ControlCenter._on_model_profile_saved(self, *_args)` (ранее возникала ошибка `takes 1 positional argument but 2 were given`).\n'
            '- **Исправлены выбор GPU и проверка VRAM для `seppia`**:\n'
            '  - Политика `largest_vram_gpu` при равном объёме VRAM теперь предпочитает вычислительную `TCC`-карту без монитора вместо `WDDM`-карты с дисплеем.\n'
            '  - `build_seppia_command()` закрепляет выбранную `evaluation.assigned_gpus` через `CUDA_VISIBLE_DEVICES` и `--device 0`.\n'
            '  - При активном offload `seppia` (`--vram-budget` / `--embed-host`) и ≥ 2048 MiB свободной VRAM выводится предупреждение вместо жёсткой блокировки запуска.\n'
            '  - `apply_gpu_choice(..., GPU_ONE)` больше не затирает `explicit_uuid_list` при редактировании профиля.\n\n'
            '### Українська\n'
            '- **Виправлено зависання перемикання режимів GPU (WDDM ↔ TCC)**: усунуто deadlock у `nvml.dll` під час скидання драйвера та збільшено таймаут `nvidia-smi -dm` у `LocalAgentGpuModeHelper.cs` з 10 с до 45 с із 20-секундною повторною перевіркою драйвера.\n'
            '- **Виправлено збереження налаштувань профілю рушія на Dashboard**: виправлено сигнатуру `ControlCenter._on_model_profile_saved(self, *_args)`.\n'
            '- **Виправлено вибір GPU та перевірку VRAM для `seppia`**: `largest_vram_gpu` тепер обирає обчислювальну `TCC`-карту без монітора, `build_seppia_command()` закріплює її через `CUDA_VISIBLE_DEVICES`, а при активному `--vram-budget`/`--embed-host` виводиться попередження замість блокування.'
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
