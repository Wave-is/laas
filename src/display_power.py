"""Immediate Windows monitor power-off via non-blocking Win32 PostMessageW."""
import logging
import sys
import threading
import time

log = logging.getLogger(__name__)

HWND_BROADCAST = 0xFFFF
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
MONITOR_OFF = 2
SMTO_ABORTIFHUNG = 0x0002

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _default_set_execution_state():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    fn = kernel32.SetThreadExecutionState
    fn.argtypes = [wintypes.DWORD]
    fn.restype = wintypes.DWORD
    return fn


def set_keep_awake(enabled: bool, set_exec_state=None) -> bool:
    """Prevent Windows idle sleep while still allowing displays to power off."""
    if set_exec_state is None and sys.platform != 'win32':
        return False
    flags = (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) if enabled else ES_CONTINUOUS
    try:
        fn = set_exec_state or _default_set_execution_state()
        return bool(fn(flags))
    except Exception:
        log.exception('Failed to update execution state (keep_awake=%s)', enabled)
        return False


def _default_post_message():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    fn = user32.SendMessageTimeoutW
    fn.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    fn.restype = ctypes.c_ssize_t

    def _send(hwnd, msg, wparam, lparam):
        result = ctypes.c_size_t(0)
        return bool(fn(hwnd, msg, wparam, lparam, SMTO_ABORTIFHUNG, 500, ctypes.byref(result)))

    return _send


def turn_off_display_now(post_message=None) -> bool:
    """Send SC_MONITORPOWER (MONITOR_OFF) via bounded SendMessageTimeoutW."""
    if post_message is None and sys.platform != 'win32':
        return False
    try:
        fn = post_message or _default_post_message()
        return bool(fn(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF))
    except Exception:
        log.exception('Failed to turn off display')
        return False


def schedule_display_off(delay_sec: float = 0.85, *, post_message=None, spawn=None) -> bool:
    """Turn off the display after a brief delay so menu close / mouse release won't wake it."""
    if post_message is None and sys.platform != 'win32':
        return False
    delay = max(0.0, float(delay_sec))

    def _run():
        try:
            if delay > 0:
                time.sleep(delay)
            turn_off_display_now(post_message=post_message)
        except Exception:
            log.exception('Scheduled display power-off failed')

    if spawn is not None:
        spawn(_run)
    else:
        threading.Thread(target=_run, name='laas-display-off', daemon=True).start()
    return True
