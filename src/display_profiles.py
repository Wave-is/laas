"""Windows CCD display layout capture, friendly monitor naming, and profile switching."""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
from datetime import datetime, timezone
import logging
import os
import re
from threading import RLock
import time
from typing import Dict, List, Optional, Tuple

from .i18n import tr
from .paths import data_dir
from .storage import atomic_write, read_document

log = logging.getLogger(__name__)

PROFILES_FILE = data_dir() / 'config' / 'display_profiles.yaml'
LAST_MULTI_FILE = data_dir() / 'config' / 'display_last_multi.yaml'

QDC_ALL_PATHS = 1
QDC_ONLY_ACTIVE_PATHS = 2
DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1
DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME = 2
DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1
DISPLAYCONFIG_PATH_ACTIVE = 0x00000001
DISPLAYCONFIG_PATH_MODE_IDX_INVALID = 0xFFFFFFFF

SDC_TOPOLOGY_EXTEND = 0x00000004
SDC_VALIDATE = 0x00000040
SDC_APPLY = 0x00000080
SDC_USE_SUPPLIED_DISPLAY_CONFIG = 0x00000020
SDC_ALLOW_CHANGES = 0x00000400
SDC_SAVE_TO_DATABASE = 0x00000200

ROTATION_TO_DEG = {1: 0, 2: 90, 3: 180, 4: 270}
DEG_TO_ROTATION = {v: k for k, v in ROTATION_TO_DEG.items()}


class LUID(C.Structure):
    _fields_ = [('LowPart', W.DWORD), ('HighPart', W.LONG)]


class Rational(C.Structure):
    _fields_ = [('Numerator', W.UINT), ('Denominator', W.UINT)]


class PathSourceInfo(C.Structure):
    _fields_ = [
        ('adapterId', LUID),
        ('id', W.UINT),
        ('modeInfoIdx', W.UINT),
        ('statusFlags', W.UINT),
    ]


class PathTargetInfo(C.Structure):
    _fields_ = [
        ('adapterId', LUID),
        ('id', W.UINT),
        ('modeInfoIdx', W.UINT),
        ('outputTechnology', W.UINT),
        ('rotation', W.UINT),
        ('scaling', W.UINT),
        ('refreshRate', Rational),
        ('scanLineOrdering', W.UINT),
        ('targetAvailable', W.BOOL),
        ('statusFlags', W.UINT),
    ]


class DisplayConfigPathInfo(C.Structure):
    _fields_ = [
        ('sourceInfo', PathSourceInfo),
        ('targetInfo', PathTargetInfo),
        ('flags', W.UINT),
    ]


class DisplayConfigModeInfo(C.Structure):
    _fields_ = [
        ('infoType', W.UINT),
        ('id', W.UINT),
        ('adapterId', LUID),
        ('payload', C.c_byte * 48),
    ]


class DeviceInfoHeader(C.Structure):
    _fields_ = [
        ('type', W.UINT),
        ('size', W.UINT),
        ('adapterId', LUID),
        ('id', W.UINT),
    ]


class TargetDeviceName(C.Structure):
    _fields_ = [
        ('header', DeviceInfoHeader),
        ('flags', W.UINT),
        ('outputTechnology', W.UINT),
        ('edidManufactureId', W.USHORT),
        ('edidProductCodeId', W.USHORT),
        ('connectorInstance', W.UINT),
        ('monitorFriendlyDeviceName', W.WCHAR * 64),
        ('monitorDevicePath', W.WCHAR * 128),
    ]


class SourceDeviceName(C.Structure):
    _fields_ = [
        ('header', DeviceInfoHeader),
        ('viewGdiDeviceName', W.WCHAR * 32),
    ]


class SourceMode(C.Structure):
    _fields_ = [
        ('width', W.UINT),
        ('height', W.UINT),
        ('pixelFormat', W.UINT),
        ('posX', W.LONG),
        ('posY', W.LONG),
    ]


