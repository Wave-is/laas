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
    assert 'Мониторы' in titles
    monitors_item = next(i for i in menu.items if getattr(i, 'text', None) == 'Мониторы')
    sub_titles = [getattr(item, 'text', None) for item in monitors_item.submenu.items]
    assert 'Отключить вторичные мониторы' in sub_titles
    assert 'Включить все мониторы' in sub_titles
    assert 'Настроить мониторы…' in sub_titles
    model_item = next(i for i in menu.items if getattr(i, 'text', None) == 'Модель')
    assert model_item.submenu.items[-1].text == 'Выгрузить модель'


def _make_fake_ccd(specs):
    """Build synthetic CCD arrays (u32, np, paths, nm, modes) matching specs."""
    import ctypes as C
    from ctypes import wintypes as W
    from unittest.mock import MagicMock
    from src.display_profiles import (
        DisplayConfigModeInfo,
        DisplayConfigPathInfo,
        DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE,
        DISPLAYCONFIG_PATH_ACTIVE,
        SourceMode,
    )

    n = len(specs)
    paths = (DisplayConfigPathInfo * n)()
    modes = (DisplayConfigModeInfo * n)()
    for i, sp in enumerate(specs):
        paths[i].sourceInfo.id = i
        paths[i].sourceInfo.modeInfoIdx = i
        paths[i].targetInfo.id = 100 + i
        paths[i].targetInfo.rotation = sp.get('rot_code', 1)
        paths[i].flags = DISPLAYCONFIG_PATH_ACTIVE
        modes[i].infoType = DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE
        modes[i].id = i
        sm = SourceMode(width=sp['w'], height=sp['h'], pixelFormat=4, posX=sp['x'], posY=sp['y'])
        C.memmove(modes[i].payload, C.byref(sm), C.sizeof(sm))

    u32 = MagicMock()
    u32.calls = []

    def fake_set(num_paths, path_arr, num_modes, mode_arr, flags):
        snapshot_modes = []
        if mode_arr is not None:
            for j in range(num_modes):
                sm = SourceMode()
                C.memmove(C.byref(sm), mode_arr[j].payload, C.sizeof(sm))
                snapshot_modes.append((sm.posX, sm.posY, sm.width, sm.height))
        u32.calls.append((num_paths, flags, snapshot_modes, path_arr is None))
        return 0

    u32.SetDisplayConfig.side_effect = fake_set
    return u32, W.UINT(n), paths, W.UINT(n), modes


def _fake_read_entry(u32, path, modes, mode_count, adapter_names=None):
    import ctypes as C
    from src.display_profiles import SourceMode
    idx = path.sourceInfo.modeInfoIdx
    sm = SourceMode()
    C.memmove(C.byref(sm), modes[idx].payload, C.sizeof(sm))
    return {
        'friendly_name': f'MON{idx}',
        'edid_key': f'0001:000{idx}',
        'device_path_id': f'mon#{idx}',
        'gdi_name': f'DISPLAY{idx + 1}',
        'adapter_luid': '00000000:00014fec',
        'gpu_name': 'GPU',
        'native_width': int(sm.width),
        'native_height': int(sm.height),
        'logical_width': int(sm.width),
        'logical_height': int(sm.height),
        'pos_x': int(sm.posX),
        'pos_y': int(sm.posY),
        'rotation': 0,
        'refresh_hz': 60.0,
        'primary': (int(sm.posX) == 0 and int(sm.posY) == 0),
    }


def test_set_primary_monitor_shifts_coordinates_to_zero(tmp_path):
    mgr = DisplayProfileManager(path=tmp_path / 'profiles.yaml')
    fake_ccd = _make_fake_ccd([
        {'x': 0, 'y': 0, 'w': 3840, 'h': 2160},
        {'x': 3840, 'y': 100, 'w': 1920, 'h': 1080},
    ])
    with (
        patch('src.display_profiles.os.name', 'nt'),
        patch('src.display_profiles._query_raw_ccd', return_value=fake_ccd),
        patch('src.display_profiles._read_path_entry', side_effect=_fake_read_entry),
    ):
        res = mgr.set_primary_monitor('mon#1')
    assert res['Success'] is True
    assert res['Changed'] is True
    # Validate + apply calls
    assert len(fake_ccd[0].calls) == 2
    final_modes = fake_ccd[0].calls[-1][2]
    assert final_modes[0][:2] == (-3840, -100)
    assert final_modes[1][:2] == (0, 0)


def test_disable_secondary_monitors_passes_only_primary_and_saves_snapshot(tmp_path):
    mgr = DisplayProfileManager(path=tmp_path / 'profiles.yaml')
    fake_ccd = _make_fake_ccd([
        {'x': 0, 'y': 0, 'w': 3840, 'h': 2160},
        {'x': -1080, 'y': 98, 'w': 1080, 'h': 1920},
        {'x': 3840, 'y': 107, 'w': 1080, 'h': 1920},
    ])
    with (
        patch('src.display_profiles.os.name', 'nt'),
        patch('src.display_profiles._query_raw_ccd', return_value=fake_ccd),
        patch('src.display_profiles._read_path_entry', side_effect=_fake_read_entry),
    ):
        res = mgr.disable_secondary_monitors()
    assert res['Success'] is True
    assert res['Changed'] is True
    assert res['DisabledCount'] == 2
    assert mgr.last_multi_path.is_file()
    # SetDisplayConfig called with num_paths == 1 (primary only)
    assert fake_ccd[0].calls[-1][0] == 1
    assert fake_ccd[0].calls[-1][2][0][:2] == (0, 0)


def test_restore_all_monitors_extends_and_restores_snapshot(tmp_path):
    from src.display_profiles import SDC_TOPOLOGY_EXTEND
    mgr = DisplayProfileManager(path=tmp_path / 'profiles.yaml')
    fake_ccd_3 = _make_fake_ccd([
        {'x': 0, 'y': 0, 'w': 3840, 'h': 2160},
        {'x': -1080, 'y': 98, 'w': 1080, 'h': 1920},
        {'x': 3840, 'y': 107, 'w': 1080, 'h': 1920},
    ])
    with (
        patch('src.display_profiles.os.name', 'nt'),
        patch('src.display_profiles._query_raw_ccd', return_value=fake_ccd_3),
        patch('src.display_profiles._read_path_entry', side_effect=_fake_read_entry),
    ):
        mgr.disable_secondary_monitors()

    fake_ccd_after = _make_fake_ccd([
        {'x': 0, 'y': 0, 'w': 3840, 'h': 2160},
        {'x': 3840, 'y': 0, 'w': 1080, 'h': 1920},
        {'x': 4920, 'y': 0, 'w': 1080, 'h': 1920},
    ])
    with (
        patch('src.display_profiles.os.name', 'nt'),
        patch('src.display_profiles.C.windll.user32', fake_ccd_after[0]),
        patch('src.display_profiles._query_raw_ccd', return_value=fake_ccd_after),
        patch('src.display_profiles._read_path_entry', side_effect=_fake_read_entry),
        patch('src.display_profiles.time.sleep'),
    ):
        res = mgr.restore_all_monitors()
    assert res['Success'] is True
    assert res['Restored'] == 3
    # First call must extend topology
    assert (fake_ccd_after[0].calls[0][1] & SDC_TOPOLOGY_EXTEND) != 0
    # Final apply restores exact saved coordinates
    assert fake_ccd_after[0].calls[-1][2][1][:2] == (-1080, 98)
    assert fake_ccd_after[0].calls[-1][2][2][:2] == (3840, 107)

