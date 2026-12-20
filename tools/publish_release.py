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
            '- **Truthful TCC/WDDM Mode Reporting & Safe GPU Switching**:\n'
            '  - Added contradictory NVML state detection (`TCC` + `display_active=True`) with automatic `nvidia-smi` fallback and NVML reinitialization.\n'
            '  - Added an authoritative `nvidia-smi` read window (`10s`) after every GPU reset and paused stale NVML polling during `SWITCHING`, eliminating misleading transient mode flips on the Dashboard.\n'
            '  - `gpu-first-wddm-rest-tcc` now sorts NVIDIA GPUs by `(pci_bus_id, index)` and always keeps display-active NVIDIA GPUs in WDDM.\n'
            '- **Per-GPU Multi-Monitor Visibility**:\n'
            '  - DXGI enumeration now collects every attached monitor (`DISPLAY1 (2560×1440)`, etc.) and count per GPU across NVIDIA, Intel, and AMD cards.\n'
            '  - Dashboard tiles, Hardware page cards, and the GPU confirmation dialog now clearly show which exact monitor(s) are connected to which GPU(s) (including multiple monitors spread across different cards) with color-coded `TCC blocked` / `TCC · Compute` / `WDDM · no monitor` indicators.\n'
            '- **Clean Full Engine Upgrades**: Full installer (`Setup-x64.exe`) now removes stale `{app}\\engine` files before unpacking the new engine bundle (`seppia v0.8.0 cu134`, `llama.cpp b13501`, `llama-swap v284`).\n\n'
            '### Русский\n'
            '- **Честное отображение режимов TCC/WDDM и безопасное переключение GPU**:\n'
            '  - Добавлена детекция противоречивого состояния NVML (`TCC` + активный дисплей) с автоматическим откатом на свежий `nvidia-smi` и переинициализацией NVML.\n'
            '  - После любого сброса драйвера GPU включено 10-секундное окно авторитетного чтения напрямую из `nvidia-smi`, а фоновый опрос NVML во время `SWITCHING` ставится на паузу — на Dashboard больше не мигают ложные режимы.\n'
            '  - Режим `gpu-first-wddm-rest-tcc` сортирует карты NVIDIA по `(pci_bus_id, index)` и гарантированно оставляет в `WDDM` все карты с подключённым монитором.\n'
            '- **Отображение всех мониторов на каждой видеокарте**:\n'
            '  - DXGI-перечисление собирает список и количество всех подключённых мониторов (например `DISPLAY1 (2560×1440)`) для каждой карты NVIDIA, Intel и AMD.\n'
            '  - На плитках Dashboard, на вкладке «Оборудование» и в окне подтверждения переключения GPU явно видно, к каким именно картам подключены мониторы (в том числе несколько мониторов на разных картах), с цветовой индикацией `TCC запрещён` / `TCC · Вычисления` / `WDDM · без монитора`.\n'
            '- **Чистое обновление движков**: полный установщик (`Setup-x64.exe`) теперь очищает старую папку `{app}\\engine` перед распаковкой актуальных бинарников (`seppia v0.8.0 cu134`, `llama.cpp b13501`, `llama-swap v284`).\n\n'
            '### Українська\n'
            '- **Правдиве відображення режимів TCC/WDDM і безпечне перемикання GPU**:\n'
            '  - Додано виявлення суперечливого стану NVML (`TCC` + активний дисплей) з автоматичним відкатом на свіжий `nvidia-smi` та переініціалізацією NVML.\n'
            '  - Після кожного скидання драйвера GPU вмикається 10-секундне вікно авторитетного читання безпосередньо з `nvidia-smi`, а фонове опитування NVML під час `SWITCHING` призупиняється.\n'
            '  - Режим `gpu-first-wddm-rest-tcc` сортує карти NVIDIA за `(pci_bus_id, index)` і гарантовано лишає у `WDDM` усі карти з підключеним монітором.\n'
            '- **Відображення всіх моніторів на кожній відеокарті**:\n'
            '  - DXGI збирає список і кількість усіх підключених моніторів (наприклад `DISPLAY1 (2560×1440)`) для кожної карти NVIDIA, Intel та AMD.\n'
            '  - На плитках Dashboard, у розділі «Обладнання» та у вікні підтвердження перемикання GPU чітко видно, до яких карт підключені монітори (у тому числі декілька моніторів на різних картах), з кольоровою індикацією `TCC заборонено` / `TCC · Обчислення` / `WDDM · без монітора`.\n'
            '- **Чисте оновлення рушіїв**: повний інсталятор (`Setup-x64.exe`) тепер очищає стару теку `{app}\\engine` перед розпакуванням актуальних бінарників (`seppia v0.8.0 cu134`, `llama.cpp b13501`, `llama-swap v284`).'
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