def _luid_str(luid: LUID) -> str:
    return f'{luid.HighPart & 0xFFFFFFFF:08x}:{luid.LowPart:08x}'


def _parse_device_path_id(path: str) -> str:
    """Extract stable monitor identity token from Windows device interface path."""
    raw = (path or '').strip()
    if not raw:
        return ''
    parts = [p for p in raw.split('#') if p]
    # Typical format: \\?\DISPLAY#AOC3277#5&12345678&0&UID4352#{...}
    if len(parts) >= 3:
        return f'{parts[1]}#{parts[2]}'.lower()
    return raw.lower()


def format_monitor_short(monitor: dict) -> str:
    """Short human-readable monitor badge: e.g. 'U3277WB 3840×2160' or 'P185FPC 1080×1920 ↻270°'."""
    name = (monitor.get('friendly_name') or monitor.get('gdi_name') or 'Display').strip()
    lw = int(monitor.get('logical_width') or monitor.get('native_width') or 0)
    lh = int(monitor.get('logical_height') or monitor.get('native_height') or 0)
    rot = int(monitor.get('rotation') or 0)
    bits = [name]
    if lw > 0 and lh > 0:
        bits.append(f'{lw}×{lh}')
    if rot in (90, 180, 270):
        bits.append(f'↻{rot}°')
    return ' '.join(bits)


def _slugify(name: str, existing: set[str]) -> str:
    base = re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-')[:36]
    if not base:
        base = 'layout'
    candidate = base
    n = 2
    while candidate in existing:
        candidate = f'{base}-{n}'
        n += 1
    return candidate


def _query_raw_ccd():
    if os.name != 'nt':
        raise RuntimeError(tr('Профили мониторов доступны только в Windows.'))
    u32 = C.windll.user32
    np, nm = W.UINT(), W.UINT()
    rc = u32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, C.byref(np), C.byref(nm))
    if rc != 0:
        raise RuntimeError(f'GetDisplayConfigBufferSizes failed: {rc}')
    paths = (DisplayConfigPathInfo * np.value)()
    modes = (DisplayConfigModeInfo * nm.value)()
    rc = u32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, C.byref(np), paths, C.byref(nm), modes, None)
    if rc != 0:
        raise RuntimeError(f'QueryDisplayConfig failed: {rc}')
    return u32, np, paths, nm, modes


def _read_path_entry(u32, path: DisplayConfigPathInfo, modes, mode_count: int, adapter_names: Optional[Dict[str, str]] = None) -> dict:
    tn = TargetDeviceName()
    tn.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME
    tn.header.size = C.sizeof(tn)
    tn.header.adapterId = path.targetInfo.adapterId
    tn.header.id = path.targetInfo.id
    u32.DisplayConfigGetDeviceInfo(C.byref(tn))

    sn = SourceDeviceName()
    sn.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
    sn.header.size = C.sizeof(sn)
    sn.header.adapterId = path.sourceInfo.adapterId
    sn.header.id = path.sourceInfo.id
    u32.DisplayConfigGetDeviceInfo(C.byref(sn))

    sm = SourceMode()
    src_idx = path.sourceInfo.modeInfoIdx
    if src_idx < mode_count:
        C.memmove(C.byref(sm), modes[src_idx].payload, C.sizeof(sm))

    gdi_name = (sn.viewGdiDeviceName or '').replace('\\\\.\\', '').strip()
    friendly = (tn.monitorFriendlyDeviceName or '').strip() or gdi_name or 'Display'
    edid_key = f'{tn.edidManufactureId:04x}:{tn.edidProductCodeId:04x}'
    device_path_id = _parse_device_path_id(tn.monitorDevicePath)
    luid = _luid_str(path.sourceInfo.adapterId)
    rot_deg = ROTATION_TO_DEG.get(path.targetInfo.rotation, 0)
    nw, nh = int(sm.width), int(sm.height)
    # Windows CCD reports source mode width/height in logical (post-rotation) coords on some drivers
    # and native coords on others. Check Desktop rect via EnumDisplaySettings fallback only when needed;
    # here use source mode directly as logical size.
    lw, lh = nw, nh
    if nw > nh and rot_deg in (90, 270):
        lw, lh = nh, nw
    hz = round(path.targetInfo.refreshRate.Numerator / max(1, path.targetInfo.refreshRate.Denominator), 1)
    gpu_name = (adapter_names or {}).get(luid, '')
    return {
        'friendly_name': friendly,
        'edid_key': edid_key,
        'device_path_id': device_path_id,
        'gdi_name': gdi_name,
        'adapter_luid': luid,
        'gpu_name': gpu_name,
        'native_width': nw,
        'native_height': nh,
        'logical_width': lw,
        'logical_height': lh,
        'pos_x': int(sm.posX),
        'pos_y': int(sm.posY),
        'rotation': rot_deg,
        'refresh_hz': hz,
        'primary': (int(sm.posX) == 0 and int(sm.posY) == 0),
    }


