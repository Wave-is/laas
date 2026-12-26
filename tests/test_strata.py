"""Unit and integration tests for universal Strata inference engine support."""
from pathlib import Path
import json
import pytest

from src.compatibility import compatibility_evaluator
from src.engines import strata
from src.hardware_topology import GpuDeviceInfo, HardwareTopology
from src.model_backend import compile_swap
from src.model_library import validate_profile
from src.profiles_schema import CompatibilityStatus, ModelProfile
from src.validation import validate_registry


def _make_terminal(tmp_path):
    root = tmp_path / 'terminal' / 'current'
    bin_dir = root / 'bin'
    py_dir = root / 'python'
    bin_dir.mkdir(parents=True)
    py_dir.mkdir(parents=True)
    cmd = bin_dir / 'strata.cmd'
    cmd.write_text('@echo off\n', encoding='utf-8')
    script = root / 'strata.py'
    script.write_text('print("stub")\n', encoding='utf-8')
    py_exe = py_dir / ('python.exe' if strata.os.name == 'nt' else 'python')
    py_exe.write_bytes(b'MZ')
    (root / 'VERSION').write_text('0.2.44\n', encoding='utf-8')
    cfg = tmp_path / 'strata-flash.json'
    cfg.write_text(json.dumps({'model': 'test'}), encoding='utf-8')
    return cmd, py_exe, script, cfg


def _make_legacy(tmp_path):
    root = tmp_path / 'legacy_strata'
    eng_dir = root / 'engine'
    serve_dir = root / 'serve'
    eng_dir.mkdir(parents=True)
    serve_dir.mkdir(parents=True)
    exe = eng_dir / ('strata.exe' if strata.os.name == 'nt' else 'strata')
    exe.write_bytes(b'MZ')
    server_py = serve_dir / 'server.py'
    server_py.write_text('# stub\n', encoding='utf-8')
    (eng_dir / 'BUILD.json').write_text(json.dumps({'version': '0.1.94'}), encoding='utf-8')
    cfg = root / 'strata-test.json'
    cfg.write_text(json.dumps({'model': 'legacy'}), encoding='utf-8')
    return exe, server_py, cfg


def _topology():
    return HardwareTopology(
        devices=[
            GpuDeviceInfo(
                index=0, name='RTX A5000', uuid='GPU-aaa', vendor='NVIDIA',
                driver_mode='WDDM', vram_total_mib=23028, vram_free_mib=22000,
                display_active=False, is_tcc=False,
            ),
            GpuDeviceInfo(
                index=1, name='RTX A5000', uuid='GPU-bbb', vendor='NVIDIA',
                driver_mode='TCC', vram_total_mib=23028, vram_free_mib=22000,
                display_active=False, is_tcc=True,
            ),
        ],
        is_simulated=True,
    )


def test_detect_strata_terminal_and_legacy(tmp_path):
    cmd, _py, _script, _cfg = _make_terminal(tmp_path)
    info = strata.detect_strata(str(cmd))
    assert info['installed'] is True
    assert info['mode'] == 'terminal'
    assert info['version'] == '0.2.44'
    assert info['executable'] == str(cmd)

    exe, server_py, _lcfg = _make_legacy(tmp_path)
    linfo = strata.detect_strata(str(exe))
    assert linfo['installed'] is True
    assert linfo['mode'] == 'legacy'
    assert linfo['version'] == '0.1.94'
    assert linfo['server_script'] == str(server_py)


