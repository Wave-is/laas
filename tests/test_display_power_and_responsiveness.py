"""Regression tests for immediate display power-off and UI responsiveness fixes."""
import hashlib
import queue
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock
import pytest


def test_display_power_uses_post_message_with_delay():
    from src.display_power import (
        HWND_BROADCAST,
        MONITOR_OFF,
        SC_MONITORPOWER,
        WM_SYSCOMMAND,
        schedule_display_off,
    )

    calls = []
    done = threading.Event()

    def fake_post(hwnd, msg, wparam, lparam):
        calls.append((threading.current_thread().ident, hwnd, msg, wparam, lparam))
        done.set()
        return 1

    caller_tid = threading.current_thread().ident
    t0 = time.monotonic()
    ok = schedule_display_off(delay_sec=0.05, post_message=fake_post)
    elapsed_submit = time.monotonic() - t0
    assert ok is True
    assert elapsed_submit < 0.04
    assert done.wait(timeout=2.0)
    assert len(calls) == 1
    tid, hwnd, msg, wparam, lparam = calls[0]
    assert tid != caller_tid
    assert (hwnd, msg, wparam, lparam) == (HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows native tray menu')
def test_tray_menu_contains_display_off_and_works_when_busy(monkeypatch):
    from src.ui.control_center import ControlCenter
    from src.ui.tray_controls import TrayControls

    class Harness(TrayControls):
        pass

    harness = Harness()
    harness.events = queue.Queue()
    harness.busy = True
    harness.busy_label = 'Loading'
    harness.topology = None
    harness.ready_model_ids = set()
    harness.ready_model_names = []
    harness.controller = SimpleNamespace(adapters={}, frontends={})
    monkeypatch.setattr('src.ui.tray_controls.shared_services.profiles', lambda: {})

    menu = harness._tray_menu()
    entries = {item.text: item for item in menu.items}
    assert 'Погасить экран' in entries
    item = entries['Погасить экран']
    assert item.enabled is True
    item(None)
    assert harness.events.get_nowait() == ('tray_action', ('display_off', None), None)

    scheduled = []
    monkeypatch.setattr('src.display_power.schedule_display_off', lambda *a, **kw: scheduled.append(True) or True)
    ControlCenter._dispatch_tray(harness, 'display_off', None)
    assert scheduled == [True]


def test_tray_style_action_safe_when_settings_not_built(tmp_path, monkeypatch):
    from src.config import AppConfig
    from src.ui.control_center import ControlCenter
    import src.ui.control_center as cc_mod

    cfg = AppConfig(tmp_path / 'station.yaml')
    monkeypatch.setattr(cc_mod, 'config', cfg)

    app = SimpleNamespace(
        busy=False,
        _preview_tray_preferences=Mock(),
        _refresh_tray=Mock(),
    )
    ControlCenter._dispatch_tray(app, 'tray_style', 'logo')
    assert cfg.get('tray_style') == 'logo'
    app._preview_tray_preferences.assert_called_once()
    app._refresh_tray.assert_called_once_with(rebuild=True)


def test_tray_refresh_offloads_to_worker_and_deduplicates(monkeypatch):
    from src.hardware_topology import GpuDeviceInfo, HardwareTopology
    from src.ui.tray_controls import TrayControls

    class FakeIcon:
        def __init__(self):
            self.icon_writes = []
            self.title_writes = []
            self.pending_menu = None
            self._menu_open = False

        @property
        def icon(self):
            return None

        @icon.setter
        def icon(self, val):
            self.icon_writes.append((threading.current_thread().ident, val))

        @property
        def title(self):
            return ''

        @title.setter
        def title(self, val):
            self.title_writes.append((threading.current_thread().ident, val))

        def stop(self):
            pass

    class Harness(TrayControls):
        pass

    h = Harness()
    h.stop_event = threading.Event()
    h.busy = False
    h.backend_online = True
    h.ready_model_ids = set()
    h.ready_model_names = []
    h.topology = HardwareTopology([
        GpuDeviceInfo(index=0, uuid='GPU-1', name='RTX A5000', temp_c=50, load_percent=10, vram_used_mib=1024, vram_total_mib=24576)
    ])
    h.controller = SimpleNamespace(adapters={}, frontends={})
    fake_icon = FakeIcon()
    h.tray_icons = [fake_icon]
    h.tray = fake_icon
    monkeypatch.setattr(h, '_tray_preferences', lambda: {
        'tray_style': 'single_peak',
        'tray_theme': 'dark_tile',
        'tray_display_mode': 'temp',
        'tray_metric_gpu0': 'temp',
        'tray_metric_gpu1': 'temp',
        'tray_channels': None,
    })

    render_calls = []
    monkeypatch.setattr('src.ui.tray_controls.renderer.render', lambda *a, **kw: (render_calls.append(1), 'IMG')[1])

    caller_tid = threading.current_thread().ident
    try:
        # Three identical refreshes should render & push Win32 icon/title only once, off the caller thread.
        h._refresh_tray(rebuild=False)
        h._refresh_tray(rebuild=False)
        h._refresh_tray(rebuild=False)
        deadline = time.monotonic() + 2.0
        while not fake_icon.icon_writes and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.05)
        assert len(fake_icon.icon_writes) == 1
        assert len(fake_icon.title_writes) == 1
        assert len(render_calls) == 1
        assert fake_icon.icon_writes[0][0] != caller_tid
        assert fake_icon.title_writes[0][0] != caller_tid
    finally:
        h.stop_event.set()
        if hasattr(h, '_tray_wakeup'):
            h._tray_wakeup.set()
        if hasattr(h, '_tray_worker_thread') and h._tray_worker_thread:
            h._tray_worker_thread.join(timeout=1.0)


