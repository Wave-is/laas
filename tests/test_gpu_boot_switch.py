"""Tests for GPU live-switch process guard and boot-time pending driver-mode switching."""
from src import gpu_modes as gm_mod
from src.gpu_modes import ProfileExecutionManager, parse_nvidia_smi_processes
from src.hardware_topology import GpuDeviceInfo, HardwareTopology
from src.services.gpu_mode_client import GpuModeServiceClient


def test_parse_nvidia_smi_processes_compute_and_graphics():
    comp_csv = 'GPU-00000000-0000-0000-0000-000000000001, 1234, C:\\AI\\llama-server.exe, 4096\n'
    table_text = """
+-----------------------------------------------------------------------------------------+
| Processes:                                                                              |
|  GPU   GI   CI              PID   Type   Process name                        GPU Memory |
|=========================================================================================|
|    0   N/A  N/A     1234      C   C:\\AI\\llama-server.exe                     4096MiB |
|    1   N/A  N/A     5678    C+G   C:\\Program Files\\Chrome\\chrome.exe          215MiB |
+-----------------------------------------------------------------------------------------+
"""
    uuid_map = {
        0: 'GPU-00000000-0000-0000-0000-000000000001',
        1: 'GPU-00000000-0000-0000-0000-000000000002',
    }
    procs = parse_nvidia_smi_processes(comp_csv, table_text, uuid_by_index=uuid_map)
    assert len(procs) == 2
    by_pid = {p['pid']: p for p in procs}
    assert by_pid[1234]['type'] == 'C'
    assert by_pid[5678]['type'] == 'C+G'
    assert by_pid[5678]['gpu_uuid'] == 'GPU-00000000-0000-0000-0000-000000000002'

    filtered = parse_nvidia_smi_processes(
        comp_csv, table_text, uuid_by_index=uuid_map,
        target_uuids=['GPU-00000000-0000-0000-0000-000000000002'],
    )
    assert [p['pid'] for p in filtered] == [5678]


def test_live_switch_blocked_when_gpu_busy(monkeypatch):
    mgr = ProfileExecutionManager()
    uid = 'GPU-00000000-0000-0000-0000-000000000002'
    top = HardwareTopology(devices=[
        GpuDeviceInfo(index=1, name='RTX A5000', uuid=uid, vendor='NVIDIA',
                      driver_mode='WDDM', pending_driver_mode='WDDM',
                      display_active=False, tcc_supported=True),
    ])
    monkeypatch.setattr(gm_mod.gpu_service_client, 'is_service_running', lambda: True)
    monkeypatch.setattr(gm_mod.supervisor, 'status', lambda _k: {'running': False, 'owned': False})
    monkeypatch.setattr(gm_mod.pm, 'is_llama_swap_running', lambda: False)
    monkeypatch.setattr(gm_mod.pm, 'is_seppia_running', lambda *a, **k: False)
    monkeypatch.setattr(gm_mod.pm, 'is_strata_running', lambda *a, **k: False)
    monkeypatch.setattr(gm_mod, 'query_gpu_processes', lambda uuids: [
        {'gpu_uuid': uid, 'pid': 5678, 'name': 'chrome.exe', 'type': 'C+G', 'memory': '215MiB'}
    ])

    plan = [{'gpu_stable_id': uid, 'target_mode': 'TCC'}]
    changes = [{'gpu_stable_id': uid, 'name': 'RTX A5000', 'index': 1, 'current_mode': 'WDDM', 'pending_mode': 'WDDM', 'target_mode': 'TCC'}]
    res = mgr._execute_plan(plan, top, changes, force_live=False)
    assert res['Success'] is False
    assert res['CanScheduleReboot'] is True
    assert res['BusyProcesses'][0]['pid'] == 5678
    assert 'chrome.exe' in res['Message']


def test_schedule_gpu_plan_client_validation():
    client = GpuModeServiceClient()
    sent = []
    client._exchange = lambda data, timeout_ms: (sent.append(data), {'Success': True, 'Scheduled': True})[1]
    uid = 'GPU-00000000-0000-0000-0000-000000000002'
    res = client.schedule_driver_mode_plan([{'gpu_stable_id': uid, 'target_mode': 'TCC'}])
    assert res['Success'] is True
    assert b'ScheduleDriverModePlan' in sent[0]

    bad = client.schedule_driver_mode_plan([{'gpu_stable_id': 'bad', 'target_mode': 'TCC'}])
    assert bad['Success'] is False
