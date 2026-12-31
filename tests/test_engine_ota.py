"""Tests for unified OTA Engine Update Manager (llama.cpp, llama-swap, seppia, Strata)."""
from pathlib import Path
from src import engine_updates
from src.config import config


def _fake_releases(url):
    if 'llama.cpp' in url:
        return [{
            'tag_name': 'b14000',
            'draft': False,
            'html_url': 'https://example.com/llama/b14000',
            'assets': [
                {'name': 'llama-b14000-bin-win-cuda-13.5-x64.zip', 'browser_download_url': 'https://example.com/llama.zip', 'size': 100},
                {'name': 'cudart-llama-bin-win-cuda-13.5-x64.zip', 'browser_download_url': 'https://example.com/cudart.zip', 'size': 50},
            ],
        }]
    if 'llama-swap' in url:
        return [{
            'tag_name': 'v290',
            'draft': False,
            'prerelease': False,
            'html_url': 'https://example.com/swap/v290',
            'assets': [
                {'name': 'llama-swap_290_windows_amd64.zip', 'browser_download_url': 'https://example.com/swap.zip', 'size': 20},
            ],
        }]
    if 'seppia' in url:
        return [{
            'tag_name': 'v0.9.0',
            'draft': False,
            'html_url': 'https://example.com/seppia/v0.9.0',
            'assets': [
                {'name': 'seppia-windows-x86_64-cu134.zip', 'browser_download_url': 'https://example.com/seppia.zip', 'size': 80},
            ],
        }]
    if 'Strata' in url:
        return [{
            'tag_name': 'v0.2.45',
            'draft': False,
            'prerelease': False,
            'html_url': 'https://example.com/strata/v0.2.45',
            'assets': [
                {'name': 'install.ps1', 'browser_download_url': 'https://example.com/install.ps1', 'size': 10},
                {'name': 'strata-control-0.1.97-windows-x86_64.zip', 'browser_download_url': 'https://example.com/ctrl.zip', 'size': 60},
            ],
        }]
    return []


def test_pick_strata_extracts_build_version_and_ps1():
    rows = _fake_releases('https://api.github.com/repos/Niko1221/Strata/releases')
    picked = engine_updates.pick_strata(rows)
    assert picked is not None
    assert picked['component'] == engine_updates.STRATA
    assert picked['tag'] == 'v0.2.45'
    assert picked['build_version'] == '0.1.97'
    assert picked['label'] == 'v0.2.45 (0.1.97)'
    assert picked['asset']['name'] == 'install.ps1'


def test_check_updates_all_four_engines():
    current = {
        'cuda_major': 13,
        'cuda_major_hint': 13,
        engine_updates.LLAMA: {'path': Path('llama-server.exe'), 'version': {'build': 13644, 'label': 'b13644'}, 'installed': True},
        engine_updates.SWAP: {'path': Path('llama-swap.exe'), 'version': {'build': 290, 'label': 'v290'}, 'installed': True},
        engine_updates.SEPPIA: {'path': Path('seppia.exe'), 'version': {'tag': 'v0.8.3', 'label': 'v0.8.3'}, 'installed': True},
        engine_updates.STRATA: {'path': None, 'version': None, 'installed': False},
    }
    updates = engine_updates.check_updates(current, fetch=_fake_releases)
    assert set(updates.keys()) == set(engine_updates.ALL_COMPONENTS)
    assert updates[engine_updates.LLAMA]['update'] is True
    assert updates[engine_updates.SWAP]['update'] is False
    assert updates[engine_updates.SEPPIA]['update'] is True
    assert updates[engine_updates.STRATA]['installed'] is False
    assert updates[engine_updates.STRATA]['update'] is False
    assert updates[engine_updates.STRATA]['can_install'] is True

    # Installed older Strata should flag update=True
    current[engine_updates.STRATA] = {'path': Path('strata.cmd'), 'version': {'tag': '0.1.96', 'label': '0.1.96'}, 'installed': True}
    updates2 = engine_updates.check_updates(current, fetch=_fake_releases)
    assert updates2[engine_updates.STRATA]['update'] is True
    assert updates2[engine_updates.STRATA]['can_install'] is False


