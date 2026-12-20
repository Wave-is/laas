"""Regression tests for NVML stale-state fallback and first_wddm_rest_tcc GPU selection."""
from unittest.mock import patch

from src.gpu_modes import ProfileExecutionManager
from src.hardware import HardwareEngine
from src.hardware_topology import GpuDeviceInfo, HardwareTopology, TopologyDiscoveryEngine


def test_hardware_engine_falls_back_to_smi_on_contradictory_nvml():
    eng = HardwareEngine.__new__(HardwareEngine)
    import threading
    eng._lock = threading.RLock()
    eng._cache = []
    eng._cache_at = 0
    eng.last_error = None
    eng.is_available = True
    eng.nvml = None

    smi_rows = [{
        'index': 0,
        'uuid': 'GPU-00000000-0000-0000-0000-000000000001',
        'pci_bus_id': '00000000:01:00.0',
        'name': 'NVIDIA RTX A5000',
        'vendor': 'NVIDIA',
        'driver_mode': 'WDDM',
        'pending_driver_mode': 'WDDM',
        'display_active': True,
    }]

    with (
        patch.object(eng, '_query_via_nvml', side_effect=RuntimeError('Contradictory NVML state for GPU-1: TCC with active display')),
        patch.object(eng, '_query_via_nvidia_smi', return_value=smi_rows) as smi_mock,
        patch.object(eng, '_init_nvml') as reinit_mock,
    ):
        rows = eng.query_all_gpus(force=True)
    assert smi_mock.call_count == 1
    assert reinit_mock.call_count == 1
    assert rows[0]['driver_mode'] == 'WDDM'
    assert rows[0]['display_active'] is True


def test_hardware_engine_authoritative_uses_nvidia_smi_directly():
    eng = HardwareEngine.__new__(HardwareEngine)
    import threading
    eng._lock = threading.RLock()
    eng._cache = [{'index': 0, 'uuid': 'STALE', 'driver_mode': 'TCC', 'vendor': 'NVIDIA'}]
    eng._cache_at = 1e12
    eng.last_error = None
    eng.is_available = True
    eng.nvml = None

    smi_rows = [{
        'index': 0,
        'uuid': 'GPU-00000000-0000-0000-0000-000000000001',
        'pci_bus_id': '00000000:01:00.0',
        'name': 'NVIDIA RTX A5000',
        'vendor': 'NVIDIA',
        'driver_mode': 'WDDM',
        'pending_driver_mode': 'WDDM',
        'display_active': True,
    }]

    with (
        patch.object(eng, '_query_via_nvml') as nvml_mock,
        patch.object(eng, '_query_via_nvidia_smi', return_value=smi_rows) as smi_mock,
    ):
        rows = eng.query_all_gpus(force=True, authoritative=True)
    assert smi_mock.call_count == 1
    assert nvml_mock.call_count == 0
    assert rows[0]['driver_mode'] == 'WDDM'


def test_preview_first_wddm_rest_tcc_sorts_by_pci_bus_and_protects_display_gpu():
    mgr = ProfileExecutionManager()
    # Deliberately reversed order in topology list.
    gpu1 = GpuDeviceInfo(
        index=1,
        uuid='GPU-00000000-0000-0000-0000-000000000002',
        pci_bus_id='00000000:02:00.0',
        name='NVIDIA RTX A5000',
        vendor='NVIDIA',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=True,
        display_active=False,
    )
    gpu0 = GpuDeviceInfo(
        index=0,
        uuid='GPU-00000000-0000-0000-0000-000000000001',
        pci_bus_id='00000000:01:00.0',
        name='NVIDIA RTX A5000',
        vendor='NVIDIA',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=True,
        display_active=True,
    )
    preview = mgr.preview_gpu_plan('gpu-first-wddm-rest-tcc', HardwareTopology(devices=[gpu1, gpu0]))
    assert preview['Plan'] == [{'gpu_stable_id': gpu1.uuid, 'target_mode': 'TCC'}]

    # If the monitor is physically attached to GPU 1 instead of GPU 0, GPU 1 stays in WDDM and GPU 0 switches to TCC.
    gpu0_nodisp = GpuDeviceInfo(
        index=0,
        uuid=gpu0.uuid,
        pci_bus_id='00000000:01:00.0',
        name='NVIDIA RTX A5000',
        vendor='NVIDIA',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=True,
        display_active=False,
    )
    gpu1_disp = GpuDeviceInfo(
        index=1,
        uuid=gpu1.uuid,
        pci_bus_id='00000000:02:00.0',
        name='NVIDIA RTX A5000',
        vendor='NVIDIA',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=True,
        display_active=True,
    )
    preview_swapped_mon = mgr.preview_gpu_plan('gpu-first-wddm-rest-tcc', HardwareTopology(devices=[gpu0_nodisp, gpu1_disp]))
    assert preview_swapped_mon['Plan'] == [{'gpu_stable_id': gpu0.uuid, 'target_mode': 'TCC'}]