def capture_current_layout(adapter_names: Optional[Dict[str, str]] = None) -> List[dict]:
    """Capture all active Windows displays via CCD API."""
    if os.name != 'nt':
        return []
    u32, np, paths, nm, modes = _query_raw_ccd()
    monitors = [_read_path_entry(u32, paths[i], modes, nm.value, adapter_names) for i in range(np.value)]
    monitors.sort(key=lambda m: (not m['primary'], m['pos_x'], m['pos_y'], m['gdi_name']))
    return monitors


def monitors_by_adapter_luid() -> Dict[str, List[dict]]:
    """Map adapter LUID string -> list of active CCD monitor dicts."""
    result: Dict[str, List[dict]] = {}
    if os.name != 'nt':
        return result
    try:
        for m in capture_current_layout():
            result.setdefault(m['adapter_luid'], []).append(m)
    except Exception:
        log.debug('CCD monitor query failed', exc_info=True)
    return result


def match_saved_to_live(saved_monitors: List[dict], live_monitors: List[dict]) -> List[Tuple[dict, dict]]:
    """Match saved monitor configs to live monitors across GPU cable swaps.

    Priority:
      1. Exact device_path_id (distinguishes identical-model panels on the same cable/port)
      2. Exact edid_key (survives moving a cable between Intel iGPU and NVIDIA)
      3. Exact friendly_name (fallback)
    Each live monitor is matched at most once.
    """
    matched: List[Tuple[dict, dict]] = []
    used_saved = set()
    used_live = set()

    def _pass(key_fn):
        for si, sm in enumerate(saved_monitors):
            if si in used_saved:
                continue
            sk = key_fn(sm)
            if not sk:
                continue
            for li, lm in enumerate(live_monitors):
                if li in used_live:
                    continue
                if key_fn(lm) == sk:
                    matched.append((sm, lm))
                    used_saved.add(si)
                    used_live.add(li)
                    break

    _pass(lambda m: (m.get('device_path_id') or '').strip().lower())
    _pass(lambda m: '' if (m.get('edid_key') or '').strip().lower() in ('', '0000:0000') else m['edid_key'].strip().lower())
    _pass(lambda m: (m.get('friendly_name') or '').strip().lower())
    return matched


def monitor_identity_key(monitor: dict) -> str:
    """Stable identifier for one active monitor (distinguishes identical models)."""
    for field in ('device_path_id', 'gdi_name', 'edid_key', 'friendly_name'):
        val = (monitor.get(field) or '').strip()
        if val and val.lower() != '0000:0000':
            return val
    return ''


def _find_monitor_index(live: List[dict], key: Optional[str]) -> Optional[int]:
    target = (key or '').strip().lower()
    if not target:
        return None
    for field in ('device_path_id', 'gdi_name', 'edid_key', 'friendly_name'):
        for idx, m in enumerate(live):
            val = (m.get(field) or '').strip().lower()
            if val and val == target:
                return idx
    return None


