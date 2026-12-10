"""The model server (llama-swap and seppia) lifecycle. Every start uses Station configuration."""
import socket
import time
from pathlib import Path
from . import model_server
from .supervisor import supervisor
from .engines.llama_swap import LlamaSwapEngine
from .engines.seppia import SeppiaEngine, build_seppia_command, find_seppia_executable, parse_seppia_log
from .engines.seppia_proxy import SeppiaTelemetryProxy, find_free_port
from .i18n import tr

KEY = 'service:llama-swap'
SEPPIA_KEY = 'service:seppia'


def _result(success, message, **details):
    return {'Success': success, 'Message': message, **details}


class ProcessManager:
    def __init__(self):
        self._seppia_proxy = None
        self._seppia_meta = {
            'profile_id': None,
            'model_id': None,
            'host': '127.0.0.1',
            'port': 8080,
            'internal_port': None,
            'telemetry_compat': 'auto',
            'executable': '',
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
        h = (host or self._seppia_meta.get('host') or '127.0.0.1').strip()
        p = int(port or self._seppia_meta.get('port') or 8080)
        return SeppiaEngine(f'http://{h}:{p}').is_online()

    def seppia_info(self, online=None):
        host = (self._seppia_meta.get('host') or '127.0.0.1').strip()
        port = int(self._seppia_meta.get('port') or 8080)
        url = f'http://{host}:{port}'
        status = supervisor.status(SEPPIA_KEY)
        online = self.is_seppia_running(host, port) if online is None else online
        starting = bool(status['running'] and not online and self._seppia_meta.get('state') == 'STARTING')
        log_path = supervisor.records.get(SEPPIA_KEY, {}).get('log')
        parsed = parse_seppia_log(supervisor.tail(SEPPIA_KEY, limit=16000)) if (status['running'] or log_path) else {}
        proxy_metrics = self._seppia_proxy.get_metrics() if self._seppia_proxy else {}
        live_metrics = {
            'tok_s': proxy_metrics.get('tok_s') if proxy_metrics.get('tok_s') is not None else parsed.get('tok_s'),
            'ttft_ms': proxy_metrics.get('ttft_ms'),
            'cache_hit_pct': proxy_metrics.get('cache_hit_pct') if proxy_metrics.get('cache_hit_pct') is not None else parsed.get('cache_hit_pct'),
            'reused': proxy_metrics.get('reused') if proxy_metrics.get('reused') is not None else parsed.get('reused'),
            'prefilled': proxy_metrics.get('prefilled') if proxy_metrics.get('prefilled') is not None else parsed.get('prefilled'),
            'accept': proxy_metrics.get('accept') if proxy_metrics.get('accept') is not None else parsed.get('accept'),
        }
        models = SeppiaEngine(url).list_models() if online else []
        model_id = self._seppia_meta.get('model_id')
        if not models and online and model_id:
            models = [model_id]
        exe = self._seppia_meta.get('executable') or str(find_seppia_executable() or '')
        return {
            'engine': 'seppia',
            'online': online,
            'starting': starting,
            'owned': status['owned'],
            'pid': status['pid'] or (self._listener_port(port)[0] if online else None),
            'url': url,
            'api_url': url + '/v1',
            'listen': f'{host}:{port}',
            'lan': host in ('0.0.0.0', '::'),
            'lan_urls': [],
            'config_path': '',
            'stale_config': False,
            'log': log_path,
            'executable': exe,
            'running_models': models,
            'loading': [model_id] if (starting and model_id) else [],
            'seppia_status': parsed,
            'telemetry_compat': self._seppia_meta.get('telemetry_compat', 'auto'),
            'proxy_active': self._seppia_proxy is not None,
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

    def active_backend_info(self):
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

    def start_seppia(self, profile):
        """Start seppia.exe in background with CREATE_NO_WINDOW and optional telemetry compat proxy."""
        host = (getattr(profile, 'seppia_host', '127.0.0.1') or '127.0.0.1').strip()
        port = int(getattr(profile, 'seppia_port', 8080) or 8080)
        telemetry_compat = (getattr(profile, 'seppia_telemetry_compat', 'auto') or 'auto').strip().lower()
        use_proxy = telemetry_compat in ('auto', 'on')

        if self.is_seppia_running(host, port) or self._is_port_listening(port):
            if not supervisor.status(SEPPIA_KEY)['owned'] and self._seppia_proxy is None:
                pid = self._listener_port(port)[0]
                return _result(False, tr('Порт {port} уже занят внешним процессом seppia{pid}. Остановите его перед запуском.',
                    port=port, pid=f' (PID {pid})' if pid else ''))
            stopped = self.stop_seppia()
            if not stopped['Success']:
                return stopped

        upstream_host = '127.0.0.1' if host in ('0.0.0.0', '::') else host
        internal_port = find_free_port(upstream_host, exclude_port=port) if use_proxy else port
        try:
            argv, env, warnings = build_seppia_command(
                profile,
                host_override=upstream_host if use_proxy else host,
                port_override=internal_port,
            )
        except Exception as exc:
            self._seppia_meta['state'] = 'ERROR'
            return _result(False, str(exc))
        Path(env['SEPPIA_QCACHE_DIR']).mkdir(parents=True, exist_ok=True)
        self._seppia_meta = {
            'profile_id': profile.id,
            'model_id': profile.backend_model_id,
            'host': host,
            'port': port,
            'internal_port': internal_port if use_proxy else None,
            'telemetry_compat': telemetry_compat,
            'executable': argv[0],
            'state': 'STARTING',
        }
        supervisor.start(SEPPIA_KEY, argv, cwd=str(Path(argv[0]).parent), env=env, visible=False)
        engine = SeppiaEngine(f'http://{upstream_host}:{internal_port}')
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
                return _result(False, tr('seppia завершился до готовности (порт {port}). Журнал: {log}', port=internal_port, log=log_path))
            if engine.is_online():
                if use_proxy:
                    try:
                        proxy = SeppiaTelemetryProxy(
                            host, port, upstream_host, internal_port,
                            log_metrics_fn=lambda: parse_seppia_log(supervisor.tail(SEPPIA_KEY, limit=16000)),
                        )
                        proxy.start()
                        self._seppia_proxy = proxy
                    except Exception as exc:
                        self.stop_seppia()
                        self._seppia_meta['state'] = 'ERROR'
                        return _result(False, tr('Не удалось запустить прокси телеметрии seppia на порту {port}: {error}', port=port, error=exc))
                self._seppia_meta['state'] = 'READY'
                info = self.seppia_info(True)
                return _result(True, tr('seppia запущен: {url} (PID {pid}).', url=info['api_url'], pid=info['pid']),
                    Info=info, Warnings=warnings)
            time.sleep(0.5)
        self.stop_seppia()
        self._seppia_meta['state'] = 'ERROR'
        return _result(False, tr('seppia не ответил за {seconds} секунд на http://{host}:{port}/v1/models. Журнал: {log}',
            seconds=timeout_sec, host=upstream_host, port=internal_port, log=supervisor.records.get(SEPPIA_KEY, {}).get('log', '')))

    def stop_seppia(self):
        if self._seppia_proxy is not None:
            try:
                self._seppia_proxy.stop()
            finally:
                self._seppia_proxy = None
        host = (self._seppia_meta.get('host') or '127.0.0.1').strip()
        port = int(self._seppia_meta.get('port') or 8080)
        internal_port = self._seppia_meta.get('internal_port')
        if not supervisor.status(SEPPIA_KEY)['running'] and not self.is_seppia_running(host, port):
            self._seppia_meta['state'] = 'STOPPED'
            self._seppia_meta['internal_port'] = None
            return _result(True, tr('seppia уже остановлен.'))
        if self.is_seppia_running(host, port) and not supervisor.status(SEPPIA_KEY)['owned']:
            pid = self._listener_port(port)[0]
            return _result(False, tr('seppia на http://{host}:{port} запущен не Station{pid}. Остановите его вручную.',
                host=host, port=port, pid=f' (PID {pid})' if pid else ''))
        pid = supervisor.status(SEPPIA_KEY)['pid']
        result = supervisor.stop(SEPPIA_KEY, timeout=10)
        if result['success']:
            release_deadline = time.monotonic() + 5.0
            check_ports = [p for p in (port, internal_port) if p]
            while time.monotonic() < release_deadline and any(self._is_port_listening(p) for p in check_ports):
                time.sleep(0.2)
            self._seppia_meta['state'] = 'STOPPED'
            self._seppia_meta['internal_port'] = None
            return _result(True, tr('seppia остановлен (PID {pid}), порт {port} и память освобождены.', pid=pid, port=port))
        return _result(False, tr('Не удалось остановить seppia (PID {pid}): {error}', pid=pid, error=result['message']))

    def free_gpu(self):
        # No kill-by-name fallback. Backend API manages its own models.
        ok = True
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
        if self._seppia_proxy is not None:
            try:
                self._seppia_proxy.stop()
            finally:
                self._seppia_proxy = None
        success = True
        for key in list(supervisor.records):
            if key.startswith('service:'):
                success = supervisor.stop(key)['success'] and success
        return success

pm = ProcessManager()
