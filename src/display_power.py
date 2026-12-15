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


def _default_post_message():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    fn = user32.PostMessageW
    fn.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    fn.restype = wintypes.BOOL
    return fn


def turn_off_display_now(post_message=None) -> bool:
    """Send SC_MONITORPOWER (MONITOR_OFF) asynchronously via PostMessageW."""
    if post_message is None and sys.platform != 'win32':
        return False
    try:
        fn = post_message or _default_post_message()
        return bool(fn(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF))
    except Exception:
        log.exception('Failed to turn off display')
        return False


def schedule_display_off(delay_sec: float = 0.45, *, post_message=None, spawn=None) -> bool:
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