def _activate_all_available_paths() -> int:
    """Fallback: explicitly activate one available CCD path per connected monitor target."""
    if os.name != 'nt':
        return 0
    u32 = C.windll.user32
    np, nm = W.UINT(), W.UINT()
    if u32.GetDisplayConfigBufferSizes(QDC_ALL_PATHS, C.byref(np), C.byref(nm)) != 0:
        return 0
    paths = (DisplayConfigPathInfo * np.value)()
    modes = (DisplayConfigModeInfo * nm.value)()
    if u32.QueryDisplayConfig(QDC_ALL_PATHS, C.byref(np), paths, C.byref(nm), modes, None) != 0:
        return 0
    seen_targets = set()
    next_source_by_adapter: Dict[str, int] = {}
    selected: List[DisplayConfigPathInfo] = []
    for i in range(np.value):
        p = paths[i]
        if not p.targetInfo.targetAvailable:
            continue
        luid = _luid_str(p.sourceInfo.adapterId)
        tgt_key = (luid, int(p.targetInfo.id))
        if tgt_key in seen_targets:
            continue
        seen_targets.add(tgt_key)
        copy = DisplayConfigPathInfo()
        C.memmove(C.byref(copy), C.byref(p), C.sizeof(DisplayConfigPathInfo))
        src_id = next_source_by_adapter.get(luid, 0)
        next_source_by_adapter[luid] = src_id + 1
        copy.sourceInfo.id = src_id
        copy.sourceInfo.modeInfoIdx = DISPLAYCONFIG_PATH_MODE_IDX_INVALID
        copy.targetInfo.modeInfoIdx = DISPLAYCONFIG_PATH_MODE_IDX_INVALID
        copy.flags |= DISPLAYCONFIG_PATH_ACTIVE
        selected.append(copy)
    if not selected:
        return 0
    out_paths = (DisplayConfigPathInfo * len(selected))()
    for i, item in enumerate(selected):
        C.memmove(C.byref(out_paths[i]), C.byref(item), C.sizeof(DisplayConfigPathInfo))
    rc = u32.SetDisplayConfig(
        len(selected), out_paths, 0, None,
        SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_SAVE_TO_DATABASE,
    )
    return len(selected) if rc == 0 else 0