def test_build_strata_command_terminal_resolves_python(tmp_path, monkeypatch):
    cmd, py_exe, script, cfg = _make_terminal(tmp_path)
    monkeypatch.setattr(strata.model_server, 'lan_enabled', lambda: True)
    profile = ModelProfile(
        id='qwen-strata',
        name='Qwen Strata',
        weights_path='',
        provider_type='strata',
        strata_executable=str(cmd),
        strata_config=str(cfg),
        strata_host='127.0.0.1',
        strata_port=9393,
    )
    argv, env, cwd, warnings = strata.build_strata_command(profile)
    assert warnings == []
    assert argv[0] == str(py_exe)
    assert argv[1] == str(script)
    assert argv[2:4] == ['serve', '--profile']
    assert argv[4] == str(cfg)
    assert '--host' in argv and argv[argv.index('--host') + 1] == '0.0.0.0'
    assert '--port' in argv and argv[argv.index('--port') + 1] == '9393'
    assert env['PYTHONUTF8'] == '1'
    assert env['PYTHONNOUSERSITE'] == '1'
    assert env['PYTHONPATH'] == ''
    assert cwd == str(cfg.parent)

    # Local-only toggle must bind to 127.0.0.1
    monkeypatch.setattr(strata.model_server, 'lan_enabled', lambda: False)
    argv_local, _, _, _ = strata.build_strata_command(profile)
    assert argv_local[argv_local.index('--host') + 1] == '127.0.0.1'


def test_build_strata_command_explicit_gpu_pinning_and_legacy(tmp_path, monkeypatch):
    exe, server_py, cfg = _make_legacy(tmp_path)
    monkeypatch.setattr(strata.model_server, 'lan_enabled', lambda: False)
    top = _topology()
    profile = ModelProfile(
        id='legacy-strata',
        name='Legacy Strata',
        weights_path='',
        provider_type='strata',
        strata_executable=str(exe),
        strata_config=str(cfg),
        strata_port=9400,
        gpu_selection_policy='explicit_uuid_list',
        explicit_gpu_uuids=['GPU-bbb'],
    )
    argv, env, _cwd, _w = strata.build_strata_command(profile, assigned_gpus=[top.devices[1]])
    assert argv[1] == str(server_py)
    assert argv[argv.index('--engine') + 1] == 'strata'
    assert argv[argv.index('--config') + 1] == str(cfg)
    assert env['CUDA_VISIBLE_DEVICES'] == 'GPU-bbb'


def test_parse_strata_log():
    log = (
        'loading 23.42 GiB experts...\n'
        'ready: http://127.0.0.1:9393\n'
        'generated 80 tokens (70.4 tok/s) · expert cache 92.2% hit\n'
    )
    parsed = strata.parse_strata_log(log)
    assert parsed['ready'] is True
    assert parsed['ready_url'] == 'http://127.0.0.1:9393'
    assert parsed['tok_s'] == 70.4
    assert parsed['cache_hit_pct'] == 92.2
    assert parsed['errors'] == []

    err = strata.parse_strata_log('ERROR: cuda out of memory allocating 4 GiB\n')
    assert err['errors']


def test_schema_validation_and_compatibility(tmp_path):
    _cmd, _py, _script, cfg = _make_terminal(tmp_path)
    profile = ModelProfile(
        id='strata-ok',
        name='Strata OK',
        weights_path='',
        provider_type='strata',
        strata_config=str(cfg),
        strata_host='0.0.0.0',
        strata_port=9393,
    )
    assert profile.effective_endpoint == 'http://127.0.0.1:9393/v1'
    validate_registry('model_profiles.yaml', [profile.to_dict()])
    validate_profile(profile, [])

    bad = profile.to_dict()
    bad['strata_port'] = 70000
    with pytest.raises(ValueError, match='strata_port'):
        validate_registry('model_profiles.yaml', [bad])

    top = _topology()
    ev = compatibility_evaluator.evaluate(profile, top)
    assert ev.can_run is True
    assert ev.transport_mode == 'Strata'
    assert ev.status in (CompatibilityStatus.COMPATIBLE, CompatibilityStatus.COMPATIBLE_WITH_WARNING)

    missing_cfg = ModelProfile(id='strata-nocfg', name='NoCfg', weights_path='', provider_type='strata', strata_config='')
    ev_bad = compatibility_evaluator.evaluate(missing_cfg, top)
    assert ev_bad.can_run is False


def test_strata_not_compiled_into_llama_swap(tmp_path):
    _cmd, _py, _script, cfg = _make_terminal(tmp_path)
    profile = ModelProfile(id='strata-only', name='Strata Only', weights_path='', provider_type='strata', strata_config=str(cfg))
    with pytest.raises(ValueError):
        compile_swap([profile], _topology(), None, 'llama-server.exe', path=tmp_path / 'swap.yaml')
