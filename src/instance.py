"""One control center per data directory, with a loopback SHOW-only channel and Win32 Named Mutex."""
import hashlib
import logging
import socket
import sys
import threading
import os
from pathlib import Path
from .paths import data_dir
from .i18n import tr

log = logging.getLogger(__name__)

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5


class StationInstance:
    def __init__(self, directory=None):
        self.directory = Path(directory or data_dir()).resolve()
        key = os.path.normcase(str(self.directory)).encode('utf-8')
        digest = hashlib.sha256(key).hexdigest()
        self.port = 47000 + int(digest[:8], 16) % 1500
        self.mutex_name = f'Local\\LocalAgentAIStation_{digest[:16]}'
        self.mutex_handle = None
        self.server = None
        self._listener = None
        self.stop = threading.Event()
        self.show_callback = None
        self.pending_show = False
        self._lock = threading.Lock()

    def acquire(self):
        """Acquire single-instance lock. Returns True if this is the primary instance, False if already running."""
        # 1. Win32 Named Mutex check (instant, kernel-level, zero race condition)
        if sys.platform == 'win32':
            try:
                import ctypes
                from ctypes import wintypes
                kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                kernel.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
                kernel.CreateMutexW.restype = wintypes.HANDLE
                kernel.CloseHandle.argtypes = [wintypes.HANDLE]
                handle = kernel.CreateMutexW(None, False, self.mutex_name)
                last_err = ctypes.get_last_error()
                if last_err in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED) or not handle:
                    # Another instance is already running (or exists with elevated security descriptor).
                    # Signal it to show window and exit this duplicate process cleanly.
                    if handle:
                        kernel.CloseHandle(handle)
                    self._signal_existing()
                    return False
                self.mutex_handle = handle
            except Exception as exc:
                log.debug("Win32 mutex check failed: %s", exc)

        # 2. Bind loopback socket for inter-process SHOW signals
        server = socket.socket()
        if sys.platform != 'win32':
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.settimeout(0.5)
        try:
            server.bind(('127.0.0.1', self.port))
            server.listen(5)
        except OSError:
            if self.mutex_handle:
                # We hold the Win32 named mutex; fall back to an OS-assigned port if the hashed port is OS-reserved.
                try:
                    server.bind(('127.0.0.1', 0))
                    server.listen(5)
                    self.port = server.getsockname()[1]
                except OSError:
                    server.close()
                    kernel.CloseHandle(self.mutex_handle)
                    self.mutex_handle = None
                    return False
            else:
                server.close()
                # If socket bind fails, try to notify existing instance and exit cleanly
                self._signal_existing()
                return False

        self.server = server
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            (self.directory / '.instance_port').write_text(str(self.port), encoding='ascii')
        except OSError:
            pass
        self._start_accept_loop()
        return True

    def _signal_existing(self):
        """Send SHOW command to the running primary instance."""
        port = self.port
        try:
            port_file = self.directory / '.instance_port'
            if port_file.is_file():
                raw = port_file.read_text(encoding='ascii').strip()
                if raw.isdigit():
                    port = int(raw)
        except OSError:
            pass
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=2.0) as peer:
                peer.sendall(b'SHOW\n')
                resp = peer.recv(64)
                if resp == b'LOCAL_AGENT_AI_STATION\n':
                    return True
        except OSError:
            pass
        return True  # Return True so duplicate process exits rather than crashing

    def _start_accept_loop(self):
        def run():
            while not self.stop.is_set():
                try:
                    client, _ = self.server.accept()
                    with client:
                        client.settimeout(1.5)
                        data = client.recv(64)
                        if data == b'SHOW\n':
                            with self._lock:
                                if self.show_callback:
                                    self.show_callback()
                                else:
                                    self.pending_show = True
                            client.sendall(b'LOCAL_AGENT_AI_STATION\n')
                except (OSError, AttributeError):
                    pass
        self._listener = threading.Thread(target=run, daemon=True)
        self._listener.start()

    def listen(self, show):
        """Attach the UI show callback; triggers immediately if a SHOW was already received during startup."""
        with self._lock:
            self.show_callback = show
            if self.pending_show:
                self.pending_show = False
                try:
                    show()
                except Exception:
                    pass

    def close(self):
        self.stop.set()
        if self.server is None and not self.mutex_handle:
            return
        if self.server:
            try:
                self.server.close()
            except Exception:
                pass
            self.server = None
        if self._listener and self._listener is not threading.current_thread():
            self._listener.join(timeout=2.5)
        try:
            port_file = self.directory / '.instance_port'
            if port_file.is_file():
                port_file.unlink()
        except OSError:
            pass
        if self.mutex_handle and sys.platform == 'win32':
            import ctypes
            from ctypes import wintypes
            close_handle = ctypes.WinDLL('kernel32').CloseHandle
            close_handle.argtypes = [wintypes.HANDLE]
            close_handle(self.mutex_handle)
            self.mutex_handle = None
