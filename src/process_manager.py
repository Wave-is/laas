"""The model server (llama-swap, seppia, and strata) lifecycle. Every start uses Station configuration."""
import socket
import time
from pathlib import Path
from . import model_server
from .supervisor import supervisor
from .engines.llama_swap import LlamaSwapEngine
from .engines.seppia import SeppiaEngine, build_seppia_command, find_seppia_executable, parse_seppia_log, seppia_bind_host, seppia_local_host
from .engines.strata import StrataEngine, build_strata_command, find_strata_executable, parse_strata_log, strata_bind_host, strata_local_host
from .i18n import tr

KEY = 'service:llama-swap'
SEPPIA_KEY = 'service:seppia'
STRATA_KEY = 'service:strata'


def _result(success, message, **details):
    return {'Success': success, 'Message': message, **details}


class ProcessManager:
    def __init__(self):
        self._seppia_meta = {
            'profile_id': None,
            'model_id': None,
            'host': '127.0.0.1',
            'port': 8080,
            'executable': '',
            'state': 'STOPPED',
        }
        self._strata_meta = {
            'profile_id': None,
            'model_id': None,
            'host': '127.0.0.1',
            'port': 9393,
            'executable': '',
            'config_path': '',
            'state': 'STOPPED',
        }

    def is_llama_swap_running(self):
        return LlamaSwapEngine().is_online()

    def _is_port_listening(self, port):
        try:
            import psutil
            for connection in psutil.net_connections('tcp'):
                if connection.status == 'LISTEN' and connection.laddr and connection.laddr.port == port:
                    return True
            return False
        except Exception:
            try:
                with socket.create_connection(('127.0.0.1', int(port)), timeout=0.3):
                    return True
            except OSError:
                return False

    def is_seppia_running(self, host=None, port=None):
        h = seppia_local_host(host or self._seppia_meta.get('host'))
        p = int(port or self._seppia_meta.get('port') or 8080)
        return SeppiaEngine(f'http://{h}:{p}').is_online()

    def seppia_info(self, online=None):
        bind_host = (self._seppia_meta.get('host') or '127.0.0.1').strip()
        local_host = seppia_local_host(bind_host)
        port = int(self._seppia_meta.get('port') or 8080)
        url = f'http://{local_host}:{port}'
        status = supervisor.status(SEPPIA_KEY)
        online = self.is_seppia_running(local_host, port) if online is None else online
        starting = bool(status['running'] and not online and self._seppia_meta.get('state') == 'STARTING')
        log_path = supervisor.records.get(SEPPIA_KEY, {}).get('log')
        parsed = parse_seppia_log(supervisor.tail(SEPPIA_KEY, limit=16000)) if (status['running'] or log_path) else {}
        live_metrics = {
            'tok_s': parsed.get('tok_s'),
            'ttft_ms': None,
            'cache_hit_pct': parsed.get('cache_hit_pct'),
            'reused': parsed.get('reused'),
            'prefilled': parsed.get('prefilled'),
            'accept': parsed.get('accept'),
        }
        models = SeppiaEngine(url).list_models() if online else []
        model_id = self._seppia_meta.get('model_id')
        if not models and online and model_id:
            models = [model_id]
        exe = self._seppia_meta.get('executable') or str(find_seppia_executable() or '')
        lan = bind_host in ('0.0.0.0', '::')
        lan_urls = [f'http://{ip}:{port}/v1' for ip in model_server.lan_addresses()] if lan else []
        return {
            'engine': 'seppia',
            'online': online,
            'starting': starting,
            'owned': status['owned'],
            'pid': status['pid'] or (self._listener_port(port)[0] if online else None),
            'url': url,
            'api_url': url + '/v1',
            'listen': f'{bind_host}:{port}',
            'lan': lan,
            'lan_urls': lan_urls,
            'config_path': '',
            'stale_config': False,
            'log': log_path,
            'executable': exe,
            'running_models': models,
            'loading': [model_id] if (starting and model_id) else [],
            'seppia_status': parsed,
            'live_metrics': live_metrics,
        }

    def _listener_port(self, port):
        try:
            import psutil
            for connection in psutil.net_connections('tcp'):
                if connection.status == 'LISTEN' and connection.laddr and connection.laddr.port == port:
                    ip = connection.laddr.ip
                    return connection.pid, ('0.0.0.0' if ip in ('0.0.0.0', '::') else ip) + f':{port}'
        except Exception:
            pass
        return None, None

    def is_strata_running(self, host=None, port=None):
        h = strata_local_host(host or self._strata_meta.get('host'))
        p = int(port or self._strata_meta.get('port') or 9393)
        return StrataEngine(f'http://{h}:{p}').is_online()

    def strata_info(self, online=None):
        bind_host = (self._strata_meta.get('host') or '127.0.0.1').strip()
        local_host = strata_local_host(bind_host)
        port = int(self._strata_meta.get('port') or 9393)
        url = f'http://{local_host}:{port}'
        status = supervisor.status(STRATA_KEY)
        online = self.is_strata_running(local_host, port) if online is None else online
        starting = bool(status['running'] and not online and self._strata_meta.get('state') == 'STARTING')
        log_path = supervisor.records.get(STRATA_KEY, {}).get('log')
        parsed = parse_strata_log(supervisor.tail(STRATA_KEY, limit=16000)) if (status['running'] or log_path) else {}
        live_metrics = {
            'tok_s': parsed.get('tok_s'),
            'ttft_ms': None,
            'cache_hit_pct': parsed.get('cache_hit_pct'),
        }
        models = StrataEngine(url).list_models() if online else []
        model_id = self._strata_meta.get('model_id')
        if not models and online and model_id:
            models = [model_id]
        exe = self._strata_meta.get('executable') or str(find_strata_executable() or '')
        lan = bind_host in ('0.0.0.0', '::')
        lan_urls = [f'http://{ip}:{port}/v1' for ip in model_server.lan_addresses()] if lan else []
        return {
            'engine': 'strata',
            'online': online,
            'starting': starting,
            'owned': status['owned'],
            'pid': status['pid'] or (self._listener_port(port)[0] if online else None),
            'url': url,
            'api_url': url + '/v1',
            'listen': f'{bind_host}:{port}',
            'lan': lan,
            'lan_urls': lan_urls,
            'config_path': self._strata_meta.get('config_path') or '',
            'stale_config': False,
            'log': log_path,
            'executable': exe,
            'running_models': models,
            'loading': [model_id] if (starting and model_id) else [],
            'strata_status': parsed,
            'live_metrics': live_metrics,
        }

    def active_backend_info(self):
        strata_status = supervisor.status(STRATA_KEY)
        if strata_status['running'] or self._strata_meta.get('state') in ('STARTING', 'READY'):
            st_info = self.strata_info()
            if st_info['online'] or st_info['starting']:
                return st_info
        seppia_status = supervisor.status(SEPPIA_KEY)
        if seppia_status['running'] or self._seppia_meta.get('state') in ('STARTING', 'READY'):
            s_info = self.seppia_info()
            if s_info['online'] or s_info['starting']:
                return s_info
        swap_online = self.is_llama_swap_running()
        info = self.backend_info(swap_online)
        info['engine'] = 'llama-swap'
        info['starting'] = False
        info['running_models'] = []
        info['loading'] = []
        return info

    def _owned_command(self):
        process = supervisor.owned_process(KEY)
        if not process:
            return None
        try:
            return process.cmdline()
        except Exception:
            return None

    def _listener(self):
        """(PID, bind address) of the process listening on the server port."""
        try:
            import psutil
            port = model_server.port()
            for connection in psutil.net_connections('tcp'):
                if connection.status == 'LISTEN' and connection.laddr and connection.laddr.port == port:
                    ip = connection.laddr.ip
                    return connection.pid, ('0.0.0.0' if ip in ('0.0.0.0', '::') else ip) + f':{port}'
        except Exception:
            pass
        return None, None

    def _port_owner(self):
        return self._listener()[0]

    def backend_info(self, online=None):
        """Everything the UI needs to say which server runs, where, and who owns it."""
        online = self.is_llama_swap_running() if online is None else online
        status = supervisor.status(KEY)
        command = self._owned_command() if status['owned'] else None
        listen = None
        config_path = None
        if command:
            for flag, value in zip(command, command[1:]):
                if flag == '-listen':
                    listen = value
                elif flag == '-config':
                    config_path = value
        generated = model_server.generated_config_path()
        info = {'online': online, 'owned': status['owned'], 'pid': status['pid'],
                'url': model_server.local_url(), 'api_url': model_server.api_url(),
                'listen': listen, 'lan': bool(listen and listen.startswith(('0.0.0.0', '[::]'))),
                'lan_urls': [], 'config_path': config_path or str(generated),
                'stale_config': bool(config_path) and Path(config_path) != generated,
                'log': supervisor.records.get(KEY, {}).get('log'),
                'executable': str(model_server.swap_executable() or '')}
        if online and not status['owned']:
            info['pid'], info['listen'] = self._listener()
            info['lan'] = bool(info['listen'] and info['listen'].startswith('0.0.0.0'))
        if info['lan']:
            port = model_server.port()
            info['lan_urls'] = [f'http://{ip}:{port}/v1' for ip in model_server.lan_addresses()]
        return info

    def describe(self, info=None):
        info = info or self.backend_info()
        if not info['online']:
            return tr('Остановлен')
        if info['owned']:
            who = tr('запущен Station, PID {pid}', pid=info['pid'])
        else:
            who = tr('запущен вне Station, PID {pid}', pid=info['pid']) if info['pid'] else tr('запущен вне Station')
        where = info['listen'] or info['url'].removeprefix('http://')
        return tr('Работает на {address} ({owner})', address=where, owner=who)

    def start_llama_swap(self, config_path=None):
        """Start the server with the generated configuration. Returns a result dictionary."""
        path = Path(config_path) if config_path else model_server.generated_config_path()
        if self.is_llama_swap_running():
            info = self.backend_info(True)
            if not info['owned']:
                if info['pid']:
                    message = tr('{server} уже работает на {url}, но запущен не Station (PID {pid}). Station не управляет его конфигурацией.',
                        server=model_server.SERVER_TITLE, url=info['url'], pid=info['pid'])
                else:
                    message = tr('{server} уже работает на {url}, но запущен не Station. Station не управляет его конфигурацией.',
                        server=model_server.SERVER_TITLE, url=info['url'])
                return _result(True, message, Info=info)
            return _result(True, tr('{server} уже работает: {url}', server=model_server.SERVER_TITLE, url=info['url']), Info=info)
        exe = model_server.swap_executable()
        if not exe:
            return _result(False, model_server.describe_missing_runtime())
        if not path.is_file():
            return _result(False, tr('Нет конфигурации сервера моделей ({path}). Загрузите модель на странице «Станция» — '
                'Station создаст конфигурацию из профилей моделей.', path=path))
        listen = model_server.listen_address()
        supervisor.start(KEY, [str(exe), '-config', str(path), '-listen', listen], cwd=str(exe.parent))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if not supervisor.status(KEY)['running']:
                log = supervisor.records.get(KEY, {}).get('log', '')
                return _result(False, tr('{server} завершился сразу после запуска. Возможно, порт {port} занят. Журнал: {log}',
                    server=model_server.SERVER_TITLE, port=model_server.port(), log=log))
            if self.is_llama_swap_running():
                info = self.backend_info(True)
                extra = (' ' + tr('Доступ из сети: {urls}', urls=', '.join(info['lan_urls']))) if info['lan_urls'] else ''
                return _result(True, tr('{server} запущен: {url} (PID {pid}).', server=model_server.SERVER_TITLE,
                    url=info['api_url'], pid=info['pid']) + extra, Info=info)
            time.sleep(.25)
        return _result(False, tr('{server} не ответил за 15 секунд на {url}. Журнал: {log}', server=model_server.SERVER_TITLE,
            url=model_server.local_url(), log=supervisor.records.get(KEY, {}).get('log', '')))

    def stop_llama_swap(self):
        if not self.is_llama_swap_running() and not supervisor.status(KEY)['running']:
            return _result(True, tr('{server} уже остановлен.', server=model_server.SERVER_TITLE))
        if self.is_llama_swap_running() and not supervisor.status(KEY)['owned']:
            pid = self._port_owner()
            if pid:
                message = tr('{server} на {url} запущен не Station (PID {pid}). Остановите его там, где запускали.',
                    server=model_server.SERVER_TITLE, url=model_server.local_url(), pid=pid)
            else:
                message = tr('{server} на {url} запущен не Station. Остановите его там, где запускали.',
                    server=model_server.SERVER_TITLE, url=model_server.local_url())
            return _result(False, message)
        pid = supervisor.status(KEY)['pid']
        result = supervisor.stop(KEY)
        if result['success']:
            return _result(True, tr('{server} остановлен (PID {pid}), порт {port} свободен.',
                server=model_server.SERVER_TITLE, pid=pid, port=model_server.port()))
        return _result(False, tr('Не удалось остановить {server} (PID {pid}): {error}',
            server=model_server.SERVER_TITLE, pid=pid, error=result['message']))

    def start_seppia(self, profile, assigned_gpus=None):
        """Start seppia.exe in background with CREATE_NO_WINDOW and poll GET /v1/models until ready."""
        bind_host = seppia_bind_host(profile)
        local_host = seppia_local_host(bind_host)
        port = int(getattr(profile, 'seppia_port', 8080) or 8080)
        if self.is_seppia_running(local_host, port):
            if not supervisor.status(SEPPIA_KEY)['owned']:
                pid = self._listener_port(port)[0]
                return _result(False, tr('Порт {port} уже занят внешним процессом seppia{pid}. Остановите его перед запуском.',
                    port=port, pid=f' (PID {pid})' if pid else ''))
            stopped = self.stop_seppia()
            if not stopped['Success']:
                return stopped
        try:
            argv, env, warnings = build_seppia_command(profile, assigned_gpus=assigned_gpus)
        except Exception as exc:
            self._seppia_meta['state'] = 'ERROR'
            return _result(False, str(exc))
        Path(env['SEPPIA_QCACHE_DIR']).mkdir(parents=True, exist_ok=True)
        self._seppia_meta = {
            'profile_id': profile.id,
            'model_id': profile.backend_model_id,
            'host': bind_host,
            'local_host': local_host,
            'port': port,
            'executable': argv[0],
            'state': 'STARTING',
        }
        supervisor.start(SEPPIA_KEY, argv, cwd=str(Path(argv[0]).parent), env=env, visible=False)
        engine = SeppiaEngine(f'http://{local_host}:{port}')
        timeout_sec = max(int(getattr(profile, 'startup_timeout', 240) or 240), 90)
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            if not supervisor.status(SEPPIA_KEY)['running']:
                self._seppia_meta['state'] = 'ERROR'
                tail = supervisor.tail(SEPPIA_KEY, limit=8000)
                parsed = parse_seppia_log(tail)
                log_path = supervisor.records.get(SEPPIA_KEY, {}).get('log', '')
                err_detail = '; '.join(parsed.get('errors') or [])
                if err_detail:
                    return _result(False, tr('seppia завершился с ошибкой: {error}. Журнал: {log}', error=err_detail, log=log_path))
                return _result(False, tr('seppia завершился до готовности (порт {port}). Журнал: {log}', port=port, log=log_path))
            if engine.is_online():
                self._seppia_meta['state'] = 'READY'
                info = self.seppia_info(True)
                extra = (' ' + tr('Доступ из сети: {urls}', urls=', '.join(info['lan_urls']))) if info['lan_urls'] else ''
                return _result(True, tr('seppia запущен: {url} (PID {pid}).', url=info['api_url'], pid=info['pid']) + extra,
                    Info=info, Warnings=warnings)
            time.sleep(0.5)
        self.stop_seppia()
        self._seppia_meta['state'] = 'ERROR'
        return _result(False, tr('seppia не ответил за {seconds} секунд на http://{host}:{port}/v1/models. Журнал: {log}',
            seconds=timeout_sec, host=local_host, port=port, log=supervisor.records.get(SEPPIA_KEY, {}).get('log', '')))

    def start_strata(self, profile, assigned_gpus=None):
        """Start Strata server in background with CREATE_NO_WINDOW and poll GET /v1/models until ready."""
        bind_host = strata_bind_host(profile)
        local_host = strata_local_host(bind_host)
        port = int(getattr(profile, 'strata_port', 9393) or 9393)
        if self.is_strata_running(local_host, port):
            if not supervisor.status(STRATA_KEY)['owned']:
                pid = self._listener_port(port)[0]
                return _result(False, tr('Порт {port} уже занят внешним процессом Strata{pid}. Остановите его перед запуском.',
                    port=port, pid=f' (PID {pid})' if pid else ''))
            stopped = self.stop_strata()
            if not stopped['Success']:
                return stopped
        try:
            argv, env, cwd, warnings = build_strata_command(profile, assigned_gpus=assigned_gpus)
        except Exception as exc:
            self._strata_meta['state'] = 'ERROR'
            return _result(False, str(exc))
        self._strata_meta = {
            'profile_id': profile.id,
            'model_id': profile.backend_model_id,
            'host': bind_host,
            'local_host': local_host,
            'port': port,
            'executable': argv[0],
            'config_path': getattr(profile, 'strata_config', '') or '',
            'state': 'STARTING',
        }
        supervisor.start(STRATA_KEY, argv, cwd=cwd, env=env, visible=False)
        engine = StrataEngine(f'http://{local_host}:{port}')
        timeout_sec = max(int(getattr(profile, 'startup_timeout', 240) or 240), 90)
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            if not supervisor.status(STRATA_KEY)['running']:
                self._strata_meta['state'] = 'ERROR'
                tail = supervisor.tail(STRATA_KEY, limit=8000)
                parsed = parse_strata_log(tail)
                log_path = supervisor.records.get(STRATA_KEY, {}).get('log', '')
                err_detail = '; '.join(parsed.get('errors') or [])
                if err_detail:
                    return _result(False, tr('Strata завершился с ошибкой: {error}. Журнал: {log}', error=err_detail, log=log_path))
                return _result(False, tr('Strata завершился до готовности (порт {port}). Журнал: {log}', port=port, log=log_path))
            if engine.is_online():
                self._strata_meta['state'] = 'READY'
                info = self.strata_info(True)
                extra = (' ' + tr('Доступ из сети: {urls}', urls=', '.join(info['lan_urls']))) if info['lan_urls'] else ''
                return _result(True, tr('Strata запущен: {url} (PID {pid}).', url=info['api_url'], pid=info['pid']) + extra,
                    Info=info, Warnings=warnings)
            time.sleep(0.5)
        self.stop_strata()
        self._strata_meta['state'] = 'ERROR'
        return _result(False, tr('Strata не ответил за {seconds} секунд на http://{host}:{port}/v1/models. Журнал: {log}',
            seconds=timeout_sec, host=local_host, port=port, log=supervisor.records.get(STRATA_KEY, {}).get('log', '')))

    def stop_strata(self):
        local_host = strata_local_host(self._strata_meta.get('host'))
        port = int(self._strata_meta.get('port') or 9393)
        if not supervisor.status(STRATA_KEY)['running'] and not self.is_strata_running(local_host, port):
            self._strata_meta['state'] = 'STOPPED'
            return _result(True, tr('Strata уже остановлен.'))
        if self.is_strata_running(local_host, port) and not supervisor.status(STRATA_KEY)['owned']:
            pid = self._listener_port(port)[0]
            return _result(False, tr('Strata на http://{host}:{port} запущен не Station{pid}. Остановите его вручную.',
                host=local_host, port=port, pid=f' (PID {pid})' if pid else ''))
        pid = supervisor.status(STRATA_KEY)['pid']
        result = supervisor.stop(STRATA_KEY, timeout=10)
        if result['success']:
            release_deadline = time.monotonic() + 5.0
            while time.monotonic() < release_deadline and self._is_port_listening(port):
                time.sleep(0.2)
            self._strata_meta['state'] = 'STOPPED'
            return _result(True, tr('Strata остановлен (PID {pid}), порт {port} и память освобождены.', pid=pid, port=port))
        return _result(False, tr('Не удалось остановить Strata (PID {pid}): {error}', pid=pid, error=result['message']))

    def stop_seppia(self):
        local_host = seppia_local_host(self._seppia_meta.get('host'))
        port = int(self._seppia_meta.get('port') or 8080)
        if not supervisor.status(SEPPIA_KEY)['running'] and not self.is_seppia_running(local_host, port):
            self._seppia_meta['state'] = 'STOPPED'
            return _result(True, tr('seppia уже остановлен.'))
        if self.is_seppia_running(local_host, port) and not supervisor.status(SEPPIA_KEY)['owned']:
            pid = self._listener_port(port)[0]
            return _result(False, tr('seppia на http://{host}:{port} запущен не Station{pid}. Остановите его вручную.',
                host=local_host, port=port, pid=f' (PID {pid})' if pid else ''))
        pid = supervisor.status(SEPPIA_KEY)['pid']
        result = supervisor.stop(SEPPIA_KEY, timeout=10)
        if result['success']:
            release_deadline = time.monotonic() + 5.0
            while time.monotonic() < release_deadline and self._is_port_listening(port):
                time.sleep(0.2)
            self._seppia_meta['state'] = 'STOPPED'
            return _result(True, tr('seppia остановлен (PID {pid}), порт {port} и память освобождены.', pid=pid, port=port))
        return _result(False, tr('Не удалось остановить seppia (PID {pid}): {error}', pid=pid, error=result['message']))

    def free_gpu(self):
        # No kill-by-name fallback. Backend API manages its own models.
        ok = True
        if supervisor.status(STRATA_KEY)['running'] or self.is_strata_running():
            if supervisor.status(STRATA_KEY)['owned']:
                ok = self.stop_strata()['Success'] and ok
            else:
                return False
        if supervisor.status(SEPPIA_KEY)['running'] or self.is_seppia_running():
            if supervisor.status(SEPPIA_KEY)['owned']:
                ok = self.stop_seppia()['Success']
            else:
                return False
        if self.is_llama_swap_running() and not supervisor.status(KEY)['owned']:
            return False
        if not self.is_llama_swap_running():
            return ok
        engine = LlamaSwapEngine()
        if not engine.unload_models():
            # Some Windows llama-swap builds cannot signal a CREATE_NO_WINDOW child.
            # Only the independently identified Station-owned process tree may be stopped.
            return self.stop_llama_swap()['Success'] and ok
        try:
            if not engine.request('/running', timeout=5).get('running', []):
                return ok
            return self.stop_llama_swap()['Success'] and ok
        except Exception:
            return False

    def stop_all(self):
        success = True
        for key in list(supervisor.records):
            if key.startswith('service:'):
                success = supervisor.stop(key)['success'] and success
        return success

pm = ProcessManager()
