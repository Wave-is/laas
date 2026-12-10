"""Unit and integration tests for seppia inference engine support."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.agents.qwen_code.adapter import QwenCodeAdapter
from src.engines import seppia
from src.engines.seppia_proxy import SeppiaTelemetryProxy, augment_chat_payload, find_free_port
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
    assert '--host' in argv and argv[argv.index('--host') + 1] == '127.0.0.1'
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


def test_parse_seppia_log_prefix_cache_and_augment_payload():
    parsed = seppia.parse_seppia_log(
        'ready in 20.1s\n[req] reused=1500 prefilled=500 accept=3.2/4 tok_s=58.4\n'
    )
    assert parsed['reused'] == 1500
    assert parsed['prefilled'] == 500
    assert parsed['accept'] == '3.2/4'
    assert parsed['tok_s'] == 58.4
    assert parsed['cache_hit_pct'] == 75.0

    # Inject missing telemetry
    missing = {'id': '1', 'choices': [], 'usage': {'prompt_tokens': 2000, 'completion_tokens': 40}}
    augment_chat_payload(missing, tok_s=58.4, reused=1500, prefilled=500)
    assert missing['timings']['predicted_per_second'] == 58.4
    assert missing['usage']['prompt_tokens_details']['cached_tokens'] == 1500

    # Non-destructive rule: preserve upstream non-zero values if future seppia populates them
    present = {
        'id': '2',
        'choices': [],
        'timings': {'predicted_per_second': 99.1},
        'usage': {'prompt_tokens': 2000, 'prompt_tokens_details': {'cached_tokens': 1800}},
    }
    augment_chat_payload(present, tok_s=58.4, reused=1500, prefilled=500)
    assert present['timings']['predicted_per_second'] == 99.1
    assert present['usage']['prompt_tokens_details']['cached_tokens'] == 1800


def test_seppia_telemetry_proxy_sse_and_json():
    import http.server
    import threading
    import urllib.request

    class FakeSeppiaHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get('Content-Length') or 0)
            req = json.loads(self.rfile.read(length).decode('utf-8'))
            if req.get('stream'):
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                chunks = [
                    'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"Hi"}}]}\n\n',
                    'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"!"},"finish_reason":"stop"}],"usage":{"prompt_tokens":1000,"completion_tokens":10}}\n\n',
                    'data: [DONE]\n\n',
                ]
                for c in chunks:
                    self.wfile.write(c.encode('utf-8'))
                    self.wfile.flush()
            else:
                body = json.dumps({
                    'id': 'c2',
                    'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'ok'}}],
                    'usage': {'prompt_tokens': 1000, 'completion_tokens': 5},
                }).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

    upstream_port = find_free_port()
    proxy_port = find_free_port(exclude_port=upstream_port)
    upstream = http.server.ThreadingHTTPServer(('127.0.0.1', upstream_port), FakeSeppiaHandler)
    t_up = threading.Thread(target=upstream.serve_forever, daemon=True)
    t_up.start()

    proxy = SeppiaTelemetryProxy(
        '127.0.0.1', proxy_port, '127.0.0.1', upstream_port,
        log_metrics_fn=lambda: {'reused': 800, 'prefilled': 200, 'tok_s': 64.5, 'cache_hit_pct': 80.0, 'accept': '3.0/4'},
    )
    proxy.start()
    try:
        # 1. Non-streaming JSON request
        req_json = urllib.request.Request(
            f'http://127.0.0.1:{proxy_port}/v1/chat/completions',
            data=json.dumps({'model': 'm', 'messages': [], 'stream': False}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
        )
        with urllib.request.urlopen(req_json, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        assert data['timings']['predicted_per_second'] == 64.5
        assert data['usage']['prompt_tokens_details']['cached_tokens'] == 800

        # 2. Streaming SSE request
        req_sse = urllib.request.Request(
            f'http://127.0.0.1:{proxy_port}/v1/chat/completions',
            data=json.dumps({'model': 'm', 'messages': [], 'stream': True}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
        )
        with urllib.request.urlopen(req_sse, timeout=5) as resp:
            raw_sse = resp.read().decode('utf-8')
        assert 'data: [DONE]' in raw_sse
        assert '"cached_tokens": 800' in raw_sse
        assert '"predicted_per_second":' in raw_sse

        metrics = proxy.get_metrics()
        assert metrics['cache_hit_pct'] == 80.0
        assert metrics['reused'] == 800
        assert metrics['tok_s'] is not None
    finally:
        proxy.stop()
        upstream.shutdown()
        upstream.server_close()

