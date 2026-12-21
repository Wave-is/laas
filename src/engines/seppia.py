"""Seppia (and empatraai/seppia --vram-budget fork) engine adapter, CLI/env builder, and log parser."""
import json
import os
from pathlib import Path
import re
import shutil
import urllib.request

from .base import BaseEngine
from .. import gguf, model_server
from ..config import config
from ..i18n import tr
from ..paths import data_dir

SEPPIA_EXE = 'seppia.exe' if os.name == 'nt' else 'seppia'
SEPPIA_CTX_CHOICES = ('32768', '65536', '131072', '262144', '1048576', 'auto')
SEPPIA_VRAM_BUDGETS = ('auto', '6gb', '8gb', '12gb', '16gb', '24gb', 'off')
SEPPIA_KV_QUANTS = ('seal2', 'seal3', 'seal4', 'fp8', 'int8', 'bf16')
SEPPIA_DRAFTERS = ('none', 'auto', 'mtp', 'dflash2', 'dspark', 'hybrid')
SEPPIA_VISION_MODES = ('off', 'auto', 'on')

SEPPIA_PRESETS = {
    'vram_8gb': {
        'label': tr('8 ГБ VRAM (128K + DFlash2 + 6GB budget)'),
        'hint': tr('При бюджете 6gb фактическое потребление VRAM вместе с ОС составляет ~7.5 ГБ; требуется ~20–28 ГБ свободной RAM.'),
        'params': {
            'context': 131072,
            'seppia_ctx_auto': False,
            'seppia_vram_budget': '6gb',
            'seppia_kv_quant': 'seal2',
            'seppia_embed_host': True,
            'seppia_drafter': 'dflash2',
            'seppia_vision_mode': 'off',
            'vision': False,
            'seppia_temperature': 1.0,
            'seppia_top_p': 0.95,
        },
    },
    'vram_12_16gb': {
        'label': tr('12–16 ГБ VRAM (128K–256K)'),
        'hint': tr('Автоматический бюджет VRAM с переносом n-gram в pinned RAM и DFlash2.'),
        'params': {
            'context': 131072,
            'seppia_ctx_auto': False,
            'seppia_vram_budget': 'auto',
            'seppia_kv_quant': 'seal2',
            'seppia_embed_host': True,
            'seppia_drafter': 'dflash2',
            'seppia_temperature': 1.0,
            'seppia_top_p': 0.95,
        },
    },
    'vram_24gb_plus': {
        'label': tr('24 ГБ+ VRAM (1M контекст)'),
        'hint': tr('Максимальный контекст 1M токенов без жёсткого ограничения VRAM.'),
        'params': {
            'context': 1048576,
            'seppia_ctx_auto': False,
            'seppia_vram_budget': 'off',
            'seppia_kv_quant': 'seal2',
            'seppia_embed_host': True,
            'seppia_drafter': 'dflash2',
            'seppia_temperature': 1.0,
            'seppia_top_p': 0.95,
        },
    },
}

_READY_RE = re.compile(r'\bready\s+in\s+([^\r\n]+)', re.I)
_PINNED_LAYERS_RE = re.compile(r'(\d+)\s+layers?\s+(?:in|to|on)\s+pinned(?:\s+host)?\s+ram', re.I)
_REUSED_RE = re.compile(r'\breused=(\d+)\b')
_PREFILLED_RE = re.compile(r'\bprefilled=(\d+)\b')
_ACCEPT_RE = re.compile(r'\baccept=([^\s,;\r\n]+)')
_TOK_S_RE = re.compile(r'\btok_s=([0-9]+(?:\.[0-9]+)?)')
_ERROR_PATTERNS = (
    ('unsupported_ggml_type', re.compile(r'unsupported\s+ggml_type[^\r\n]*', re.I)),
    ('oom', re.compile(r'(?:out of memory|cuda\s+out\s+of\s+memory|failed to allocate[^\r\n]*)', re.I)),
    ('cuda_error', re.compile(r'cuda\s+error[^\r\n]*', re.I)),
)


def find_seppia_executable(explicit_path=None):
    """Locate seppia.exe from explicit path, config, engine folders, portable dirs, or PATH."""
    candidates = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    cfg_exe = config.get('seppia_executable')
    if cfg_exe:
        candidates.append(Path(cfg_exe))
    for folder in (
        model_server.bundled_runtime_dir(),
        model_server.runtime_dir(),
        Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs/Local Agent AI Station/engine',
        Path(os.environ.get('ProgramFiles', '')) / 'Local Agent AI Station/engine',
        Path('D:/AI/seppia'),
        Path('C:/AI/seppia'),
        Path('D:/AI/QWEN_LOCAL_STACK_2026'),
    ):
        if folder:
            found = model_server._search(folder, SEPPIA_EXE)
            if found:
                candidates.append(found)
    for cand in candidates:
        try:
            if cand and cand.is_file():
                return cand
        except OSError:
            continue
    which = shutil.which(SEPPIA_EXE) or shutil.which('seppia')
    return Path(which) if which else None


