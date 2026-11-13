"""Colors and small helpers shared by the control center and its page modules."""
BG = '#10161e'
PANEL = '#18222e'
EDGE = '#28394a'
TEXT = '#e6eef6'
MUTED = '#91a2b4'
ACCENT = '#56d6b1'
WARNING = '#f8ad88'


def number(value, suffix=''):
    return '—' if value is None else f'{value:g}{suffix}'


def apply_window_icon(window):
    """Apply Station icon via Tkinter and Win32 API immediately so no feather icon ever flashes."""
    if not window:
        return
    try:
        if not window.winfo_exists():
            return
    except Exception:
        return
    import sys
    from ..paths import resource_path
    ico_path = str(resource_path('assets/brand/station.ico'))
    try:
        window.iconbitmap(ico_path)
    except Exception:
        pass
    try:
        from PIL import ImageTk
        from ..branding import mark_image
        if not hasattr(window, '_window_icon_img'):
            window._window_icon_img = ImageTk.PhotoImage(mark_image(64))
        window.iconphoto(True, window._window_icon_img)
    except Exception:
        pass
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LocalAgent.AIStation.3')
            hwnd = window.winfo_id()
            root_hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
            if not hasattr(apply_window_icon, '_cached_hicons'):
                # LR_LOADFROMFILE = 0x0010, IMAGE_ICON = 1
                h_big = ctypes.windll.user32.LoadImageW(None, ico_path, 1, 48, 48, 0x0010)
                h_sm = ctypes.windll.user32.LoadImageW(None, ico_path, 1, 16, 16, 0x0010)
                apply_window_icon._cached_hicons = (h_big, h_sm)
                fn = getattr(ctypes.windll.user32, 'SetClassLongPtrW', ctypes.windll.user32.SetClassLongW)
                fn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
                fn.restype = ctypes.c_void_p
                apply_window_icon._set_class = fn
            hicon_big, hicon_sm = apply_window_icon._cached_hicons
            set_class = apply_window_icon._set_class
            if hicon_big:
                ctypes.windll.user32.SendMessageW(root_hwnd, 0x0080, 1, hicon_big)
                set_class(root_hwnd, -14, hicon_big)
            if hicon_sm:
                ctypes.windll.user32.SendMessageW(root_hwnd, 0x0080, 0, hicon_sm)
                set_class(root_hwnd, -34, hicon_sm)
        except Exception:
            pass

