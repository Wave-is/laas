"""Unit and integration tests for seppia inference engine support."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.agents.qwen_code.adapter import QwenCodeAdapter
from src.engines import seppia
from src.gpu_modes import ProfileExecutionManager
from src.hardware_topology import GpuDeviceInfo, HardwareTopology
from src.process_manager import ProcessManager
from src.profiles_schema import ModelProfile
from src.validation import validate_registry


def _make_seppia_env(tmp_path):
    exe_dir = tmp_path / 'seppia_bin'
    exe_dir.mkdir(parents=True)
    exe = exe_dir / ('seppia.exe' if seppia.SEPPIA_EXE.endswith('.exe') else 'seppia')
    exe.write_bytes(b'MZ')
    dll = exe_dir / 'cublasLt64_13.dll'
    dll.write_bytes(b'DLL')

    models_dir = tmp_path / 'models'
    models_dir.mkdir()
    shard1 = models_dir / 'Qwen3-32B-Q4_K_M-00001-of-00002.gguf'
    shard2 = models_dir / 'Qwen3-32B-Q4_K_M-00002-of-00002.gguf'
    shard1.write_bytes(b'GGUF')
    shard2.write_bytes(b'GGUF')

    drafter_dir = tmp_path / 'dflash2'
    drafter_dir.mkdir()
    (drafter_dir / 'model.safetensors').write_bytes(b'SAFETENSORS')
    return exe, shard1, shard2, drafter_dir


def test_validate_gguf_shards_and_drafter(tmp_path):
    exe, shard1, shard2, drafter_dir = _make_seppia_env(tmp_path)

    assert seppia.validate_gguf_shards(shard1) == shard1
    with pytest.raises(ValueError, match='00001'):
        seppia.validate_gguf_shards(shard2)

    shard2.unlink()
    with pytest.raises(ValueError, match='00002-of-00002'):
        seppia.validate_gguf_shards(shard1)

    assert seppia.validate_drafter('dflash2', str(drafter_dir)) == drafter_dir
    (drafter_dir / 'model.safetensors').unlink()
    with pytest.raises(ValueError, match='model.safetensors'):
        seppia.validate_drafter('dflash2', str(drafter_dir))

    has_cublas, dlls = seppia.check_cublas_nearby(exe)
    assert has_cublas is True
    assert dlls == ['cublasLt64_13.dll']


def test_build_seppia_command_and_env(tmp_path, monkeypatch):
    exe, shard1, _shard2, drafter_dir = _make_seppia_env(tmp_path)
    monkeypatch.setattr('src.engines.seppia.data_dir', lambda: tmp_path / 'data')

    profile = ModelProfile(
        id='qwen-seppia',
        name='Qwen Seppia',
        weights_path=str(shard1),
        provider_type='seppia',
        seppia_executable=str(exe),
        seppia_host='127.0.0.1',
        seppia_port=8081,
        seppia_device=1,
        context=131072,
        seppia_ctx_auto=False,
        seppia_vram_budget='6gb',
        seppia_kv_quant='seal2',
        seppia_embed_host=True,
        seppia_drafter='dflash2',
        seppia_drafter_path=str(drafter_dir),
        seppia_vision_mode='off',
        seppia_temperature=1.0,
        seppia_top_p=0.95,
        seppia_indexer_budget=1024,
    )

    argv, env, warnings = seppia.build_seppia_command(profile)
    assert warnings == []
    assert argv[0] == str(exe)
    assert argv[1] == 'serve'
    assert argv[2] == str(shard1)
    assert '--no-banner' in argv
    assert '--model-id' in argv and argv[argv.index('--model-id') + 1] == 'qwen-seppia'
    assert '--host' in argv and argv[argv.index('--host') + 1] == '0.0.0.0'
    assert '--port' in argv and argv[argv.index('--port') + 1] == '8081'
    assert '--device' in argv and argv[argv.index('--device') + 1] == '1'
    assert '--ctx' in argv and argv[argv.index('--ctx') + 1] == '131072'
    assert '--vram-budget' in argv and argv[argv.index('--vram-budget') + 1] == '6gb'
    assert '--quant' in argv and argv[argv.index('--quant') + 1] == 'kv=seal2'
    assert '--embed-host' in argv
    assert '--drafter' in argv and argv[argv.index('--drafter') + 1] == 'dflash2'
    assert '--drafter-path' in argv and argv[argv.index('--drafter-path') + 1] == str(drafter_dir)
    assert '--vision' in argv and argv[argv.index('--vision') + 1] == 'off'
    assert '--temperature' in argv and argv[argv.index('--temperature') + 1] == '1.0'
    assert '--top-p' in argv and argv[argv.index('--top-p') + 1] == '0.95'
    assert env['SEPPIA_INDEXER_BUDGET'] == '1024'
    assert env['SEPPIA_QCACHE_DIR'].endswith('qcache')

    # Verify auto context and budget=off omit --vram-budget and pass --ctx auto
    profile.seppia_ctx_auto = True
    profile.seppia_vram_budget = 'off'
    argv2, _, _ = seppia.build_seppia_command(profile)
    assert argv2[argv2.index('--ctx') + 1] == 'auto'
    assert '--vram-budget' not in argv2


def test_parse_seppia_log_and_ram_warning(monkeypatch):
    parsed = seppia.parse_seppia_log(
        'loading model...\n24 layers in pinned host RAM\nserver ready in 27.4s\n'
    )
    assert parsed['ready'] is True
    assert parsed['ready_in'] == '27.4s'
    assert parsed['pinned_layers'] == 24
    assert parsed['errors'] == []

    err_parsed = seppia.parse_seppia_log('fatal: unsupported ggml_type 39\ncuda out of memory')
    assert len(err_parsed['errors']) == 2

    profile = ModelProfile(id='m', name='M', weights_path='m.gguf', provider_type='seppia', seppia_embed_host=True)
    import psutil
    monkeypatch.setattr(psutil, 'virtual_memory', lambda: SimpleNamespace(available=18 * (1024 ** 3)))
    monkeypatch.setattr(psutil, 'process_iter', lambda attrs=None: [SimpleNamespace(info={'name': 'vmmemWSL'})])
    ram = seppia.check_system_ram_for_seppia(profile)
    assert ram['ok'] is False
    assert ram['wsl_active'] is True
    assert 'wsl --shutdown' in ram['warning']


def test_seppia_lifecycle_and_engine_switching(tmp_path, monkeypatch):
    exe, shard1, _shard2, drafter_dir = _make_seppia_env(tmp_path)
    seppia_model = ModelProfile(
        id='seppia-m1',
        name='Seppia M1',
        weights_path=str(shard1),
        provider_type='seppia',
        seppia_executable=str(exe),
        seppia_host='127.0.0.1',
        seppia_port=8080,
        seppia_drafter='dflash2',
        seppia_drafter_path=str(drafter_dir),
    )
    llama_model = ModelProfile(
        id='llama-m1',
        name='Llama M1',
        weights_path=str(shard1),
        provider_type='llama_cpp',
    )

    state = {'seppia_running': False, 'seppia_online': False, 'swap_running': False, 'events': []}
    mgr = ProcessManager()

    monkeypatch.setattr('src.process_manager.supervisor.start', lambda key, argv, **kw: state['events'].append(('start', key)) or state.update(seppia_running=True))
    monkeypatch.setattr('src.process_manager.supervisor.status', lambda key: {'running': state['seppia_running'] if key == 'service:seppia' else state['swap_running'], 'owned': True, 'pid': 1234 if (state['seppia_running'] or state['swap_running']) else None})
    monkeypatch.setattr('src.process_manager.supervisor.stop', lambda key, timeout=8: state['events'].append(('stop', key)) or state.update(**({'seppia_running': False, 'seppia_online': False} if key == 'service:seppia' else {'swap_running': False})) or {'success': True, 'message': 'ok'})
    monkeypatch.setattr('src.process_manager.supervisor.tail', lambda key, limit=8000: 'ready in 1.2s')
    monkeypatch.setattr(mgr, '_is_port_listening', lambda port: False)

    poll_count = {'n': 0}
    def fake_is_online(self):
        if not state['seppia_running']:
            return False
        poll_count['n'] += 1
        if poll_count['n'] >= 2:
            state['seppia_online'] = True
        return state['seppia_online']

    monkeypatch.setattr('src.process_manager.SeppiaEngine.is_online', fake_is_online)
    monkeypatch.setattr('src.process_manager.SeppiaEngine.list_models', lambda self: ['seppia-m1'] if state['seppia_online'] else [])
    monkeypatch.setattr('src.process_manager.time.sleep', lambda _s: None)

    started = mgr.start_seppia(seppia_model)
    assert started['Success'] is True
    assert state['seppia_online'] is True
    assert mgr.active_backend_info()['engine'] == 'seppia'

    stopped = mgr.stop_seppia()
    assert stopped['Success'] is True
    assert state['seppia_running'] is False

    # Test ProfileExecutionManager switches cleanly from llama-swap -> seppia -> llama-swap
    exec_mgr = ProfileExecutionManager()
    top = HardwareTopology(devices=[GpuDeviceInfo(index=0, uuid='GPU-1', name='RTX', vendor='NVIDIA', vram_total_mib=24576, vram_free_mib=23000, driver_mode='TCC', display_active=False)])
    monkeypatch.setattr(exec_mgr, 'get_current_topology', lambda: top)
    monkeypatch.setattr('src.gpu_modes.topology_engine.discover_live', lambda force=False: top)
    monkeypatch.setattr('src.gpu_modes.hardware.reinit', lambda: None)
    monkeypatch.setattr('src.gpu_modes.pm', mgr)
    monkeypatch.setattr('src.gpu_modes.profile_storage.get_model_profile', lambda mid: {'seppia-m1': seppia_model, 'llama-m1': llama_model}.get(mid))
    monkeypatch.setattr('src.gpu_modes.profile_storage.get_gpu_profile', lambda _gid: None)

    # Simulate llama-swap currently running when switching to seppia
    state['swap_running'] = True
    monkeypatch.setattr(mgr, 'is_llama_swap_running', lambda: state['swap_running'])
    monkeypatch.setattr(mgr, 'stop_llama_swap', lambda: state['events'].append(('stop', 'service:llama-swap')) or state.update(swap_running=False) or {'Success': True, 'Message': 'stopped'})
    monkeypatch.setattr(mgr, 'start_llama_swap', lambda _p: state['events'].append(('start', 'service:llama-swap')) or state.update(swap_running=True) or {'Success': True, 'Message': 'started'})

    poll_count['n'] = 0
    res1 = exec_mgr.apply_model_profile_only('seppia-m1')
    assert res1['Success'] is True
    assert ('stop', 'service:llama-swap') in state['events']
    assert ('start', 'service:seppia') in state['events']

    # Now switch from seppia back to llama_cpp
    monkeypatch.setattr(exec_mgr, '_compile', lambda _t, _h: (tmp_path / 'swap.yaml', False, {}))
    monkeypatch.setattr(mgr, 'backend_info', lambda online=None: {'online': state['swap_running'], 'owned': True, 'listen': '127.0.0.1:9292', 'stale_config': False, 'log': ''})
    monkeypatch.setattr(exec_mgr.engine, 'switch_model', lambda _m, _t=240: True)
    res2 = exec_mgr.apply_model_profile_only('llama-m1')
    assert res2['Success'] is True
    assert ('stop', 'service:seppia') in state['events']
    assert ('start', 'service:llama-swap') in state['events']


def test_qwen_adapter_config_for_seppia_preserves_user_settings(tmp_path, monkeypatch):
    qwen_home = tmp_path / '.qwen'
    qwen_home.mkdir()
    settings_path = qwen_home / 'settings.json'
    settings_path.write_text(json.dumps({
        'theme': 'dark',
        'env': {'CUSTOM_USER_VAR': 'keep-me'},
        'modelProviders': {'custom-provider': [{'id': 'ext'}]},
    }), encoding='utf-8')
    monkeypatch.setenv('QWEN_HOME', str(qwen_home))

    adapter = QwenCodeAdapter()
    adapter.schema_confirmed = True
    model = ModelProfile(
        id='seppia-qwen',
        name='Seppia Qwen',
        weights_path='model.gguf',
        provider_type='seppia',
        seppia_host='127.0.0.1',
        seppia_port=8080,
        context=131072,
        seppia_temperature=1.0,
        seppia_top_p=0.95,
        seppia_vision_mode='auto',
        vision=True,
    )

    res = adapter.configure_model_provider([model])
    assert res.ok
    merged = res.data.after
    assert merged['theme'] == 'dark'
    assert merged['env']['CUSTOM_USER_VAR'] == 'keep-me'
    assert merged['env']['QWEN_STREAM_IDLE_TIMEOUT_MS'] == '0'
    assert merged['modelProviders']['custom-provider'] == [{'id': 'ext'}]
    entry = merged['modelProviders']['local-agent-station'][0]
    assert entry['baseUrl'] == 'http://127.0.0.1:8080/v1'
    assert entry['generationConfig']['timeout'] == 600000
    assert entry['generationConfig']['contextWindowSize'] == 131072
    assert entry['generationConfig']['samplingParams'] == {'temperature': 1.0, 'top_p': 0.95, 'max_tokens': 16384}
    assert entry['capabilities']['thinking'] is True


def test_validate_registry_accepts_seppia_profile():
    p = ModelProfile(
        id='seppia-test',
        name='Seppia Test',
        weights_path='test.gguf',
        provider_type='seppia',
        seppia_port=8080,
        seppia_vram_budget='6gb',
        seppia_kv_quant='seal2',
        seppia_drafter='dflash2',
        seppia_vision_mode='off',
    )
    rows = validate_registry('model_profiles.yaml', [p.to_dict()])
    assert len(rows) == 1
    assert len(seppia.SEPPIA_PRESETS) == 3


def test_parse_seppia_log_prefix_cache():
    parsed = seppia.parse_seppia_log(
        'ready in 20.1s\n[req] reused=1500 prefilled=500 accept=3.2/4 tok_s=58.4\n'
    )
    assert parsed['reused'] == 1500
    assert parsed['prefilled'] == 500
    assert parsed['accept'] == '3.2/4'
    assert parsed['tok_s'] == 58.4
    assert parsed['cache_hit_pct'] == 75.0


def test_start_backend_respects_seppia_and_stops_seppia_for_llama(monkeypatch):
    from src.gpu_modes import ProfileExecutionManager
    from src.profile_storage import profile_storage
    from src.config import config

    mgr = ProfileExecutionManager()
    seppia_profile = ModelProfile(
        id='seppia-backend-test',
        name='Seppia Test',
        weights_path='test.gguf',
        provider_type='seppia',
        seppia_port=8080,
    )
    llama_profile = ModelProfile(
        id='llama-backend-test',
        name='Llama Test',
        weights_path='test.gguf',
        provider_type='llama_cpp',
    )

    # Case 1: Selected profile uses seppia -> start_backend delegates to apply_model_profile_only
    called = []
    monkeypatch.setattr(config, 'get', lambda k, d=None: seppia_profile.id if k == 'selected_model_profile' else d)
    monkeypatch.setattr(profile_storage, 'get_model_profile', lambda pid: seppia_profile if pid == seppia_profile.id else None)
    monkeypatch.setattr(mgr, 'apply_model_profile_only', lambda pid, auto_start=True: (called.append((pid, auto_start)), {'Success': True, 'Engine': 'seppia'})[1])

    res = mgr.start_backend()
    assert res['Success']
    assert called == [(seppia_profile.id, True)]

    # Case 2: Selected profile uses llama_cpp -> stop running seppia before starting llama-swap
    from src import gpu_modes as gm_mod
    stop_calls = []
    monkeypatch.setattr(config, 'get', lambda k, d=None: llama_profile.id if k == 'selected_model_profile' else d)
    monkeypatch.setattr(profile_storage, 'get_model_profile', lambda pid: llama_profile if pid == llama_profile.id else None)
    monkeypatch.setattr(gm_mod.supervisor, 'status', lambda key: {'running': key == 'service:seppia', 'owned': True})
    monkeypatch.setattr(gm_mod.pm, 'is_seppia_running', lambda *a, **kw: True)
    monkeypatch.setattr(gm_mod.pm, 'stop_seppia', lambda: (stop_calls.append('stop_seppia'), {'Success': True, 'Message': 'stopped'})[1])
    monkeypatch.setattr(gm_mod.pm, 'is_llama_swap_running', lambda: False)
    monkeypatch.setattr(mgr, 'get_current_topology', lambda: object())
    monkeypatch.setattr(mgr, 'get_active_gpu_profile', lambda: object())
    monkeypatch.setattr(mgr, '_compile', lambda top, hw: ('swap.yaml', False, {}))
    monkeypatch.setattr(gm_mod.pm, 'start_llama_swap', lambda path: {'Success': True, 'Message': 'llama started'})

    res2 = mgr.start_backend()
    assert res2['Success']
    assert stop_calls == ['stop_seppia']


def test_engine_switch_and_station_button_no_flicker_on_poll():
    import tkinter as tk
    import customtkinter as ctk
    from src.ui.control_center import EngineSwitch, StationButton

    try:
        app = ctk.CTk()
        app.withdraw()
    except tk.TclError as exc:
        pytest.skip(f'Tk display unavailable: {exc}')

    try:
        sw = EngineSwitch(app)
        sw.pack()
        btn = StationButton(app, text='Params', width=165, height=28)
        btn.pack()
        sw.set('seppia')
        app.update()

        widths_before = {k: b.winfo_width() for k, b in sw._buttons.items()}
        draws = []
        for k, b in sw._buttons.items():
            orig = b._draw
            b._draw = lambda *a, name=k, o=orig, **kw: (draws.append(('sw', name)), o(*a, **kw))
        orig_btn_draw = btn._draw
        btn._draw = lambda *a, **kw: (draws.append(('btn', 'params')), orig_btn_draw(*a, **kw))

        # Simulate periodic telemetry refreshes without changing value/state
        for _ in range(5):
            sw.set('seppia')
            sw.configure(state='normal')
            btn.configure(state='normal')
            app.update()

        assert draws == []
        assert {k: b.winfo_width() for k, b in sw._buttons.items()} == widths_before

        # Actual state transition triggers a single coherent update with stable widths
        sw.configure(state='disabled')
        btn.configure(state='disabled')
        app.update()
        assert len(draws) > 0
        assert {k: b.winfo_width() for k, b in sw._buttons.items()} == widths_before
    finally:
        app.destroy()


def test_on_model_profile_saved_accepts_profile_argument():
    import inspect
    from src.ui.control_center import ControlCenter
    sig = inspect.signature(ControlCenter._on_model_profile_saved)
    params = list(sig.parameters.values())
    # Must accept (self, profile) as passed by ModelDialog._save()
    sig.bind(object(), object())
    assert len(params) >= 2 or any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)


def test_largest_vram_gpu_prefers_tcc_compute_gpu_over_wddm_display():
    from src.compatibility import compatibility_evaluator
    from src.hardware_topology import GpuDeviceInfo, HardwareTopology

    gpu0 = GpuDeviceInfo(
        index=0, uuid='GPU-00000000-0000-0000-0000-000000000001',
        name='NVIDIA RTX A5000', vendor='NVIDIA', driver_mode='WDDM',
        is_tcc=False, display_active=True, vram_total_mib=23028, vram_free_mib=17825,
    )
    gpu1 = GpuDeviceInfo(
        index=1, uuid='GPU-00000000-0000-0000-0000-000000000002',
        name='NVIDIA RTX A5000', vendor='NVIDIA', driver_mode='TCC',
        is_tcc=True, display_active=False, vram_total_mib=23028, vram_free_mib=21400,
    )
    p = ModelProfile(
        id='single-seppia', name='Single Seppia', weights_path='test.gguf',
        provider_type='seppia', backend='cuda', gpu_selection_policy='largest_vram_gpu',
        min_gpu_count=1, max_gpu_count=1, min_total_vram_mib=21500, min_free_vram_per_gpu_mib=22200,
        seppia_embed_host=True, seppia_vram_budget='auto',
    )
    top = HardwareTopology(devices=[gpu0, gpu1], is_simulated=True)
    res = compatibility_evaluator.evaluate(p, top)
    assert [g.uuid for g in res.assigned_gpus] == [gpu1.uuid]
    assert res.can_run is True
    assert any('vram-budget' in w or 'embed-host' in w for w in res.warnings)


def test_build_seppia_command_pins_assigned_gpu_uuid(tmp_path):
    from src.hardware_topology import GpuDeviceInfo
    exe = tmp_path / 'seppia.exe'
    exe.write_bytes(b'MZ')
    (tmp_path / 'cublasLt64_13.dll').write_bytes(b'MZ')
    gguf = tmp_path / 'model.gguf'
    gguf.write_bytes(b'GGUF')

    gpu1 = GpuDeviceInfo(
        index=1, uuid='GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483',
        name='NVIDIA RTX A5000', vendor='NVIDIA', driver_mode='TCC',
        is_tcc=True, display_active=False, vram_total_mib=23028, vram_free_mib=21400,
    )
    p = ModelProfile(
        id='single-seppia', name='Single Seppia', weights_path=str(gguf),
        provider_type='seppia', backend='cuda', gpu_selection_policy='largest_vram_gpu',
        seppia_device=0, seppia_embed_host=True, seppia_vram_budget='auto',
    )
    argv, env, _ = seppia.build_seppia_command(p, executable=exe, weights_path=gguf, assigned_gpus=[gpu1])
    assert env['CUDA_VISIBLE_DEVICES'] == gpu1.uuid
    assert argv[argv.index('--device') + 1] == '0'


def test_apply_gpu_choice_one_preserves_explicit_uuid_list():
    from src import model_library
    p = ModelProfile(
        id='pinned', name='Pinned', weights_path='test.gguf',
        gpu_selection_policy='explicit_uuid_list',
        explicit_gpu_uuids=['GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483'],
        min_gpu_count=1, max_gpu_count=1,
    )
    model_library.apply_gpu_choice(p, model_library.GPU_ONE)
    assert p.gpu_selection_policy == 'explicit_uuid_list'
    assert p.explicit_gpu_uuids == ['GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483']
    assert p.max_gpu_count == 1


def test_seppia_lan_bind_host_and_local_endpoint(monkeypatch):
    from src import model_server
    p_default = ModelProfile(
        id='seppia-lan', name='Seppia LAN', weights_path='test.gguf',
        provider_type='seppia', seppia_host='127.0.0.1', seppia_port=8080,
    )
    monkeypatch.setattr(model_server, 'lan_enabled', lambda: True)
    assert seppia.seppia_bind_host(p_default) == '0.0.0.0'
    monkeypatch.setattr(model_server, 'lan_enabled', lambda: False)
    assert seppia.seppia_bind_host(p_default) == '127.0.0.1'

    p_explicit = ModelProfile(
        id='seppia-ip', name='Seppia IP', weights_path='test.gguf',
        provider_type='seppia', seppia_host='192.168.1.22', seppia_port=8080,
    )
    assert seppia.seppia_bind_host(p_explicit) == '192.168.1.22'

    p_wildcard = ModelProfile(
        id='seppia-wc', name='Seppia WC', weights_path='test.gguf',
        provider_type='seppia', seppia_host='0.0.0.0', seppia_port=8080,
    )
    assert p_wildcard.effective_endpoint == 'http://127.0.0.1:8080/v1'
    assert seppia.seppia_local_host('0.0.0.0') == '127.0.0.1'
    assert seppia.seppia_local_host('::') == '127.0.0.1'