def check_cublas_nearby(seppia_exe):
    """Verify at least one cublasLt64_*.dll exists next to seppia.exe."""
    if not seppia_exe:
        return False, []
    parent = Path(seppia_exe).parent
    if not parent.is_dir():
        return False, []
    dlls = sorted(p.name for p in parent.glob('cublasLt64_*.dll') if p.is_file())
    return bool(dlls), dlls


def validate_gguf_shards(weights_path):
    """Validate GGUF model path and all shards for multi-part models like *-00001-of-00002.gguf."""
    if not weights_path:
        raise ValueError(tr('Путь к файлу модели (.gguf) не задан.'))
    path = Path(model_server.resolve_model_file(str(weights_path)))
    if not path.is_file():
        raise ValueError(tr('Файл модели не найден: {path}', path=path))
    match = gguf.SPLIT_PATTERN.search(path.name)
    if match:
        part, total = int(match.group(1)), int(match.group(2))
        if part != 1:
            raise ValueError(tr('Для многофайловой модели выберите первый шард (-00001-of-{total:05d}.gguf): {name}',
                total=total, name=path.name))
        prefix = path.name[:match.start()]
        missing = []
        for idx in range(1, total + 1):
            shard = path.parent / f'{prefix}-{idx:05d}-of-{total:05d}.gguf'
            if not shard.is_file():
                missing.append(shard.name)
        if missing:
            raise ValueError(tr('Не найдены части многофайловой модели: {shards}', shards=', '.join(missing)))
    return path


def validate_drafter(drafter, drafter_path):
    """Validate speculative drafter directory (especially dflash2 with model.safetensors)."""
    mode = (drafter or 'none').strip().lower()
    if mode not in SEPPIA_DRAFTERS:
        raise ValueError(tr('Неподдерживаемый режим drafter: {mode}', mode=mode))
    if mode != 'dflash2':
        if drafter_path and Path(drafter_path).exists():
            p = Path(drafter_path)
            return p.parent if p.is_file() else p
        return None
    if not drafter_path:
        raise ValueError(tr('Для drafter=dflash2 укажите путь к папке с model.safetensors.'))
    p = Path(drafter_path)
    if p.is_file() and p.name.lower() == 'model.safetensors':
        return p.parent
    if p.is_dir() and (p / 'model.safetensors').is_file():
        return p
    raise ValueError(tr('В папке dflash2 не найден файл model.safetensors: {path}', path=drafter_path))


def check_system_ram_for_seppia(profile, warn_threshold_gb=28.0, min_recommended_gb=24.0):
    """Check free system RAM and active WSL VM when seppia uses pinned host RAM."""
    needs_pinned = bool(getattr(profile, 'seppia_embed_host', False)) or (
        getattr(profile, 'seppia_vram_budget', 'off') not in ('', 'off', None)
    )
    if not needs_pinned:
        return {'ok': True, 'available_gb': None, 'wsl_active': False, 'warning': ''}
    try:
        import psutil
        avail_gb = psutil.virtual_memory().available / (1024 ** 3)
        wsl_active = False
        for proc in psutil.process_iter(['name']):
            name = (proc.info.get('name') or '').lower()
            if name in ('vmmemwsl', 'vmmemwsl.exe', 'vmmem', 'vmmem.exe'):
                wsl_active = True
                break
    except Exception:
        return {'ok': True, 'available_gb': None, 'wsl_active': False, 'warning': ''}

    if avail_gb >= warn_threshold_gb:
        return {'ok': True, 'available_gb': round(avail_gb, 1), 'wsl_active': wsl_active, 'warning': ''}

    if avail_gb < min_recommended_gb:
        msg = tr(
            'Мало свободной оперативной памяти ({avail} ГБ). Для режима seppia с --embed-host / --vram-budget обычно требуется 17–28+ ГБ pinned RAM.',
            avail=f'{avail_gb:.1f}',
        )
    else:
        msg = tr(
            'Свободно {avail} ГБ RAM — на границе для больших моделей seppia (может потребоваться до 28 ГБ pinned RAM).',
            avail=f'{avail_gb:.1f}',
        )
    if wsl_active:
        msg += ' ' + tr('Обнаружен активный процесс vmmemWSL: при нехватке памяти выполните wsl --shutdown.')
    return {'ok': False, 'available_gb': round(avail_gb, 1), 'wsl_active': wsl_active, 'warning': msg}