def test_app_updates_download_throttles_progress_notifications(tmp_path, monkeypatch):
    from src.app_updates import UpdateManager, UpdateState

    mgr = UpdateManager()
    payload = b'x' * (131072 * 25)  # 25 chunks
    digest = hashlib.sha256(payload).hexdigest()
    mgr.release_info = {
        'version': '0.2.0-beta.99',
        'installer_name': 'setup.exe',
        'installer_url': 'https://example.com/setup.exe',
        'installer_size': len(payload),
        'checksums_url': 'https://example.com/SHA256SUMS.txt',
    }
    monkeypatch.setattr('tempfile.gettempdir', lambda: str(tmp_path))

    class FakeResp:
        def __init__(self, data):
            self.data = data
            self.headers = {'Content-Length': str(len(data))}
            self.pos = 0

        def read(self, size=-1):
            if self.pos >= len(self.data):
                return b''
            chunk = self.data[self.pos:self.pos + size] if size > 0 else self.data[self.pos:]
            self.pos += len(chunk)
            return chunk

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda req, timeout=30: FakeResp(f'{digest}  setup.exe\n'.encode())
        if 'SHA256SUMS' in (req.full_url if hasattr(req, 'full_url') else str(req))
        else FakeResp(payload),
    )

    events = []
    mgr.subscribe(lambda state, data: events.append((state, data['progress'])))
    mgr.start_download()
    if mgr._download_thread:
        mgr._download_thread.join(timeout=5)

    assert mgr.state == UpdateState.READY
    # Must deliver DOWNLOADING start and final READY without firing 25 per-chunk events immediately.
    assert events[0][0] == UpdateState.DOWNLOADING
    assert events[-1] == (UpdateState.READY, 1.0)
    assert len(events) < 10


