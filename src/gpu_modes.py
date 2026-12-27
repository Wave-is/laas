"""Independent hardware and model operations with verified state transitions."""
from datetime import datetime, timezone
import logging
import re
import subprocess
import threading
import time
from pathlib import Path
from .config import config
from .profile_storage import profile_storage
from .profiles_schema import GpuHardwareProfile, StationPreset
from .hardware_topology import topology_engine
from .hardware import hardware, hidden_options
from .compatibility import compatibility_evaluator
from .services.gpu_mode_client import gpu_service_client
from .process_manager import pm
from .supervisor import supervisor
from .engines.llama_swap import LlamaSwapEngine
from .model_backend import compile_swap, launch_signature
from . import model_server
from .i18n import tr


def parse_nvidia_smi_processes(compute_csv='', table_text='', uuid_by_index=None, target_uuids=None):
    """Parse active compute and graphics (C/G/C+G) processes from nvidia-smi outputs."""
    wanted = {u.lower() for u in target_uuids} if target_uuids else None
    found = {}
    for raw in (compute_csv or '').splitlines():
        parts = [p.strip() for p in raw.split(',')]
        if len(parts) < 3 or not parts[0].startswith('GPU-'):
            continue
        uuid = parts[0]
        if wanted and uuid.lower() not in wanted:
            continue
        pid = int(parts[1]) if parts[1].isdigit() else None
        name = parts[2]
        mem = parts[3] if len(parts) > 3 else ''
        key = (uuid.lower(), pid, name)
        found[key] = {'gpu_uuid': uuid, 'pid': pid, 'name': name, 'type': 'C', 'memory': mem}

    # Parse `nvidia-smi` table rows: |    0   N/A  N/A     12345    C+G   ...process.exe      123MiB |
    row_re = re.compile(r'^\|\s*(\d+)\s+\S+\s+\S+\s+(\d+)\s+(C\+G|C|G)\s+(.+?)\s+(\d+MiB|N/A)\s*\|$')
    in_procs = False
    for line in (table_text or '').splitlines():
        stripped = line.strip()
        if 'Processes:' in stripped:
            in_procs = True
            continue
        if not in_procs:
            continue
        m = row_re.match(stripped)
        if not m:
            continue
        idx = int(m.group(1))
        pid = int(m.group(2))
        ptype = m.group(3)
        name = m.group(4).strip()
        mem = m.group(5).strip()
        uuid = (uuid_by_index or {}).get(idx, f'index:{idx}')
        if wanted and uuid.lower() not in wanted:
            continue
        key = (uuid.lower(), pid, name)
        if key not in found:
            found[key] = {'gpu_uuid': uuid, 'pid': pid, 'name': name, 'type': ptype, 'memory': mem}
        elif ptype != 'C':
            found[key]['type'] = ptype
    return list(found.values())