def resolve_qcache_dir(profile, exe_path=None):
    """Resolve SEPPIA_QCACHE_DIR next to seppia.exe when writable, else under Station data_dir."""
    explicit = (getattr(profile, 'seppia_qcache_dir', '') or '').strip()
    if explicit:
        return Path(explicit)
    if exe_path:
        candidate = Path(exe_path).parent / 'qcache'
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / '.write_probe'
            probe.write_text('ok', encoding='ascii')
            probe.unlink()
            return candidate
        except OSError:
            pass
    fallback = data_dir() / 'seppia' / 'qcache'
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def seppia_bind_host(profile) -> str:
    """Bind address for seppia.exe: follows global LAN access toggle (0.0.0.0 when LAN enabled, 127.0.0.1 when local-only)."""
    raw = (getattr(profile, 'seppia_host', '') or '').strip()
    if raw and raw not in ('127.0.0.1', 'localhost', '::1', '0.0.0.0', '::'):
        return raw
    return '0.0.0.0' if model_server.lan_enabled() else '127.0.0.1'


def seppia_local_host(host=None) -> str:
    """Connectable loopback host for local HTTP checks and local agents (never 0.0.0.0/::)."""
    h = (host or '127.0.0.1').strip()
    if h in ('0.0.0.0', '::', '', '::1'):
        return '127.0.0.1'
    return h


def build_seppia_command(profile, executable=None, weights_path=None, assigned_gpus=None):
    """Build (argv, env, warnings) for launching seppia.exe from a ModelProfile."""
    exe = find_seppia_executable(executable or getattr(profile, 'seppia_executable', ''))
    if not exe or not exe.is_file():
        raise ValueError(tr('Не найден seppia.exe. Укажите путь к исполняемому файлу в профиле модели.'))

    warnings = []
    has_cublas, _ = check_cublas_nearby(exe)
    if not has_cublas:
        warnings.append(tr('Рядом с {exe} не найден cublasLt64_*.dll — убедитесь, что CUDA runtime библиотеки лежат в этой папке.', exe=exe.name))

    first_shard = validate_gguf_shards(weights_path or profile.weights_path)
    drafter = (getattr(profile, 'seppia_drafter', 'none') or 'none').strip().lower()
    drafter_dir = validate_drafter(drafter, getattr(profile, 'seppia_drafter_path', ''))

    host = seppia_bind_host(profile)
    port = int(getattr(profile, 'seppia_port', 8080) or 8080)
    explicit_uuids = list(getattr(profile, 'explicit_gpu_uuids', None) or [])
    pin_uuids = (getattr(profile, 'gpu_selection_policy', '') == 'explicit_uuid_list') and bool(explicit_uuids)
    assigned_uuids = [
        str(g.uuid)
        for g in (assigned_gpus or [])
        if getattr(g, 'vendor', '') == 'NVIDIA' and str(getattr(g, 'uuid', '')).startswith('GPU-')
    ]
    pinned_uuids = explicit_uuids if pin_uuids else assigned_uuids
    device = 0 if pinned_uuids else int(getattr(profile, 'seppia_device', 0) or 0)
    ctx_val = 'auto' if getattr(profile, 'seppia_ctx_auto', False) else str(int(profile.context or 131072))
    kv_quant = (getattr(profile, 'seppia_kv_quant', 'seal2') or 'seal2').strip().lower()
    vram_budget = (getattr(profile, 'seppia_vram_budget', 'auto') or 'auto').strip().lower()
    temperature = getattr(profile, 'seppia_temperature', 1.0)
    top_p = getattr(profile, 'seppia_top_p', 0.95)
    vision_mode = (getattr(profile, 'seppia_vision_mode', 'off') or 'off').strip().lower()

    argv = [
        str(exe),
        'serve',
        str(first_shard),
        '--no-banner',
        '--model-id', profile.backend_model_id,
        '--host', host,
        '--port', str(port),
        '--device', str(device),
        '--ctx', ctx_val,
        '--quant', f'kv={kv_quant}',
        '--temperature', str(temperature),
        '--top-p', str(top_p),
    ]
    if vram_budget and vram_budget != 'off':
        argv += ['--vram-budget', vram_budget]
    if getattr(profile, 'seppia_embed_host', False):
        argv.append('--embed-host')
    if drafter and drafter != 'none':
        argv += ['--drafter', drafter]
        if drafter_dir:
            argv += ['--drafter-path', str(drafter_dir)]

    if vision_mode == 'on':
        mmproj = model_server.resolve_model_file(profile.mmproj_path) if profile.mmproj_path else None
        if mmproj and Path(mmproj).is_file():
            argv += ['--vision', 'on', '--vision-path', str(Path(mmproj))]
        else:
            argv += ['--vision', 'on']
    elif vision_mode in ('off', 'auto'):
        argv += ['--vision', vision_mode]

    qcache = resolve_qcache_dir(profile, exe)
    env = {
        'SEPPIA_QCACHE_DIR': str(qcache),
        'SEPPIA_INDEXER_BUDGET': str(int(getattr(profile, 'seppia_indexer_budget', 1024) or 1024)),
    }
    if pinned_uuids:
        env['CUDA_VISIBLE_DEVICES'] = ','.join(str(u) for u in pinned_uuids)
    return argv, env, warnings


