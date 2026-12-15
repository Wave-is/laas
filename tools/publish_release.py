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
            '- Added immediate display power-off (**Turn off display**) to the system tray menu and quick actions menu via non-blocking Win32 `PostMessageW` (`SC_MONITORPOWER`) with a short anti-wake delay; works even while Station is busy.\n'
            '- Fixed UI/command freezes and unresponsiveness on weak or heavily loaded PCs: offloaded tray icon rendering and Win32 `Shell_NotifyIconW` calls to a coalescing background worker with font & render caching, throttled OTA download progress events and eliminated cross-thread Tkinter calls, prevented hidden modal error dialogs when minimized to tray, moved blocking subprocess/HTTP/process-scan calls off the UI thread, filtered OS process scanning to desktop frontend names, cached `services.yaml` and made HTTP probes lock-free, and added UI stall diagnostics.\n'
            '- Includes the full autonomous engine bundle (`llama.cpp`, `llama-swap`, `seppia`, CUDA runtime DLLs).\n\n'
            '### Русский\n'
            '- В меню трея и «Меню действий» добавлен пункт **«Погасить экран»** — принудительное выключение дисплея без ожидания таймера через неблокирующий Win32 `PostMessageW` (`SC_MONITORPOWER`) с короткой паузой против мгновенного пробуждения; работает даже во время занятости Station (`busy`).\n'
            '- Устранены причины зависания интерфейса и команд на слабых и нагруженных ПК: рендеринг трея и Win32-вызовы `Shell_NotifyIconW` вынесены в коалесцирующий фоновый поток с кэшированием шрифтов и рендера, дросселированы события прогресса OTA и убраны кросс-поточные вызовы Tkinter/CTk, исключены скрытые модальные окна ошибок в трее, блокирующие подпроцессы/HTTP/сканы процессов убраны из UI-потока, скан процессов ОС фильтруется только по desktop-агентам, `services.yaml` кэшируется без удержания блокировки на время HTTP-проб, добавлена диагностика подвисаний цикла событий.\n'
            '- Включает полный автономный комплект движков (`llama.cpp`, `llama-swap`, `seppia`, CUDA runtime DLL).\n\n'
            '### Українська\n'
            '- До меню трею та «Меню дій» додано пункт **«Вимкнути екран»** — примусове вимкнення дисплея без очікування таймера через неблокувальний Win32 `PostMessageW` (`SC_MONITORPOWER`) з короткою паузою проти миттєвого пробудження; працює навіть під час зайнятості Station.\n'
            '- Усунено причини зависання інтерфейсу та команд на слабких і навантажених ПК: рендеринг трею та Win32-виклики `Shell_NotifyIconW` винесено у фоновий потік із кешуванням шрифтів і рендера, дросельовано події прогресу OTA та прибрано крос-потокові виклики Tkinter/CTk, виключено приховані модальні вікна помилок у треї, блокувальні підпроцеси/HTTP/скани процесів прибрано з UI-потоку, скан процесів ОС фільтрується лише за desktop-агентами, `services.yaml` кешується без утримання блокування під час HTTP-проб, додано діагностику затримок циклу подій.\n'
            '- Містить повний автономний комплект рушіїв (`llama.cpp`, `llama-swap`, `seppia`, CUDA runtime DLL).'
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