class DisplayProfileManager:
    """Persist and apply named Windows monitor layout/orientation profiles."""

    def __init__(self, path=None, last_multi_path=None):
        self.path = path or PROFILES_FILE
        self.last_multi_path = last_multi_path or (self.path.parent / 'display_last_multi.yaml' if path else LAST_MULTI_FILE)
        self._lock = RLock()

    def _load_all(self) -> List[dict]:
        raw = read_document(self.path, [])
        return raw if isinstance(raw, list) else []

    def _save_all(self, rows: List[dict]) -> None:
        atomic_write(self.path, rows)

    def list_profiles(self) -> List[dict]:
        with self._lock:
            return [dict(p) for p in self._load_all()]

    def get_profile(self, profile_id: str) -> Optional[dict]:
        with self._lock:
            return next((dict(p) for p in self._load_all() if p.get('id') == profile_id), None)

    def save_profile(self, name: str, layout: Optional[List[dict]] = None, profile_id: Optional[str] = None) -> dict:
        clean_name = (name or '').strip()
        if not clean_name:
            raise ValueError(tr('Укажите название профиля мониторов.'))
        monitors = layout if layout is not None else capture_current_layout()
        if not monitors:
            raise ValueError(tr('Не найдено ни одного активного монитора для сохранения.'))
        with self._lock:
            rows = self._load_all()
            existing_ids = {r.get('id', '') for r in rows}
            target_id = profile_id if profile_id and profile_id in existing_ids else _slugify(clean_name, existing_ids)
            record = {
                'id': target_id,
                'name': clean_name,
                'updated_at': datetime.now(timezone.utc).isoformat(),
                'monitors': monitors,
            }
            replaced = False
            for i, row in enumerate(rows):
                if row.get('id') == target_id:
                    rows[i] = record
                    replaced = True
                    break
            if not replaced:
                rows.append(record)
            self._save_all(rows)
            return dict(record)

    def delete_profile(self, profile_id: str) -> bool:
        with self._lock:
            rows = self._load_all()
            kept = [r for r in rows if r.get('id') != profile_id]
            if len(kept) == len(rows):
                return False
            self._save_all(kept)
            return True

    def _apply_monitor_list(self, saved_monitors: List[dict], label: str) -> dict:
        u32, np, paths, nm, modes = _query_raw_ccd()
        live = [_read_path_entry(u32, paths[i], modes, nm.value) for i in range(np.value)]
        # If some monitors were disabled earlier, extend desktop first so Windows re-attaches them.
        if len(live) < len(saved_monitors):
            ext_rc = u32.SetDisplayConfig(0, None, 0, None, SDC_APPLY | SDC_TOPOLOGY_EXTEND)
            if ext_rc == 0:
                time.sleep(0.8)
                u32, np, paths, nm, modes = _query_raw_ccd()
                live = [_read_path_entry(u32, paths[i], modes, nm.value) for i in range(np.value)]
            if len(live) < len(saved_monitors) and _activate_all_available_paths() > 0:
                time.sleep(0.8)
                u32, np, paths, nm, modes = _query_raw_ccd()
                live = [_read_path_entry(u32, paths[i], modes, nm.value) for i in range(np.value)]
        pairs = match_saved_to_live(saved_monitors, live)
        if not pairs:
            return {'Success': False, 'Message': tr('Подключённые мониторы не совпадают ни с одним экраном в профиле «{name}».', name=label)}

        # Map live index back from object identity
        live_idx_map = {id(entry): idx for idx, entry in enumerate(live)}
        for saved, lm in pairs:
            idx = live_idx_map[id(lm)]
            path = paths[idx]
            rot_code = DEG_TO_ROTATION.get(int(saved.get('rotation') or 0), 1)
            path.targetInfo.rotation = rot_code

            src_idx = path.sourceInfo.modeInfoIdx
            if src_idx < nm.value and modes[src_idx].infoType == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                sm = SourceMode()
                C.memmove(C.byref(sm), modes[src_idx].payload, C.sizeof(sm))
                sm.posX = int(saved.get('pos_x', sm.posX))
                sm.posY = int(saved.get('pos_y', sm.posY))
                sw = int(saved.get('native_width') or saved.get('logical_width') or 0)
                sh = int(saved.get('native_height') or saved.get('logical_height') or 0)
                if sw > 0 and sh > 0:
                    sm.width = sw
                    sm.height = sh
                C.memmove(modes[src_idx].payload, C.byref(sm), C.sizeof(sm))

        val_rc = u32.SetDisplayConfig(
            np.value, paths, nm.value, modes,
            SDC_VALIDATE | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES,
        )
        if val_rc != 0:
            return {'Success': False, 'Message': tr('Windows отклонила схему мониторов (код {code}).', code=val_rc)}

        apply_rc = u32.SetDisplayConfig(
            np.value, paths, nm.value, modes,
            SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_SAVE_TO_DATABASE,
        )
        if apply_rc != 0:
            return {'Success': False, 'Message': tr('Не удалось применить схему мониторов (код {code}).', code=apply_rc)}
        return {
            'Success': True,
            'Matched': len(pairs),
            'Total': len(saved_monitors),
            'Message': tr('Схема «{name}» применена ({matched}/{total} мониторов).',
                          name=label, matched=len(pairs), total=len(saved_monitors)),
        }

    def apply_profile(self, profile_id: str) -> dict:
        profile = self.get_profile(profile_id)
        if not profile:
            return {'Success': False, 'Message': tr('Профиль мониторов «{id}» не найден.', id=profile_id)}
        if os.name != 'nt':
            return {'Success': False, 'Message': tr('Применение схем мониторов доступно только в Windows.')}
        saved_monitors = profile.get('monitors') or []
        if not saved_monitors:
            return {'Success': False, 'Message': tr('Профиль мониторов пуст.')}
        try:
            return self._apply_monitor_list(saved_monitors, profile['name'])
        except Exception as exc:
            log.exception('Failed to apply display profile %s', profile_id)
            return {'Success': False, 'Message': str(exc)}

    def set_primary_monitor(self, monitor_key: str) -> dict:
        """Make the specified active monitor the Windows primary display (shifts coords to 0, 0)."""
        if os.name != 'nt':
            return {'Success': False, 'Message': tr('Управление мониторами доступно только в Windows.')}
        try:
            u32, np, paths, nm, modes = _query_raw_ccd()
            live = [_read_path_entry(u32, paths[i], modes, nm.value) for i in range(np.value)]
            target_idx = _find_monitor_index(live, monitor_key)
            if target_idx is None:
                return {'Success': False, 'Message': tr('Указанный монитор не найден среди активных.')}
            target = live[target_idx]
            target_name = format_monitor_short(target)
            dx, dy = int(target['pos_x']), int(target['pos_y'])
            if dx == 0 and dy == 0:
                return {'Success': True, 'Changed': False, 'Message': tr('Монитор «{name}» уже является основным.', name=target_name)}
            seen_modes = set()
            for i in range(np.value):
                src_idx = paths[i].sourceInfo.modeInfoIdx
                if src_idx in seen_modes or src_idx >= nm.value:
                    continue
                if modes[src_idx].infoType == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                    seen_modes.add(src_idx)
                    sm = SourceMode()
                    C.memmove(C.byref(sm), modes[src_idx].payload, C.sizeof(sm))
                    sm.posX = int(sm.posX) - dx
                    sm.posY = int(sm.posY) - dy
                    C.memmove(modes[src_idx].payload, C.byref(sm), C.sizeof(sm))
            val_rc = u32.SetDisplayConfig(
                np.value, paths, nm.value, modes,
                SDC_VALIDATE | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES,
            )
            if val_rc != 0:
                return {'Success': False, 'Message': tr('Windows не позволила сменить основной монитор (код {code}).', code=val_rc)}
            apply_rc = u32.SetDisplayConfig(
                np.value, paths, nm.value, modes,
                SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_SAVE_TO_DATABASE,
            )
            if apply_rc != 0:
                return {'Success': False, 'Message': tr('Не удалось назначить основной монитор (код {code}).', code=apply_rc)}
            return {'Success': True, 'Changed': True, 'Primary': target_name, 'Message': tr('Основной монитор: «{name}».', name=target_name)}
        except Exception as exc:
            log.exception('Failed to set primary monitor %s', monitor_key)
            return {'Success': False, 'Message': str(exc)}

    def disable_secondary_monitors(self, primary_key: Optional[str] = None) -> dict:
        """Disable desktop extension on all secondary monitors, keeping only the primary active."""
        if os.name != 'nt':
            return {'Success': False, 'Message': tr('Управление мониторами доступно только в Windows.')}
        try:
            u32, np, paths, nm, modes = _query_raw_ccd()
            live = [_read_path_entry(u32, paths[i], modes, nm.value) for i in range(np.value)]
            if len(live) <= 1:
                return {'Success': True, 'Changed': False, 'Message': tr('Вторичные мониторы уже отключены (активен только один монитор).')}
            target_idx = _find_monitor_index(live, primary_key) if primary_key else None
            if target_idx is None:
                target_idx = next((i for i, m in enumerate(live) if m.get('primary')), 0)
            target = live[target_idx]
            target_name = format_monitor_short(target)

            # Auto-save current multi-monitor layout so user can restore it in 1 click.
            try:
                atomic_write(self.last_multi_path, {
                    'saved_at': datetime.now(timezone.utc).isoformat(),
                    'monitors': live,
                })
            except Exception:
                log.debug('Failed to persist pre-disable monitor snapshot', exc_info=True)

            only_paths = (DisplayConfigPathInfo * 1)()
            C.memmove(C.byref(only_paths[0]), C.byref(paths[target_idx]), C.sizeof(DisplayConfigPathInfo))
            only_paths[0].flags |= DISPLAYCONFIG_PATH_ACTIVE

            src_idx = only_paths[0].sourceInfo.modeInfoIdx
            if src_idx < nm.value and modes[src_idx].infoType == DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                sm = SourceMode()
                C.memmove(C.byref(sm), modes[src_idx].payload, C.sizeof(sm))
                sm.posX = 0
                sm.posY = 0
                C.memmove(modes[src_idx].payload, C.byref(sm), C.sizeof(sm))

            val_rc = u32.SetDisplayConfig(
                1, only_paths, nm.value, modes,
                SDC_VALIDATE | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES,
            )
            if val_rc != 0:
                return {'Success': False, 'Message': tr('Windows отклонила отключение вторичных мониторов (код {code}).', code=val_rc)}
            apply_rc = u32.SetDisplayConfig(
                1, only_paths, nm.value, modes,
                SDC_APPLY | SDC_USE_SUPPLIED_DISPLAY_CONFIG | SDC_ALLOW_CHANGES | SDC_SAVE_TO_DATABASE,
            )
            if apply_rc != 0:
                return {'Success': False, 'Message': tr('Не удалось отключить вторичные мониторы (код {code}).', code=apply_rc)}
            disabled_count = len(live) - 1
            return {
                'Success': True,
                'Changed': True,
                'DisabledCount': disabled_count,
                'Primary': target_name,
                'Message': tr('Оставлен только основной монитор «{name}»; вторичные ({count}) отключены.',
                              name=target_name, count=disabled_count),
            }
        except Exception as exc:
            log.exception('Failed to disable secondary monitors')
            return {'Success': False, 'Message': str(exc)}

    def restore_all_monitors(self) -> dict:
        """Re-enable all connected monitors (Extend) and restore the last multi-monitor layout if saved."""
        if os.name != 'nt':
            return {'Success': False, 'Message': tr('Управление мониторами доступно только в Windows.')}
        try:
            u32 = C.windll.user32
            ext_rc = u32.SetDisplayConfig(0, None, 0, None, SDC_APPLY | SDC_TOPOLOGY_EXTEND)
            time.sleep(0.8)
            try:
                _u, _np, _paths, _nm, _modes = _query_raw_ccd()
                active_count = int(_np.value)
            except Exception:
                active_count = 0
            if ext_rc != 0 or active_count <= 1:
                activated = _activate_all_available_paths()
                if activated > 0:
                    time.sleep(0.8)
                elif ext_rc != 0:
                    return {'Success': False, 'Message': tr('Не удалось включить все мониторы (код {code}).', code=ext_rc)}
            snapshot = read_document(self.last_multi_path, {})
            saved_monitors = snapshot.get('monitors') if isinstance(snapshot, dict) else None
            if saved_monitors:
                restored = self._apply_monitor_list(saved_monitors, tr('предыдущая схема'))
                if restored.get('Success'):
                    return {
                        'Success': True,
                        'Restored': restored.get('Matched', len(saved_monitors)),
                        'Message': tr('Все мониторы включены, предыдущая схема восстановлена ({matched}/{total}).',
                                      matched=restored.get('Matched', len(saved_monitors)), total=len(saved_monitors)),
                    }
            return {'Success': True, 'Message': tr('Все подключённые мониторы включены (расширение рабочего стола).')}
        except Exception as exc:
            log.exception('Failed to restore all monitors')
            return {'Success': False, 'Message': str(exc)}


display_profile_manager = DisplayProfileManager()
