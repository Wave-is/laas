"""Responsive desktop control center. Workers communicate through a queue, never Tk calls."""
import json
import logging
import os
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as ctk
from ..paths import APP_NAME, VERSION, data_dir, resource_path
from ..config import config
from ..profile_storage import profile_storage
from ..hardware_topology import topology_engine
from ..gpu_modes import gpu_mode_manager
from ..controller import StationController
from ..process_manager import pm
from .. import model_server
from ..supervisor import supervisor
from ..storage import read_document, atomic_write, digest
from ..agent_sync import apply_preview
from ..tray_renderer import renderer
from ..shared_services import shared_services
from ..startup import should_start_minimized
from ..branding import mark_image
from ..i18n import LANGUAGES, current_language, tr
from ..app_updates import update_manager, UpdateState
from ..engine_updates import engine_update_manager, EngineUpdateState
from .update_dialog import UpdateDialog
from .tray_controls import TrayControls
from .gpu_confirmation import GpuControls
from .service_controls import ServiceControls
from .agent_controls import AgentControls
from .startup_controls import StartupControls
from .pages.models import ModelsPage
from .pages.hardware import HardwarePage
from .pages.displays import DisplaysPage
from .pages.cluster import ClusterPage
from .pages.monitoring import MonitoringPage
from .pages.logs import LogsPage
from .pages.schedules import SchedulesPage
from .pages.maintenance import MaintenancePage
from .pages.watchdog import WatchdogSection
from .pages.wizard import FirstRunWizard

from .common import BG, PANEL, EDGE, TEXT, MUTED, ACCENT, WARNING, number, apply_window_icon


def result_message(value):
    if 'Message' not in value:
        return tr('Готово')
    text = str(value['Message'])
    return {'Frontend process started': tr('Агент запущен'), 'Terminal opened': tr('Терминал агента открыт'),
            'No driver changes required': tr('Переключение GPU не требуется: режимы уже соответствуют профилю'),
            'Agent runtime selected': tr('Основной агент выбран'), 'Frontend selected': tr('Способ запуска агента выбран'),
            'Finish and close active agent sessions before changing GPU drivers': tr('Перед переключением GPU завершите и закройте сеансы агентов')}.get(text, text)

# Stable page ids; titles are translated only for display.
# Sidebar order. Each id needs a _build_<id>() method (see src/ui/pages) and a title below.
PAGE_IDS = ('station', 'hardware', 'displays', 'models', 'cluster', 'agents', 'services', 'monitoring', 'logs', 'startup', 'schedules', 'maintenance', 'settings')

def page_title(page_id):
    return {'station': tr('Станция'), 'hardware': tr('Оборудование'), 'displays': tr('Мониторы'), 'models': tr('Модели'), 'cluster': tr('LLM-кластер'),
            'agents': tr('Агенты'), 'services': tr('Службы'), 'monitoring': tr('Мониторинг'), 'logs': tr('Журналы'),
            'startup': tr('Автозапуск'), 'schedules': tr('Расписания'), 'maintenance': tr('Обслуживание'),
            'settings': tr('Настройки')}.get(page_id, page_id)

def testing_guide_path(language=None):
    """Testing guide in the interface language, falling back to the Russian original."""
    language = language or current_language()
    suffix = {'en': 'EN', 'uk': 'UK'}.get(language)
    if suffix:
        localized = resource_path(f'docs/TESTING_GUIDE_{suffix}.md')
        if localized.is_file():
            return localized
    return resource_path('docs/TESTING_GUIDE_RU.md')

def restart_command():
    """Command line that starts Station again with the same arguments."""
    import sys
    if getattr(sys, 'frozen', False):
        return [sys.executable, *sys.argv[1:]]
    return [sys.executable, str(Path(sys.argv[0]).resolve()), *sys.argv[1:]]

class StationButton(ctk.CTkButton):
    """A disabled button must look inactive: grey fill and muted text, never a pale accent."""
    def __init__(self, *args, primary=False, **kwargs):
        self.primary = primary
        super().__init__(*args, fg_color=ACCENT if primary else EDGE, text_color=BG if primary else TEXT,
            text_color_disabled='#5d6d7e', hover_color='#71e2c2' if primary else '#364a60', **kwargs)
    def configure(self, require_redraw=False, **kwargs):
        if 'state' in kwargs:
            target_fg = ACCENT if self.primary and kwargs['state'] == 'normal' else EDGE if kwargs['state'] == 'normal' else '#1f2b37'
            if (kwargs['state'] == self._state
                    and self._fg_color == self._check_color_type(target_fg, transparency=True)
                    and len(kwargs) == 1 and not require_redraw):
                return
            kwargs['fg_color'] = target_fg
        return super().configure(require_redraw=require_redraw, **kwargs)


class ProfileCombo(ctk.CTkComboBox):
    def __init__(self, *args, resolver, values, **kwargs):
        self.resolver = resolver
        self.labels = self._labels(values)
        super().__init__(*args, values=list(self.labels.values()), **kwargs)
    def _labels(self, values):
        from collections import Counter
        labels = {id: self.resolver(id) for id in values}
        counts = Counter(labels.values())
        return {id: label if counts[label] == 1 else f'{label} ({id})' for id, label in labels.items()}
    def get(self):
        value = super().get()
        return next((id for id, label in self.labels.items() if label == value), value)
    def set(self, value):
        super().set(self.labels.get(value, value))
    def configure(self, require_redraw=False, **kwargs):
        if 'values' in kwargs:
            self.labels = self._labels(kwargs['values'])
            kwargs['values'] = list(self.labels.values())
        return super().configure(require_redraw=require_redraw, **kwargs)


class EngineSwitch(ctk.CTkFrame):
    """Fixed-width, state-cached pill switch so periodic telemetry ticks never resize or redraw it."""

    def __init__(self, master, command=None, height=28):
        super().__init__(master, fg_color='#111b25', corner_radius=7, border_width=1, border_color=EDGE)
        self._command = command
        self._value = 'llama.cpp'
        self._state = 'normal'
        self._buttons = {}
        widths = (('llama.cpp', 82), ('seppia', 68), ('Strata', 66))
        for idx, (label, width) in enumerate(widths):
            btn = ctk.CTkButton(
                self,
                text=label,
                width=width,
                height=max(20, height - 4),
                corner_radius=5,
                font=('Segoe UI', 12),
                command=lambda val=label: self._clicked(val),
            )
            btn.pack(side='left', padx=(2 if idx == 0 else 1, 2 if idx == len(widths) - 1 else 1), pady=2)
            self._buttons[label] = btn
        self._apply_styles()

    def _clicked(self, value):
        if self._state != 'normal' or value == self._value:
            return
        self.set(value)
        if self._command:
            self._command(value)

    def _apply_styles(self):
        enabled = self._state == 'normal'
        for value, btn in self._buttons.items():
            selected = value == self._value
            btn.configure(
                fg_color=(ACCENT if enabled else EDGE) if selected else '#111b25',
                hover_color='#71e2c2' if selected else EDGE,
                text_color=BG if selected else TEXT,
                text_color_disabled='#9fb1c4' if selected else '#5d6d7e',
                state=self._state,
            )

    def get(self):
        return self._value

    def cget(self, attribute_name):
        if attribute_name == 'state':
            return self._state
        return super().cget(attribute_name)

    def set(self, value):
        if value not in self._buttons or value == self._value:
            return
        self._value = value
        self._apply_styles()

    def configure(self, require_redraw=False, **kwargs):
        changed = False
        if 'command' in kwargs:
            self._command = kwargs.pop('command')
        if 'state' in kwargs:
            new_state = kwargs.pop('state')
            if new_state != self._state:
                self._state = new_state
                changed = True
        if kwargs or require_redraw:
            super().configure(require_redraw=require_redraw, **kwargs)
        if changed:
            self._apply_styles()

