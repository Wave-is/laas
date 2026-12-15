"""Global Windows hotkeys on a dedicated message-loop thread."""
import ctypes
from ctypes import wintypes
import logging
import sys
import threading

log = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

HOTKEY_DISPLAY_OFF = 1
HOTKEY_UNLOAD_MODEL = 2

DEFAULT_HOTKEYS = (
    (HOTKEY_DISPLAY_OFF, MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, 0x44, 'display_off'),   # Ctrl+Alt+Shift+D
    (HOTKEY_UNLOAD_MODEL, MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, 0x55, 'unload_model'),  # Ctrl+Alt+Shift+U
)


class GlobalHotkeyManager:
    """Registers global system hotkeys on Windows and invokes mapped callbacks."""

    def __init__(self, callbacks=None):
        self.callbacks = dict(callbacks or {})
        self._lock = threading.Lock()
        self._thread = None
        self._thread_id = None
        self._running = False
        self._registered = []

    @property
    def active(self) -> bool:
        return self._running

    def start(self) -> bool:
        if sys.platform != 'win32':
            return False
        with self._lock:
            if self._running:
                return True
            ready = threading.Event()
            self._running = True
            self._thread = threading.Thread(
                target=self._loop, args=(ready,), name='laas-global-hotkeys', daemon=True
            )
            self._thread.start()
        ready.wait(timeout=1.5)
        return self._running

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            tid = self._thread_id
            thread = self._thread
        if sys.platform == 'win32' and tid:
            try:
                user32 = ctypes.windll.user32
                user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                user32.PostThreadMessageW.restype = wintypes.BOOL
                user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)

    def dispatch(self, action_name: str) -> bool:
        cb = self.callbacks.get(action_name)
        if not cb:
            return False
        try:
            cb()
            return True
        except Exception:
            log.exception('Global hotkey action failed: %s', action_name)
            return False

    def _loop(self, ready: threading.Event):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = wintypes.BOOL

        self._thread_id = kernel32.GetCurrentThreadId()
        registered = []
        id_to_action = {}
        for hid, mods, vk, action in DEFAULT_HOTKEYS:
            try:
                if user32.RegisterHotKey(None, hid, mods, vk):
                    registered.append(hid)
                    id_to_action[hid] = action
                else:
                    log.debug('Could not register global hotkey id=%s', hid)
            except Exception:
                log.debug('RegisterHotKey exception for id=%s', hid, exc_info=True)
        self._registered = registered
        ready.set()

        msg = wintypes.MSG()
        try:
            while self._running:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == WM_HOTKEY:
                    action = id_to_action.get(int(msg.wParam))
                    if action:
                        self.dispatch(action)
        finally:
            for hid in registered:
                try:
                    user32.UnregisterHotKey(None, hid)
                except Exception:
                    pass
            self._registered = []
            self._thread_id = None
            self._running = False
