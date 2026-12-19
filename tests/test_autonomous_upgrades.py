"""Comprehensive offline tests for v0.2.0-beta.39 autonomous upgrades across Phases 1-5."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src import app_updates, display_power, engine_updates, model_backend, model_server
from src.agents import load_adapters
from src.cluster_discovery import ClusterDiscovery, DISCOVERY_PORT
from src.cluster_manager import ClusterManager, send_wake_on_lan
from src.compatibility import recommend_model_params
from src.config import config
from src.hardware_topology import GpuDeviceInfo, HardwareTopology
from src.hotkeys import GlobalHotkeyManager
from src.profiles_schema import ModelProfile
from src.telemetry_server import TelemetryHandler, telemetry_server
from src.ui.tray_controls import TrayControls
from src.watchdog import ModelServerWatchdog, SEPPIA_KEY


def test_watchdog_handles_seppia_starting_state_without_restart():
    restarts = []
    wd = ModelServerWatchdog(
        record_exists=lambda: True,
        process_alive=lambda: True,
        load_model=lambda m: restarts.append(('load', m)) or {'Success': True},
        start_server=lambda: restarts.append(('start',)) or {'Success': True},
        active_model=lambda: 'qwen-seppia',
    )
    assert wd.poll({'online': False, 'starting': True, 'owned': True, 'engine': 'seppia'}) == 'starting'
    assert wd.expected is True
    assert wd.poll({'online': True, 'starting': False, 'owned': True, 'engine': 'seppia'}) == 'ok'
    assert restarts == []


def test_cluster_discovery_uses_config_port_and_inprocess_gpus():
    old_port = config.get('telemetry_port', 9273)
    try:
        config.set('telemetry_port', 9311)
        disc = ClusterDiscovery()
        fake_gpus = [{
            'index': 0,
            'name': 'NVIDIA RTX A5000',
            'vram_total_mib': 24576,
            'vendor': 'NVIDIA',
        }]
        with patch('src.hardware.hardware.query_all_gpus', return_value=fake_gpus):
            payload = disc._build_local_payload()
        assert disc.port == DISCOVERY_PORT
        assert payload['telemetry_url'].endswith(':9311/metrics')
        assert len(payload['gpus']) == 1
        assert payload['gpus'][0]['vram_gb'] == 24.0
    finally:
        config.set('telemetry_port', old_port)


def test_cluster_manager_poll_llama_server_does_not_name_error():
    cm = ClusterManager()
    node = {'id': 'srv1', 'name': 'Worker 1', 'url': 'http://127.0.0.1:8080', 'type': 'llama_server'}
    with patch('urllib.request.urlopen', side_effect=OSError('connection refused')):
        out = cm._poll_llama_server(node, node['url'], 0.0)
    assert out['status'] == 'offline'


def test_send_wake_on_lan_builds_magic_packet():
    sent = []

    class FakeSock:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def setsockopt(self, *args):
            pass

        def sendto(self, data, addr):
            sent.append((data, addr))

    with patch('socket.socket', return_value=FakeSock()):
        assert send_wake_on_lan('AA:BB:CC:DD:EE:FF', broadcast_ip='192.168.1.255', port=9) is True
    assert len(sent) == 1
    packet, addr = sent[0]
    assert addr == ('192.168.1.255', 9)
    assert len(packet) == 102
    assert packet[:6] == b'\xff' * 6
    assert packet[6:] == bytes.fromhex('AABBCCDDEEFF') * 16

    with pytest.raises(ValueError):
        send_wake_on_lan('invalid-mac')


def test_display_power_keep_awake():
    calls = []
    assert display_power.set_keep_awake(True, set_exec_state=lambda f: calls.append(f) or 1) is True
    assert display_power.set_keep_awake(False, set_exec_state=lambda f: calls.append(f) or 1) is True
    assert calls == [
        display_power.ES_CONTINUOUS | display_power.ES_SYSTEM_REQUIRED,
        display_power.ES_CONTINUOUS,
    ]


def test_global_hotkey_manager_dispatch():
    hits = []
    mgr = GlobalHotkeyManager({
        'display_off': lambda: hits.append('display_off'),
        'unload_model': lambda: hits.append('unload_model'),
    })
    assert mgr.dispatch('display_off') is True
    assert mgr.dispatch('unload_model') is True
    assert mgr.dispatch('unknown') is False
    assert hits == ['display_off', 'unload_model']


def test_app_updates_select_download_asset():
    release = {
        'version': '0.2.0-beta.39',
        'installer_name': 'LocalAgentAIStation-0.2.0-beta.39-Setup-x64.exe',
        'installer_url': 'https://example.com/setup.exe',
        'installer_size': 2_000_000_000,
        'update_installer_name': 'LocalAgentAIStation-0.2.0-beta.39-Update-x64.exe',
        'update_installer_url': 'https://example.com/update.exe',
        'update_installer_size': 80_000_000,
    }
    mgr = app_updates.update_manager
    with patch.object(mgr, '_has_local_engines', return_value=True):
        url, name, size = mgr.select_download_asset(release)
        assert name.endswith('-Update-x64.exe')
        assert url == 'https://example.com/update.exe'
        assert size == 80_000_000
    with patch.object(mgr, '_has_local_engines', return_value=False):
        url, name, size = mgr.select_download_asset(release)
        assert name.endswith('-Setup-x64.exe')
        assert url == 'https://example.com/setup.exe'
        assert size == 2_000_000_000


def test_engine_updates_seppia_version_and_pick():
    parsed = engine_updates.parse_seppia_version('{"tag": "v0.8.0"}')
    assert parsed == {'tag': 'v0.8.0', 'label': 'v0.8.0'}
    rows = [{
        'tag_name': 'v0.8.0',
        'draft': False,
        'html_url': 'https://github.com/sfumato-ai/seppia/releases/tag/v0.8.0',
        'assets': [
            {'name': 'seppia-windows-x86_64-cu128.zip', 'browser_download_url': 'https://example.com/cu128.zip', 'size': 456},
            {'name': 'seppia-windows-x86_64-cu134.zip', 'browser_download_url': 'https://example.com/cu134.zip', 'size': 123},
        ],
    }]
    picked_13 = engine_updates.pick_seppia(rows, major=13)
    assert picked_13['component'] == engine_updates.SEPPIA
    assert picked_13['label'] == 'v0.8.0'
    assert picked_13['asset']['name'] == 'seppia-windows-x86_64-cu134.zip'
    picked_12 = engine_updates.pick_seppia(rows, major=12)
    assert picked_12['asset']['name'] == 'seppia-windows-x86_64-cu128.zip'


def test_telemetry_server_remote_control_auth(monkeypatch):
    import http.client
    import threading

    monkeypatch.setitem(config._data, 'remote_control_enabled', True)
    monkeypatch.setitem(config._data, 'remote_control_token_ref', 'test_ctl_tok')
    monkeypatch.setattr('src.secrets_store.secret_store.get', lambda ref: 'secret-token-123' if ref == 'test_ctl_tok' else None)

    class _Srv:
        server_address = ('127.0.0.1', 0)

    from http.server import HTTPServer
    srv = HTTPServer(('127.0.0.1', 0), TelemetryHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        conn.request('GET', '/api/control/status')
        resp = conn.getresponse()
        resp.read()
        assert resp.status == 401

        conn.request('POST', '/api/control/model/unload', body=b'{}',
                     headers={'Authorization': 'Bearer wrong-token'})
        resp = conn.getresponse()
        resp.read()
        assert resp.status == 401

        with patch('src.gpu_modes.gpu_mode_manager.apply_model_profile_only', return_value={'Success': True, 'Message': 'ok'}):
            conn.request('POST', '/api/control/model/unload', body=b'{}',
                         headers={'Authorization': 'Bearer secret-token-123'})
            resp = conn.getresponse()
            data = json.loads(resp.read().decode('utf-8'))
            assert resp.status == 200
            assert data['Success'] is True
    finally:
        srv.shutdown()
        srv.server_close()


def test_model_server_and_backend_api_key(tmp_path, monkeypatch):
    monkeypatch.setitem(config._data, 'llama_swap_api_key', 'test-lan-secret')
    assert model_server.api_key() == 'test-lan-secret'
    assert model_server.effective_api_key() == 'test-lan-secret'

    exe = tmp_path / 'llama-server.exe'
    weights = tmp_path / 'model.gguf'
    exe.write_bytes(b'MZ')
    weights.write_bytes(b'GGUF')

    m = ModelProfile(id='m1', name='Test', weights_path=str(weights), backend='cuda', gpu_layers=99, context=8192)
    dev = GpuDeviceInfo(index=0, uuid='GPU-1', name='RTX A5000', vendor='NVIDIA', vram_total_mib=24576, vram_free_mib=24000)
    entry = model_backend.build_model_entry(m, [dev], str(exe))
    assert '--api-key' in entry['cmd']
    assert 'test-lan-secret' in entry['cmd']


def test_modern_agent_adapters_present_and_configure(monkeypatch):
    monkeypatch.setitem(config._data, 'llama_swap_api_key', 'laas-key-99')
    adapters = load_adapters()
    assert {'claude-code', 'codex', 'opencode'}.issubset(adapters.keys())

    m = ModelProfile(id='qwen-test', name='Qwen Test', weights_path='',
                     endpoint='http://127.0.0.1:9292/v1', context=32768)

    cc_res = adapters['claude-code'].configure_model_binding(m)
    assert cc_res.ok
    assert cc_res.data.after['env']['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:9292'
    assert cc_res.data.after['env']['ANTHROPIC_AUTH_TOKEN'] == 'laas-key-99'
    assert cc_res.data.after['model'] == 'qwen-test'

    oc_res = adapters['opencode'].configure_model_binding(m)
    assert oc_res.ok
    assert oc_res.data.after['model'] == 'laas/qwen-test'
    assert oc_res.data.after['provider']['laas']['options']['apiKey'] == 'laas-key-99'


def test_recommend_model_params_llama_and_seppia():
    top = HardwareTopology(devices=[
        GpuDeviceInfo(index=0, uuid='GPU-1', name='RTX A5000', vendor='NVIDIA', vram_total_mib=24576, vram_free_mib=24000)
    ])
    fake_info = SimpleNamespace(
        context_length=65536,
        block_count=48,
        kv_elements_per_token=lambda: 65536,
    )
    weights_bytes = 15 * 1024 * 1024 * 1024
    rec = recommend_model_params('', top, engine='llama_cpp', info=fake_info, weights_bytes=weights_bytes)
    assert rec['engine'] == 'llama_cpp'
    assert rec['context'] >= 4096
    assert rec['kv_type'] in ('f16', 'q8_0', 'q4_0')

    rec_sep = recommend_model_params('', top, engine='seppia', info=fake_info, weights_bytes=weights_bytes)
    assert rec_sep['engine'] == 'seppia'
    assert rec_sep['seppia_ctx_auto'] is True
    assert rec_sep['seppia_kv_quant'] == 'seal2'


def test_tray_menu_preserves_unload_at_end_and_adds_new_menus():
    class DummyTray(TrayControls):
        def __init__(self):
            self.busy = False
            self.busy_label = ''
            self.ready_model_ids = set()
            self.ready_model_names = []
            self.topology = None
            self.backend_online = False
            self.backend_info = {}
            self.controller = SimpleNamespace(adapters={}, frontends={})
            self.events = []

        def _enqueue_tray(self, name, value):
            self.events.append((name, value))

    tray = DummyTray()
    menu = tray._tray_menu()
    titles = [getattr(item, 'text', None) for item in menu.items]
    assert 'Сценарии' in titles
    assert 'Не давать ПК уснуть' in titles
    model_item = next(i for i in menu.items if getattr(i, 'text', None) == 'Модель')
    assert model_item.submenu.items[-1].text == 'Выгрузить модель'
    sub_titles = [getattr(i, 'text', None) for i in model_item.submenu.items]
    assert 'Движок' in sub_titles