def query_gpu_processes(target_uuids=None, timeout=5):
    """Best-effort query of active compute/graphics processes on NVIDIA GPUs."""
    try:
        smi_map = subprocess.run(
            ['nvidia-smi', '--query-gpu=index,uuid', '--format=csv,noheader'],
            capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace',
            **hidden_options(),
        )
        uuid_by_index = {}
        for line in (smi_map.stdout or '').splitlines():
            parts = [p.strip() for p in line.split(',')]
            if len(parts) == 2 and parts[0].isdigit() and parts[1].startswith('GPU-'):
                uuid_by_index[int(parts[0])] = parts[1]
        comp = subprocess.run(
            ['nvidia-smi', '--query-compute-apps=gpu_uuid,pid,process_name,used_memory', '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace',
            **hidden_options(),
        )
        table = subprocess.run(
            ['nvidia-smi'],
            capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace',
            **hidden_options(),
        )
        return parse_nvidia_smi_processes(comp.stdout, table.stdout, uuid_by_index=uuid_by_index, target_uuids=target_uuids)
    except Exception:
        return []

class ProfileExecutionManager:
    def __init__(self):
        self._lock = threading.RLock()
        self.state = 'IDLE'
        self.last_switch_log = []
        self.engine = LlamaSwapEngine()
        self.rollback_plan = []
    def log(self, message):
        logging.getLogger(__name__).info('GPU mode: %s', message)
        self.last_switch_log.append(datetime.now(timezone.utc).isoformat() + ' ' + message)
        self.last_switch_log = self.last_switch_log[-200:]
    def get_current_topology(self):
        return topology_engine.discover_live()
    def detect_hardware_mode(self, topology=None):
        top = topology or self.get_current_topology()
        devices = [d for d in top.devices if d.vendor == 'NVIDIA']
        if not top.devices:
            return 'CPU_ONLY'
        if not devices:
            return 'GRAPHICS'
        if all(d.driver_mode == 'TCC' for d in devices):
            return 'AI_MAX'
        if all(d.driver_mode == 'WDDM' for d in devices):
            return 'GRAPHICS'
        if all(d.driver_mode in ('WDDM', 'TCC') for d in devices):
            return 'HYBRID'
        return 'UNKNOWN'
    def get_active_gpu_profile(self):
        selected = profile_storage.get_gpu_profile(config.get('active_gpu_profile'))
        return selected or profile_storage.get_gpu_profile('gpu-unchanged')
    def get_active_model_profile(self):
        return profile_storage.get_model_profile(config.get('active_model_profile', 'none')) or profile_storage.get_model_profile('none')
    QUICK_GPU_MODES = (('gpu-all-wddm', tr('Все GPU в WDDM'), ('WDDM',)),
                       ('gpu-all-tcc', tr('Все GPU в TCC'), ('TCC',)),
                       ('gpu-first-wddm-rest-tcc', tr('Первая GPU в WDDM, остальные в TCC'), ('WDDM', 'TCC')))
    @staticmethod
    def _sorted_nvidia(devices):
        return sorted(
            (d for d in devices if d.vendor == 'NVIDIA'),
            key=lambda d: (d.pci_bus_id.lower() if d.pci_bus_id else '', d.index),
        )

    def current_quick_mode(self, topology):
        """Which quick mode matches the actual driver modes of NVIDIA cards (None if none does)."""
        nvidia = self._sorted_nvidia(topology.devices)
        modes = [d.driver_mode for d in nvidia]
        if not modes:
            return None
        if all(m == 'WDDM' for m in modes):
            return 'gpu-all-wddm'
        if all(m == 'TCC' for m in modes):
            return 'gpu-all-tcc'
        if modes[0] == 'WDDM' and all(m == 'TCC' for m in modes[1:]):
            return 'gpu-first-wddm-rest-tcc'
        display_nv = [d for d in nvidia if d.display_active is True]
        if len(display_nv) == 1 and display_nv[0].driver_mode == 'WDDM' and all(
            d.driver_mode == 'TCC' for d in nvidia if d.uuid != display_nv[0].uuid
        ):
            return 'gpu-first-wddm-rest-tcc'
        return None
    def get_active_preset(self):
        return next((p for p in profile_storage.station_presets.values() if
            p.gpu_profile_id == config.get('active_gpu_profile') and p.model_profile_id == config.get('active_model_profile') and
            p.primary_agent_runtime == config.get('primary_agent_runtime') and p.preferred_frontend == config.get('preferred_frontend')), None)
    def get_nvlink_status(self):
        top = self.get_current_topology()
        return {'physical_bridge': 'LINKED' if top.physical_nvlink_cliques else 'DISCONNECTED' if top.nvlink_verified else 'UNKNOWN',
            'cuda_p2p_status': 'AVAILABLE' if top.cuda_p2p_cliques else 'UNAVAILABLE' if top.p2p_verified else 'UNKNOWN',
            'p2p_active': bool(top.cuda_p2p_cliques), 'traffic': 'NOT MEASURED'}
    def preview_gpu_plan(self, profile_id, topology=None):
        profile = profile_storage.get_gpu_profile(profile_id)
        if not profile:
            raise ValueError(tr('GPU-профиль «{profile_id}» не найден', profile_id=profile_id))
        top = topology or topology_engine.discover_live(force=True, authoritative=True)
        if top.discovery_error:
            raise ValueError(tr('Опрос оборудования не завершён: {error}', error=top.discovery_error))
        plan, warnings, changes = [], [], []
        included = {s.lower() for s in profile.included_devices}
        excluded = {s.lower() for s in profile.excluded_devices}
        rules = {r.gpu_stable_id.lower(): r for r in profile.rules}
        missing = set(rules) - {d.uuid.lower() for d in top.devices}
        if missing:
            raise ValueError(tr('В профиле указаны GPU, которых сейчас нет: {gpus}', gpus=', '.join(sorted(missing))))
        displays = [d for d in top.devices if d.display_active is True]
        graphics = {d.uuid for d in displays or top.devices[:1]}
        nvidia = self._sorted_nvidia(top.devices)
        nvidia_displays = {d.uuid for d in nvidia if d.display_active is True}
        primary_wddm_nvidia = nvidia_displays if nvidia_displays else ({nvidia[0].uuid} if nvidia else set())
        for d in top.devices:
            if d.uuid.lower() in excluded or (included and d.uuid.lower() not in included):
                continue
            rule = rules.get(d.uuid.lower())
            if rule and rule.role == 'excluded':
                continue
            target = rule.target_driver_mode if rule else 'UNCHANGED'
            if not rule:
                if profile.general_policy == 'all_wddm': target = 'WDDM'
                elif profile.general_policy in ('all_tcc', 'all_compute'): target = 'TCC'
                elif profile.general_policy == 'one_graphics_rest_compute': target = 'WDDM' if d.uuid in graphics else 'TCC'
                elif profile.general_policy == 'first_wddm_rest_tcc': target = 'WDDM' if d.uuid in primary_wddm_nvidia else 'TCC'
            if target in ('UNCHANGED', 'UNSUPPORTED'):
                continue
            if d.vendor != 'NVIDIA':
                if rule and target != d.driver_mode:
                    raise ValueError(tr('{gpu}: переключение режима драйвера не поддерживается', gpu=d.name))
                continue
            if d.driver_mode == target and d.pending_driver_mode in (target, 'UNKNOWN'):
                continue
            if target == 'TCC' and d.tcc_supported is False:
                if rule:
                    raise ValueError(tr('{gpu}: режим TCC не поддерживается', gpu=d.name))
                warnings.append(tr('{gpu}: TCC не поддерживается, режим оставлен без изменений', gpu=d.name))
                continue
            if target == 'TCC' and d.tcc_supported is None:
                warnings.append(tr('{gpu}: поддержка TCC неизвестна; результат должен подтвердить драйвер', gpu=d.name))
            if target == 'TCC' and d.display_active is not False:
                raise ValueError(tr('{gpu}: переключение в TCC заблокировано — дисплей активен или его состояние неизвестно. Отключите мониторы от этой карты и подключите их к GPU, остающейся в WDDM.', gpu=d.name))
            plan.append({'gpu_stable_id': d.uuid, 'target_mode': target})
            changes.append({'gpu_stable_id': d.uuid, 'name': d.name, 'index': d.index,
                'current_mode': d.driver_mode, 'pending_mode': d.pending_driver_mode, 'target_mode': target})
        display_gpus = [
            {
                'index': d.index,
                'name': d.name,
                'uuid': d.uuid,
                'vendor': d.vendor,
                'driver_mode': d.driver_mode,
                'display_count': int(getattr(d, 'display_count', 0) or (1 if d.display_active else 0)),
                'display_names': list(getattr(d, 'display_names', None) or []),
            }
            for d in top.devices
            if d.display_active is True
        ]
        return {'Plan': plan, 'Warnings': warnings, 'Profile': profile.id,
            'ProfileName': profile.name, 'Changes': changes, 'DisplayGpus': display_gpus}

    def gpu_status(self, topology=None):
        """Return structured GPU driver mode and helper status for CLI/agent callers."""
        top = topology or self.get_current_topology()
        return {
            'Success': not bool(top.discovery_error),
            'HardwareMode': self.detect_hardware_mode(top),
            'ActiveGpuProfile': config.get('active_gpu_profile'),
            'HelperServiceInstalled': gpu_service_client.is_service_installed(),
            'HelperServiceRunning': gpu_service_client.is_service_running(),
            'DiscoveryError': top.discovery_error,
            'Devices': [
                {
                    'index': d.index,
                    'name': d.name,
                    'uuid': d.uuid,
                    'vendor': d.vendor,
                    'driver_mode': d.driver_mode,
                    'pending_driver_mode': d.pending_driver_mode,
                    'display_active': d.display_active,
                    'tcc_supported': d.tcc_supported,
                    'vram_total_mib': d.vram_total_mib,
                    'vram_free_mib': d.vram_free_mib,
                }
                for d in top.devices
            ],
        }

    def _resolve_nvidia_devices(self, top, gpu_selector=None):
        nvidia = sorted((d for d in top.devices if d.vendor == 'NVIDIA'), key=lambda d: d.index)
        if not nvidia:
            raise ValueError(tr('Видеокарты NVIDIA не обнаружены'))
        if gpu_selector is None or not str(gpu_selector).strip():
            if len(nvidia) == 1:
                return [nvidia[0]]
            available = ', '.join(f'{d.index}: {d.name} ({d.uuid}, {d.driver_mode})' for d in nvidia)
            raise ValueError(tr('Найдено несколько GPU NVIDIA. Укажите --gpu <индекс или UUID>. Доступны: {gpus}', gpus=available))
        sel = str(gpu_selector).strip()
        if sel.lower() == 'all':
            return nvidia
        if sel.isdigit():
            idx = int(sel)
            matches = [d for d in nvidia if d.index == idx]
            if matches:
                return matches
        exact_uuid = [d for d in nvidia if d.uuid.lower() == sel.lower()]
        if exact_uuid:
            return exact_uuid
        by_name = [d for d in nvidia if sel.lower() in d.name.lower()]
        if len(by_name) == 1:
            return by_name
        if len(by_name) > 1:
            raise ValueError(tr('Несколько GPU соответствуют «{gpu}»; укажите индекс или UUID.', gpu=gpu_selector))
        raise ValueError(tr('GPU «{gpu}» не найдена', gpu=gpu_selector))

    def _validate_target_mode(self, device, target, strict=True):
        warnings = []
        if target == 'TCC' and device.tcc_supported is False:
            if strict:
                raise ValueError(tr('{gpu}: режим TCC не поддерживается', gpu=device.name))
            warnings.append(tr('{gpu}: TCC не поддерживается, режим оставлен без изменений', gpu=device.name))
            return False, warnings
        if target == 'TCC' and device.tcc_supported is None:
            warnings.append(tr('{gpu}: поддержка TCC неизвестна; результат должен подтвердить драйвер', gpu=device.name))
        if target == 'TCC' and device.display_active is not False:
            raise ValueError(tr('{gpu}: переключение в TCC заблокировано — дисплей активен или его состояние неизвестно. Отключите мониторы от этой карты и подключите их к GPU, остающейся в WDDM.', gpu=device.name))
        return True, warnings

    def _execute_plan(self, plan, top, changes, gpu_profile_id=None, force_live=False):
        use_service = gpu_service_client.is_service_running()
        if supervisor.status('service:strata').get('running') or getattr(pm, 'is_strata_running', lambda: False)():
            stopped_strata = pm.stop_strata()
            if not stopped_strata['Success']:
                return {'Success': False, 'Message': tr('{reason} Затем повторите переключение GPU.', reason=stopped_strata['Message'])}
        if supervisor.status('service:seppia').get('running') or getattr(pm, 'is_seppia_running', lambda: False)():
            stopped_seppia = pm.stop_seppia()
            if not stopped_seppia['Success']:
                return {'Success': False, 'Message': tr('{reason} Затем повторите переключение GPU.', reason=stopped_seppia['Message'])}
        if pm.is_llama_swap_running():
            stopped = pm.stop_llama_swap()
            if not stopped['Success']:
                return {'Success': False, 'Message': tr('{reason} Затем повторите переключение GPU.', reason=stopped['Message'])}
        if not force_live:
            busy = query_gpu_processes([p['gpu_stable_id'] for p in plan])
            if busy:
                names = ', '.join(f"{Path(p['name']).name} (PID {p['pid']})" if p.get('pid') else Path(p['name']).name for p in busy[:5])
                return {
                    'Success': False,
                    'BusyProcesses': busy,
                    'CanScheduleReboot': True,
                    'Plan': plan,
                    'Message': tr('Живое переключение GPU заблокировано: карты заняты процессами ({procs}). Закройте их или выберите «Применить при перезагрузке».', procs=names),
                }
        config.update({'active_model_profile': 'none', 'active_preset': None})
        self.rollback_plan = [{'gpu_stable_id': p['gpu_stable_id'], 'target_mode': top.get_device_by_uuid(p['gpu_stable_id']).driver_mode} for p in plan]
        self.state = 'SWITCHING'
        self.log('Applying ' + str(plan))
        if use_service:
            response = gpu_service_client.apply_driver_mode_plan(plan, timeout_ms=60000+30000*len(plan))
        else:
            # No service: one UAC prompt for this switch only.
            from .services.elevated_switch import apply_plan_elevated
            self.log('GPU helper service is not running; using a one-time elevated switch')
            response = apply_plan_elevated(plan, timeout_ms=60000+15000*len(plan))
        hardware.reinit()
        verified = topology_engine.discover_live(force=True, authoritative=True)
        def _plan_matches(top_snap):
            for entry in plan:
                device = top_snap.get_device_by_uuid(entry['gpu_stable_id'])
                if device is None or device.driver_mode != entry['target_mode'] or device.pending_driver_mode != entry['target_mode']:
                    return False, device, entry
            return True, None, None
        msg_low = str(response.get('Message', '')).lower()
        timeout_markers = (
            'timeout',
            'timed out',
            tr('Служба GPU не ответила вовремя; обновите состояние оборудования перед повтором').lower(),
            tr('Служба GPU разорвала соединение').lower(),
        )
        if (
            not response.get('Success')
            and not response.get('RebootRequired')
            and not response.get('Cancelled')
            and any(tok in msg_low for tok in timeout_markers)
        ):
            self.log('Helper returned timeout/disconnect; verifying driver state for up to 20s')
            matched, _, _ = _plan_matches(verified)
            deadline = time.monotonic() + 20.0
            while not matched and time.monotonic() < deadline:
                time.sleep(2.0)
                verified = topology_engine.discover_live(force=True, authoritative=True)
                matched, _, _ = _plan_matches(verified)
            if matched:
                self.log('Driver state matched target plan after helper timeout')
                response['Success'] = True
        if response.get('RebootRequired'):
            response['Message'] = tr('Драйвер применит новые режимы только после перезагрузки Windows.')
        if response.get('Success'):
            matched, device, entry = _plan_matches(verified)
            if not matched:
                response = {'Success': False, 'Message': tr('Драйвер не подтвердил новый режим для {gpu}: ожидался {mode}.',
                    gpu=device.name if device else entry['gpu_stable_id'], mode=entry['target_mode'])}
        if response.get('Success'):
            matched_profile = gpu_profile_id or self.current_quick_mode(verified)
            if matched_profile:
                config.set('active_gpu_profile', matched_profile)
            change_text = ', '.join(f'GPU {c["index"]} → {c["target_mode"]}' for c in changes)
            message = tr('Режимы GPU переключены и проверены: {changes}. Модель выгружена — загрузите её заново, когда будете готовы.', changes=change_text)
            response['Message'] = message if use_service else tr('(без службы, с подтверждением прав) {message}', message=message)
        self.log(response.get('Message', str(response)))
        response['RollbackPlan'] = self.rollback_plan
        response['Devices'] = self.gpu_status(verified)['Devices']
        return response

    def schedule_gpu_plan(self, plan, reboot=False):
        """Schedule a one-shot GPU mode switch for next Windows boot (before user apps start)."""
        if not plan:
            return {'Success': False, 'Message': tr('План переключения GPU пуст.')}
        if not gpu_service_client.is_service_running():
            return {'Success': False, 'Message': tr('Для переключения при перезагрузке нужна работающая служба LocalAgentGpuModeHelper (установите в «Настройках»).')}
        res = gpu_service_client.schedule_driver_mode_plan(plan)
        if not res.get('Success'):
            return res
        if reboot:
            try:
                subprocess.Popen(
                    ['shutdown', '/r', '/t', '5', '/c', tr('LAAS: перезагрузка для безопасного переключения режима GPU')],
                    **hidden_options(),
                )
                return {**res, 'Rebooting': True, 'Message': tr('План сохранён. Windows перезагрузится через 5 секунд и применит режим GPU до входа в систему.')}
            except Exception as exc:
                return {**res, 'Rebooting': False, 'Message': tr('План сохранён на следующую перезагрузку, но не удалось запустить ребут: {error}', error=exc)}
        return {**res, 'Rebooting': False, 'Message': tr('План сохранён. Переключение GPU выполнится автоматически при следующей перезагрузке Windows до запуска приложений.')}

    def get_pending_gpu_plan(self):
        if not gpu_service_client.is_service_running():
            return {'Success': False, 'PendingPlan': None, 'LastBootResult': None}
        return gpu_service_client.get_pending_plan()

    def clear_pending_gpu_plan(self):
        if not gpu_service_client.is_service_running():
            return {'Success': False, 'Message': tr('Служба LocalAgentGpuModeHelper не запущена.')}
        return gpu_service_client.clear_pending_plan()

    def set_gpu_mode(self, target_mode, gpu_selector=None, check_agents=False, on_reboot=False, reboot=False, force_live=False):
        """Switch one GPU (by index/UUID/name) or 'all' NVIDIA GPUs to TCC or WDDM."""
        with self._lock:
            try:
                target = str(target_mode or '').strip().upper()
                if target not in ('TCC', 'WDDM'):
                    return {'Success': False, 'Message': tr('Недопустимый режим GPU: {mode}. Ожидается TCC или WDDM.', mode=target_mode)}
                top = topology_engine.discover_live(force=True, authoritative=True)
                if top.discovery_error:
                    return {'Success': False, 'Message': tr('Опрос оборудования не завершён: {error}', error=top.discovery_error)}
                devices = self._resolve_nvidia_devices(top, gpu_selector)
                if check_agents and any(supervisor.status(k)['running'] for k in supervisor.records if k.startswith(('agent:', 'frontend:'))):
                    return {'Success': False, 'Message': tr('Перед переключением GPU завершите и закройте агентов, запущенных из Station.')}
                plan, warnings, changes = [], [], []
                for d in devices:
                    if d.driver_mode == target and d.pending_driver_mode in (target, 'UNKNOWN'):
                        continue
                    ok, dev_warnings = self._validate_target_mode(d, target, strict=True)
                    warnings.extend(dev_warnings)
                    if ok:
                        plan.append({'gpu_stable_id': d.uuid, 'target_mode': target})
                        changes.append({'gpu_stable_id': d.uuid, 'name': d.name, 'index': d.index,
                            'current_mode': d.driver_mode, 'pending_mode': d.pending_driver_mode, 'target_mode': target})
                if not plan:
                    return {
                        'Success': True,
                        'Changed': False,
                        'Message': tr('Переключение GPU не требуется: целевой режим {mode} уже активен.', mode=target),
                        'Plan': [],
                        'Warnings': warnings,
                        'Devices': self.gpu_status(top)['Devices'],
                    }
                if on_reboot:
                    result = self.schedule_gpu_plan(plan, reboot=reboot)
                else:
                    result = self._execute_plan(plan, top, changes, force_live=force_live)
                result['Changed'] = bool(result.get('Success')) and not on_reboot
                result['Plan'] = plan
                result['Changes'] = changes
                if warnings:
                    result['Warnings'] = warnings
                return result
            except Exception as exc:
                self.log(str(exc))
                return {'Success': False, 'Message': str(exc)}
            finally:
                self.state = 'IDLE'

    def apply_gpu_profile_only(self, gpu_profile_id, suppress_model_handling=False, expected_plan=None, check_agents=True, on_reboot=False, reboot=False, force_live=False):
        with self._lock:
            try:
                top = topology_engine.discover_live(force=True, authoritative=True)
                preview = self.preview_gpu_plan(gpu_profile_id, top)
                plan = preview['Plan']
                # A reviewed (including empty) plan never authorizes newly discovered changes.
                if expected_plan is not None and sorted(plan, key=lambda p: p['gpu_stable_id']) != sorted(expected_plan, key=lambda p: p['gpu_stable_id']):
                    return {'Success': False, 'Message': tr('Состояние GPU изменилось после проверки. Выберите профиль ещё раз.')}
                if not plan:
                    config.set('active_gpu_profile', gpu_profile_id)
                    return {'Success': True, 'Message': tr('Переключение GPU не требуется: режимы уже соответствуют профилю'), **preview}
                if check_agents and any(supervisor.status(k)['running'] for k in supervisor.records if k.startswith(('agent:', 'frontend:'))):
                    return {'Success': False, 'Message': tr('Перед переключением GPU завершите и закройте агентов, запущенных из Station.')}
                if on_reboot:
                    return {**preview, **self.schedule_gpu_plan(plan, reboot=reboot)}
                return {**preview, **self._execute_plan(plan, top, preview['Changes'], gpu_profile_id=gpu_profile_id, force_live=force_live)}
            except Exception as exc:
                self.log(str(exc))
                return {'Success': False, 'Message': str(exc)}
            finally:
                self.state = 'IDLE'
    def apply_model_profile_only(self, model_profile_id, auto_start=True):
        with self._lock:
            model = profile_storage.get_model_profile(model_profile_id)
            if not model:
                return {'Success': False, 'Message': tr('Профиль модели «{profile_id}» не найден', profile_id=model_profile_id)}
            if model.id == 'none':
                active = self.get_active_model_profile()
                if active and active.provider_type in ('openai_compatible', 'ollama'):
                    return {'Success': False, 'Message': tr('Модель управляется внешним сервером. Выгрузите её средствами этого сервера.')}
                if not pm.free_gpu():
                    return {'Success': False, 'Message': tr('Не удалось выгрузить модель: {status}. Если сервер запущен не Station, выгрузите модель в нём самом.', status=pm.describe())}
                config.update({'active_model_profile': 'none', 'active_preset': None})
                self.engine._active_model = None
                return {'Success': True, 'Message': tr('Модель выгружена, видеопамять освобождена.')}
            if model.provider_type in ('openai_compatible', 'ollama'):
                try:
                    if not auto_start:
                        config.set('selected_model_profile', model.id)
                        return {'Success': True, 'Message': tr('Выбрана внешняя модель «{name}» ({endpoint})', name=model.name, endpoint=model.endpoint)}
                    import requests
                    response = requests.post(model.endpoint.rstrip('/') + '/chat/completions',
                        json={'model': model.backend_model_id, 'messages': [{'role': 'user', 'content': 'Reply OK.'}],
                            'max_tokens': 16, 'chat_template_kwargs': {'enable_thinking': False}}, timeout=model.startup_timeout)
                    response.raise_for_status()
                    if not response.json().get('choices'):
                        raise ValueError(tr('Внешний сервер {endpoint} вернул пустой ответ', endpoint=model.endpoint))
                    config.set('active_model_profile', model.id)
                    return {'Success': True, 'Message': tr('Внешняя модель «{name}» отвечает: {endpoint}', name=model.name, endpoint=model.endpoint)}
                except Exception as exc:
                    return {'Success': False, 'Message': str(exc)}
            top = self.get_current_topology()
            hw_profile = self.get_active_gpu_profile()
            if model.provider_type == 'strata':
                from .engines.strata import find_strata_executable
                strata_exe = find_strata_executable(getattr(model, 'strata_executable', ''))
                signature = launch_signature(model, hw_profile, strata_exe and str(strata_exe), top)
                host = (getattr(model, 'strata_host', '') or '127.0.0.1').strip()
                port = int(getattr(model, 'strata_port', 9393) or 9393)
                if auto_start and config.get('active_model_signature') == signature and supervisor.status('service:strata')['owned'] and getattr(pm, 'is_strata_running', lambda *_: False)(host, port):
                    config.set('active_model_profile', model.id)
                    return {'Success': True, 'Message': tr('Модель «{name}» уже загружена (Strata): {url}, id «{model_id}»',
                        name=model.name, url=model.effective_endpoint, model_id=model.backend_model_id)}
                if auto_start:
                    stopped_any = False
                    if pm.is_llama_swap_running():
                        if not supervisor.status('service:llama-swap')['owned']:
                            return {'Success': False, 'Message': tr('{status}. Остановите llama-swap перед запуском Strata.', status=pm.describe())}
                        stopped = pm.stop_llama_swap()
                        if not stopped['Success']:
                            return stopped
                        self.engine._active_model = None
                        stopped_any = True
                    if supervisor.status('service:seppia').get('running') or getattr(pm, 'is_seppia_running', lambda: False)():
                        stopped_seppia = pm.stop_seppia()
                        if not stopped_seppia['Success']:
                            return stopped_seppia
                        stopped_any = True
                    if supervisor.status('service:strata').get('running') or getattr(pm, 'is_strata_running', lambda *_: False)(host, port):
                        stopped_strata = pm.stop_strata()
                        if not stopped_strata['Success']:
                            return stopped_strata
                        stopped_any = True
                    if stopped_any:
                        config.update({'active_model_profile': 'none', 'active_preset': None})
                        hardware.reinit()
                        top = topology_engine.discover_live(force=True)
                evaluation = compatibility_evaluator.evaluate(model, top, hw_profile)
                if not evaluation.can_run:
                    return {'Success': False, 'Message': evaluation.summary, 'Evaluation': evaluation.to_dict()}
                if not auto_start:
                    config.set('selected_model_profile', model.id)
                    return {'Success': True, 'Message': tr('Модель «{name}» выбрана (Strata); сервер не запускался', name=model.name)}
                started = pm.start_strata(model, assigned_gpus=evaluation.assigned_gpus)
                if not started.get('Success'):
                    config.update({'active_model_profile': 'none', 'active_preset': None})
                    return started
                config.update({'active_model_profile': model.id, 'selected_model_profile': model.id,
                    'active_model_signature': signature, 'active_preset': None})
                gpus = ', '.join(f'GPU {g.index}' for g in evaluation.assigned_gpus) or 'auto'
                warnings = list(evaluation.warnings) + list(started.get('Warnings') or [])
                return {'Success': True, 'Message': tr('Модель «{name}» загружена через Strata ({gpus}) и отвечает: {url}, id «{model_id}»',
                    name=model.name, gpus=gpus, url=model.effective_endpoint, model_id=model.backend_model_id),
                    'Evaluation': evaluation.to_dict(), 'Warnings': warnings}
            if model.provider_type == 'seppia':
                from .engines.seppia import find_seppia_executable
                seppia_exe = find_seppia_executable(model.seppia_executable)
                signature = launch_signature(model, hw_profile, seppia_exe and str(seppia_exe), top)
                host = (model.seppia_host or '127.0.0.1').strip()
                port = int(model.seppia_port or 8080)
                if auto_start and config.get('active_model_signature') == signature and supervisor.status('service:seppia')['owned'] and pm.is_seppia_running(host, port):
                    config.set('active_model_profile', model.id)
                    return {'Success': True, 'Message': tr('Модель «{name}» уже загружена (seppia): {url}, id «{model_id}»',
                        name=model.name, url=model.effective_endpoint, model_id=model.backend_model_id)}
                if auto_start:
                    stopped_any = False
                    if pm.is_llama_swap_running():
                        if not supervisor.status('service:llama-swap')['owned']:
                            return {'Success': False, 'Message': tr('{status}. Остановите llama-swap перед запуском seppia.', status=pm.describe())}
                        stopped = pm.stop_llama_swap()
                        if not stopped['Success']:
                            return stopped
                        self.engine._active_model = None
                        stopped_any = True
                    if supervisor.status('service:seppia').get('running') or getattr(pm, 'is_seppia_running', lambda *_: False)(host, port):
                        stopped_seppia = pm.stop_seppia()
                        if not stopped_seppia['Success']:
                            return stopped_seppia
                        stopped_any = True
                    if supervisor.status('service:strata').get('running') or getattr(pm, 'is_strata_running', lambda: False)():
                        stopped_strata = pm.stop_strata()
                        if not stopped_strata['Success']:
                            return stopped_strata
                        stopped_any = True
                    if stopped_any:
                        config.update({'active_model_profile': 'none', 'active_preset': None})
                        hardware.reinit()
                        top = topology_engine.discover_live(force=True)
                evaluation = compatibility_evaluator.evaluate(model, top, hw_profile)
                if not evaluation.can_run:
                    return {'Success': False, 'Message': evaluation.summary, 'Evaluation': evaluation.to_dict()}
                if not auto_start:
                    config.set('selected_model_profile', model.id)
                    return {'Success': True, 'Message': tr('Модель «{name}» выбрана (seppia); сервер не запускался', name=model.name)}
                started = pm.start_seppia(model, assigned_gpus=evaluation.assigned_gpus)
                if not started.get('Success'):
                    config.update({'active_model_profile': 'none', 'active_preset': None})
                    return started
                config.update({'active_model_profile': model.id, 'selected_model_profile': model.id,
                    'active_model_signature': signature, 'active_preset': None})
                gpus = ', '.join(f'GPU {g.index}' for g in evaluation.assigned_gpus) or f'CUDA:{model.seppia_device}'
                warnings = list(evaluation.warnings) + list(started.get('Warnings') or [])
                return {'Success': True, 'Message': tr('Модель «{name}» загружена через seppia ({gpus}) и отвечает: {url}, id «{model_id}»',
                    name=model.name, gpus=gpus, url=model.effective_endpoint, model_id=model.backend_model_id),
                    'Evaluation': evaluation.to_dict(), 'Warnings': warnings}
            if auto_start and (supervisor.status('service:strata').get('running') or getattr(pm, 'is_strata_running', lambda: False)()):
                stopped_strata = pm.stop_strata()
                if not stopped_strata['Success']:
                    return stopped_strata
                config.update({'active_model_profile': 'none', 'active_preset': None})
                hardware.reinit()
                top = topology_engine.discover_live(force=True)
            if auto_start and (supervisor.status('service:seppia').get('running') or getattr(pm, 'is_seppia_running', lambda: False)()):
                stopped_seppia = pm.stop_seppia()
                if not stopped_seppia['Success']:
                    return stopped_seppia
                config.update({'active_model_profile': 'none', 'active_preset': None})
                hardware.reinit()
                top = topology_engine.discover_live(force=True)
            server_exe = model_server.llama_server_executable()
            signature = launch_signature(model, hw_profile, server_exe and str(server_exe), top)
            if auto_start and pm.is_llama_swap_running():
                try:
                    rows = self.engine.request('/running').get('running', [])
                    running = [r['model'] for r in rows]
                    if config.get('active_model_signature') == signature and any(
                            r['model'] == model.backend_model_id and r.get('state') == 'ready' for r in rows):
                        if self.engine.switch_model(model.backend_model_id, model.startup_timeout):
                            config.set('active_model_profile', model.id)
                            return {'Success': True, 'Message': tr('Модель «{name}» уже загружена и отвечает: {url}, id «{model_id}»',
                                name=model.name, url=model_server.api_url(), model_id=model.backend_model_id)}
                    if running:
                        # This preflight checks only whether unloading could help. Actual free
                        # memory is measured again after the owned backend releases its model.
                        from dataclasses import replace
                        candidate = replace(top, devices=[replace(d, vram_free_mib=d.vram_total_mib) for d in top.devices])
                        possible = compatibility_evaluator.evaluate(model, candidate, hw_profile)
                        if not possible.can_run:
                            return {'Success': False, 'Message': possible.summary, 'Evaluation': possible.to_dict()}
                        if not supervisor.status('service:llama-swap')['owned']:
                            return {'Success': False, 'Message': tr('{status}. Этот сервер запущен не Station, поэтому Station не может сменить в нём модель.', status=pm.describe())}
                        if not pm.free_gpu():
                            return {'Success': False, 'Message': tr('Сервер моделей не выгрузил текущую модель. {status}', status=pm.describe())}
                        config.update({'active_model_profile': 'none', 'active_preset': None})
                        hardware.reinit()
                        top = topology_engine.discover_live(force=True)
                except Exception as exc:
                    return {'Success': False, 'Message': str(exc)}
            evaluation = compatibility_evaluator.evaluate(model, top, hw_profile)
            if not evaluation.can_run:
                return {'Success': False, 'Message': evaluation.summary, 'Evaluation': evaluation.to_dict()}
            if not auto_start:
                config.set('selected_model_profile', model.id)
                return {'Success': True, 'Message': tr('Модель «{name}» выбрана; сервер моделей не запускался', name=model.name)}
            try:
                path, changed, _ = self._compile(top, hw_profile)
                info = pm.backend_info() if pm.is_llama_swap_running() else None
                needs_restart = info is not None and (changed or info['stale_config'] or
                    (info['owned'] and info['listen'] != model_server.listen_address()))
                if needs_restart:
                    stopped = pm.stop_llama_swap()
                    if not stopped['Success']:
                        raise RuntimeError(tr('Список моделей изменился, но сервер нельзя перезапустить. {reason}', reason=stopped['Message']))
                    self.engine._active_model = None
                    config.update({'active_model_profile': 'none', 'active_preset': None})
                    hardware.reinit()
                    top = topology_engine.discover_live(force=True)
                    evaluation = compatibility_evaluator.evaluate(model, top, hw_profile)
                    if not evaluation.can_run:
                        raise RuntimeError(evaluation.summary)
                    path, _, _ = self._compile(top, hw_profile)
                if not pm.is_llama_swap_running():
                    started = pm.start_llama_swap(path)
                    if not started['Success']:
                        raise RuntimeError(started['Message'])
                if not self.engine.switch_model(model.backend_model_id, model.startup_timeout):
                    config.update({'active_model_profile': 'none', 'active_preset': None})
                    raise RuntimeError(tr('Модель «{name}» не ответила за {seconds} с: {error}. Журнал сервера: {log}',
                        name=model.name, seconds=model.startup_timeout, error=self.engine.last_error or tr('пустой ответ'),
                        log=pm.backend_info().get('log') or tr('нет')))
                config.update({'active_model_profile': model.id, 'selected_model_profile': model.id,
                    'active_model_signature': signature, 'active_preset': None})
                gpus = ', '.join(f'GPU {g.index}' for g in evaluation.assigned_gpus) or 'CPU'
                return {'Success': True, 'Message': tr('Модель «{name}» загружена ({gpus}) и ответила. Адрес для агентов: {url}, id «{model_id}»',
                    name=model.name, gpus=gpus, url=model_server.api_url(), model_id=model.backend_model_id), 'Evaluation': evaluation.to_dict()}
            except Exception as exc:
                return {'Success': False, 'Message': str(exc)}
    def _compile(self, topology, hw_profile):
        server_exe = model_server.llama_server_executable()
        if not server_exe or not model_server.swap_executable():
            raise RuntimeError(model_server.describe_missing_runtime())
        return compile_swap(list(profile_storage.model_profiles.values()), topology, hw_profile, str(server_exe))
    def start_backend(self):
        """Start the model server for the selected engine (strata, seppia, or llama-swap)."""
        selected_id = config.get('selected_model_profile') or config.get('active_model_profile')
        profile = profile_storage.get_model_profile(selected_id) if selected_id else None
        if profile and profile.id != 'none' and profile.provider_type in ('seppia', 'strata'):
            return self.apply_model_profile_only(profile.id, auto_start=True)
        with self._lock:
            try:
                if supervisor.status('service:strata').get('running') or getattr(pm, 'is_strata_running', lambda: False)():
                    stopped_strata = pm.stop_strata()
                    if not stopped_strata['Success']:
                        return stopped_strata
                if supervisor.status('service:seppia').get('running') or getattr(pm, 'is_seppia_running', lambda: False)():
                    stopped_seppia = pm.stop_seppia()
                    if not stopped_seppia['Success']:
                        return stopped_seppia
                top = self.get_current_topology()
                path, changed, skipped = self._compile(top, self.get_active_gpu_profile())
                info = pm.backend_info() if pm.is_llama_swap_running() else None
                if info and info['owned'] and (changed or info['stale_config'] or info['listen'] != model_server.listen_address()):
                    stopped = pm.stop_llama_swap()
                    if not stopped['Success']:
                        return stopped
                    self.engine._active_model = None
                    config.update({'active_model_profile': 'none', 'active_preset': None})
                result = pm.start_llama_swap(path)
                if result['Success'] and skipped:
                    result['Message'] += ' ' + tr('Не вошли в конфигурацию: {models}', models='; '.join(f'{k} — {v}' for k, v in skipped.items()))
                return result
            except Exception as exc:
                return {'Success': False, 'Message': str(exc)}
    def stop_backend(self):
        with self._lock:
            extra_res = None
            if supervisor.status('service:strata').get('running') or getattr(pm, 'is_strata_running', lambda: False)():
                extra_res = pm.stop_strata()
                if not extra_res['Success']:
                    return extra_res
            if supervisor.status('service:seppia').get('running') or getattr(pm, 'is_seppia_running', lambda: False)():
                extra_res = pm.stop_seppia()
                if not extra_res['Success']:
                    return extra_res
            result = pm.stop_llama_swap()
            if result['Success']:
                self.engine._active_model = None
                config.update({'active_model_profile': 'none', 'active_preset': None})
                if extra_res and not pm.is_llama_swap_running():
                    return extra_res
            return result
    def apply_preset(self, preset_id):
        with self._lock:
            p = profile_storage.get_station_preset(preset_id)
            if not p or not profile_storage.get_gpu_profile(p.gpu_profile_id) or not profile_storage.get_model_profile(p.model_profile_id):
                return {'Success': False, 'Message': tr('В пресете указан отсутствующий GPU-профиль или профиль модели')}
            result = self.apply_gpu_profile_only(p.gpu_profile_id, True)
            if not result.get('Success'):
                return result
            result = self.apply_model_profile_only(p.model_profile_id, p.auto_start_model)
            if result.get('Success'):
                config.update({'active_preset': p.id, 'primary_agent_runtime': p.primary_agent_runtime, 'preferred_frontend': p.preferred_frontend})
            return result
    def save_current_as_preset(self, name, icon='*', description=''):
        import uuid
        p = StationPreset(id='user-'+uuid.uuid4().hex[:8], name=name, icon=icon, description=description,
            gpu_profile_id=config.get('active_gpu_profile'), model_profile_id=config.get('active_model_profile'),
            primary_agent_runtime=config.get('primary_agent_runtime'), preferred_frontend=config.get('preferred_frontend'))
        profile_storage.save_station_preset(p)
        return p

gpu_mode_manager = ProfileExecutionManager()