def test_current_quick_mode_recognizes_display_gpu_in_wddm():
    mgr = ProfileExecutionManager()
    top = HardwareTopology(devices=[
        GpuDeviceInfo(index=0, uuid='GPU-1', pci_bus_id='00000000:01:00.0', vendor='NVIDIA', driver_mode='TCC', display_active=False),
        GpuDeviceInfo(index=1, uuid='GPU-2', pci_bus_id='00000000:02:00.0', vendor='NVIDIA', driver_mode='WDDM', display_active=True),
    ])
    assert mgr.current_quick_mode(top) == 'gpu-first-wddm-rest-tcc'


def test_discover_live_passes_authoritative_flag():
    engine = TopologyDiscoveryEngine()
    with patch('src.hardware_topology.hardware.query_all_gpus', return_value=[]) as mock_q:
        engine.discover_live(force=True, authoritative=True)
    mock_q.assert_called_once_with(True, authoritative=True)


def test_reinit_prefers_smi_for_post_reset_window():
    import threading
    eng = HardwareEngine.__new__(HardwareEngine)
    eng._lock = threading.RLock()
    eng._cache = [{'index': 0, 'uuid': 'STALE', 'driver_mode': 'TCC', 'vendor': 'NVIDIA'}]
    eng._cache_at = 1e12
    eng.last_error = None
    eng.is_available = True
    eng.nvml = None

    smi_rows = [{
        'index': 0,
        'uuid': 'GPU-00000000-0000-0000-0000-000000000001',
        'pci_bus_id': '00000000:01:00.0',
        'name': 'NVIDIA RTX A5000',
        'vendor': 'NVIDIA',
        'driver_mode': 'WDDM',
        'pending_driver_mode': 'WDDM',
        'display_active': True,
    }]

    with patch.object(eng, '_init_nvml'):
        eng.reinit()
    with (
        patch.object(eng, '_query_via_nvml') as nvml_mock,
        patch.object(eng, '_query_via_nvidia_smi', return_value=smi_rows) as smi_mock,
    ):
        rows = eng.query_all_gpus(force=False, authoritative=False)
    assert smi_mock.call_count == 1
    assert nvml_mock.call_count == 0
    assert rows[0]['driver_mode'] == 'WDDM'


def test_preview_gpu_plan_reports_multiple_monitors_across_gpus():
    mgr = ProfileExecutionManager()
    gpu0 = GpuDeviceInfo(
        index=0,
        uuid='GPU-00000000-0000-0000-0000-000000000001',
        pci_bus_id='00000000:01:00.0',
        name='NVIDIA RTX A5000',
        vendor='NVIDIA',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=True,
        display_active=True,
        display_count=2,
        display_names=['DISPLAY1 (2560×1440)', 'DISPLAY2 (1920×1080)'],
    )
    gpu1 = GpuDeviceInfo(
        index=1,
        uuid='GPU-00000000-0000-0000-0000-000000000002',
        pci_bus_id='00000000:02:00.0',
        name='NVIDIA RTX A5000',
        vendor='NVIDIA',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=True,
        display_active=False,
        display_count=0,
        display_names=[],
    )
    igpu = GpuDeviceInfo(
        index=2,
        uuid='DXGI-00000000:00015a37',
        name='Intel(R) UHD Graphics 770',
        vendor='Intel',
        driver_mode='WDDM',
        pending_driver_mode='WDDM',
        tcc_supported=False,
        display_active=True,
        display_count=1,
        display_names=['DISPLAY3 (1920×1080)'],
    )
    preview = mgr.preview_gpu_plan('gpu-first-wddm-rest-tcc', HardwareTopology(devices=[gpu0, gpu1, igpu]))
    assert preview['Plan'] == [{'gpu_stable_id': gpu1.uuid, 'target_mode': 'TCC'}]
    assert len(preview['DisplayGpus']) == 2
    assert preview['DisplayGpus'][0]['display_count'] == 2
    assert preview['DisplayGpus'][0]['display_names'] == ['DISPLAY1 (2560×1440)', 'DISPLAY2 (1920×1080)']
    assert preview['DisplayGpus'][1]['vendor'] == 'Intel'
    assert preview['DisplayGpus'][1]['display_names'] == ['DISPLAY3 (1920×1080)']

