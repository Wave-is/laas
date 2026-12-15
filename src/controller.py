"""Agent-neutral application orchestration. Frontend changes do not touch GPUs/models."""
from pathlib import Path
import shutil
from .agents import load_adapters
from .config import config
from .profile_storage import profile_storage
from .gpu_modes import gpu_mode_manager
from .paths import data_dir
from .storage import read_document
from .supervisor import supervisor
from .agents.base import probe
from .i18n import tr

class StationController:
    def __init__(self):
        self.adapters = load_adapters()
        self.agent_status = {}
        self.frontends = {}

    def discover_agents(self):
        self.frontends = {}
        settings = {row['id']: row for row in read_document(data_dir() / 'config/agent_runtimes.yaml', [])}
        for id, adapter in self.adapters.items():
            adapter.settings = settings.get(id, {})
            if adapter.settings.get('enabled') is False:
                continue
            try:
                result = adapter.detect()
            except Exception as exc:
                from .agents.base import Result, Support
                result = Result(Support.ERROR, str(exc))
            self.agent_status[id] = result.to_dict()
            for frontend in adapter.frontends:
                self.frontends[frontend['id']] = frontend
        for row in read_document(data_dir() / 'config/agent_frontends.yaml', []):
            row = dict(row)
            row.setdefault('name', row.get('display_name', row['id']))
            row.setdefault('type', row.get('frontend_type', 'desktop'))
            if 'status' not in row:
                row['status'] = 'INSTALLED' if Path(row.get('executable', '')).is_file() else 'NOT INSTALLED'
            self.frontends[row['id']] = row
        return self.agent_status

    def preview_sync(self, runtime_id, bind_model=None):
        from .agent_sync import combine_previews
        from .node_models import discover_cluster_models
        from .cluster_manager import cluster_manager
        cluster_models = []
        try:
            cluster_models = discover_cluster_models(cluster_manager)
        except Exception:
            pass
        adapter = self.adapters[runtime_id]
        provider = adapter.configure_model_provider(
            list(profile_storage.model_profiles.values()),
            cluster_models=cluster_models)
        if not provider.ok:
            raise ValueError(provider.message)
        previews = [provider.data]
        if bind_model and bind_model.id != 'none':
            binding = adapter.configure_model_binding(bind_model)
            if not binding.ok:
                raise ValueError(binding.message)
            previews.append(binding.data)
        return combine_previews(previews)

    def model_binding_state(self, runtime_id, model):
        """READY: agent already uses this model (other stale entries allowed); NEEDS_REVIEW otherwise."""
        adapter = self.adapters[runtime_id]
        if not model or model.id == 'none' or not adapter.manifest.get('provider_sync', True):
            return 'READY'
        try:
            if self.preview_sync(runtime_id, model).status == 'IN SYNC':
                return 'READY'
        except Exception:
            pass
        return 'READY_STALE' if adapter.binding_ready(model) else 'NEEDS_REVIEW'

    def installation_options(self, runtime_id):
        """Expose official release links even when discovery found no executable."""
        adapter = self.adapters[runtime_id]
        url = adapter.manifest.get('releases_url')
        if not url:
            return []
        from urllib.parse import urlsplit
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError(tr('Адрес страницы релизов должен начинаться с https:// и не содержать логин и пароль'))
        options = [{'label': tr('Официальные релизы') if adapter.command else tr('Установить ↗'),
                    'url': url, 'missing': not bool(adapter.command)}]
        if adapter.command and any(f['type'] == 'desktop' and f['status'] == 'NOT INSTALLED' for f in adapter.frontends):
            options.append({'label': tr('Установить Desktop ↗'), 'url': url, 'missing': True})
        return options

    def open_installation_page(self, runtime_id):
        import webbrowser
        options = self.installation_options(runtime_id)
        if not options:
            return {'Success': False, 'Message': tr('Для этого агента страница релизов не задана.')}
        if not webbrowser.open(options[0]['url'], new=2):
            return {'Success': False, 'Message': tr('Браузер не открылся. Страница релизов: {url}', url=options[0]['url'])}
        return {'Success': True, 'Message': tr('Открыта официальная страница. После установки нажмите «Найти агенты заново».')}

    def select_runtime(self, id):
        if id not in self.adapters:
            raise ValueError(tr('Неизвестный агент: {id}', id=id))
        config.set('primary_agent_runtime', id)
        return {'Success': True, 'Message': tr('Основной агент: {name}', name=self.adapters[id].manifest.get('name', id))}

    def select_frontend(self, id):
        frontend = self.frontends.get(id)
        if not frontend:
            raise ValueError(tr('Неизвестный способ запуска агента: {id}', id=id))
        if frontend['status'] in ('NOT INSTALLED', 'UNSUPPORTED BY INSTALLED VERSION'):
            alternatives = [f['name'] for f in self.frontends.values() if f['runtime_id'] == frontend['runtime_id'] and f['status'] == 'INSTALLED']
            return {'Success': False, 'Message': tr('{name} не установлен. Доступно: {alternatives}', name=frontend['name'], alternatives=', '.join(alternatives))
                if alternatives else tr('{name} не установлен. Других установленных вариантов нет.', name=frontend['name'])}
        config.update({'preferred_frontend': id, 'primary_agent_runtime': frontend['runtime_id']})
        return {'Success': True, 'Message': tr('Выбран: {name}', name=frontend['name'])}

    def desktop_frontend_names(self):
        """Lowercase executable basenames for configured desktop frontends."""
        return {
            Path(f['executable']).name.lower()
            for f in self.frontends.values()
            if f.get('type') == 'desktop' and f.get('executable')
        }

    @staticmethod
    def running_executables(target_names=None):
        """Normalized executable path -> PID for visible processes (optionally filtered by exe name)."""
        import os
        import psutil
        result = {}
        if target_names is not None:
            names = {str(n).lower() for n in target_names if n}
            if not names:
                return result
            for process in psutil.process_iter(['pid', 'name']):
                name = (process.info.get('name') or '').lower()
                if name not in names:
                    continue
                try:
                    exe = process.exe()
                except (psutil.Error, OSError):
                    continue
                if exe:
                    result.setdefault(os.path.normcase(exe), process.info['pid'])
            return result
        for process in psutil.process_iter(['pid', 'exe']):
            exe = process.info.get('exe')
            if exe:
                result.setdefault(os.path.normcase(exe), process.info['pid'])
        return result

    def frontend_status(self, id, processes=None):
        """running/owned/pid. Desktop apps opened outside Station are found by their executable."""
        import os
        frontend = self.frontends.get(id)
        if not frontend:
            return {'running': False, 'owned': False, 'pid': None}
        key = 'agent:' + frontend['runtime_id'] if frontend['type'] == 'terminal' else 'frontend:' + id
        status = supervisor.status(key)
        if status['running'] or frontend['type'] != 'desktop' or not frontend.get('executable'):
            return status
        try:
            index = self.running_executables() if processes is None else processes
        except Exception:
            return status
        pid = index.get(os.path.normcase(frontend['executable']))
        return {'running': bool(pid), 'owned': False, 'pid': pid}

    def launch_frontend(self, id=None, *, remember=True, folder=None):
        id = id or config.get('preferred_frontend')
        frontend = self.frontends.get(id)
        if not frontend or frontend.get('status') not in ('INSTALLED', 'SUPPORTED (experimental)'):
            return {'Success': False, 'Message': tr('Этот способ запуска агента не установлен. После установки нажмите «Найти агенты заново» на странице «Агенты».')}
        selected = self.select_frontend(id) if remember else {'Success': True}
        if not selected['Success']:
            return selected
        current = self.frontend_status(id)
        if current['running']:
            name = frontend.get('name', id)
            if current.get('pid'):
                message = (tr('{name} уже запущен из Station (PID {pid}).', name=name, pid=current['pid']) if current.get('owned') else
                    tr('{name} уже запущен (открыт не из Station, PID {pid}).', name=name, pid=current['pid']))
            else:
                message = (tr('{name} уже запущен из Station.', name=name) if current.get('owned') else
                    tr('{name} уже запущен (открыт не из Station).', name=name))
            return {'Success': True, 'Message': message}
        adapter = self.adapters[frontend['runtime_id']]
        # Terminal agents work on the files of the folder they open in; desktop apps choose projects themselves.
        workspace = folder or config.get('last_agent_folder') or str(Path.home())
        if not Path(workspace).is_dir():
            workspace = str(Path.home())
        model = gpu_mode_manager.get_active_model_profile()
        model = model if model and model.id != 'none' else None
        try:
            preview = self.preview_sync(frontend['runtime_id'], model)
            if preview.status != 'IN SYNC':
                from .agent_sync import apply_preview
                apply_preview(preview, accept_custom=True)
        except Exception:
            pass
        if frontend['type'] == 'terminal':
            result = adapter.start(workspace, model)
            if result.message:
                message = result.message
            elif isinstance(result.data, dict) and result.data.get('pid'):
                message = tr('{name} открыт (PID {pid}), папка {workspace}', name=frontend['name'], pid=result.data['pid'], workspace=workspace)
            else:
                message = tr('{name} открыт', name=frontend['name'])
            return {'Success': result.ok, 'Message': message, 'Details': result.data}
        if frontend.get('adapter_launch'):
            result = adapter.launch_frontend(frontend, workspace, model)
            return {'Success': result.ok, 'Message': result.message, 'Details': result.data}
        args = []
        visible = False
        if frontend['type'] == 'desktop':
            executable = frontend.get('executable')
            if not executable or not Path(executable).is_file():
                return {'Success': False, 'Message': tr('Не найден файл программы: {path}', path=executable or frontend['name'])}
            args = [executable] + frontend.get('launch_arguments', [])
        elif frontend['type'] == 'daemon':
            help_text = probe(adapter.command + ['serve', '--help'])
            if '--hostname' not in help_text:
                return {'Success': False, 'Message': tr('Эта версия {name} не поддерживает запуск только на 127.0.0.1 (--hostname)', name=frontend['name'])}
            port = adapter.settings.get('daemon_port', 4170)
            if type(port) is not int or not 1024 <= port <= 65535:
                return {'Success': False, 'Message': tr('Порт фонового сервера должен быть целым числом от 1024 до 65535')}
            args = adapter.command + ['serve', '--hostname', '127.0.0.1', '--port', str(port)]
        elif frontend['type'] == 'gateway':
            args = adapter.command + ['gateway', 'run']
        elif frontend['type'] == 'dashboard':
            args = adapter.command + ['dashboard']
        elif frontend['type'] == 'vscode':
            launcher = shutil.which('code')
            # Invoke the native editor executable, never interpolate a shell command.
            executable = Path(launcher).parent.parent / 'Code.exe' if launcher else None
            if not executable or not executable.is_file():
                return {'Success': False, 'Message': tr('VS Code (Code.exe) не найден')}
            args = [str(executable), workspace]
        else:
            return {'Success': False, 'Message': tr('Неподдерживаемый способ запуска: {type}', type=frontend['type'])}
        from .model_server import effective_api_key
        environment = adapter.process_environment()
        environment['LOCAL_AGENT_STATION_API_KEY'] = effective_api_key()
        locations = adapter.get_config_locations().data or {}
        home_variable = adapter.manifest.get('home_environment')
        if home_variable and locations.get('user'):
            environment[home_variable] = str(Path(locations['user']).parent)
        result = supervisor.start('frontend:' + id, args, cwd=workspace, visible=visible, env=environment)
        if result['running']:
            message = tr('{name} запущен (PID {pid}), рабочая папка {workspace}', name=frontend['name'], pid=result['pid'], workspace=workspace)
        else:
            message = tr('{name} завершился сразу после запуска. Журнал: {log}', name=frontend['name'],
                log=supervisor.records.get('frontend:' + id, {}).get('log', ''))
        return {'Success': result['running'], 'Message': message, 'Details': result}

    def stop_frontend(self, id):
        frontend = self.frontends.get(id)
        if not frontend:
            return {'Success': False, 'Message': tr('Неизвестный способ запуска агента: {id}', id=id)}
        if frontend['type'] == 'terminal':
            result = self.adapters[frontend['runtime_id']].stop()
            return {'Success': result.ok, 'Message': result.message}
        result = supervisor.stop('frontend:' + id)
        return {'Success': result['success'], 'Message': result['message']}

    def apply_preset(self, preset_id):
        preset = profile_storage.get_station_preset(preset_id)
        if not preset:
            return {'Success': False, 'Message': tr('Пресет «{id}» не найден', id=preset_id)}
        if preset.primary_agent_runtime not in self.adapters:
            return {'Success': False, 'Message': tr('Агент из пресета не найден: {id}', id=preset.primary_agent_runtime)}
        if preset.auto_start_agents and preset.preferred_frontend not in self.frontends:
            return {'Success': False, 'Message': tr('Способ запуска агента из пресета недоступен: {id}', id=preset.preferred_frontend)}
        result = gpu_mode_manager.apply_preset(preset_id)
        if result.get('Success') and preset.auto_start_agents:
            result = self.launch_frontend(preset.preferred_frontend)
            if result.get('Success'):
                try:
                    for runtime in preset.background_agent_runtimes:
                        frontend = next((f['id'] for f in self.frontends.values() if f['runtime_id'] == runtime and f['type'] == 'gateway'), runtime)
                        background = self.launch_frontend(frontend)
                        if not background.get('Success'):
                            return background
                finally:
                    config.set('preferred_frontend', preset.preferred_frontend)
        else:
            self.sync_all_agents_silently()
        return result

    def sync_all_agents_silently(self):
        """Silently synchronize model profiles and active model binding for all installed agents."""
        model = gpu_mode_manager.get_active_model_profile()
        model = model if model and model.id != 'none' else None
        synced = []
        for runtime_id, adapter in self.adapters.items():
            if not adapter.manifest.get('provider_sync', True):
                continue
            try:
                preview = self.preview_sync(runtime_id, model)
                if preview.status != 'IN SYNC':
                    from .agent_sync import apply_preview
                    apply_preview(preview, accept_custom=True)
                    synced.append(runtime_id)
            except Exception:
                pass
        return synced