def test_update_events_use_call_in_ui_not_after():
    from src.ui.control_center import ControlCenter
    from src.ui.pages.maintenance import MaintenancePage
    from src.ui.pages.schedules import SchedulesPage

    calls = []
    cc = SimpleNamespace(
        stop_event=threading.Event(),
        after=Mock(side_effect=AssertionError('Must not call .after() from background thread')),
        call_in_ui=lambda fn: calls.append(('cc', fn)),
        _handle_update_state_change=Mock(),
        _sync_station_update_ui=Mock(),
        worker=Mock(side_effect=AssertionError('Must not call .worker() directly from poll thread')),
    )

    ControlCenter._on_app_update_event(cc, 'AVAILABLE', {'release': {}})
    MaintenancePage._on_station_update_event(cc, 'READY', {'release': {}})
    SchedulesPage._execute_schedule_action(cc, 'unload_model', 'none')

    assert [tag for tag, _ in calls] == ['cc', 'cc', 'cc']
    calls[0][1]()
    calls[1][1]()
    cc._handle_update_state_change.assert_called_once()
    cc._sync_station_update_ui.assert_called_once()


def test_running_executables_filters_by_target_names(monkeypatch):
    import psutil
    from src.controller import StationController

    assert StationController.running_executables(target_names=set()) == {}

    class FakeProc:
        def __init__(self, pid, name, exe_path):
            self.info = {'pid': pid, 'name': name}
            self._exe = exe_path
            self.exe_called = False

        def exe(self):
            self.exe_called = True
            return self._exe

    p_other = FakeProc(10, 'svchost.exe', r'C:\Windows\System32\svchost.exe')
    p_qwen = FakeProc(20, 'Qwen.exe', r'C:\Apps\Qwen\Qwen.exe')
    monkeypatch.setattr(psutil, 'process_iter', lambda attrs=None: [p_other, p_qwen])

    found = StationController.running_executables(target_names={'qwen.exe'})
    assert not p_other.exe_called
    assert p_qwen.exe_called
    assert len(found) == 1 and list(found.values()) == [20]


def test_shared_services_profiles_cache_and_nonblocking_probe(tmp_path, monkeypatch):
    from src.shared_services import SharedServices

    svc_file = tmp_path / 'services.yaml'
    svc_file.write_text(
        '- id: comfy\n  name: ComfyUI\n  type: remote\n  kind: comfyui\n'
        '  url: http://127.0.0.1:8188\n  health_url: http://127.0.0.1:8188/system_stats\n',
        encoding='utf-8',
    )
    ss = SharedServices(path=svc_file)
    read_count = 0
    import src.shared_services as ss_mod
    orig_read = ss_mod.read_document

    def counting_read(*a, **kw):
        nonlocal read_count
        read_count += 1
        return orig_read(*a, **kw)

    monkeypatch.setattr(ss_mod, 'read_document', counting_read)
    assert 'comfy' in ss.profiles()
    assert 'comfy' in ss.profiles()
    assert read_count == 1

    # Touching the file with different size invalidates the cache.
    svc_file.write_text(
        '- id: comfy\n  name: ComfyUI 2\n  type: remote\n  kind: comfyui\n'
        '  url: http://127.0.0.1:8188\n  health_url: http://127.0.0.1:8188/system_stats\n',
        encoding='utf-8',
    )
    assert ss.profiles()['comfy']['name'] == 'ComfyUI 2'
    assert read_count == 2

    # Verify _probe() runs without holding ss._lock.
    lock_free_during_probe = []
    def fake_probe(profile):
        acquired = ss._lock.acquire(blocking=False)
        lock_free_during_probe.append(acquired)
        if acquired:
            ss._lock.release()
        return {'health': 'READY', 'checked_at': 1.0, 'message': 'ok'}

    monkeypatch.setattr(ss, '_probe', fake_probe)
    st = ss.status('comfy', force=True)
    assert lock_free_during_probe == [True]
    assert st['health'] == 'READY'


def test_tray_renderer_font_cache():
    from src.tray_renderer import _load_font

    _load_font.cache_clear()
    f1 = _load_font(24)
    f2 = _load_font(24)
    assert f1 is f2
    assert _load_font.cache_info().hits >= 1
