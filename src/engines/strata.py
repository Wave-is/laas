"""Strata (Niko1221/Strata) engine adapter, detection, CLI/env builder, and log parser.

Supports both:
- Official Strata Terminal (`%LOCALAPPDATA%\\Strata\\terminal\\current\\bin\\strata.cmd`),
- Legacy checkout (`<Strata>\\serve\\server.py --engine strata`).

Honest detection only: if Strata is not installed, `detect_strata()` reports `installed=False`
and points the user to the official GitHub releases page.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import urllib.request

from .base import BaseEngine
from .. import model_server
from ..config import config
from ..i18n import tr

STRATA_RELEASES_URL = 'https://github.com/Niko1221/Strata/releases/latest'

_READY_RE = re.compile(r'\bready:\s*(https?://[^\s\r\n]+)', re.I)
_TOK_S_RE = re.compile(r'\(\s*([0-9]+(?:\.[0-9]+)?)\s*tok/s\s*\)', re.I)
_THINK_TOK_S_RE = re.compile(r'\b([0-9]+(?:\.[0-9]+)?)\s*tok/s\b', re.I)
_CACHE_HIT_RE = re.compile(r'expert\s+cache\s+([0-9]+(?:\.[0-9]+)?)\s*%\s*hit', re.I)
_ERROR_PATTERNS = (
    ('oom', re.compile(r'(?:out of memory|cuda\s+out\s+of\s+memory|failed to allocate[^\r\n]*)', re.I)),
    ('error', re.compile(r'(?:^|\n)\s*(?:error|traceback|fatal)[:\s][^\r\n]*', re.I)),
)


def _terminal_candidates():
    out = []
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA')
        if local:
            out.append(Path(local) / 'Strata' / 'terminal' / 'current' / 'bin' / 'strata.cmd')
    else:
        out.append(Path.home() / '.local' / 'share' / 'strata' / 'terminal' / 'current' / 'bin' / 'strata')
    which = shutil.which('strata') or shutil.which('strata.cmd')
    if which:
        out.append(Path(which))
    return out


def _legacy_dirs():
    dirs = []
    cfg_dir = (config.get('strata_dir') or '').strip() if hasattr(config, 'get') else ''
    if cfg_dir:
        dirs.append(Path(cfg_dir))
    if os.name == 'nt':
        dirs.append(Path('C:/AI/Strata'))
        dirs.append(Path('D:/AI/Strata'))
    return dirs


def find_strata_executable(explicit_path=None):
    """Locate Strata Terminal (`strata.cmd` / `strata`) or explicit executable path."""
    candidates = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    candidates.extend(_terminal_candidates())
    for d in _legacy_dirs():
        candidates.append(d / 'engine' / ('strata.exe' if os.name == 'nt' else 'strata'))
    seen = set()
    for path in candidates:
        try:
            key = str(path).lower()
            if key in seen:
                continue
            seen.add(key)
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def find_strata_configs():
    """Return discovered Strata run-config JSON paths (without modifying anything)."""
    found = []
    seen = set()
    for d in _legacy_dirs():
        if not d.is_dir():
            continue
        try:
            for item in sorted(d.glob('strata-*.json')):
                key = str(item).lower()
                if key not in seen and item.is_file():
                    seen.add(key)
                    found.append(str(item))
        except OSError:
            continue
    return found


def detect_strata(explicit_path=None):
    """Inspect local Strata installation honestly."""
    exe = find_strata_executable(explicit_path)
    mode = 'none'
    server_script = ''
    version = ''
    if exe:
        name = exe.name.lower()
        if name in ('strata.cmd', 'strata') and 'engine' not in [p.lower() for p in exe.parts[-3:]]:
            mode = 'terminal'
            ver_file = exe.parent.parent / 'VERSION'
            if ver_file.is_file():
                try:
                    version = ver_file.read_text(encoding='utf-8', errors='replace').strip()
                except OSError:
                    pass
        else:
            # Legacy engine binary: check sibling serve/server.py
            root = exe.parent.parent
            script = root / 'serve' / 'server.py'
            if script.is_file():
                mode = 'legacy'
                server_script = str(script)
            build_json = exe.parent / 'BUILD.json'
            if build_json.is_file():
                try:
                    version = str(json.loads(build_json.read_text(encoding='utf-8')).get('version', ''))
                except Exception:
                    pass
    if mode == 'none':
        for d in _legacy_dirs():
            script = d / 'serve' / 'server.py'
            if script.is_file():
                mode = 'legacy'
                server_script = str(script)
                if not exe:
                    eng = d / 'engine' / ('strata.exe' if os.name == 'nt' else 'strata')
                    if eng.is_file():
                        exe = eng
                break
    return {
        'installed': mode != 'none',
        'mode': mode,
        'executable': str(exe) if exe else '',
        'server_script': server_script,
        'version': version,
        'configs': find_strata_configs(),
        'releases_url': STRATA_RELEASES_URL,
    }


def strata_bind_host(profile) -> str:
    """Bind address for Strata: follows global LAN access toggle (0.0.0.0 when LAN enabled, 127.0.0.1 when local-only)."""
    raw = (getattr(profile, 'strata_host', '') or '').strip()
    if raw and raw not in ('127.0.0.1', 'localhost', '::1', '0.0.0.0', '::'):
        return raw
    return '0.0.0.0' if model_server.lan_enabled() else '127.0.0.1'


def strata_local_host(host=None) -> str:
    """Connectable loopback host for local HTTP checks and local agents (never 0.0.0.0/::)."""
    h = (host or '127.0.0.1').strip()
    if h in ('0.0.0.0', '::', '', '::1'):
        return '127.0.0.1'
    return h


def build_strata_command(profile, executable=None, assigned_gpus=None):
    """Build (argv, env, cwd, warnings) for launching Strata from a ModelProfile."""
    explicit = executable or getattr(profile, 'strata_executable', '') or ''
    info = detect_strata(explicit)
    if not info['installed']:
        raise ValueError(tr('Strata не установлена. Установите официальный релиз ({url}) или укажите путь к strata.cmd / strata.exe.', url=STRATA_RELEASES_URL))

    cfg_path = (getattr(profile, 'strata_config', '') or '').strip()
    if not cfg_path:
        raise ValueError(tr('Не указан файл конфигурации Strata (.json) в профиле модели.'))
    cfg = Path(cfg_path)
    if not cfg.is_file():
        raise ValueError(tr('Файл конфигурации Strata не найден: {path}', path=cfg_path))

    bind_host = strata_bind_host(profile)
    port = int(getattr(profile, 'strata_port', 9393) or 9393)
    warnings = []

    if info['mode'] == 'terminal':
        exe_path = Path(info['executable'])
        env = {'PYTHONUTF8': '1'}
        # supervisor.start() rejects .cmd/.bat/.ps1 wrappers: invoke the bundled Python + strata.py directly.
        if exe_path.suffix.lower() in ('.cmd', '.bat'):
            root = exe_path.parent if (exe_path.parent / 'strata.py').is_file() else exe_path.parent.parent
            script = root / 'strata.py'
            if not script.is_file():
                raise ValueError(tr('Не найден strata.py рядом с {path}. Проверьте установку Strata Terminal.', path=str(exe_path)))
            bundled_py = root / 'python' / ('python.exe' if os.name == 'nt' else 'python')
            venv_py = root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
            override_py = os.environ.get('STRATA_PYTHON', '').strip()
            if override_py and Path(override_py).is_file():
                py_exe = override_py
            elif bundled_py.is_file():
                py_exe = str(bundled_py)
                env.update({'PYTHONNOUSERSITE': '1', 'PYTHONHOME': '', 'PYTHONPATH': ''})
            elif venv_py.is_file():
                py_exe = str(venv_py)
            else:
                import sys
                py_exe = sys.executable if not getattr(sys, 'frozen', False) else (shutil.which('python') or 'python')
            argv = [py_exe, str(script), 'serve', '--profile', str(cfg), '--host', bind_host, '--port', str(port)]
        else:
            argv = [str(exe_path), 'serve', '--profile', str(cfg), '--host', bind_host, '--port', str(port)]
        cwd = str(cfg.parent)
    else:
        import sys
        py = sys.executable if not getattr(sys, 'frozen', False) else (shutil.which('python') or 'python')
        script = info['server_script']
        argv = [py, script, '--engine', 'strata', '--config', str(cfg), '--host', bind_host, '--port', str(port)]
        cwd = str(Path(script).parent.parent)
        env = {'PYTHONUTF8': '1'}

    if assigned_gpus:
        nv_uuids = [
            str(g.uuid) for g in assigned_gpus
            if getattr(g, 'vendor', '') == 'NVIDIA' and str(getattr(g, 'uuid', '')).startswith('GPU-')
        ]
        # Respect explicit single/subset pinning; leave unset when all NVIDIA cards are already in the config.
        if nv_uuids and getattr(profile, 'gpu_selection_policy', '') == 'explicit_uuid_list':
            env['CUDA_VISIBLE_DEVICES'] = ','.join(nv_uuids)
    return argv, env, cwd, warnings


def parse_strata_log(text):
    """Extract readiness, tok/s, expert-cache hit rate, and errors from Strata logs."""
    if not text:
        return {'ready': False, 'ready_url': None, 'tok_s': None, 'cache_hit_pct': None, 'errors': []}
    ready_url = None
    for m in _READY_RE.finditer(text):
        ready_url = m.group(1).strip()
    tok_s = None
    for m in _TOK_S_RE.finditer(text):
        tok_s = float(m.group(1))
    if tok_s is None:
        for m in _THINK_TOK_S_RE.finditer(text):
            tok_s = float(m.group(1))
    cache_hit_pct = None
    for m in _CACHE_HIT_RE.finditer(text):
        cache_hit_pct = float(m.group(1))
    errors = []
    for _kind, pat in _ERROR_PATTERNS:
        for m in pat.finditer(text):
            line = m.group(0).strip()
            if line and line not in errors:
                errors.append(line[:240])
    return {
        'ready': bool(ready_url),
        'ready_url': ready_url,
        'tok_s': tok_s,
        'cache_hit_pct': cache_hit_pct,
        'errors': errors[-5:],
    }


class StrataEngine(BaseEngine):
    """Lightweight HTTP client for an OpenAI-compatible Strata server."""

    def __init__(self, base_url='http://127.0.0.1:9393'):
        cleaned = (base_url or 'http://127.0.0.1:9393').rstrip('/')
        if cleaned.endswith('/v1'):
            cleaned = cleaned[:-3]
        self.base_url = cleaned
        self._active_model = None
        self.last_error = None

    def is_online(self, timeout=1.5):
        try:
            with urllib.request.urlopen(self.base_url + '/v1/models', timeout=timeout) as resp:
                ok = 200 <= resp.status < 300
                if not ok:
                    self._active_model = None
                return ok
        except Exception as exc:
            self.last_error = str(exc)
            self._active_model = None
            return False

    def list_models(self, timeout=2.0):
        try:
            with urllib.request.urlopen(self.base_url + '/v1/models', timeout=timeout) as resp:
                data = json.loads(resp.read() or b'{}')
                return [str(m.get('id')) for m in (data.get('data') or []) if isinstance(m, dict) and m.get('id')]
        except Exception as exc:
            self.last_error = str(exc)
            return []

    def get_active_model(self):
        models = self.list_models()
        if not models:
            return None
        if self._active_model in models:
            return self._active_model
        return models[0]

    def switch_model(self, model_id, timeout=30):
        models = self.list_models()
        if model_id in models:
            self._active_model = model_id
            self.last_error = None
            return True
        self.last_error = tr('Модель «{model_id}» не найдена на сервере Strata', model_id=model_id)
        return False

    def unload_models(self):
        self._active_model = None
        return True

    def get_status(self):
        online = self.is_online()
        return {
            'name': 'strata',
            'online': online,
            'url': self.base_url,
            'active_model': self.get_active_model() if online else None,
            'error': self.last_error,
        }