def parse_seppia_log(text):
    """Extract readiness timing, pinned RAM layers, prefix-cache metrics, and known errors from seppia logs."""
    if not text:
        return {
            'ready': False, 'ready_in': None, 'pinned_layers': None, 'errors': [],
            'reused': None, 'prefilled': None, 'accept': None, 'tok_s': None, 'cache_hit_pct': None,
        }
    ready_match = None
    for match in _READY_RE.finditer(text):
        ready_match = match.group(1).strip()
    pinned_match = None
    for match in _PINNED_LAYERS_RE.finditer(text):
        pinned_match = int(match.group(1))
    reused = None
    for match in _REUSED_RE.finditer(text):
        reused = int(match.group(1))
    prefilled = None
    for match in _PREFILLED_RE.finditer(text):
        prefilled = int(match.group(1))
    accept = None
    for match in _ACCEPT_RE.finditer(text):
        accept = match.group(1).strip()
    tok_s = None
    for match in _TOK_S_RE.finditer(text):
        tok_s = float(match.group(1))
    cache_hit_pct = None
    if reused is not None and prefilled is not None and (reused + prefilled) > 0:
        cache_hit_pct = round(100.0 * reused / (reused + prefilled), 1)
    elif reused is not None and reused > 0:
        cache_hit_pct = 100.0
    errors = []
    for _, pattern in _ERROR_PATTERNS:
        for match in pattern.finditer(text):
            line = match.group(0).strip()
            if line and line not in errors:
                errors.append(line)
    return {
        'ready': ready_match is not None,
        'ready_in': ready_match,
        'pinned_layers': pinned_match,
        'reused': reused,
        'prefilled': prefilled,
        'accept': accept,
        'tok_s': tok_s,
        'cache_hit_pct': cache_hit_pct,
        'errors': errors[-5:],
    }


class SeppiaEngine(BaseEngine):
    """HTTP adapter for a running seppia server (OpenAI /v1/models, /v1/chat/completions, /v1/responses, /v1/messages)."""

    def __init__(self, base_url='http://127.0.0.1:8080'):
        self.base_url = self._normalize_base(base_url)
        self._active_model = None
        self.last_error = None

    @staticmethod
    def _normalize_base(url):
        cleaned = (url or 'http://127.0.0.1:8080').rstrip('/')
        if cleaned.endswith('/v1'):
            cleaned = cleaned[:-3]
        return cleaned

    def request(self, path, payload=None, timeout=3, method=None):
        data = json.dumps(payload).encode('utf-8') if payload is not None else None
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers={'Content-Type': 'application/json'},
            method=method,
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f'HTTP {response.status}')
            raw = response.read()
            return json.loads(raw) if raw else {}

    def is_online(self):
        try:
            payload = self.request('/v1/models', timeout=2)
            ok = isinstance(payload.get('data'), list)
            if not ok:
                self._active_model = None
            return ok
        except Exception as exc:
            self.last_error = str(exc)
            self._active_model = None
            return False

    def list_models(self):
        try:
            return [m['id'] for m in self.request('/v1/models', timeout=3).get('data', []) if isinstance(m, dict) and m.get('id')]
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
        self.last_error = tr('Модель «{model_id}» не найдена на сервере seppia', model_id=model_id)
        return False

    def unload_models(self):
        self._active_model = None
        return True

    def get_status(self):
        online = self.is_online()
        return {
            'name': 'seppia',
            'online': online,
            'url': self.base_url,
            'active_model': self.get_active_model() if online else None,
            'error': self.last_error,
        }