def test_engine_update_manager_check_and_install(monkeypatch):
    mgr = engine_updates.EngineUpdateManager()
    events = []
    mgr.subscribe(lambda state, data: events.append((state, len(data.get('available_updates') or {}))))

    fake_current = {
        'cuda_major': 13,
        'cuda_major_hint': 13,
        engine_updates.LLAMA: {'path': Path('llama-server.exe'), 'version': {'build': 13644, 'label': 'b13644'}, 'installed': True},
        engine_updates.SWAP: {'path': Path('llama-swap.exe'), 'version': {'build': 290, 'label': 'v290'}, 'installed': True},
        engine_updates.SEPPIA: {'path': Path('seppia.exe'), 'version': {'tag': 'v0.9.0', 'label': 'v0.9.0'}, 'installed': True},
        engine_updates.STRATA: {'path': None, 'version': None, 'installed': False},
    }
    monkeypatch.setattr(engine_updates, 'installed', lambda runner=None: fake_current)

    snap = mgr.check_updates(background=False, fetch=_fake_releases)
    assert snap['state'] == engine_updates.EngineUpdateState.AVAILABLE
    assert list(snap['available_updates'].keys()) == [engine_updates.LLAMA]
    assert list(snap['missing_components'].keys()) == [engine_updates.STRATA]
    assert events[-1] == (engine_updates.EngineUpdateState.AVAILABLE, 1)

    called = []
    def fake_install(cur, upd, comps, progress=None):
        called.extend(comps)
        if progress:
            progress('llama.cpp', 100, 100)
        fake_current[engine_updates.LLAMA] = {'path': Path('llama-server.exe'), 'version': {'build': 14000, 'label': 'b14000'}, 'installed': True}
        return Path('active-new')

    res = mgr.install_components([engine_updates.LLAMA], background=False, installer=fake_install, fetch=_fake_releases)
    assert res['Success'] is True
    assert called == [engine_updates.LLAMA]
    assert mgr.state == engine_updates.EngineUpdateState.DONE
    assert mgr.get_status_dict()['available_updates'] == {}


def test_engine_update_config_defaults():
    assert 'engine_update_check' in config._data
    assert 'engine_update_auto_install' in config._data
    assert 'engine_update_interval_hours' in config._data
    assert isinstance(config.get('engine_update_check'), bool)
    assert config.get('engine_update_auto_install') is True


def test_engine_update_manager_auto_install(monkeypatch):
    mgr = engine_updates.EngineUpdateManager()
    fake_current = {
        'cuda_major': 13,
        'cuda_major_hint': 13,
        engine_updates.LLAMA: {'path': Path('llama-server.exe'), 'version': {'build': 13644, 'label': 'b13644'}, 'installed': True},
        engine_updates.SWAP: {'path': Path('llama-swap.exe'), 'version': {'build': 290, 'label': 'v290'}, 'installed': True},
        engine_updates.SEPPIA: {'path': Path('seppia.exe'), 'version': {'tag': 'v0.9.0', 'label': 'v0.9.0'}, 'installed': True},
        engine_updates.STRATA: {'path': None, 'version': None, 'installed': False},
    }
    monkeypatch.setattr(engine_updates, 'installed', lambda runner=None: fake_current)
    installed_list = []

    def fake_install(cur, upd, comps, progress=None):
        installed_list.extend(comps)
        fake_current[engine_updates.LLAMA] = {'path': Path('llama-server.exe'), 'version': {'build': 14000, 'label': 'b14000'}, 'installed': True}
        return Path('active-auto')

    snap = mgr.check_updates(background=False, fetch=_fake_releases, auto_install=True, installer=fake_install)
    assert installed_list == [engine_updates.LLAMA]
    assert snap['state'] == engine_updates.EngineUpdateState.DONE
    assert snap['available_updates'] == {}


def test_find_seppia_prefers_runtime_dir_over_bundled(tmp_path, monkeypatch):
    from src.engines import seppia
    bundled = tmp_path / 'bundled' / 'seppia'
    managed = tmp_path / 'managed' / 'active-1' / 'seppia'
    bundled.mkdir(parents=True)
    managed.mkdir(parents=True)
    b_exe = bundled / seppia.SEPPIA_EXE
    m_exe = managed / seppia.SEPPIA_EXE
    b_exe.write_bytes(b'old')
    m_exe.write_bytes(b'new')

    monkeypatch.setattr(seppia.config, 'get', lambda k, d=None: '' if k == 'seppia_executable' else d)
    monkeypatch.setattr(seppia.model_server, 'bundled_runtime_dir', lambda: bundled.parent)
    monkeypatch.setattr(seppia.model_server, 'runtime_dir', lambda: managed.parent)

    assert seppia.find_seppia_executable() == m_exe