class ControlCenter(ModelsPage, HardwarePage, DisplaysPage, ClusterPage, MonitoringPage, LogsPage, SchedulesPage, MaintenancePage, WatchdogSection, FirstRunWizard, AgentControls, StartupControls, ServiceControls, GpuControls, TrayControls, ctk.CTk):
    def __init__(self, start_minimized=False, no_tray=False, skip_startup=False, from_startup=False):
        super().__init__()
        early_minimized = should_start_minimized(
            start_minimized=start_minimized,
            from_startup=from_startup,
            startup_cfg=config.get('startup'),
            has_tray=not no_tray,
        )
        if early_minimized:
            self.withdraw()
        ctk.set_appearance_mode('dark')
        self.title(tr('{app} — центр управления', app=APP_NAME))
        self.geometry('1180x790')
        self.minsize(1080, 680)
        self.configure(fg_color=BG)
        if sys.platform == 'win32':
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                kernel32.GetCurrentThread.restype = ctypes.c_void_p
                kernel32.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
                # THREAD_PRIORITY_ABOVE_NORMAL = 1 protects UI responsiveness from compute saturation
                kernel32.SetThreadPriority(kernel32.GetCurrentThread(), 1)
            except Exception:
                pass
        self._set_window_icon()
        self.events = queue.Queue()
        self.pending_actions = {}
        self.stop_event = threading.Event()
        self._ui_heartbeat = time.monotonic()
        self._last_freeze_dump = 0.0
        self.controller = StationController()
        self.topology = None
        self.tray = None
        self.no_tray = no_tray
        self.skip_startup = skip_startup
        self.tray_icons = []
        self._keep_awake_active = False
        self._hotkeys = None
        self.backend_online = False
        self.backend_info = None
        self.ready_model_ids = set()
        self.ready_model_names = []
        self.frontend_running = {}
        self.frontend_states = {}
        self.dashboard_gpus = {}
        self.dashboard_gpu_ids = None
        self.tray_signature = None
        self.busy = False
        self.busy_label = ''
        self.pages = {}
        self._built_pages = set()
        # Extension points for page modules: UI-thread telemetry callbacks, background poll callbacks
        # (called on the polling thread with the same snapshot) and extra Settings sections.
        self.telemetry_hooks = []
        self.poll_hooks = []
        self.page_show_hooks = {}
        self.controls = []
        self.gpu_widgets = {}
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        try:
            model_server.fill_missing_folders(profile_storage.model_profiles.values())
        except Exception:
            logging.getLogger(__name__).exception('Cannot fill engine/models folders')
        self._build_sidebar()
        self.body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.body.grid(row=0, column=1, sticky='nsew', padx=24, pady=(14, 14))
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(2, weight=1)
        self.heading = ctk.CTkLabel(self.body, text=tr('Ваша локальная AI-станция'), font=('Segoe UI', 24, 'bold'), anchor='w', height=0)
        self.heading.grid(row=0, column=0, sticky='ew')
        self.status_label = ctk.CTkLabel(self.body, text=tr('Обнаружение оборудования и агентов…'), text_color=MUTED, anchor='w',
            justify='left', wraplength=900, height=0)
        self.status_label.grid(row=1, column=0, sticky='ew', pady=(2, 8))
        self._init_background_services()
        self._ensure_page_built('station')
        self.show_page('station')
        self.protocol('WM_DELETE_WINDOW', self.hide_to_tray)
        self.after(50, self._set_window_icon)
        self.after(100, self._drain_events)
        self.worker(self.controller.discover_agents, self._agents_discovered, label=tr('Поиск агентов'))
        threading.Thread(target=self._poll, daemon=True).start()
        if not no_tray:
            self._create_tray()
        if profile_storage.warnings:
            self.after(3000, lambda: self.status_label.configure(text=tr('Предупреждение: {details}', details='; '.join(profile_storage.warnings)[:380]), text_color='#f8ad88'))
        minimized_in_tray = should_start_minimized(
            start_minimized=start_minimized,
            from_startup=from_startup,
            startup_cfg=config.get('startup'),
            has_tray=bool(self.tray),
        )
        if minimized_in_tray:
            self.withdraw()
        elif early_minimized:
            self.deiconify()
        self._last_update_check = time.time()
        update_manager.subscribe(self._on_app_update_event)
        if config.get('app_update_check', True):
            self.after(15000, self._initial_update_check)
        self._last_engine_update_check = time.time()
        engine_update_manager.subscribe(self._on_engine_update_event)
        if config.get('engine_update_check', True):
            self.after(25000, self._initial_engine_update_check)
        if config.get('global_hotkeys_enabled', True):
            self._setup_global_hotkeys(True)
        if not config.get('first_run_completed') and not config.get('models_dir') and not no_tray and not minimized_in_tray:
            self.after(1500, self._open_first_run_wizard)
        # Page modules may define _after_build_<name>(self) for work that needs the finished window.
        for name in sorted(n for n in dir(self) if n.startswith('_after_build_')):
            try:
                getattr(self, name)()
            except Exception:
                logging.getLogger(__name__).exception('After-build hook failed: %s', name)

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=215, fg_color='#141d27', corner_radius=0)
        sidebar.grid(row=0, column=0, sticky='nsew')
        sidebar.grid_propagate(False)
        sidebar.pack_propagate(False)
        self.brand_image = ctk.CTkImage(mark_image(128), size=(48, 48))
        brand = ctk.CTkLabel(sidebar, text='', image=self.brand_image)
        brand.pack(anchor='w', padx=20, pady=(16, 0))
        brand.bind('<Button-3>', self._show_quick_menu)
        ctk.CTkLabel(sidebar, text='LOCAL AGENT\nAI STATION', font=('Segoe UI', 14, 'bold'), justify='left').pack(anchor='w', padx=20, pady=(6, 12))
        self.nav_buttons = {}
        for page_id in PAGE_IDS:
            button = ctk.CTkButton(sidebar, text=page_title(page_id), anchor='w', height=33, corner_radius=6,
                font=('Segoe UI', 12), fg_color='transparent', hover_color=EDGE, command=lambda name=page_id: self.show_page(name))
            button.pack(fill='x', padx=10, pady=1)
            self.nav_buttons[page_id] = button
        ctk.CTkButton(sidebar, text=tr('Меню действий'), fg_color=EDGE, height=32, corner_radius=6, command=self._show_quick_menu).pack(fill='x', padx=14, pady=(10, 0))
        ctk.CTkButton(sidebar, text=tr('Свернуть в трей'), fg_color='transparent', hover_color=EDGE, height=32, corner_radius=6, command=self.hide_to_tray).pack(fill='x', padx=14, pady=(3, 0))
        self.sidebar_version_label = ctk.CTkLabel(sidebar, text=tr('Независимый локальный\nцентр управления') + '\nv' + VERSION, justify='left',
            text_color=MUTED, font=('Segoe UI', 11))
        self.sidebar_version_label.pack(side='bottom', anchor='w', padx=20, pady=12)
        self.sidebar_update_btn = ctk.CTkButton(
            sidebar, text='', fg_color=ACCENT, text_color=BG,
            hover_color='#71e2c2', font=('Segoe UI', 10, 'bold'), height=30, corner_radius=6,
            command=self._on_sidebar_update_clicked
        )
        self.sidebar_engine_update_btn = ctk.CTkButton(
            sidebar, text='', fg_color='#f59e0b', text_color='#111827',
            hover_color='#fbbf24', font=('Segoe UI', 10, 'bold'), height=30, corner_radius=6,
            command=lambda: self.show_page('maintenance')
        )

    def _on_app_update_event(self, state, data):
        try:
            if not self.stop_event.is_set():
                self.call_in_ui(lambda s=state, d=data: self._handle_update_state_change(s, d))
        except Exception:
            pass

    def _handle_update_state_change(self, state, data):
        rel = data.get('release') or {}
        ver = rel.get('tag_name', '').lstrip('v') or rel.get('version', '')
        if state == UpdateState.AVAILABLE:
            self.sidebar_update_btn.configure(
                text=tr('📥 Обновить (v{version})', version=ver),
                fg_color=ACCENT, hover_color='#71e2c2', text_color=BG, state='normal')
            self.sidebar_update_btn.pack(side='bottom', fill='x', padx=14, pady=(0, 8))
        elif state == UpdateState.DOWNLOADING:
            pct = int(data.get('progress', 0.0) * 100)
            self.sidebar_update_btn.configure(
                text=tr('⏳ Загрузка {pct}%', pct=pct),
                fg_color='#2563eb', hover_color='#1d4ed8', text_color='#ffffff', state='normal')
            self.sidebar_update_btn.pack(side='bottom', fill='x', padx=14, pady=(0, 8))
        elif state == UpdateState.READY:
            self.sidebar_update_btn.configure(
                text=tr('🚀 Перезапустить (v{version})', version=ver),
                fg_color='#22c55e', hover_color='#16a34a', text_color='#ffffff', state='normal')
            self.sidebar_update_btn.pack(side='bottom', fill='x', padx=14, pady=(0, 8))
        elif state == UpdateState.INSTALLING:
            self.sidebar_update_btn.configure(
                text=tr('⏳ Обновление…'),
                fg_color='#eab308', hover_color='#ca8a04', text_color='#000000', state='disabled')
            self.sidebar_update_btn.pack(side='bottom', fill='x', padx=14, pady=(0, 8))
        else:
            self.sidebar_update_btn.pack_forget()

    def _on_sidebar_update_clicked(self):
        if update_manager.state == UpdateState.READY:
            success, msg = update_manager.apply_update(silent=True)
            if success:
                self.after(300, self.quit_app)
            else:
                self.status_label.configure(text=msg, text_color=WARNING)
            return
        elif update_manager.state in (UpdateState.AVAILABLE, UpdateState.ERROR, UpdateState.IDLE):
            update_manager.start_download()
            return

    def _initial_update_check(self):
        if not self.stop_event.is_set() and config.get('app_update_check', True):
            self._last_update_check = time.time()
            update_manager.check_updates(background=True)

    def _on_engine_update_event(self, state, data):
        try:
            if not self.stop_event.is_set():
                self.call_in_ui(lambda s=state, d=data: self._handle_engine_update_state_change(s, d))
        except Exception:
            pass

    def _handle_engine_update_state_change(self, state, data):
        if not hasattr(self, 'sidebar_engine_update_btn') or not self.sidebar_engine_update_btn.winfo_exists():
            return
        avail = data.get('available_updates') or {}
        if state == EngineUpdateState.AVAILABLE and avail:
            self.sidebar_engine_update_btn.configure(
                text=tr('⚡ Движки ({count})', count=len(avail)),
                fg_color='#f59e0b', hover_color='#fbbf24', text_color='#111827', state='normal')
            self.sidebar_engine_update_btn.pack(side='bottom', fill='x', padx=14, pady=(0, 6))
        elif state == EngineUpdateState.INSTALLING:
            pct = int(float(data.get('progress', 0.0)) * 100)
            self.sidebar_engine_update_btn.configure(
                text=tr('⏳ Движки {pct}%', pct=pct),
                fg_color='#2563eb', hover_color='#1d4ed8', text_color='#ffffff', state='normal')
            self.sidebar_engine_update_btn.pack(side='bottom', fill='x', padx=14, pady=(0, 6))
        else:
            self.sidebar_engine_update_btn.pack_forget()

    def _initial_engine_update_check(self):
        if not self.stop_event.is_set() and config.get('engine_update_check', True):
            self._last_engine_update_check = time.time()
            engine_update_manager.check_updates(
                background=True,
                auto_install=bool(config.get('engine_update_auto_install', True)),
            )

    def page(self, name):
        page = ctk.CTkScrollableFrame(self.body, fg_color=BG, corner_radius=0)
        page.grid_columnconfigure(0, weight=1)
        # Modern slim scrollbar with auto-hide: completely disappears when page fits window
        page._scrollbar.configure(width=8, fg_color='transparent', button_color='#243342', button_hover_color='#364a60')
        page._scrollbar.grid_remove()
        orig_set = page._scrollbar.set

        def _auto_scroll_set(first, last):
            orig_set(first, last)
            try:
                f, l = float(first), float(last)
                if f <= 0.0 and l >= 1.0:
                    if page._scrollbar.winfo_ismapped():
                        page._scrollbar.grid_remove()
                else:
                    if not page._scrollbar.winfo_ismapped():
                        page._scrollbar.grid()
            except Exception:
                pass

        page._parent_canvas.configure(yscrollcommand=_auto_scroll_set)
        self.pages[name] = page
        return page

    def _init_background_services(self):
        from ..startup import StartupRunner
        self.startup_cancel = threading.Event()
        self.startup_scheduled = False
        self.startup_pending = False
        self.startup_runner = StartupRunner(self.controller, shared_services, gpu_mode_manager, profile_storage)
        self._build_startup_banner()

        from .pages.monitoring import MetricsStore, MetricsSampler, alert_settings
        self.metrics_store = MetricsStore()
        self.metrics_sampler = MetricsSampler(self.metrics_store, on_alert=self._monitoring_alert, alert_settings=alert_settings)
        self.poll_hooks.append(self.metrics_sampler.on_poll)

        from ..schedules import ScheduleManager
        self.schedule_manager = ScheduleManager(
            action_runner=self._execute_schedule_action,
            notify=lambda msg: self.call_in_ui(lambda: self.notify(msg, tr('LAAS: расписание')))
        )
        self.poll_hooks.append(self._schedules_poll)

    def _ensure_page_built(self, name):
        if name in self._built_pages:
            return
        self._built_pages.add(name)
        build_method = getattr(self, '_build_' + name, None)
        if build_method:
            build_method()

    def show_page(self, name):
        """Show a page by its ASCII id: station, hardware, models, agents, services or settings."""
        if name not in PAGE_IDS:
            return
        self._ensure_page_built(name)
        if name not in self.pages:
            return
        self.current_page_name = name
        if name == 'startup':
            self._refresh_startup_choices()
        elif name == 'settings':
            self._refresh_helper_status()
        elif name == 'station' and hasattr(self, 'topology') and self.topology:
            self._update_dashboard(self.topology, self.backend_online, list(getattr(self, 'ready_model_ids', [])))
        elif name == 'hardware' and hasattr(self, 'topology') and self.topology:
            self._update_hardware(self.topology)
        elif name == 'services' and hasattr(self, 'service_states') and self.service_states:
            self._refresh_service_cards(self.service_states)
        if name in self.page_show_hooks:
            self.page_show_hooks[name]()
        for page in self.pages.values():
            page.grid_remove()
        self.pages[name].grid(row=2, column=0, sticky='nsew')
        self.heading.configure(text=tr('Обзор станции') if name == 'station' else page_title(name))
        for label, button in self.nav_buttons.items():
            button.configure(fg_color=EDGE if label == name else 'transparent', text_color=ACCENT if label == name else TEXT)

    def _set_window_icon(self):
        apply_window_icon(self)

    def card(self, parent, title, description=''):
        frame = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
        frame.pack(fill='x', padx=1, pady=(0, 12))
        ctk.CTkLabel(frame, text=title, font=('Segoe UI', 16, 'bold'), anchor='w', height=0).pack(fill='x', padx=20, pady=(12, 3))
        if description:
            ctk.CTkLabel(frame, text=description, text_color=MUTED, wraplength=760, justify='left', anchor='w', height=0).pack(fill='x', padx=20, pady=(0, 8))
        return frame

    def button(self, parent, text, command, primary=False, width=140, pady=(5, 6)):
        button = StationButton(parent, text=text, command=command, height=36, corner_radius=7,
            width=width, primary=primary)
        button.pack(side='left', padx=(0, 10), pady=pady)
        self.controls.append(button)
        return button

    def row(self, parent):
        frame = ctk.CTkFrame(parent, fg_color='transparent')
        frame.pack(fill='x', padx=20)
        return frame

    def combo(self, parent, values, value=None, width=365, pady=(5, 6)):
        def label(id):
            for collection in (profile_storage.gpu_profiles, profile_storage.model_profiles, profile_storage.station_presets):
                if id in collection:
                    item = collection[id]
                    if (collection is profile_storage.model_profiles and item.id != 'none'
                            and getattr(item, 'provider_type', None) == 'seppia'
                            and 'seppia' not in item.name.lower()):
                        return f'[Seppia] {item.name}'
                    if (collection is profile_storage.model_profiles and item.id != 'none'
                            and getattr(item, 'provider_type', None) == 'strata'
                            and 'strata' not in item.name.lower()):
                        return f'[Strata] {item.name}'
                    return item.name
            if id in self.controller.adapters:
                return self.controller.adapters[id].manifest.get('name', id)
            return self.controller.frontends.get(id, {}).get('name', id)
        widget = ProfileCombo(parent, resolver=label, values=values or ['—'], width=width, height=36, state='readonly',
            fg_color='#111b25', border_color=EDGE, button_color=EDGE, dropdown_fg_color=PANEL)
        widget.pack(side='left', padx=(0, 12), pady=pady)
        widget.set(value if value in values else values[0] if values else '—')
        return widget

    def _build_station(self):
        page = self.page('station')

        # Single master grid frame to lock column 0, 1, 2 boundaries across all rows
        dash = ctk.CTkFrame(page, fg_color='transparent')
        dash.pack(fill='x', pady=(0, 10))
        dash.grid_columnconfigure(0, weight=1, uniform='dash_col')
        dash.grid_columnconfigure(1, weight=1, uniform='dash_col')
        dash.grid_columnconfigure(2, weight=1, uniform='dash_col')

        self.dashboard_stats = {}
        self.dashboard_backend_heading = None
        for column, (key, label) in enumerate((('backend', tr('СЕРВЕР МОДЕЛЕЙ')), ('model', tr('ЗАГРУЖЕННАЯ МОДЕЛЬ')), ('agent', tr('АГЕНТ')))):
            tile = ctk.CTkFrame(dash, fg_color=PANEL, border_color=EDGE, border_width=1, corner_radius=12)
            tile.grid(row=0, column=column, sticky='nsew', padx=(0 if column == 0 else 5, 0 if column == 2 else 5), pady=(0, 10))
            heading = ctk.CTkLabel(tile, text=label, font=('Segoe UI', 10, 'bold'), text_color=MUTED, anchor='w', height=0)
            heading.pack(fill='x', padx=15, pady=(8, 0))
            if key == 'backend':
                self.dashboard_backend_heading = heading
            value = ctk.CTkLabel(tile, text=tr('Проверка…'), font=('Segoe UI', 17, 'bold'), anchor='w', wraplength=230, justify='left', height=0)
            value.pack(fill='x', padx=15, pady=(3, 1))
            detail = ctk.CTkLabel(tile, text=tr('Ожидание данных'), font=('Segoe UI', 11), text_color=MUTED, anchor='w',
                justify='left', wraplength=300, height=0)
            detail.pack(fill='x', padx=15, pady=(0, 8))
            self.dashboard_stats[key] = (value, detail)

        ctk.CTkLabel(dash, text=tr('Оборудование сейчас'), anchor='w', font=('Segoe UI', 16, 'bold'), height=0).grid(
            row=1, column=0, columnspan=3, sticky='w', pady=(2, 6))

        self.dashboard_gpu_area = ctk.CTkFrame(dash, fg_color='transparent')
        self.dashboard_gpu_area.grid(row=2, column=0, columnspan=3, sticky='nsew', pady=(0, 10))
        self.dashboard_gpu_area.grid_columnconfigure(0, weight=1, uniform='dash_col')
        self.dashboard_gpu_area.grid_columnconfigure(1, weight=1, uniform='dash_col')
        self.dashboard_gpu_area.grid_columnconfigure(2, weight=1, uniform='dash_col')
        self.dashboard_empty = ctk.CTkLabel(self.dashboard_gpu_area, text=tr('Обнаружение GPU…'), text_color=MUTED, height=0)
        self.dashboard_empty.grid(row=0, column=0, columnspan=3)

        # Row 3 Left 2/3: Model and Agent card
        card = ctk.CTkFrame(dash, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
        card.grid(row=3, column=0, columnspan=2, sticky='nsew', padx=(0, 5))

        ctk.CTkLabel(card, text=tr('Модель и агент'), font=('Segoe UI', 16, 'bold'), anchor='w', height=0).pack(fill='x', padx=18, pady=(10, 2))
        ctk.CTkLabel(card, text=tr('Выберите модель и движок (llama.cpp через llama-swap, seppia или Strata). При смене движка Station сама остановит прежний сервер и освободит GPU.'), text_color=MUTED, wraplength=520, justify='left', anchor='w', height=0).pack(fill='x', padx=18, pady=(0, 6))

        row = self.row(card)
        self.model_combo = self.combo(row, [id for id, m in profile_storage.model_profiles.items() if id != 'none' and m.status != 'disabled'],
            config.get('selected_model_profile', config.get('active_model_profile')), 365)
        self.dashboard_model_start = self.button(row, '▶', self._start_selected_model, True, width=44)
        self.model_combo.configure(command=lambda value: self._on_dashboard_model_selected())
        self.dashboard_model_stop = self.button(row, '⏹', lambda: (self._notify_watchdog_stop(), self.worker(lambda: gpu_mode_manager.apply_model_profile_only('none'), label=tr('Выгрузка модели'))), width=44)
        self.dashboard_model_config = self.button(row, '🔧', self._edit_dashboard_selected_model, width=44)

        engine_row = self.row(card)
        ctk.CTkLabel(engine_row, text=tr('Движок профиля:'), text_color=MUTED, font=('Segoe UI', 12), width=130, anchor='w').pack(side='left')
        self.dashboard_engine_switch = EngineSwitch(
            engine_row,
            command=self._on_dashboard_engine_switched,
            height=28,
        )
        self.dashboard_engine_switch.pack(side='left', padx=(0, 10), pady=(2, 4))
        self.dashboard_seppia_params_btn = StationButton(
            engine_row,
            text=tr('Параметры движка…'),
            command=self._edit_dashboard_selected_model,
            height=28,
            width=165,
            corner_radius=6,
        )
        self.dashboard_seppia_params_btn.pack(side='left', pady=(2, 4))
        self.controls.append(self.dashboard_seppia_params_btn)
        self._sync_dashboard_engine_switch()

        row = self.row(card)
        self.runtime_combo = self.combo(row, list(self.controller.adapters), config.get('primary_agent_runtime'), 160)
        self.runtime_combo.configure(command=lambda value: self._select_runtime(self.runtime_combo.get()))
        self.frontend_combo = self.combo(row, [], width=193)
        self.frontend_combo.configure(command=lambda value: self._refresh_dashboard_buttons())
        self.dashboard_agent_start = self.button(row, '▶', self._launch_frontend, True, width=44)
        self.dashboard_agent_stop = self.button(row, '⏹', lambda: self._run_selection(self.frontend_combo, self.controller.stop_frontend, tr('Остановка агента')), width=44)
        self.dashboard_agent_config = self.button(row, '🔧', self._configure_agent, width=44)

        row = self.row(card)
        box = ctk.CTkFrame(row, width=365, height=36, fg_color='#111b25', border_color=EDGE, border_width=2, corner_radius=6)
        box.pack(side='left', padx=(0, 12), pady=(5, 6))
        box.pack_propagate(False)
        self.dashboard_server_dot = ctk.CTkLabel(box, text='●', text_color=MUTED, width=18, height=0)
        self.dashboard_server_dot.pack(side='left', padx=(10, 2))
        self.dashboard_server_label = ctk.CTkLabel(box, text=tr('Сервер моделей: проверка…'), anchor='w', text_color=TEXT, height=0)
        self.dashboard_server_label.pack(side='left', fill='x', expand=True)
        self.dashboard_server_start = self.button(row, '▶', lambda: self.worker(gpu_mode_manager.start_backend, label=tr('Запуск сервера моделей')), True, width=44)
        self.dashboard_server_stop = self.button(row, '⏹', lambda: (self._notify_watchdog_stop(), self.worker(gpu_mode_manager.stop_backend, label=tr('Остановка сервера моделей'))), width=44)
        self.dashboard_server_config = self.button(row, '🔧', lambda: self.show_page('services'), width=44)

        preset_row = self.row(card)
        preset_ids = list(profile_storage.station_presets)
        self.preset_combo = self.combo(preset_row, preset_ids, config.get('active_station_preset') or (preset_ids[0] if preset_ids else None), 365)
        self.dashboard_preset_start = self.button(preset_row, '▶',
            lambda: self.worker(lambda: self.controller.apply_preset(self.preset_combo.get()), label=tr('Применение сценария')),
            True, width=44)
        ctk.CTkLabel(preset_row, text=tr('Быстрый сценарий'), text_color=MUTED, font=('Segoe UI', 12)).pack(side='left', padx=(2, 0))

        self.combination_label = ctk.CTkLabel(card, text=tr('Выберите модель и нажмите «Загрузить модель».'), anchor='w', justify='left', text_color=MUTED, wraplength=520, height=0)
        self.combination_label.pack(fill='x', padx=18, pady=(2, 8))

        # Row 3 Right 1/3: System Resources card
        sys_card = ctk.CTkFrame(dash, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
        sys_card.grid(row=3, column=2, sticky='nsew', padx=(5, 0))


        ctk.CTkLabel(sys_card, text=tr('Ресурсы системы'), font=('Segoe UI', 14, 'bold'), anchor='w', height=0).pack(fill='x', padx=14, pady=(10, 1))
        ctk.CTkLabel(sys_card, text=tr('Нагрузка ПК в реальном времени'), text_color=MUTED, font=('Segoe UI', 11), anchor='w', height=0).pack(fill='x', padx=14, pady=(0, 4))

        cpu_frame = ctk.CTkFrame(sys_card, fg_color='transparent')
        cpu_frame.pack(fill='x', padx=14, pady=(1, 0))
        ctk.CTkLabel(cpu_frame, text=tr('ЦПУ'), font=('Segoe UI', 11, 'bold'), text_color=MUTED, anchor='w').pack(side='left')
        self.sys_cpu_val = ctk.CTkLabel(cpu_frame, text='—', font=('Segoe UI', 11, 'bold'), anchor='e')
        self.sys_cpu_val.pack(side='right')
        self.sys_cpu_bar = ctk.CTkProgressBar(sys_card, height=4, fg_color=EDGE, progress_color=ACCENT)
        self.sys_cpu_bar.pack(fill='x', padx=14, pady=(1, 3))
        self.sys_cpu_bar.set(0)

        ram_frame = ctk.CTkFrame(sys_card, fg_color='transparent')
        ram_frame.pack(fill='x', padx=14, pady=(1, 0))
        ctk.CTkLabel(ram_frame, text=tr('ОЗУ'), font=('Segoe UI', 11, 'bold'), text_color=MUTED, anchor='w').pack(side='left')
        self.sys_ram_val = ctk.CTkLabel(ram_frame, text='—', font=('Segoe UI', 11, 'bold'), anchor='e')
        self.sys_ram_val.pack(side='right')
        self.sys_ram_bar = ctk.CTkProgressBar(sys_card, height=4, fg_color=EDGE, progress_color=ACCENT)
        self.sys_ram_bar.pack(fill='x', padx=14, pady=(1, 3))
        self.sys_ram_bar.set(0)

        disk_frame = ctk.CTkFrame(sys_card, fg_color='transparent')
        disk_frame.pack(fill='x', padx=14, pady=(1, 0))
        ctk.CTkLabel(disk_frame, text=tr('Диск'), font=('Segoe UI', 11, 'bold'), text_color=MUTED, anchor='w').pack(side='left')
        self.sys_disk_val = ctk.CTkLabel(disk_frame, text='—', font=('Segoe UI', 11, 'bold'), anchor='e')
        self.sys_disk_val.pack(side='right')
        self.sys_disk_bar = ctk.CTkProgressBar(sys_card, height=4, fg_color=EDGE, progress_color=ACCENT)
        self.sys_disk_bar.pack(fill='x', padx=14, pady=(1, 3))
        self.sys_disk_bar.set(0)

        net_frame = ctk.CTkFrame(sys_card, fg_color='transparent')
        net_frame.pack(fill='x', padx=14, pady=(1, 6))
        ctk.CTkLabel(net_frame, text=tr('Сеть'), font=('Segoe UI', 11, 'bold'), text_color=MUTED, anchor='w').pack(side='left')
        self.sys_net_val = ctk.CTkLabel(net_frame, text='—', font=('Segoe UI', 11), text_color=MUTED, anchor='e')
        self.sys_net_val.pack(side='right')

    def _build_agents(self):
        page = self.page('agents')
        card = self.card(page, tr('Запуск и установка агентов'), tr('В карточке агента выберите способ запуска (Desktop, терминал и т. д.) и нажмите «Запустить агента». «Установить ↗» открывает официальные релизы; после установки нажмите «Найти агенты заново».'))
        row = self.row(card)
        self.button(row, tr('Найти агенты заново'), lambda: self.worker(self.controller.discover_agents, self._agents_discovered, label=tr('Поиск агентов')), True, width=180)
        self.button(row, tr('Настройки агентов (YAML)'), lambda: self.edit_document('agent_runtimes.yaml'), width=200)
        self.button(row, tr('Способы запуска (YAML)'),lambda: self.edit_document('agent_frontends.yaml'), width=200)
        self.agent_cards = ctk.CTkFrame(page, fg_color='transparent')
        self.agent_cards.pack(fill='both', expand=True)

    def _build_services(self):
        page = self.page('services')
        card = self.card(page, model_server.SERVER_TITLE,
            tr('Station поддерживает три локальных движка: llama-swap (прокси, запускающий llama-server из llama.cpp), прямой сервер seppia (KV-кэш seal2, --vram-budget, n-gram в pinned RAM) и Strata (MoE с экспертным кэшем). Движок выбирается в профиле модели; при переключении Station сама останавливает прежний сервер и освобождает GPU.'))
        self.server_status_label = ctk.CTkLabel(card, text=tr('Проверка…'), anchor='w', font=('Segoe UI', 16, 'bold'))
        self.server_status_label.pack(fill='x', padx=20)
        self.server_detail_label = ctk.CTkLabel(card, text='', anchor='w', justify='left', text_color=MUTED, wraplength=900)
        self.server_detail_label.pack(fill='x', padx=20, pady=(4, 0))
        row = self.row(card)
        self.button(row, tr('Запустить сервер'), lambda: self.worker(gpu_mode_manager.start_backend, label=tr('Запуск сервера моделей')), True, width=160)
        self.button(row, tr('Остановить сервер'), lambda: (self._notify_watchdog_stop(), self.worker(gpu_mode_manager.stop_backend, label=tr('Остановка сервера моделей'))), width=160)
        self.button(row, tr('Веб-панель ↗'), self._open_server_ui, width=130)
        self.button(row, tr('Скопировать адрес'), self._copy_server_address, width=160)
        row = self.row(card)
        self.button(row, tr('Журнал сервера'), self._open_server_log, width=160)
        self.button(row, tr('Конфигурация'),lambda: self._open_path(model_server.generated_config_path()), width=160)
        self._build_service_connections(page)

    def _open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def _open_path(self, path):
        path = Path(path)
        if path.exists():
            os.startfile(str(path))
        else:
            self.status_label.configure(text=tr('Файл ещё не создан: {path}', path=path), text_color='#f8ad88')

    def _open_server_log(self):
        info = getattr(self, 'backend_info', None) or {}
        log = (info.get('log')
               or supervisor.records.get('service:strata', {}).get('log')
               or supervisor.records.get('service:seppia', {}).get('log')
               or supervisor.records.get('service:llama-swap', {}).get('log'))
        if log and Path(log).is_file():
            os.startfile(log)
        else:
            self.status_label.configure(text=tr('Журнал сервера появится после его первого запуска через Station.'), text_color=MUTED)

    def _open_server_ui(self):
        engine_name, profile = self._preferred_engine_and_profile()
        info = getattr(self, 'backend_info', None) or {}
        if engine_name == 'seppia':
            base = info.get('url') or (f"http://{profile.seppia_host or '127.0.0.1'}:{int(profile.seppia_port or 8080)}" if profile else model_server.local_url())
            self._open_url(base.rstrip('/') + '/v1/models')
        elif engine_name == 'strata':
            base = info.get('url') or (f"http://{getattr(profile, 'strata_host', '') or '127.0.0.1'}:{int(getattr(profile, 'strata_port', 9393) or 9393)}" if profile else model_server.local_url())
            self._open_url(base.rstrip('/') + '/v1/models')
        else:
            base = info.get('url') or model_server.local_url()
            self._open_url(base.rstrip('/') + '/ui')

    def _copy_server_address(self):
        engine_name, profile = self._preferred_engine_and_profile()
        info = getattr(self, 'backend_info', None) or {}
        if info.get('online') or info.get('starting'):
            url = info.get('api_url') or model_server.api_url()
        elif engine_name in ('seppia', 'strata') and profile:
            url = profile.effective_endpoint
        else:
            url = model_server.api_url()
        self.clipboard_clear()
        self.clipboard_append(url)
        self.status_label.configure(text=tr('Скопирован адрес для агентов: {url} (OpenAI-совместимый API)', url=url), text_color=ACCENT)

    def _build_startup(self):
        self._build_startup_settings(self.page('startup'))

    def _build_language_settings(self, page):
        self.interface_language = current_language()  # The language this window was built with.
        card = self.card(page, tr('Язык интерфейса'))
        row = self.row(card)
        names = {name: code for code, name in LANGUAGES.items()}
        self.language_combo = ctk.CTkComboBox(row, values=list(LANGUAGES.values()), width=240, height=36, state='readonly',
            fg_color='#111b25', border_color=EDGE, button_color=EDGE, dropdown_fg_color=PANEL,
            command=lambda name: self._select_language(names.get(name)))
        self.language_combo.pack(side='left', padx=(0, 12), pady=14)
        self.language_combo.set(LANGUAGES[self.interface_language])
        self.language_restart = ctk.CTkFrame(card, fg_color='transparent')
        ctk.CTkLabel(self.language_restart, text=tr('Язык изменится после перезапуска Station.'), anchor='w',
            text_color='#f8ad88').pack(side='left', padx=(20, 12))
        StationButton(self.language_restart, text=tr('Перезапустить Station'), command=self._restart_app, height=36,
            corner_radius=7, width=190, primary=True).pack(side='left', pady=(0, 14))

    def _select_language(self, code):
        if code not in LANGUAGES:
            return
        config.set('language', code)
        if code == self.interface_language:
            self.language_restart.pack_forget()
        else:
            self.language_restart.pack(fill='x', pady=(0, 4))

    def _restart_app(self):
        """Start a fresh Station process, then quit; the new one waits for this PID before taking the instance lock."""
        import subprocess
        environment = dict(os.environ, LOCAL_AGENT_STATION_RESTART_WAIT=str(os.getpid()))
        environment.pop('LOCAL_AGENT_STATION_LANGUAGE', None)
        try:
            import tempfile
            subprocess.Popen(restart_command(), env=environment, close_fds=True, cwd=str(tempfile.gettempdir()),
                creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
        except OSError as exc:
            messagebox.showerror(APP_NAME, tr('Не удалось перезапустить Station: {error}', error=exc), parent=self)
            return
        self.quit_app()

    def _build_settings(self):
        page = self.page('settings')
        self.settings_page = page
        self._build_language_settings(page)
        self._build_tray_settings(page)
        card = self.card(page, tr('Папки и сервер моделей'), tr('Данные и настройки Station: {path}', path=data_dir()))
        self.path_entries = {}
        for key, title, hint in [
                ('runtime_dir', tr('Папка движка'), tr('Программы, которые запускают модели: llama-swap.exe, llama-server.exe (llama.cpp) и seppia.exe (sfumato-ai/seppia). Встроенный движок ставится вместе со Station — оставьте поле пустым, чтобы использовать его. Другую папку указывайте, только если нужна своя сборка движка.')),
                ('models_dir', tr('Папка моделей'), tr('Где лежат файлы моделей .gguf. Если в профиле модели указано только имя файла, он ищется здесь.')),
                ('logs_dir', tr('Папка журналов (логов)'), tr('Куда сохраняются журналы работы станции (station.log). Оставьте пустым для папки по умолчанию. Можно указать локальный путь или общую сетевую папку (например \\\\server\\share\\laas-logs).'))]:
            ctk.CTkLabel(card, text=title, anchor='w', font=('Segoe UI', 13, 'bold')).pack(fill='x', padx=20, pady=(8, 0))
            ctk.CTkLabel(card, text=hint, anchor='w', text_color=MUTED, wraplength=900, justify='left').pack(fill='x', padx=20)
            row = self.row(card)
            entry = ctk.CTkEntry(row, width=540)
            entry.insert(0, config.get(key, ''))
            entry.pack(side='left', fill='x', expand=True, pady=(4, 4), padx=(0, 12))
            self.path_entries[key] = entry
            ctk.CTkButton(row, text=tr('Обзор'), width=90, fg_color=EDGE,
                command=lambda e=entry: self._browse(e, True)).pack(side='left')
        self.runtime_found_label = ctk.CTkLabel(card, text='', anchor='w', justify='left', text_color=MUTED, wraplength=900)
        self.runtime_found_label.pack(fill='x', padx=20, pady=(6, 0))
        ctk.CTkLabel(card, text=tr('Сеть'), anchor='w', font=('Segoe UI', 13, 'bold')).pack(fill='x', padx=20, pady=(12, 0))
        self.lan_var = tk.BooleanVar(value=config.get('llama_swap_lan_access') is True)
        ctk.CTkCheckBox(card, text=tr('Разрешить доступ к серверу моделей из локальной сети (без пароля)'), variable=self.lan_var,
            command=self._refresh_path_hints).pack(anchor='w', padx=20, pady=(4, 0))
        self.lan_label = ctk.CTkLabel(card, text='', anchor='w', justify='left', text_color=MUTED, wraplength=900)
        self.lan_label.pack(fill='x', padx=20, pady=(2, 0))
        ctk.CTkLabel(card, text=tr('Ключ API сервера моделей (опционально, Bearer token)'), anchor='w', font=('Segoe UI', 12, 'bold')).pack(fill='x', padx=20, pady=(8, 0))
        key_row = self.row(card)
        self.api_key_entry = ctk.CTkEntry(key_row, width=360, show='*')
        self.api_key_entry.insert(0, str(config.get('llama_swap_api_key') or ''))
        self.api_key_entry.pack(side='left', padx=(0, 8), pady=(4, 4))
        self.button(key_row, tr('Сгенерировать'), self._generate_api_key, width=130)
        self.button(key_row, tr('Копировать'), lambda: self._copy_entry_text(self.api_key_entry), width=110)
        self._refresh_path_hints()
        row = self.row(card)
        self.button(row, tr('Сохранить'), self._save_paths, True)
        from ..paths import logs_dir
        self.button(row, tr('Открыть папку логов'), lambda: self._open_path(logs_dir()), width=180)
        self.button(row, tr('Открыть папку данных'), lambda: self._open_path(data_dir()), width=190)
        card = self.card(page, tr('Управление режимами GPU'), tr('Переключать видеокарты между WDDM и TCC может только администратор. '
            'Служба переключения ставится установщиком Station и выполняет только эту операцию, без окна подтверждения прав. '
            'Если службы нет, при каждом переключении Windows один раз спросит права администратора.'))
        self.helper_status_label = ctk.CTkLabel(card, text=tr('Проверка службы…'), anchor='w', justify='left', wraplength=900)
        self.helper_status_label.pack(fill='x', padx=20)
        row = self.row(card)
        self.button(row, tr('Установить или восстановить службу'), self._install_helper, width=280)
        self.button(row, tr('Снова спрашивать перед переключением'), self._reset_gpu_confirmation, width=280)
        row = self.row(card)
        self.button(row, tr('GPU-профили (YAML)'), lambda: self.edit_document('hardware_profiles.yaml'), width=180)
        self._build_control_settings_card(page)
        # Page modules add Settings cards by defining _settings_section_<name>(self, page).
        for name in sorted(n for n in dir(self) if n.startswith('_settings_section_')):
            getattr(self, name)(page)

    def _refresh_helper_status(self):
        from ..services.gpu_mode_client import gpu_service_client
        if hasattr(self, 'helper_status_label') and self.helper_status_label.winfo_exists():
            self.helper_status_label.configure(text=tr('Проверка службы…'), text_color=MUTED)
        def check():
            try:
                running, installed = gpu_service_client.is_service_running(), gpu_service_client.is_service_installed()
            except Exception:
                running, installed = False, False
            def apply():
                lbl = getattr(self, 'helper_status_label', None)
                if lbl is None or not lbl.winfo_exists():
                    return
                lbl.configure(
                    text=tr('Служба работает: переключение режимов GPU без запроса прав.') if running else
                         tr('Служба установлена, но не запущена. Нажмите «Установить или восстановить службу».') if installed else
                         tr('Служба не установлена. Переключение режимов будет каждый раз запрашивать права администратора.'),
                    text_color=ACCENT if running else '#f8ad88')
            self.call_in_ui(apply)
        threading.Thread(target=check, name='laas-helper-status', daemon=True).start()

    def _browse(self, entry, directory):
        path = filedialog.askdirectory(parent=self) if directory else filedialog.askopenfilename(parent=self)
        if path:
            entry.delete(0, 'end'); entry.insert(0, path)

    def _refresh_path_hints(self):
        from ..engines.seppia import find_seppia_executable
        from ..engines.strata import detect_strata
        swap, server = model_server.swap_executable(), model_server.llama_server_executable()
        seppia_exe = find_seppia_executable()
        strata_info = detect_strata()
        bundled = model_server.bundled_runtime_dir()
        engine = model_server.runtime_dir()
        source = (tr('встроенный движок Station') if bundled and engine == bundled else tr('папка {path}', path=engine) if engine else tr('папка не выбрана'))
        cuda_name, cuda_path = model_server.cuda_runtime_status()
        cuda = ('\n' + tr('CUDA: {name} найден ({path})', name=cuda_name, path=cuda_path.parent) if cuda_path else
                '\n' + tr('CUDA: не найден {name} — установите NVIDIA CUDA Toolkit этой версии', name=cuda_name) if cuda_name else '')
        missing = tr('не найден')
        strata_label = (f"{strata_info['executable']} ({strata_info['mode']})" if strata_info['installed'] else missing)
        self.runtime_found_label.configure(
            text=tr('Используется: {source}', source=source) + f'\nllama-swap.exe: {swap or missing}\nllama-server.exe: {server or missing}\nseppia.exe: {seppia_exe or missing}\nStrata: {strata_label}' + cuda,
            text_color=MUTED if swap and server and (cuda_path or not cuda_name) else '#f8ad88')
        addresses = ', '.join(f'http://{ip}:{model_server.port()}/v1' for ip in model_server.lan_addresses()) or tr('сетевые адреса не найдены')
        self.lan_label.configure(text=tr('С этого ПК: {url}.', url=model_server.api_url()) + ' ' + (
            tr('Из сети: {addresses}. Брандмауэр Windows должен разрешать порт {port}.', addresses=addresses, port=model_server.port())
            if self.lan_var.get() else tr('Другие компьютеры подключиться не смогут.')))

    def _save_paths(self):
        try:
            values = {key: entry.get().strip() for key, entry in self.path_entries.items()}
            for key in ('runtime_dir', 'models_dir', 'logs_dir'):
                if values.get(key):
                    p = Path(values[key])
                    try:
                        p.mkdir(parents=True, exist_ok=True)
                    except Exception as e:
                        raise ValueError(tr('Папка не найдена или недоступна: {path}', path=values[key]))
                    if not p.is_dir():
                        raise ValueError(tr('Папка не найдена: {path}', path=values[key]))
            lan_changed = (config.get('llama_swap_lan_access') is True) != self.lan_var.get()
            values['llama_swap_lan_access'] = self.lan_var.get()
            if hasattr(self, 'api_key_entry') and self.api_key_entry.winfo_exists():
                new_key = self.api_key_entry.get().strip()
                if new_key != (config.get('llama_swap_api_key') or ''):
                    lan_changed = True
                values['llama_swap_api_key'] = new_key
            if values['runtime_dir'] != config.get('runtime_dir'):
                # A new engine folder replaces explicit executables located elsewhere.
                # When runtime_dir is cleared, clear explicit executables so bundled engine is used.
                for key in ('llama_swap_executable', 'llama_server_executable'):
                    old = config.get(key)
                    if old and (not values['runtime_dir'] or not os.path.normcase(old).startswith(os.path.normcase(values['runtime_dir']))):
                        values[key] = ''
            logs_dir_changed = values.get('logs_dir') != config.get('logs_dir')
            config.update(values)
            if logs_dir_changed:
                try:
                    from ..paths import logs_dir as get_logs_dir
                    from logging.handlers import RotatingFileHandler
                    new_logs = get_logs_dir()
                    new_logs.mkdir(parents=True, exist_ok=True)
                    root_logger = logging.getLogger()
                    old_handlers = [h for h in root_logger.handlers if isinstance(h, RotatingFileHandler)]
                    new_handler = RotatingFileHandler(
                        new_logs / 'station.log',
                        maxBytes=2_000_000,
                        backupCount=3,
                        encoding='utf-8',
                    )
                    new_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
                    for h in old_handlers:
                        h.close()
                        root_logger.removeHandler(h)
                    root_logger.addHandler(new_handler)
                    logging.info('Logging redirected to %s', new_logs)
                except Exception as log_err:
                    logging.warning('Failed to redirect logger: %s', log_err)
            self._refresh_path_hints()
            message = tr('Настройки папок сохранены.')
            if lan_changed and self.backend_online:
                message += ' ' + tr('Сетевой доступ применится после перезапуска сервера моделей (Службы → Остановить сервер → Запустить сервер).')
            self.status_label.configure(text=message, text_color=ACCENT)
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _agents_discovered(self, result):
        if not all(id in self.controller.adapters for id in result):
            self.status_label.configure(text=result.get('Message', tr('Не удалось обнаружить агенты.')), text_color='#f8ad88')
            return
        threading.Thread(target=self.controller.sync_all_agents_silently, daemon=True).start()
        self._ensure_page_built('agents')
        for child in self.agent_cards.winfo_children():
            child.destroy()
        self.controls = [control for control in self.controls if control.winfo_exists()]
        self.agent_launch_widgets = {}
        states = {'SUPPORTED': tr('Установлен'), 'UNSUPPORTED': tr('Не установлен'),
                  'DEGRADED': tr('Требует внимания'), 'ERROR': tr('Ошибка')}
        installed = {'INSTALLED': tr('Установлен'), 'NOT INSTALLED': tr('Не установлен'),
                     'UNSUPPORTED BY INSTALLED VERSION': tr('Не поддерживается этой версией'),
                     'SUPPORTED (experimental)': tr('Экспериментальный режим')}
        for id, status in sorted(result.items(), key=lambda item: item[0] != config.get('primary_agent_runtime')):
            adapter = self.controller.adapters[id]
            version = (adapter.version or tr('версия неизвестна')).splitlines()[0]
            title = adapter.manifest.get('name', id)
            has_frontend = any(f.get('status') == 'INSTALLED' for f in self.controller.frontends.values() if f['runtime_id'] == id)
            state = states.get(status['status'], status['status']) if adapter.command else tr('Установлен') if has_frontend else tr('Не установлен')
            card = ctk.CTkFrame(self.agent_cards, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
            card.pack(fill='x', pady=(0, 10))
            header = ctk.CTkFrame(card, fg_color='transparent')
            header.pack(fill='x', padx=20, pady=(14, 6))
            ctk.CTkLabel(header, text=title, font=('Segoe UI', 17, 'bold'), anchor='w').pack(side='left')
            ctk.CTkLabel(header, text=state, text_color=ACCENT if status['status'] == 'SUPPORTED' else MUTED).pack(side='left', padx=14)
            for option in reversed(self.controller.installation_options(id)):
                ctk.CTkButton(header, text=option['label'], width=180, height=32,
                    fg_color=ACCENT if option['missing'] else EDGE,
                    text_color=BG if option['missing'] else TEXT,
                    command=lambda runtime=id: self.worker(lambda: self.controller.open_installation_page(runtime))).pack(side='right', padx=(8, 0))
            lines = [version] if adapter.version else []
            for frontend in self.controller.frontends.values():
                if frontend['runtime_id'] != id:
                    continue
                lines.append(f'{frontend["name"]}: {installed.get(frontend["status"], frontend["status"])}')
            if status.get('message') and adapter.command and status['status'] != 'SUPPORTED':
                lines.append(status['message'][-500:])
            ctk.CTkLabel(card, text='\n'.join(lines), text_color=MUTED, font=('Segoe UI', 12),
                anchor='w', justify='left', wraplength=760).pack(fill='x', padx=20, pady=(0, 14))
            self._build_agent_launch(card, id)
        self._refresh_frontend_choices()
        self._refresh_agent_launch_states()
        self._refresh_startup_choices()
        self._refresh_tray(rebuild=True)
        self._schedule_startup()

    def _refresh_frontend_choices(self):
        runtime = config.get('primary_agent_runtime')
        choices = [id for id, f in self.controller.frontends.items() if f['runtime_id'] == runtime]
        self.frontend_combo.configure(values=choices or ['—'])
        preferred = config.get('preferred_frontend')
        def is_installed(fid):
            return self.controller.frontends.get(fid, {}).get('status') in ('INSTALLED', 'SUPPORTED (experimental)')
        if preferred in choices and is_installed(preferred):
            selected = preferred
        else:
            selected = next((id for id in choices if is_installed(id)), preferred if preferred in choices else (choices[0] if choices else '—'))
        self.frontend_combo.set(selected)

    def _select_runtime(self, runtime):
        def done(result):
            self.runtime_combo.set(config.get('primary_agent_runtime'))
            self._refresh_frontend_choices()
            self._refresh_tray(rebuild=True)
        self.worker(lambda: self.controller.select_runtime(runtime), done)

    def _testing_guide(self):
        self.review(tr('Как проверить Local Agent AI Station'), testing_guide_path().read_text(encoding='utf-8'))

    def review(self, title, content, apply=None, callback=None, label=None):
        window = ctk.CTkToplevel(self)
        window.title(title); window.geometry('900x600'); window.transient(self)
        title_label = ctk.CTkLabel(window, text=title, font=('Segoe UI', 20, 'bold'))
        title_label.pack(anchor='w', padx=20, pady=15)
        text = ctk.CTkTextbox(window, font=('Consolas', 12))
        text.pack(fill='both', expand=True, padx=20, pady=(0, 10))
        text.insert('1.0', content); text.configure(state='disabled')
        row = ctk.CTkFrame(window, fg_color='transparent'); row.pack(fill='x', padx=20)
        if apply:
            self.button(row, tr('Применить показанные изменения'), lambda: (window.destroy(), self.worker(apply, callback, label=label or title)), True, width=260)
        self.button(row, tr('Отмена') if apply else tr('Закрыть'), window.destroy)


    def _launch_frontend(self, frontend_id=None):
        frontend_id = frontend_id or self.frontend_combo.get()
        frontend = self.controller.frontends.get(frontend_id)
        if not frontend:
            return
        current = self.frontend_states.get(frontend_id)
        if current is None:
            key = 'agent:' + frontend['runtime_id'] if frontend.get('type') == 'terminal' else 'frontend:' + frontend_id
            current = supervisor.status(key)
        if current.get('running'):
            self._agent_frontend_done({'Success': True, 'Message': (tr('{name} уже запущен из Station', name=frontend['name']) if current.get('owned') else
                tr('{name} уже открыт (запущен не из Station)', name=frontend['name'])) + (f', PID {current["pid"]}' if current.get('pid') else '') + '.'})
            return
        folder = None
        if frontend.get('type') in ('terminal', 'vscode'):
            # Ask which project the agent should work on; remember it for the next launch.
            folder = filedialog.askdirectory(parent=self, title=tr('Папка проекта для {name}', name=frontend['name']),
                initialdir=config.get('last_agent_folder') or str(Path.home()))
            if not folder:
                return
            config.set('last_agent_folder', str(Path(folder)))
        self.worker(lambda: self.controller.launch_frontend(frontend_id, folder=folder), self._agent_frontend_done, label=tr('Запуск: {name}', name=frontend['name']))

    def _configure_agent(self, frontend_id=None):
        frontend_id = frontend_id or self.frontend_combo.get()
        frontend = self.controller.frontends.get(frontend_id)
        if not frontend:
            return
        adapter = self.controller.adapters.get(frontend['runtime_id'])
        if not adapter:
            return
        model = gpu_mode_manager.get_active_model_profile()
        if not model or model.id == 'none':
            self.status_label.configure(text=tr('Сначала загрузите модель: после синхронизации агент проверяется тестовым запросом к ней.'), text_color=WARNING)
            return
        def ready(result):
            if not result.get('Success'):
                messagebox.showerror(APP_NAME, result.get('Message', tr('Ошибка')), parent=self)
                return
            preview = result.get('preview')
            if preview.status == 'IN SYNC':
                self.status_label.configure(text=tr('{agent}: уже синхронизирован', agent=frontend['name']), text_color=ACCENT)
                return
            self.deiconify(); self.lift()
            def apply():
                apply_preview(preview, accept_custom=True)
                return {'Success': True, 'Message': tr('{agent}: модели синхронизированы', agent=frontend['name'])}
            self.review(tr('Подключить модель «{model}» к {agent}', model=model.name, agent=frontend['name']),
                tr('Файл настроек агента: {path}', path=preview.path) + '\n'
                + tr('Будут изменены только блоки, которыми управляет Station. Перед записью создаётся резервная копия.') + '\n\n' + preview.diff, apply, self._agent_frontend_done)
        self.worker(lambda: {'Success': True, 'preview': self.controller.preview_sync(adapter.id, model)},
            ready, label=tr('Синхронизация с агентами'))

    def edit_document(self, filename):
        path = data_dir() / 'config' / filename
        expected = digest(path)
        document = read_document(path, [])
        if not path.exists():
            for name, (namefile, _, _) in profile_storage.TYPES.items():
                if namefile == filename:
                    document = [p.to_dict() for p in getattr(profile_storage, name).values()]
        import yaml
        window = ctk.CTkToplevel(self); window.title(filename); window.geometry('950x660'); window.transient(self)
        editor = ctk.CTkTextbox(window, font=('Consolas', 12)); editor.pack(fill='both', expand=True, padx=16, pady=16)
        editor.insert('1.0', yaml.safe_dump(document, allow_unicode=True, sort_keys=False))
        def save():
            try:
                from ..storage import UniqueLoader
                value = yaml.load(editor.get('1.0', 'end'), Loader=UniqueLoader)
                if not isinstance(value, list):
                    raise ValueError(tr('Ожидается YAML-список профилей'))
                from ..validation import validate_registry
                validate_registry(filename, value)
                if filename == 'model_profiles.yaml':
                    original = {row['id']: row for row in document}
                    for row in value:
                        if row != original.get(row['id']):
                            row['qualified'] = False
                atomic_write(path, value, expected_digest=expected)
                profile_storage.load_all()
                if 'services' in self._built_pages:
                    self._refresh_service_cards()
                if filename in ('agent_frontends.yaml', 'agent_runtimes.yaml'):
                    self.worker(self.controller.discover_agents, self._agents_discovered)
                self.model_combo.configure(values=[id for id, m in profile_storage.model_profiles.items() if id != 'none' and m.status != 'disabled'])
                self._sync_dashboard_engine_switch()
                if hasattr(self, 'test_model_combo'):
                    self.test_model_combo.configure(values=list(profile_storage.model_profiles))
                if hasattr(self, 'gpu_combo'):
                    self.gpu_combo.configure(values=list(profile_storage.gpu_profiles))
                if hasattr(self, 'models_text'):
                    self._refresh_models_text()
                self._refresh_tray(rebuild=True)
                window.destroy()
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=window)
        ctk.CTkButton(window, text=tr('Проверить и сохранить'), command=save, fg_color=ACCENT, text_color=BG).pack(pady=(0, 16))

    def _install_helper(self):
        import ctypes
        import csv
        import io
        import subprocess
        from ..paths import resource_path
        from ..hardware import hidden_options
        import sys
        # Installed Station keeps the reviewed script and helper in Program Files, next to the EXE.
        app_dir = Path(sys.executable).parent
        script = app_dir / 'tools/install_helper.ps1' if getattr(sys, 'frozen', False) else resource_path('src/services/install_helper.ps1')
        if not script.is_file():
            messagebox.showerror(APP_NAME, tr('Не найден сценарий установки службы: {path}. Переустановите Station.', path=script), parent=self)
            return
        system = Path(os.environ['SystemRoot']) / 'System32'
        identity = subprocess.run([str(system / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'],
            capture_output=True, text=True, check=True, timeout=5, **hidden_options()).stdout
        sid = next(csv.reader(io.StringIO(identity.strip())))[1]
        # Only the reviewed, fixed installer is elevated; daily app execution is not.
        params = subprocess.list2cmdline(['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script), '-AllowedUserSid', sid]
            + (['-InstallPath', str(app_dir)] if getattr(sys, 'frozen', False) else []))
        powershell = system / 'WindowsPowerShell/v1.0/powershell.exe'
        result = ctypes.windll.shell32.ShellExecuteW(None, 'runas', str(powershell), params, None, 0)
        if result <= 32:
            messagebox.showerror(APP_NAME, tr('Установка службы отменена или не удалась.'), parent=self)
        else:
            self.status_label.configure(text=tr('Открыт установщик службы переключения GPU. Подтвердите запрос прав администратора.'), text_color=MUTED)

    def _preferred_engine_and_profile(self, info=None):
        info = info if info is not None else getattr(self, 'backend_info', None)
        selected_id = (
            self.model_combo.get()
            if hasattr(self, 'model_combo') and self.model_combo.winfo_exists()
            else config.get('selected_model_profile')
        )
        profile = profile_storage.get_model_profile(selected_id) if selected_id else None
        if info and (info.get('online') or info.get('starting')):
            return (info.get('engine') or 'llama-swap'), profile
        if profile and profile.id != 'none' and profile.provider_type in ('seppia', 'strata'):
            return profile.provider_type, profile
        return 'llama-swap', profile

    def _sync_dashboard_engine_switch(self):
        if not hasattr(self, 'dashboard_engine_switch') or not self.dashboard_engine_switch.winfo_exists():
            return
        selected = self.model_combo.get() if hasattr(self, 'model_combo') and self.model_combo.winfo_exists() else None
        profile = profile_storage.get_model_profile(selected) if selected else None
        if profile and profile.id != 'none':
            desired_value = {'seppia': 'seppia', 'strata': 'Strata'}.get(profile.provider_type, 'llama.cpp')
            desired_state = 'disabled' if self.busy else 'normal'
        else:
            desired_value = 'llama.cpp'
            desired_state = 'disabled'
        if self.dashboard_engine_switch.get() != desired_value:
            self.dashboard_engine_switch.set(desired_value)
        if self.dashboard_engine_switch.cget('state') != desired_state:
            self.dashboard_engine_switch.configure(state=desired_state)

    def _on_dashboard_model_selected(self):
        selected = self.model_combo.get()
        if selected and selected != '—':
            config.set('selected_model_profile', selected)
        self._sync_dashboard_engine_switch()
        self._refresh_dashboard_buttons()
        if hasattr(self, 'topology') and self.topology:
            self._update_server_card(getattr(self, 'backend_info', None))
            self._update_dashboard(self.topology, self.backend_online, list(getattr(self, 'ready_model_ids', [])))

    def _on_dashboard_engine_switched(self, value):
        target_engine = {'seppia': 'seppia', 'Strata': 'strata'}.get(value, 'llama_cpp')
        self._set_profile_engine(self.model_combo.get(), target_engine)

    def _edit_dashboard_selected_model(self):
        selected = self.model_combo.get()
        model = profile_storage.get_model_profile(selected)
        if not model or model.id == 'none':
            self.show_page('models')
            return
        from .pages.model_dialogs import ModelDialog
        ModelDialog(self, profile=model, on_saved=self._on_model_profile_saved)

    def _on_model_profile_saved(self, *_args):
        model_ids = [id for id, m in profile_storage.model_profiles.items() if id != 'none' and m.status != 'disabled']
        if hasattr(self, 'model_combo') and self.model_combo.winfo_exists():
            current = self.model_combo.get()
            self.model_combo.configure(values=model_ids)
            if current in model_ids:
                self.model_combo.set(current)
            elif model_ids:
                self.model_combo.set(model_ids[0])
        if hasattr(self, 'models_text') and self.models_text.winfo_exists():
            self._refresh_models_text()
        elif hasattr(self, 'test_model_combo') and self.test_model_combo.winfo_exists():
            self.test_model_combo.configure(values=list(profile_storage.model_profiles))
        self._sync_dashboard_engine_switch()
        self._refresh_dashboard_buttons()
        self._refresh_tray(rebuild=True)
        if hasattr(self, 'topology') and self.topology:
            self._update_server_card(getattr(self, 'backend_info', None))
            self._update_dashboard(self.topology, self.backend_online, list(getattr(self, 'ready_model_ids', [])))

    def _set_profile_engine(self, profile_id, target_engine):
        profile = profile_storage.get_model_profile(profile_id)
        if not profile or profile.id == 'none':
            self._sync_dashboard_engine_switch()
            return False
        if profile.provider_type == target_engine:
            self._sync_dashboard_engine_switch()
            return True
        from copy import deepcopy
        updated = deepcopy(profile)
        updated.provider_type = target_engine
        if target_engine in ('seppia', 'strata'):
            updated.endpoint = updated.effective_endpoint
        else:
            updated.endpoint = model_server.api_url()
        updated.qualified = False
        profile_storage.save_model_profile(updated)
        config.set('selected_model_profile', updated.id)
        if hasattr(self, 'model_combo') and self.model_combo.winfo_exists():
            self.model_combo.set(updated.id)
        if hasattr(self, 'test_model_combo') and self.test_model_combo.winfo_exists():
            self.test_model_combo.set(updated.id)
        self._on_model_profile_saved()
        engine_label = {'seppia': 'seppia', 'strata': 'Strata'}.get(target_engine, 'llama.cpp')
        self.status_label.configure(
            text=tr('Профиль «{name}» переключён на движок {engine}. Нажмите ▶ для запуска.', name=updated.name, engine=engine_label),
            text_color=ACCENT,
        )
        return True

    def _start_selected_model(self):
        selected = self.model_combo.get()
        profile = profile_storage.get_model_profile(selected)
        if profile and profile.provider_type == 'seppia':
            from ..engines.seppia import check_system_ram_for_seppia
            ram = check_system_ram_for_seppia(profile)
            if not ram.get('ok', True) and ram.get('warning'):
                if not messagebox.askyesno(APP_NAME, ram['warning'] + '\n\n' + tr('Продолжить запуск модели?'), parent=self):
                    return
        self.worker(lambda: gpu_mode_manager.apply_model_profile_only(selected), label=tr('Загрузка модели'))

    def _run_selection(self, combo, action, label=None):
        selected = combo.get()
        self.worker(lambda: action(selected), label=label)

    def worker(self, action, callback=None, label=None, force=False):
        if self.busy and not force:
            self.status_label.configure(text=tr('Дождитесь завершения: {action}.', action=self.busy_label), text_color=MUTED)
            return
        label_text = str(label) if label else ''
        token = object()
        def work():
            try:
                self.events.put(('result', (token, action()), callback))
            except Exception as exc:
                logging.getLogger(__name__).exception('Action failed: %s', label_text)
                self.events.put(('result', (token, {'Success': False, 'Message':
                    ((label_text + ': ') if label_text else tr('Ошибка: ')) + str(exc)}), None))
        threading.Thread(target=work, daemon=True).start()
        self.pending_actions[token] = label_text or tr('текущее действие')
        self._update_worker_state()
        self.status_label.configure(text=(label_text + '…') if label_text else tr('Выполняется…'), text_color=MUTED)

    def _update_worker_state(self):
        self.busy = bool(self.pending_actions)
        self.busy_label = next(reversed(self.pending_actions.values()), '')
        for control in self.controls:
            if control.winfo_exists():
                control.configure(state='disabled' if self.busy else 'normal')
        self._refresh_agent_launch_states()

    def _poll(self):
        while not self.stop_event.is_set():
            try:
                if gpu_mode_manager.state == 'SWITCHING' and self.topology is not None:
                    top = self.topology
                else:
                    top = topology_engine.discover_live()
                backend_info = pm.active_backend_info()
                backend = bool(backend_info.get('online'))
                service_states = shared_services.poll(allow_restart=not self.busy and gpu_mode_manager.state == 'IDLE')
                if backend_info.get('engine') in ('seppia', 'strata'):
                    running = list(backend_info.get('running_models') or [])
                else:
                    running = []
                    if backend:
                        try:
                            rows = gpu_mode_manager.engine.request('/running').get('running', [])
                            running = [r['model'] for r in rows if r.get('state') == 'ready']
                            backend_info['loading'] = [r['model'] for r in rows if r.get('state') != 'ready']
                        except Exception:
                            pass
                last_hb = getattr(self, '_ui_heartbeat', None)
                now_mono = time.monotonic()
                if last_hb is not None and now_mono - last_hb > 15.0 and now_mono - getattr(self, '_last_freeze_dump', 0.0) > 300.0:
                    self._last_freeze_dump = now_mono
                    try:
                        import traceback
                        frames = sys._current_frames()
                        thread_names = {t.ident: t.name for t in threading.enumerate()}
                        stacks = [
                            f'--- Thread {thread_names.get(tid, tid)} ({tid}) ---\n' + ''.join(traceback.format_stack(frame))
                            for tid, frame in frames.items()
                        ]
                        logging.getLogger(__name__).warning('UI event loop stalled for %.1fs:\n%s', now_mono - last_hb, '\n'.join(stacks))
                    except Exception:
                        pass
                # Only enqueue telemetry if the queue is not backed up, reserving space for user clicks
                if self.events.qsize() < 2:
                    names = self.controller.desktop_frontend_names() if hasattr(self.controller, 'desktop_frontend_names') else None
                    processes = self.controller.running_executables(target_names=names) if names is not None else self.controller.running_executables()
                    frontend_running = {id: self.controller.frontend_status(id, processes)
                                        for id in list(self.controller.frontends)}
                    sys_metrics = None
                    try:
                        import psutil
                        drive = str(data_dir().drive or 'C:')
                        if not drive.endswith('\\'):
                            drive += '\\'
                        disk = psutil.disk_usage(drive)
                        mem = psutil.virtual_memory()
                        cpu_pct = psutil.cpu_percent(interval=None)
                        cores = psutil.cpu_count(logical=True) or 0
                        info = backend_info or {}
                        lan = info.get('lan_urls', [])
                        net_str = lan[0].removeprefix('http://').removesuffix('/v1') if lan else (info.get('listen') or '127.0.0.1:9292')
                        sys_metrics = {
                            'cpu_pct': int(cpu_pct),
                            'cores': cores,
                            'mem_used_gb': mem.used / (1024**3),
                            'mem_total_gb': mem.total / (1024**3),
                            'mem_pct': int(mem.percent),
                            'disk_free_gb': int(disk.free / (1024**3)),
                            'disk_pct': int(disk.percent),
                            'drive_name': drive.rstrip('\\'),
                            'net_str': net_str,
                        }
                    except Exception:
                        pass
                    self.events.put(('telemetry', (top, backend, running, service_states, frontend_running, backend_info, sys_metrics), None))
                thin_mode = bool(config.get('thin_client_mode'))
                for hook in list(self.poll_hooks):
                    if thin_mode and getattr(self, 'metrics_sampler', None) is not None and hook == self.metrics_sampler.on_poll:
                        continue
                    try:
                        hook(top, backend_info, running)
                    except Exception:
                        logging.getLogger(__name__).exception('Poll hook failed')
                if config.get('app_update_check', True):
                    interval = max(1, int(config.get('app_update_interval_hours', 4))) * 3600
                    now = time.time()
                    if now - self._last_update_check > interval:
                        self._last_update_check = now
                        update_manager.check_updates(background=True)
                if config.get('engine_update_check', True):
                    eng_interval = max(1, int(config.get('engine_update_interval_hours', 12))) * 3600
                    now = time.time()
                    if now - self._last_engine_update_check > eng_interval:
                        self._last_engine_update_check = now
                        engine_update_manager.check_updates(
                            background=True,
                            auto_install=bool(config.get('engine_update_auto_install', True)),
                        )
            except Exception as exc:
                if self.events.qsize() < 2:
                    self.events.put(('poll_error', str(exc), None))
            poll_wait = max(8, config.get('poll_interval_sec', 8)) if config.get('thin_client_mode') else max(2, config.get('poll_interval_sec', 3))
            self.stop_event.wait(poll_wait)

    def restore_window(self, page_name=None):
        """Reliably restore the window from tray or minimized state, bringing it to foreground."""
        try:
            if self.state() in ('iconic', 'withdrawn'):
                self.state('normal')
            self.deiconify()
        except Exception:
            pass

        apply_window_icon(self)

        if sys.platform == 'win32':
            try:
                import ctypes
                hwnd = self.winfo_id()
                root_hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
                # SW_RESTORE = 9
                ctypes.windll.user32.ShowWindow(root_hwnd, 9)
                ctypes.windll.user32.SetForegroundWindow(root_hwnd)
            except Exception:
                pass

        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

        if page_name:
            self.show_page(page_name)

    def _drain_events(self):
        self._ui_heartbeat = time.monotonic()
        latest_telemetry = None
        try:
            processed = 0
            deadline = time.monotonic() + 0.04
            while processed < 16 and (processed == 0 or time.monotonic() < deadline):
                try:
                    kind, value, callback = self.events.get_nowait()
                except queue.Empty:
                    break
                processed += 1
                if kind == 'telemetry':
                    latest_telemetry = value
                elif kind == 'result':
                    token, value = value
                    self.pending_actions.pop(token, None)
                    self._update_worker_state()
                    if callback:
                        self.status_label.configure(text=result_message(value)[:400] if value.get('Message') else '',
                            text_color=ACCENT if value.get('Success', True) else '#f8ad88')
                        callback(value)
                    else:
                        self.status_label.configure(text=result_message(value)[:400],
                            text_color=ACCENT if value.get('Success') else '#f8ad88')
                    self._refresh_agent_launch_states()
                elif kind == 'call':
                    value()
                elif kind == 'startup_progress':
                    self.startup_banner_label.configure(text=value)
                elif kind == 'poll_error' and not self.busy:
                    self.status_label.configure(text=value[:150], text_color='#f8ad88')
                elif kind == 'show':
                    self.restore_window()
                elif kind == 'quit':
                    self.quit_app()
                    return
                elif kind == 'tray_action':
                    self._dispatch_tray(*value)
                    if self.stop_event.is_set():
                        return
                elif kind == 'tray_error':
                    self.restore_window()
                    self.status_label.configure(text=tr('Трей недоступен: {error}', error=value[:120]), text_color='#f8ad88')

            if latest_telemetry is not None:
                self._update_telemetry(*latest_telemetry)
        except Exception as exc:
            logging.getLogger(__name__).exception('UI event failed')
            if not self.stop_event.is_set():
                self.status_label.configure(text=tr('Ошибка: ') + str(exc)[:140], text_color='#f8ad88')
        finally:
            if not self.stop_event.is_set():
                self.after(100, self._drain_events)

    def _update_telemetry(self, top, backend, running, service_states, frontend_running=None, backend_info=None, sys_metrics=None):
        self.topology = top
        self.backend_online = backend
        self.backend_info = backend_info
        self.service_states = service_states
        self.frontend_states = frontend_running or {}
        self.frontend_running = {id: state['running'] for id, state in self.frontend_states.items()}
        self._refresh_agent_launch_states()
        self.ready_model_ids = {m.id for m in profile_storage.model_profiles.values() if m.backend_model_id in running}
        self.ready_model_names = [m.name for id, m in profile_storage.model_profiles.items() if id in self.ready_model_ids]
        self._sync_keep_awake(running)

        # Hide auto-start banner if startup completed/cancelled
        if not getattr(self, 'startup_pending', False) and hasattr(self, 'startup_banner') and self.startup_banner.winfo_exists():
            if self.ready_model_ids or getattr(self, 'startup_scheduled', False):
                self.startup_banner.grid_forget()

        for hook in self.telemetry_hooks:
            try:
                hook(top, backend_info or {}, running)
            except Exception:
                logging.getLogger(__name__).exception('Telemetry hook failed')

        signature = tuple((d.uuid, d.driver_mode) for d in top.devices)
        changed = signature != self.tray_signature
        if changed:
            self._update_tray_sources()
            self.tray_signature = signature
        self._refresh_tray(rebuild=changed)

        # Skip heavy Canvas/Card/Widget redraws when window is minimized or hidden in tray
        if self.state() in ('withdrawn', 'iconic') or not self.winfo_viewable():
            return

        active = getattr(self, 'current_page_name', 'station')
        if active == 'settings':
            self._preview_tray_preferences()
        if active == 'hardware':
            self._update_hardware(top)
        elif active == 'services':
            self._refresh_service_cards(service_states)
        elif active == 'station':
            self._update_dashboard(top, backend, running, sys_metrics)

        self._update_server_card(backend_info)
        info = backend_info or {}
        api_url = info.get('api_url') or model_server.api_url()
        if running:
            combo_msg = tr('Модель запущена: {url}, id: {ids}', url=api_url, ids=', '.join(running))
        elif info.get('starting'):
            combo_msg = tr('Загрузка модели в {engine} ({url})…', engine=info.get('engine', 'seppia'), url=api_url)
        elif backend:
            combo_msg = tr('Сервер моделей работает ({url}), модель не загружена. Выберите модель и нажмите «Загрузить модель».', url=api_url)
        else:
            combo_msg = tr('Выберите модель и нажмите «Загрузить модель».')
        self._set_text_cached(self.combination_label, combo_msg)

    @staticmethod
    def _set_text_cached(widget, text, text_color=None):
        if getattr(widget, '_laas_last_text', None) == text and (
            text_color is None or getattr(widget, '_laas_last_color', None) == text_color
        ):
            return
        kwargs = {'text': text}
        if text_color is not None:
            kwargs['text_color'] = text_color
        widget.configure(**kwargs)
        widget._laas_last_text = text
        if text_color is not None:
            widget._laas_last_color = text_color

    @staticmethod
    def _set_progress_cached(bar, value, progress_color=None):
        rounded = round(float(value), 3)
        if progress_color is not None and getattr(bar, '_laas_last_pcolor', None) != progress_color:
            bar.configure(progress_color=progress_color)
            bar._laas_last_pcolor = progress_color
        if getattr(bar, '_laas_last_val', None) != rounded:
            bar.set(value)
            bar._laas_last_val = rounded

    def _update_server_card(self, info):
        engine_name, sel_profile = self._preferred_engine_and_profile(info)
        if info and hasattr(self, 'dashboard_server_label'):
            where = (info.get('listen') or info['url'].removeprefix('http://')) if (info['online'] or info.get('starting')) else ''
            owner = ('Station' if info['owned'] else tr('не Station')) + (f', PID {info["pid"]}' if info.get('pid') else '')
            if info.get('starting'):
                srv_text = f'{engine_name} · Starting / Loading… · {where}'
                dot_color = WARNING
            elif info['online']:
                srv_text = f'{engine_name} · {where} · {owner}'
                dot_color = ACCENT
            else:
                srv_text = tr('{engine} · остановлен', engine=engine_name)
                dot_color = MUTED
            self._set_text_cached(self.dashboard_server_label, srv_text)
            if getattr(self.dashboard_server_dot, '_laas_last_color', None) != dot_color:
                self.dashboard_server_dot.configure(text_color=dot_color)
                self.dashboard_server_dot._laas_last_color = dot_color
        if not info or not hasattr(self, 'server_status_label'):
            return
        if engine_name in ('seppia', 'strata') and (info['online'] or info.get('starting') or sel_profile):
            disp = 'Strata' if engine_name == 'strata' else 'seppia'
            state_label = tr('Запуск / загрузка…') if info.get('starting') else tr('Готов (Ready)') if info['online'] else tr('Остановлен')
            self._set_text_cached(self.server_status_label, f'{disp} · {state_label}', WARNING if info.get('starting') else ACCENT if info['online'] else MUTED)
        else:
            self._set_text_cached(self.server_status_label, pm.describe(info), ACCENT if info['online'] else MUTED)
        lines = [tr('Адрес для агентов на этом ПК: {url}', url=info['api_url'])]
        if info.get('lan_urls'):
            lines.append(tr('Адреса из локальной сети: {urls}', urls=', '.join(info['lan_urls'])))
        elif info['online'] and info['owned'] and engine_name == 'llama-swap':
            lines.append(tr('Доступ из сети выключен (включается в «Настройки → Папки и сервер моделей»).'))
        if info.get('config_path'):
            lines.append(tr('Конфигурация: {path}', path=info['config_path']))
        if info.get('stale_config'):
            lines.append(tr('Внимание: сервер запущен со старой конфигурацией. Остановите и запустите его снова.'))
        lines.append(tr('Программа: {path}', path=info['executable'] or tr('не найдена — проверьте настройки')))
        seppia_st = info.get('seppia_status') or {}
        if seppia_st.get('ready_in'):
            lines.append(tr('Готов за: {elapsed}', elapsed=seppia_st['ready_in']))
        if seppia_st.get('pinned_layers') is not None:
            lines.append(tr('Слоёв в pinned RAM: {count}', count=seppia_st['pinned_layers']))
        live_line = self._format_seppia_live_metrics(info)
        if live_line:
            lines.append(live_line)
        if info.get('loading'):
            lines.append(tr('Загружается модель: {models}', models=', '.join(info['loading'])))
        self._set_text_cached(self.server_detail_label, '\n'.join(lines))

    @staticmethod
    def _format_seppia_live_metrics(info):
        live = (info or {}).get('live_metrics') or {}
        parts = []
        if live.get('tok_s') is not None:
            parts.append(f"{live['tok_s']:.1f} tok/s")
        if live.get('ttft_ms') is not None:
            parts.append(f"TTFT {int(round(live['ttft_ms']))} ms")
        if live.get('cache_hit_pct') is not None:
            parts.append(f"cache {live['cache_hit_pct']:.1f}%")
        return ' · '.join(parts)

    def _update_dashboard(self, top, backend, running, sys_metrics=None):
        value, detail = self.dashboard_stats['backend']
        info = self.backend_info or {}
        engine_name, sel_profile = self._preferred_engine_and_profile(info)
        if getattr(self, 'dashboard_backend_heading', None):
            heading_map = {
                'seppia': tr('СЕРВЕР МОДЕЛЕЙ · SEPPIA'),
                'strata': tr('СЕРВЕР МОДЕЛЕЙ · STRATA'),
            }
            self._set_text_cached(
                self.dashboard_backend_heading,
                heading_map.get(engine_name, tr('СЕРВЕР МОДЕЛЕЙ · LLAMA-SWAP')),
            )
        if info.get('starting'):
            self._set_text_cached(value, tr('Загрузка…'), WARNING)
        else:
            self._set_text_cached(value, (tr('Работает') if info.get('owned') else tr('Работает (не Station)')) if backend else tr('Остановлен'),
                ACCENT if backend else MUTED)
        if backend or info.get('starting'):
            lines = [f"{engine_name} · {info.get('listen') or info.get('url', model_server.local_url()).removeprefix('http://')}"]
            lines[0] += f' · PID {info["pid"]}' if info.get('pid') else ''
            live_line = self._format_seppia_live_metrics(info)
            if not live_line:
                srv = ((getattr(getattr(self, 'metrics_sampler', None), 'latest', None) or {}).get('server') or {})
                live_parts = []
                if srv.get('tokens_per_s') is not None:
                    live_parts.append(f"{srv['tokens_per_s']:.1f} tok/s")
                if srv.get('in_flight') is not None:
                    live_parts.append(f"in-flight {int(srv['in_flight'])}")
                live_line = ' · '.join(live_parts)
            if live_line:
                lines.append(live_line)
            if info.get('lan_urls'):
                lines.append(tr('Сеть: {addresses}', addresses=', '.join(u.removeprefix('http://').removesuffix('/v1') for u in info['lan_urls'])))
            self._set_text_cached(detail, '\n'.join(lines))
        elif engine_name == 'seppia' and sel_profile:
            from ..engines.seppia import find_seppia_executable
            seppia_ok = bool(find_seppia_executable(sel_profile.seppia_executable))
            addr = f"{sel_profile.seppia_host or '127.0.0.1'}:{int(sel_profile.seppia_port or 8080)}"
            self._set_text_cached(detail, tr('Запустится через seppia на {address}', address=addr) if seppia_ok else
                tr('Не найден seppia.exe: укажите путь в профиле или в «Настройках»'))
        elif engine_name == 'strata' and sel_profile:
            from ..engines.strata import detect_strata
            strata_ok = detect_strata(getattr(sel_profile, 'strata_executable', '') or None)['installed']
            addr = f"{getattr(sel_profile, 'strata_host', '') or '127.0.0.1'}:{int(getattr(sel_profile, 'strata_port', 9393) or 9393)}"
            self._set_text_cached(detail, tr('Запустится через Strata на {address}', address=addr) if strata_ok else
                tr('Strata не установлена: укажите путь в профиле или откройте релизы'))
        else:
            ready = model_server.swap_executable() and model_server.llama_server_executable()
            self._set_text_cached(detail, tr('Запустится при загрузке модели на {address}', address=model_server.local_url().removeprefix('http://')) if ready else
                tr('Не найден движок: укажите папку в «Настройках»'))
        value, detail = self.dashboard_stats['model']
        names = self.ready_model_names or running
        title = names[0] if names else tr('Не загружена')
        self._set_text_cached(value, title if len(title) < 45 else title[:42]+'…', TEXT if names else MUTED)
        loading = (self.backend_info or {}).get('loading') or []
        profile = next((m for m in profile_storage.model_profiles.values() if m.backend_model_id in running), None)
        ctx_str = 'auto' if (profile and getattr(profile, 'seppia_ctx_auto', False)) else (f'{profile.context // 1024}K' if profile else '')
        self._set_text_cached(detail, (tr('id: {id} · контекст {context}', id=profile.backend_model_id, context=ctx_str) if profile else
            tr('Готово моделей: {count}', count=len(running))) if running else tr('Загружается: {models}', models=', '.join(loading)) if loading else tr('Выберите модель ниже'))
        value, detail = self.dashboard_stats['agent']
        fid = self.frontend_combo.get()
        frontend = self.controller.frontends.get(fid, {})
        from .agent_controls import frontend_state_text
        state = self.frontend_states.get(fid, {})
        self._set_text_cached(value, frontend.get('name', tr('Не выбран')), ACCENT if state.get('running') else TEXT)
        self._set_text_cached(detail, frontend_state_text(frontend, state) if frontend else tr('Выберите агента ниже'))
        ids = tuple(d.uuid for d in top.devices)
        if self.dashboard_gpu_ids != ids:
            self.dashboard_gpu_ids = ids
            for child in self.dashboard_gpu_area.winfo_children():
                child.destroy()
            self.dashboard_gpus = {}
            for index, d in enumerate(top.devices):
                col = index % 3
                tile = ctk.CTkFrame(self.dashboard_gpu_area, fg_color=PANEL, border_width=1, border_color=EDGE, corner_radius=12)
                tile.grid(row=index // 3, column=col, sticky='nsew', padx=(0 if col == 0 else 5, 0 if col == 2 else 5), pady=(0, 6))
                name = d.name.replace('NVIDIA ', '').replace('Intel(R) ', '')
                ctk.CTkLabel(tile, text=f'{d.index} · {name}', anchor='w', font=('Segoe UI', 12, 'bold'), wraplength=240, height=0).pack(fill='x', padx=14, pady=(8, 0))
                mode = ctk.CTkLabel(tile, text='', anchor='w', justify='left', wraplength=250, text_color=MUTED, font=('Segoe UI', 11), height=0)
                mode.pack(fill='x', padx=14)
                temp = ctk.CTkLabel(tile, text='', anchor='w', font=('Segoe UI', 16, 'bold'), height=0)
                temp.pack(fill='x', padx=14, pady=(2, 2))
                memory = ctk.CTkLabel(tile, text='', anchor='w', text_color=MUTED, font=('Segoe UI', 11), height=0)
                memory.pack(fill='x', padx=14)
                bar = ctk.CTkProgressBar(tile, height=5, fg_color=EDGE, progress_color=ACCENT)
                bar.pack(fill='x', padx=14, pady=(4, 8))
                self.dashboard_gpus[d.uuid] = (mode, temp, memory, bar)
            if not ids:
                ctk.CTkLabel(self.dashboard_gpu_area, text=tr('GPU не обнаружены. Доступны CPU-профили и внешние серверы.'),
                    text_color=MUTED).grid(row=0, column=0, columnspan=3, sticky='w')
        for d in top.devices:
            mode, temp, memory, bar = self.dashboard_gpus[d.uuid]
            names = list(getattr(d, 'display_names', None) or [])
            disp_count = int(getattr(d, 'display_count', 0) or (len(names) if names else (1 if d.display_active else 0)))
            if d.display_active is True:
                if disp_count == 1 and names:
                    shown = names[0].split(' ')[0]
                elif disp_count > 1:
                    shown = tr('{count} монитора', count=disp_count)
                else:
                    shown = tr('Монитор')
                lock_suffix = (' · ' + tr('TCC запрещён')) if d.vendor == 'NVIDIA' else ''
                mode_text = f'{d.driver_mode} · 🖥 {shown}{lock_suffix}'
                mode_color = WARNING
            elif d.driver_mode == 'TCC':
                mode_text = tr('TCC · Вычисления')
                mode_color = ACCENT
            elif d.driver_mode == 'WDDM' and d.display_active is False:
                mode_text = tr('WDDM · без монитора')
                mode_color = MUTED
            else:
                mode_text = d.driver_mode
                mode_color = MUTED
            if d.pending_driver_mode not in ('UNKNOWN', d.driver_mode):
                mode_text += ' · ' + tr('ожидает {mode}', mode=d.pending_driver_mode)
            self._set_text_cached(mode, mode_text, mode_color)
            self._set_text_cached(temp, f'{number(d.temp_c, "°C")}  ·  {number(d.load_percent, "%")} GPU')
            known = d.vram_total_mib and d.vram_used_mib is not None
            self._set_text_cached(memory, tr('VRAM  {used} / {total} ГБ', used=f'{d.vram_used_mib/1024:.1f}', total=f'{d.vram_total_mib/1024:.1f}') if known else tr('VRAM: измерение недоступно'))
            self._set_progress_cached(bar, max(0, min(1, d.vram_used_mib/d.vram_total_mib)) if known else 0, ACCENT if known else EDGE)

        # System resources metrics update (pre-collected in background thread to avoid UI lag)
        if hasattr(self, 'sys_cpu_val') and sys_metrics:
            try:
                self._set_text_cached(self.sys_cpu_val, tr('{pct}% ({cores} ядер)', pct=sys_metrics['cpu_pct'], cores=sys_metrics['cores']))
                self._set_progress_cached(self.sys_cpu_bar, max(0.0, min(1.0, sys_metrics['cpu_pct'] / 100.0)))
                self._set_text_cached(self.sys_ram_val, tr('{used} / {total} ГБ ({pct}%)', used=f"{sys_metrics['mem_used_gb']:.1f}", total=f"{sys_metrics['mem_total_gb']:.1f}", pct=sys_metrics['mem_pct']))
                self._set_progress_cached(self.sys_ram_bar, max(0.0, min(1.0, sys_metrics['mem_pct'] / 100.0)))
                self._set_text_cached(self.sys_disk_val, tr('{drive} {free} ГБ свободно', drive=sys_metrics['drive_name'], free=sys_metrics['disk_free_gb']))
                self._set_progress_cached(self.sys_disk_bar, max(0.0, min(1.0, sys_metrics['disk_pct'] / 100.0)))
                self._set_text_cached(self.sys_net_val, sys_metrics['net_str'])
            except Exception:
                pass

    def _generate_api_key(self):
        import secrets
        if not hasattr(self, 'api_key_entry') or not self.api_key_entry.winfo_exists():
            return
        token = 'laas-' + secrets.token_urlsafe(24)
        self.api_key_entry.delete(0, 'end')
        self.api_key_entry.insert(0, token)
        self._copy_entry_text(self.api_key_entry)

    def _copy_entry_text(self, entry_widget):
        value = entry_widget.get().strip() if entry_widget and entry_widget.winfo_exists() else ''
        if not value:
            return
        self.clipboard_clear()
        self.clipboard_append(value)
        self.status_label.configure(text=tr('Скопировано в буфер обмена.'), text_color=ACCENT)

    def _build_control_settings_card(self, page):
        from ..secrets_store import secret_store
        card = self.card(page, tr('Удалённое управление, хоткеи и лёгкий режим'),
            tr('Настройки удалённого HTTP API (порт {port}), горячих клавиш Windows, защиты от сна и экономичного режима.',
               port=config.get('telemetry_port', 9273)))
        self.remote_control_var = tk.BooleanVar(value=bool(config.get('remote_control_enabled', False)))
        ctk.CTkCheckBox(card, text=tr('Разрешить удалённое управление станцией по Bearer-токену (/api/control/*)'),
            variable=self.remote_control_var).pack(anchor='w', padx=20, pady=(4, 4))
        tok_row = self.row(card)
        ctk.CTkLabel(tok_row, text=tr('Токен управления:'), width=150, anchor='w').pack(side='left')
        self.remote_token_entry = ctk.CTkEntry(tok_row, width=320, show='*')
        ref = config.get('remote_control_token_ref') or 'remote_control_token'
        existing_tok = secret_store.get(ref) or ''
        self.remote_token_entry.insert(0, existing_tok)
        self.remote_token_entry.pack(side='left', padx=(0, 8), pady=4)
        self.button(tok_row, tr('Создать токен'), self._generate_remote_token, width=130)
        self.button(tok_row, tr('Копировать'), lambda: self._copy_entry_text(self.remote_token_entry), width=110)

        self.thin_client_var = tk.BooleanVar(value=bool(config.get('thin_client_mode', False)))
        ctk.CTkCheckBox(card, text=tr('Режим лёгкого клиента (сниженная частота опроса, без локального GPU-мониторинга)'),
            variable=self.thin_client_var).pack(anchor='w', padx=20, pady=(8, 2))
        self.hotkeys_var = tk.BooleanVar(value=bool(config.get('global_hotkeys_enabled', True)))
        ctk.CTkCheckBox(card, text=tr('Глобальные горячие клавиши: Ctrl+Alt+Shift+D (погасить экран), Ctrl+Alt+Shift+U (выгрузить модель)'),
            variable=self.hotkeys_var).pack(anchor='w', padx=20, pady=(4, 6))

        awake_row = self.row(card)
        ctk.CTkLabel(awake_row, text=tr('Не давать ПК уснуть:'), width=170, anchor='w').pack(side='left')
        self._awake_labels = {
            'auto': tr('Авто (пока загружена модель)'),
            'always': tr('Всегда включён'),
            'off': tr('Выключен'),
        }
        cur_awake = config.get('keep_awake_mode') or 'auto'
        self.keep_awake_combo = ctk.CTkOptionMenu(
            awake_row,
            values=[self._awake_labels[k] for k in self._awake_labels],
            width=280,
            height=36,
            fg_color='#111b25',
            button_color=EDGE,
            dropdown_fg_color=PANEL,
        )
        self.keep_awake_combo.set(self._awake_labels.get(cur_awake, self._awake_labels['auto']))
        self.keep_awake_combo.pack(side='left', padx=(0, 12), pady=(5, 6))

        btn_row = self.row(card)
        self.button(btn_row, tr('Сохранить настройки режима'), self._save_control_settings, True, width=220)
        self.button(btn_row, tr('Мастер первичной настройки…'), self._open_first_run_wizard, width=230)

    def _generate_remote_token(self):
        import secrets
        token = 'laas-ctl-' + secrets.token_urlsafe(24)
        self.remote_token_entry.delete(0, 'end')
        self.remote_token_entry.insert(0, token)
        self._copy_entry_text(self.remote_token_entry)

    def _save_control_settings(self):
        from ..secrets_store import secret_store
        ref = config.get('remote_control_token_ref') or 'remote_control_token'
        tok = self.remote_token_entry.get().strip() if hasattr(self, 'remote_token_entry') else ''
        if tok:
            secret_store.set(ref, tok)
        selected_label = self.keep_awake_combo.get() if hasattr(self, 'keep_awake_combo') else ''
        awake_mode = next((k for k, v in getattr(self, '_awake_labels', {}).items() if v == selected_label), 'auto')
        hotkeys_on = bool(self.hotkeys_var.get())
        config.update({
            'remote_control_enabled': bool(self.remote_control_var.get()),
            'remote_control_token_ref': ref,
            'thin_client_mode': bool(self.thin_client_var.get()),
            'global_hotkeys_enabled': hotkeys_on,
            'keep_awake_mode': awake_mode,
        })
        self._setup_global_hotkeys(hotkeys_on)
        self._sync_keep_awake(list(getattr(self, 'ready_model_ids', [])))
        self._refresh_tray(rebuild=True)
        self.status_label.configure(text=tr('Настройки режима и удалённого управления сохранены.'), text_color=ACCENT)

    def _setup_global_hotkeys(self, enabled):
        try:
            if not enabled:
                if getattr(self, '_hotkeys', None) is not None:
                    self._hotkeys.stop()
                    self._hotkeys = None
                return
            if getattr(self, '_hotkeys', None) is not None:
                return
            from ..hotkeys import GlobalHotkeyManager
            mgr = GlobalHotkeyManager({
                'display_off': lambda: self.events.put(('tray_action', ('display_off', None), None)),
                'unload_model': lambda: self.events.put(('tray_action', ('model', 'none'), None)),
            })
            mgr.start()
            self._hotkeys = mgr
        except Exception:
            logging.getLogger(__name__).debug('Global hotkeys unavailable', exc_info=True)

    def _sync_keep_awake(self, running):
        mode = config.get('keep_awake_mode') or 'auto'
        want = (mode == 'always') or (mode == 'auto' and bool(running))
        if want == getattr(self, '_keep_awake_active', False):
            return
        self._keep_awake_active = want
        try:
            from ..display_power import set_keep_awake
            set_keep_awake(want)
        except Exception:
            logging.getLogger(__name__).debug('Keep awake toggle failed', exc_info=True)

    def _dispatch_tray(self, action, value=None):
        if action == 'page':
            self.restore_window(page_name=value)
        elif action == 'logs':
            from ..paths import logs_dir
            ld = logs_dir()
            if ld.exists():
                os.startfile(str(ld))
        elif action == 'quit':
            self.quit_app()
        elif action == 'keep_awake':
            config.set('keep_awake_mode', value)
            self._sync_keep_awake(list(getattr(self, 'ready_model_ids', [])))
            self._refresh_tray(rebuild=True)
        elif action == 'display_off':
            from ..display_power import schedule_display_off
            if not schedule_display_off() and hasattr(self, 'status_label'):
                self.status_label.configure(text=tr('Выключение экрана доступно только в Windows.'), text_color=MUTED)
        elif action in ('display_profile', 'display_only_primary', 'display_restore_all', 'display_set_primary'):
            from ..display_profiles import display_profile_manager
            if action == 'display_profile':
                res = display_profile_manager.apply_profile(value)
            elif action == 'display_only_primary':
                res = display_profile_manager.disable_secondary_monitors()
            elif action == 'display_restore_all':
                res = display_profile_manager.restore_all_monitors()
            else:
                res = display_profile_manager.set_primary_monitor(value)
            if hasattr(self, 'status_label'):
                self.status_label.configure(text=res.get('Message', ''), text_color=ACCENT if res.get('Success') else WARNING)
            if not res.get('Success') and self.state() == 'withdrawn':
                self.notify(res.get('Message', ''), 'LAAS')
            if res.get('Success') and hasattr(self, '_refresh_displays_page'):
                self.after(700, self._refresh_displays_page)
        elif getattr(self, 'gpu_dialog', None) and self.gpu_dialog.winfo_exists():
            self.gpu_dialog.lift()
        elif getattr(self, 'service_editor', None) and self.service_editor.winfo_exists():
            self.service_editor.lift()
        elif action == 'model':
            is_unload = value == 'none'
            if is_unload:
                self._notify_watchdog_stop()
            elif self.busy:
                self.status_label.configure(text=tr('Дождитесь завершения текущего действия.'))
                return
            else:
                self.model_combo.set(value)
            self.worker(lambda: gpu_mode_manager.apply_model_profile_only(value),
                        label=tr('Выгрузка модели') if is_unload else tr('Загрузка модели'),
                        force=is_unload)
        elif action == 'stop_frontend':
            self.worker(lambda: self.controller.stop_frontend(value), force=True)
        elif action == 'backend_stop':
            self._notify_watchdog_stop()
            self.worker(gpu_mode_manager.stop_backend, label=tr('Остановка сервера моделей'), force=True)
        elif self.busy:
            self.status_label.configure(text=tr('Дождитесь завершения текущего действия.'))
        elif action == 'gpu':
            self._preview_gpu(value)
        elif action == 'runtime':
            self._select_runtime(value)
        elif action == 'frontend':
            self.restore_window()
            self._launch_frontend(value)
        elif action == 'install':
            self.worker(lambda: self.controller.open_installation_page(value))
        elif action == 'backend_start':
            self.worker(gpu_mode_manager.start_backend, label=tr('Запуск сервера моделей'))
        elif action.startswith('service_'):
            self._service_action(action.removeprefix('service_'), value)
        elif action == 'switch_engine':
            target_id = next(iter(self.ready_model_ids), None) or (self.model_combo.get() if hasattr(self, 'model_combo') else None)
            if target_id and target_id != 'none':
                self._set_profile_engine(target_id, value)
        elif action == 'preset':
            self.worker(lambda: self.controller.apply_preset(value), label=tr('Применение сценария'))
        elif action == 'tray_style':
            config.set('tray_style', value)
            if hasattr(self, 'tray_style_choice') and self.tray_style_choice.winfo_exists():
                self.tray_style_choice.set(value)
            self._preview_tray_preferences()
            self._refresh_tray(rebuild=True)

    @staticmethod
    def set_text(widget, content):
        widget.configure(state='normal'); widget.delete('1.0', 'end'); widget.insert('1.0', content); widget.configure(state='disabled')

    def call_in_ui(self, function):
        """Run function on the Tk thread; safe to call from poll hooks and worker threads."""
        self.events.put_nowait(('call', function, None))

    def _notify_watchdog_stop(self):
        """Tell watchdog a server stop is intentional so it does not auto-restart."""
        watchdog = getattr(self, 'watchdog', None)
        if watchdog is not None:
            watchdog.expect_stopped()

    def notify(self, message, title='LAAS'):
        """Tray balloon when available, otherwise the status line. Safe to call from the UI thread only."""
        if hasattr(self, '_tray_notify_async') and self._tray_notify_async(message, title):
            return
        if self.tray and getattr(self.tray, 'HAS_NOTIFICATION', False):
            try:
                self.tray.notify(message, title)
                return
            except Exception:
                logging.getLogger(__name__).exception('Tray notification failed')
        self.status_label.configure(text=message[:400], text_color=WARNING)

    def hide_to_tray(self):
        self.withdraw() if self.tray else self.quit_app()

    def quit_app(self):
        try:
            self._notify_watchdog_stop()
        except Exception:
            pass
        try:
            from ..setup_guard import release_setup_guard
            release_setup_guard()
        except Exception:
            pass
        update_manager.unsubscribe(self._on_app_update_event)
        if hasattr(self, '_on_station_update_event'):
            update_manager.unsubscribe(self._on_station_update_event)
        engine_update_manager.unsubscribe(self._on_engine_update_event)
        if hasattr(self, '_on_maintenance_engine_event'):
            engine_update_manager.unsubscribe(self._on_maintenance_engine_event)
        self.startup_cancel.set()
        self.stop_event.set()
        if getattr(self, '_hotkeys', None) is not None:
            try:
                self._hotkeys.stop()
            except Exception:
                pass
        if getattr(self, '_keep_awake_active', False):
            try:
                from ..display_power import set_keep_awake
                set_keep_awake(False)
            except Exception:
                pass
        if hasattr(self, '_tray_wakeup'):
            self._tray_wakeup.set()
        for job in self.tk.splitlist(self.tk.call('after', 'info')):
            self.tk.call('after', 'cancel', job)  # Widgets release their own Tcl commands on destroy.
        for icon in self.tray_icons:
            try:
                icon.stop()
            except Exception:
                pass
        self.destroy()

