"""Tests for display layout profiles, cross-GPU monitor matching, and authoritative mode overlay."""
import threading
from types import SimpleNamespace
from unittest.mock import patch

from src.display_profiles import DisplayProfileManager, format_monitor_short, match_saved_to_live
from src.hardware import HardwareEngine
from src.ui.tray_controls import TrayControls


def test_format_monitor_short_includes_rotation():
    assert format_monitor_short({
        'friendly_name': 'U3277WB',
        'logical_width': 3840,
        'logical_height': 2160,
        'rotation': 0,
    }) == 'U3277WB 3840×2160'
    assert format_monitor_short({
        'friendly_name': 'P185FPC',
        'logical_width': 1080,
        'logical_height': 1920,
        'rotation': 270,
    }) == 'P185FPC 1080×1920 ↻270°'


def test_match_saved_to_live_survives_cable_swap_and_identical_models():
    saved = [
        {
            'friendly_name': 'U3277WB',
            'edid_key': 'e305:3277',
            'device_path_id': 'aoc3277#intel-port',
            'pos_x': 0,
            'pos_y': 0,
            'rotation': 0,
        },
        {
            'friendly_name': 'P185FPC',
            'edid_key': '0706:0185',
            'device_path_id': 'apg0185#intel-port-1',
            'pos_x': -1080,
            'pos_y': 98,
            'rotation': 270,
        },
        {
            'friendly_name': 'P185FPC',
            'edid_key': '0706:1660',
            'device_path_id': 'apg1660#intel-port-2',
            'pos_x': 3840,
            'pos_y': 107,
            'rotation': 270,
        },
    ]
    # Simulate moving cables to NVIDIA (new device_path_id!) and shuffled order.
    live = [
        {'friendly_name': 'P185FPC', 'edid_key': '0706:1660', 'device_path_id': 'apg1660#nv-port-2'},
        {'friendly_name': 'U3277WB', 'edid_key': 'e305:3277', 'device_path_id': 'aoc3277#nv-port'},
        {'friendly_name': 'P185FPC', 'edid_key': '0706:0185', 'device_path_id': 'apg0185#nv-port-1'},
    ]
    pairs = match_saved_to_live(saved, live)
    assert len(pairs) == 3
    by_edid = {s['edid_key']: (s['pos_x'], l['device_path_id']) for s, l in pairs}
    assert by_edid['e305:3277'] == (0, 'aoc3277#nv-port')
    assert by_edid['0706:0185'] == (-1080, 'apg0185#nv-port-1')
    assert by_edid['0706:1660'] == (3840, 'apg1660#nv-port-2')


def test_display_profile_manager_persistence(tmp_path):
    mgr = DisplayProfileManager(path=tmp_path / 'display_profiles.yaml')
    sample_layout = [
        {
            'friendly_name': 'U3277WB',
            'edid_key': 'e305:3277',
            'device_path_id': 'aoc3277#1',
            'gdi_name': 'DISPLAY5',
            'adapter_luid': '00000000:00014fec',
            'gpu_name': 'Intel UHD 770',
            'native_width': 3840,
            'native_height': 2160,
            'logical_width': 3840,
            'logical_height': 2160,
            'pos_x': 0,
            'pos_y': 0,
            'rotation': 0,
            'refresh_hz': 60.0,
            'primary': True,
        }
    ]
    saved = mgr.save_profile('Все 3 экрана', layout=sample_layout)
    assert saved['name'] == 'Все 3 экрана'
    assert len(mgr.list_profiles()) == 1
    updated = mgr.save_profile('Все 3 экрана (обн.)', layout=sample_layout, profile_id=saved['id'])
    assert updated['id'] == saved['id']
    assert mgr.get_profile(saved['id'])['name'] == 'Все 3 экрана (обн.)'
    assert mgr.delete_profile(saved['id']) is True
    assert mgr.list_profiles() == []


def test_hardware_engine_overlays_authoritative_modes_over_stale_nvml():
    eng = HardwareEngine.__new__(HardwareEngine)
    eng._lock = threading.RLock()
    eng._cache = []
    eng._cache_at = 0
    eng.last_error = None
    eng.is_available = True
    eng.nvml = None

    stale_nvml = [{
        'index': 0,
        'uuid': 'GPU-00000000-0000-0000-0000-000000000001',
        'pci_bus_id': '00000000:01:00.0',
        'name': 'NVIDIA RTX A5000',
        'vendor': 'NVIDIA',
        'driver_mode': 'WDDM',
        'pending_driver_mode': 'WDDM',
        'is_tcc': False,
        'tcc_supported': None,
        'display_active': False,
    }]
    auth_map = {'GPU-00000000-0000-0000-0000-000000000001': ('TCC', 'TCC', False)}

    with (
        patch.object(eng, '_query_via_nvml', return_value=stale_nvml),
        patch.object(eng, '_query_authoritative_modes', return_value=auth_map) as auth_mock,
    ):
        rows = eng.query_all_gpus(force=True)
    assert auth_mock.call_count == 1
    assert rows[0]['driver_mode'] == 'TCC'
    assert rows[0]['pending_driver_mode'] == 'TCC'
    assert rows[0]['is_tcc'] is True
    assert rows[0]['tcc_supported'] is True


def test_tray_menu_includes_displays_and_preserves_unload_last():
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

        def _enqueue_tray(self, name, value):
            pass

    tray = DummyTray()
    menu = tray._tray_menu()
    titles = [getattr(item, 'text', None) for item in menu.items]
    assert 'Экраны' in titles
    model_item = next(i for i in menu.items if getattr(i, 'text', None) == 'Модель')
    assert model_item.submenu.items[-1].text == 'Выгрузить модель'
