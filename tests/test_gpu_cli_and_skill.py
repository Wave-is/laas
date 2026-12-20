"""Tests for agent-accessible per-GPU TCC/WDDM switching, CLI flags, and skill distribution."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.gpu_modes import ProfileExecutionManager
from src.hardware_topology import GpuDeviceInfo, HardwareTopology
from src.skill_distributor import KnowledgeDistributor


def _make_topology(modes=('WDDM', 'WDDM'), displays=(True, False), tcc_supported=(True, True)):
    devices = [
        GpuDeviceInfo(
            index=0,
            uuid='GPU-00000000-0000-0000-0000-000000000001',
            name='NVIDIA RTX A5000',
            vendor='NVIDIA',
            vram_total_mib=24576,
            vram_free_mib=23000,
            driver_mode=modes[0],
            pending_driver_mode=modes[0],
            display_active=displays[0],
            tcc_supported=tcc_supported[0],
        ),
        GpuDeviceInfo(
            index=1,
            uuid='GPU-00000000-0000-0000-0000-000000000002',
            name='NVIDIA RTX A5000',
            vendor='NVIDIA',
            vram_total_mib=24576,
            vram_free_mib=24000,
            driver_mode=modes[1],
            pending_driver_mode=modes[1],
            display_active=displays[1],
            tcc_supported=tcc_supported[1],
        ),
    ]
    return HardwareTopology(devices=devices)


def test_gpu_status_reports_devices_and_helper(monkeypatch):
    mgr = ProfileExecutionManager()
    top = _make_topology(modes=('WDDM', 'TCC'))
    monkeypatch.setattr(mgr, 'get_current_topology', lambda: top)
    monkeypatch.setattr('src.gpu_modes.topology_engine.discover_live', lambda force=False, authoritative=False: top)
    monkeypatch.setattr('src.gpu_modes.gpu_service_client.is_service_installed', lambda: True)
    monkeypatch.setattr('src.gpu_modes.gpu_service_client.is_service_running', lambda: True)

    status = mgr.gpu_status()
    assert status['Success'] is True
    assert status['HardwareMode'] == 'HYBRID'
    assert status['HelperServiceInstalled'] is True
    assert status['HelperServiceRunning'] is True
    assert len(status['Devices']) == 2
    assert status['Devices'][0]['driver_mode'] == 'WDDM'
    assert status['Devices'][1]['driver_mode'] == 'TCC'


def test_set_gpu_mode_single_card_tcc_and_back_to_wddm(monkeypatch):
    mgr = ProfileExecutionManager()
    state = {'modes': ['WDDM', 'WDDM']}

    def current_top():
        return _make_topology(modes=tuple(state['modes']))

    monkeypatch.setattr(mgr, 'get_current_topology', current_top)
    monkeypatch.setattr('src.gpu_modes.topology_engine.discover_live', lambda force=False, authoritative=False: current_top())
    monkeypatch.setattr('src.gpu_modes.hardware.reinit', lambda: None)
    monkeypatch.setattr('src.gpu_modes.pm.is_llama_swap_running', lambda: False)
    monkeypatch.setattr('src.gpu_modes.pm.is_seppia_running', lambda *_: False)
    monkeypatch.setattr('src.gpu_modes.supervisor.status', lambda *_: {'running': False, 'owned': False})
    monkeypatch.setattr('src.gpu_modes.gpu_service_client.is_service_running', lambda: True)

    applied_plans = []

    def fake_apply(plan, timeout_ms=60000):
        applied_plans.append(plan)
        for entry in plan:
            idx = 0 if entry['gpu_stable_id'].endswith('1') else 1
            state['modes'][idx] = entry['target_mode']
        return {'Success': True}

    monkeypatch.setattr('src.gpu_modes.gpu_service_client.apply_driver_mode_plan', fake_apply)

    # Switch GPU 1 to TCC
    res_tcc = mgr.set_gpu_mode('TCC', gpu_selector='1')
    assert res_tcc['Success'] is True
    assert res_tcc['Changed'] is True
    assert applied_plans[-1] == [{'gpu_stable_id': 'GPU-00000000-0000-0000-0000-000000000002', 'target_mode': 'TCC'}]
    assert state['modes'] == ['WDDM', 'TCC']

    # Idempotent no-op when already in TCC
    res_noop = mgr.set_gpu_mode('TCC', gpu_selector='1')
    assert res_noop['Success'] is True
    assert res_noop['Changed'] is False

    # Switch GPU 1 back to WDDM by UUID
    res_wddm = mgr.set_gpu_mode('WDDM', gpu_selector='GPU-00000000-0000-0000-0000-000000000002')
    assert res_wddm['Success'] is True
    assert res_wddm['Changed'] is True
    assert applied_plans[-1] == [{'gpu_stable_id': 'GPU-00000000-0000-0000-0000-000000000002', 'target_mode': 'WDDM'}]
    assert state['modes'] == ['WDDM', 'WDDM']


def test_set_gpu_mode_blocks_tcc_on_display_active_and_requires_selector_on_multi_gpu(monkeypatch):
    mgr = ProfileExecutionManager()
    top = _make_topology(modes=('WDDM', 'WDDM'), displays=(True, False))
    monkeypatch.setattr(mgr, 'get_current_topology', lambda: top)
    monkeypatch.setattr('src.gpu_modes.topology_engine.discover_live', lambda force=False, authoritative=False: top)

    # GPU 0 has active display -> cannot switch to TCC
    res_disp = mgr.set_gpu_mode('TCC', gpu_selector='0')
    assert res_disp['Success'] is False
    assert 'TCC' in res_disp['Message']

    # Multi-GPU without --gpu selector -> clear error
    res_multi = mgr.set_gpu_mode('TCC')
    assert res_multi['Success'] is False
    assert '--gpu' in res_multi['Message']


def test_cli_gpu_status_and_gpu_mode_output_json(tmp_path, monkeypatch):
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    source = Path(__file__).resolve().parents[1] / 'main.pyw'
    loader = SourceFileLoader('station_main', str(source))
    station_main = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(station_main)

    monkeypatch.setattr(
        'src.gpu_modes.gpu_mode_manager.gpu_status',
        lambda: {'Success': True, 'Devices': [{'index': 1, 'driver_mode': 'WDDM'}]},
    )
    out_status = tmp_path / 'status.json'
    monkeypatch.setattr(sys, 'argv', ['main.pyw', '--gpu-status', '--output', str(out_status)])
    assert station_main.main() == 0
    assert json.loads(out_status.read_text(encoding='utf-8'))['Devices'][0]['driver_mode'] == 'WDDM'

    calls = []
    monkeypatch.setattr(
        'src.gpu_modes.gpu_mode_manager.set_gpu_mode',
        lambda mode, gpu_selector=None, check_agents=False: calls.append((mode, gpu_selector, check_agents)) or {'Success': True, 'Changed': True},
    )
    out_switch = tmp_path / 'switch.json'
    monkeypatch.setattr(sys, 'argv', ['main.pyw', '--gpu-mode', 'TCC', '--gpu', '1', '--output', str(out_switch)])
    assert station_main.main() == 0
    assert calls == [('TCC', '1', False)]
    assert json.loads(out_switch.read_text(encoding='utf-8'))['Success'] is True


def test_deploy_gpu_mode_skill_writes_files(tmp_path, monkeypatch):
    fake_home = tmp_path / 'home'
    (fake_home / '.qwen').mkdir(parents=True)
    monkeypatch.setenv('QWEN_HOME', str(fake_home / '.qwen'))

    dist = KnowledgeDistributor()
    res = dist.deploy_gpu_mode_skill()
    assert res['success'] is True
    skill_dir = fake_home / '.qwen' / 'skills' / 'laas-gpu-mode'
    assert (skill_dir / 'SKILL.md').is_file()
    assert (skill_dir / 'config.json').is_file()
    assert (skill_dir / 'scripts' / 'gpu_mode.py').is_file()


def test_skill_targets_follow_runtime_home_settings(tmp_path, monkeypatch):
    from src.paths import data_dir
    from src.storage import atomic_write

    locations = {
        'Qwen Code Desktop / CLI': tmp_path / 'qwen',
        'Hermes': tmp_path / 'hermes',
        'OpenClaw': tmp_path / 'claw',
        'Pi Coding Agent': tmp_path / 'pi',
    }
    for path in locations.values():
        path.mkdir()
    monkeypatch.setenv('QWEN_HOME', str(tmp_path / 'unused'))
    monkeypatch.setenv('HERMES_HOME', str(locations['Hermes']))
    monkeypatch.setenv('OPENCLAW_STATE_DIR', str(locations['OpenClaw']))
    monkeypatch.setenv('PI_CODING_AGENT_DIR', str(locations['Pi Coding Agent']))
    monkeypatch.setenv('LOCAL_AGENT_STATION_HOME', str(tmp_path / 'station'))
    atomic_write(data_dir() / 'config/agent_runtimes.yaml', [
        {'id': 'qwen-code', 'home': str(locations['Qwen Code Desktop / CLI'])},
    ])
    found = KnowledgeDistributor().detect_agent_skills_dirs()
    assert found == {name: home / 'skills' for name, home in locations.items()}
    assert not any(path.exists() for path in found.values())
