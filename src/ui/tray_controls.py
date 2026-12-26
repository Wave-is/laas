"""Tray menu and preferences; all actions return to the Tk event queue."""
from collections import deque
import logging
import threading
import customtkinter as ctk
from ..config import config
from ..i18n import tr
from ..profile_storage import profile_storage
from ..process_manager import pm
from ..shared_services import shared_services
from ..tray_renderer import renderer
from ..tray_settings import STYLES, THEMES, METRICS, COLORS, channels_for, readouts, format_metric, describe_reading
from ..service_profiles import service_actions

# Short product name for space-constrained tray places (tooltip, notifications, menu).
TRAY_NAME = 'LAAS'


class TrayControls:
    def _show_quick_menu(self, event=None):
        """The same actions are available when Windows hides notification icons."""
        import tkinter as tk
        import pystray
        if getattr(self, 'quick_menu', None):
            self.quick_menu.destroy()
        def convert(definition, parent):
            menu = tk.Menu(parent, tearoff=False, background='#18222e', foreground='#e6eef6',
                activebackground='#28394a', activeforeground='#79edc4', font=('Segoe UI', 11))
            for entry in definition.items:
                if entry is pystray.Menu.SEPARATOR:
                    menu.add_separator()
                elif entry.visible:
                    label = ('✓ ' if entry.checked else '') + entry.text
                    state = 'normal' if entry.enabled else 'disabled'
                    if entry.submenu:
                        menu.add_cascade(label=label, menu=convert(entry.submenu, menu), state=state)
                    else:
                        menu.add_command(label=label, command=lambda entry=entry: entry(None), state=state)
            return menu
        self.quick_menu = convert(self._tray_menu(), self)
        x = event.x_root if event else self.winfo_rootx()+25
        y = event.y_root if event else self.winfo_rooty()+480
        try:
            self.quick_menu.tk_popup(x, y)
        finally:
            self.quick_menu.grab_release()

    def _tray_preferences(self):
        return {key: config.get(key) for key in ('tray_style', 'tray_theme', 'tray_channels',
            'tray_metric_gpu0', 'tray_metric_gpu1', 'tray_display_mode')}

    def _enqueue_tray(self, action, value=None):
        # Called by pystray's thread: no Tk or model/driver operations here.
        self.events.put_nowait(('tray_action', (action, value), None))

    def _tray_menu(self):
        import pystray
        Item, Menu = pystray.MenuItem, pystray.Menu
        def action(name, value=None):
            return lambda icon=None, item=None: self._enqueue_tray(name, value)
        def command(label, name, value=None, **kwargs):
            return Item(label, action(name, value), **kwargs)
        enabled = lambda item: not self.busy
        models = [command(p.name, 'model', p.id, enabled=enabled,
            checked=lambda item, id=p.id: id in self.ready_model_ids)
            for p in profile_storage.model_profiles.values() if p.id != 'none' and p.status != 'disabled']
        agents = []
        for id, adapter in self.controller.adapters.items():
            entries = [command(tr('Сделать основным агентом'), 'runtime', id, enabled=enabled,
                               checked=lambda item, id=id: config.get('primary_agent_runtime') == id)]
            for frontend in self.controller.frontends.values():
                if frontend['runtime_id'] != id:
                    continue
                fid = frontend['id']
                entries += [command(tr('Запустить: {name}', name=frontend['name']), 'frontend', fid,
                    enabled=lambda item, available=frontend['status']=='INSTALLED': available and not self.busy),
                    command(tr('Остановить: {name}', name=frontend['name']), 'stop_frontend', fid, enabled=enabled)]
            entries.append(command(tr('Официальные релизы ↗'), 'install', id, enabled=enabled))
            agents.append(Item(adapter.manifest.get('name', id), Menu(*entries)))
        from ..gpu_modes import gpu_mode_manager
        # Checkmarks follow the real driver modes, not the last saved selection.
        # QUICK_GPU_MODES labels are already translated in gpu_modes.
        gpu_entries = [command(label, 'gpu', id, enabled=enabled,
            checked=lambda item, id=id: bool(self.topology) and gpu_mode_manager.current_quick_mode(self.topology) == id)
            for id, label, _ in gpu_mode_manager.QUICK_GPU_MODES]
        from .. import model_server
        services = [Item(tr('Сервер моделей'), Menu(
            Item(lambda item: self._server_tray_text(), None, enabled=False), Menu.SEPARATOR,
            command(tr('Запустить сервер'), 'backend_start', enabled=enabled),
            command(tr('Остановить сервер'), 'backend_stop', enabled=enabled))), Menu.SEPARATOR]
        for id, profile in shared_services.profiles().items():
            from .service_controls import ACTION_LABELS
            services.append(Item(profile.get('name', id), Menu(*[
                command(ACTION_LABELS[action], 'service_' + action, id, enabled=enabled)
                for action in service_actions(profile)])))
        services.append(command(tr('Настроить службы…'), 'page', 'services'))
        engine_sub = Item(tr('Движок'), Menu(
            command('llama.cpp', 'switch_engine', 'llama_cpp', enabled=enabled),
            command('seppia', 'switch_engine', 'seppia', enabled=enabled),
            command('Strata', 'switch_engine', 'strata', enabled=enabled)))
        model_items = (models or [Item(tr('Добавьте профиль модели'), None, enabled=False)]) + [
            Menu.SEPARATOR, engine_sub, Menu.SEPARATOR,
            command(tr('Выгрузить модель'), 'model', 'none', enabled=enabled)]
        preset_items = [command(p.name, 'preset', p.id, enabled=enabled)
                        for p in profile_storage.station_presets.values()]
        keep_awake_modes = [
            ('auto', tr('Авто (пока загружена модель)')),
            ('always', tr('Всегда включён')),
            ('off', tr('Выключен')),
        ]
        keep_awake_menu = Menu(*[
            command(label, 'keep_awake', mode,
                    checked=lambda item, m=mode: (config.get('keep_awake_mode') or 'auto') == m)
            for mode, label in keep_awake_modes
        ])
        from ..display_profiles import display_profile_manager
        display_profiles = display_profile_manager.list_profiles()
        display_items = [command(p.get('name', p['id']), 'display_profile', p['id']) for p in display_profiles]
        display_menu = Menu(
            command(tr('Отключить вторичные мониторы'), 'display_only_primary'),
            command(tr('Включить все мониторы'), 'display_restore_all'),
            Menu.SEPARATOR,
            *(display_items or [Item(tr('Нет сохранённых схем'), None, enabled=False)]),
            Menu.SEPARATOR,
            command(tr('Настроить мониторы…'), 'page', 'displays'),
        )
        return Menu(
            command(tr('Открыть LAAS'), 'page', 'station', default=True),
            Item(lambda item: self._tray_status_text(), None, enabled=False), Menu.SEPARATOR,
            Item(tr('Модель'), Menu(*model_items)),
            Item(tr('Сценарии'), Menu(*(preset_items or [Item(tr('Сценарии не настроены'), None, enabled=False)]))),
            Item(tr('Агенты и интерфейсы'), Menu(*agents)),
            Menu.SEPARATOR, *gpu_entries, Menu.SEPARATOR,
            Item(tr('Службы'), Menu(*services)), Menu.SEPARATOR,
            Item(tr('Мониторы'), display_menu),
            Item(tr('Вид значка'), Menu(*[command(label, 'tray_style', key,
                checked=lambda item, key=key: config.get('tray_style') == key) for key, label in STYLES.items()])),
            command(tr('Настроить показатели трея…'), 'page', 'settings'),
            command(tr('Папка журналов'), 'logs'),
            command(tr('Погасить экран'), 'display_off'),
            Item(tr('Не давать ПК уснуть'), keep_awake_menu), Menu.SEPARATOR,
            command(tr('Выход из Station'), 'quit'))

    def _tray_status_text(self):
        if self.busy:
            return self.busy_label + '…' if self.busy_label else tr('Выполняется действие…')
        if not self.ready_model_names:
            return tr('Модель: не загружена')
        return tr('Модель: {names}', names=', '.join(self.ready_model_names))

    def _tray_tooltip(self, reading_lines, limit=127):
        """Windows cuts tray tooltips at 127 characters: shorten the model names, keep the readings."""
        tail = '\n'.join(reading_lines)
        budget = limit - len(TRAY_NAME) - 1 - (len(tail) + 1 if tail else 0)
        status = self._tray_status_text()
        if len(status) > budget and not self.busy and self.ready_model_names:
            empty = tr('Модель: {names}', names='')
            room = max(1, budget - len(empty))
            names = ', '.join(self.ready_model_names)
            status = tr('Модель: {names}', names=names[:room - 1] + '…' if len(names) > room else names)
        lines = [TRAY_NAME, status] + ([tail] if tail else [])
        return '\n'.join(lines)[:limit]

    def _server_tray_text(self):
        from ..process_manager import pm
        info = getattr(self, 'backend_info', None)
        if not info:
            return tr('Сервер моделей: проверка…')
        if info.get('engine') in ('seppia', 'strata'):
            eng = 'Strata' if info.get('engine') == 'strata' else 'seppia'
            if info.get('starting'):
                return tr('{engine}: запуск / загрузка…', engine=eng)
            if info.get('online'):
                live = info.get('live_metrics') or {}
                stats = []
                if live.get('tok_s') is not None:
                    stats.append(f"{live['tok_s']:.1f} tok/s")
                if live.get('ttft_ms') is not None:
                    stats.append(f"TTFT {int(round(live['ttft_ms']))}ms")
                if live.get('cache_hit_pct') is not None:
                    stats.append(f"cache {live['cache_hit_pct']:.0f}%")
                suffix = (' · ' + ' '.join(stats)) if stats else ''
                return tr('{engine}: работает ({address})', engine=eng, address=info.get('listen') or info.get('url', '')) + suffix
            return tr('{engine}: остановлен', engine=eng)
        return pm.describe(info)

    def _gpu_tray_text(self, uuid):
        device = self.topology.get_device_by_uuid(uuid) if self.topology else None
        if not device:
            return tr('GPU недоступен')
        return f'{device.index}: {device.name} · {device.driver_mode} · ' + format_metric(device.temp_c, 'temp')

    def _gpu_device_count(self):
        if not getattr(self, 'topology', None) or not self.topology.devices:
            return 1
        nvidia = [d for d in self.topology.devices if d.vendor == 'NVIDIA']
        return len(nvidia) if nvidia else len(self.topology.devices)

    def _tray_worker_state(self):
        if not hasattr(self, '_tray_lock'):
            self._tray_lock = threading.Lock()
            self._tray_wakeup = threading.Event()
            self._tray_pending_update = None
            self._tray_pending_notifications = deque(maxlen=8)
            self._tray_worker_thread = None

    def _ensure_tray_worker(self):
        self._tray_worker_state()
        if self._tray_worker_thread and self._tray_worker_thread.is_alive():
            return
        self._tray_worker_thread = threading.Thread(
            target=self._tray_worker_loop, name='laas-tray-worker', daemon=True
        )
        self._tray_worker_thread.start()

    def _tray_worker_loop(self):
        stop_evt = getattr(self, 'stop_event', None)
        while stop_evt is None or not stop_evt.is_set():
            self._tray_wakeup.wait(timeout=1.0)
            self._tray_wakeup.clear()
            if stop_evt is not None and stop_evt.is_set():
                break
            while True:
                with self._tray_lock:
                    pending_update = self._tray_pending_update
                    self._tray_pending_update = None
                    notif = self._tray_pending_notifications.popleft() if self._tray_pending_notifications else None
                if pending_update is None and notif is None:
                    break
                if pending_update is not None:
                    rows, is_running, prefs, icon_specs = pending_update
                    for icon, _index, ch_idx, render_key, tooltip in icon_specs:
                        if stop_evt is not None and stop_evt.is_set():
                            break
                        if getattr(icon, '_menu_open', False):
                            continue
                        try:
                            if getattr(icon, '_last_render_key', None) != render_key:
                                img = renderer.render(rows, is_running=is_running, settings=prefs, channel_index=ch_idx)
                                icon.icon = img
                                icon._last_render_key = render_key
                            if getattr(icon, '_last_tooltip', None) != tooltip:
                                icon.title = tooltip
                                icon._last_tooltip = tooltip
                        except Exception:
                            logging.getLogger(__name__).debug('Tray icon update failed', exc_info=True)
                if notif is not None:
                    icon, message, title = notif
                    try:
                        if icon and getattr(icon, 'HAS_NOTIFICATION', False):
                            icon.notify(message, title)
                    except Exception:
                        logging.getLogger(__name__).exception('Tray notification failed')

    def _stop_tray_icons_async(self, icons):
        icons = [ic for ic in (icons or ()) if ic is not None]
        if not icons:
            return
        def _stop():
            for icon in icons:
                try:
                    icon.stop()
                except Exception:
                    pass
        threading.Thread(target=_stop, name='laas-tray-stop', daemon=True).start()

    def _tray_notify_async(self, message, title='LAAS'):
        tray = getattr(self, 'tray', None)
        if not tray or not getattr(tray, 'HAS_NOTIFICATION', False):
            return False
        self._ensure_tray_worker()
        with self._tray_lock:
            self._tray_pending_notifications.append((tray, message, title))
        self._tray_wakeup.set()
        return True

    def _create_tray(self):
        if self.no_tray:
            return
        try:
            import pystray
            class StationTrayIcon(pystray.Icon):
                def __init__(self, *args, **kwargs):
                    self._menu_open = False
                    self._win32_lock = threading.RLock()
                    self._last_render_key = None
                    self._last_tooltip = None
                    super().__init__(*args, **kwargs)

                def _update_icon(self):
                    with self._win32_lock:
                        return super()._update_icon()

                def _update_title(self):
                    with self._win32_lock:
                        return super()._update_title()

                def _update_menu(self):
                    with self._win32_lock:
                        return super()._update_menu()

                def _on_notify(icon, wparam, lparam):
                    # Refresh native descriptors just before opening, never destroy
                    # an HMENU from the telemetry thread while a popup is in use.
                    if lparam == 0x0205:  # WM_RBUTTONUP
                        icon._menu_open = True
                        try:
                            icon.menu = icon.pending_menu
                            return super()._on_notify(wparam, lparam)
                        finally:
                            icon._menu_open = False
                            try:
                                import ctypes
                                if getattr(icon, '_hwnd', None):
                                    ctypes.windll.user32.PostMessageW(icon._hwnd, 0, 0, 0)
                            except Exception:
                                pass
                    return super()._on_notify(wparam, lparam)
            count = 2 if config.get('tray_style') == 'two_icons' and self._gpu_device_count() >= 2 else 1
            self.tray_icons = []
            menu = self._tray_menu()
            for index in range(count):
                icon = StationTrayIcon(f'LocalAgentAIStation{index}', renderer.render_logo(False), TRAY_NAME, menu)
                icon.pending_menu = menu
                def run(icon=icon):
                    try:
                        icon.run()
                    except Exception as exc:
                        self.events.put(('tray_error', str(exc), None))
                self.tray_icons.append(icon)
                threading.Thread(target=run, daemon=True).start()
            self.tray = self.tray_icons[0]
            self._refresh_tray()
        except Exception as exc:
            self.tray = None
            self.status_label.configure(text=tr('Трей недоступен: {error}', error=str(exc)[:100]))

    def _refresh_tray(self, rebuild=False):
        if not getattr(self, 'tray', None):
            return
        prefs = self._tray_preferences()
        desired = 2 if prefs['tray_style'] == 'two_icons' and self._gpu_device_count() >= 2 else 1
        if desired != len(self.tray_icons):
            old_icons = list(self.tray_icons)
            self.tray_icons = []
            self.tray = None
            self._stop_tray_icons_async(old_icons)
            self._create_tray()
            return
        rows = [d.to_dict() for d in self.topology.devices] if self.topology else []
        readings = readouts(rows, prefs)
        is_running = bool(getattr(self, 'backend_online', False))
        if rebuild:
            menu = self._tray_menu()
            for icon in self.tray_icons:
                icon.pending_menu = menu
        icon_specs = []
        for index, icon in enumerate(self.tray_icons):
            ch_idx = index if desired == 2 else None
            if prefs.get('tray_style') == 'logo':
                icon_readings = ()
            elif ch_idx is not None:
                icon_readings = tuple(readings[ch_idx:ch_idx + 1])
            elif prefs.get('tray_style') == 'two_icons':
                icon_readings = tuple(readings[:1])
            else:
                icon_readings = tuple(readings)
            render_key = (
                prefs.get('tray_style'),
                prefs.get('tray_theme'),
                is_running,
                ch_idx,
                tuple(
                    (
                        r.get('text_metric'),
                        r.get('fill_metric'),
                        r.get('color'),
                        None if r.get('value') is None else round(r['value']),
                        None if r.get('fill') is None else round(r['fill']),
                    )
                    for r in icon_readings
                ),
            )
            lines = [describe_reading(r, rows) for r in (readings[index:index + 1] if desired == 2 else readings)]
            tooltip = self._tray_tooltip(lines)
            icon_specs.append((icon, index, ch_idx, render_key, tooltip))
        self._ensure_tray_worker()
        with self._tray_lock:
            self._tray_pending_update = (rows, is_running, prefs, icon_specs)
        self._tray_wakeup.set()

    def _choice(self, parent, choices, selected, width=180):
        # ProfileCombo can also map non-profile values to translated labels.
        from .control_center import ProfileCombo
        widget = ProfileCombo(parent, resolver=lambda key: choices.get(key, key), values=list(choices),
            width=width, height=34, state='readonly', command=lambda value: self._preview_tray_preferences(),
            fg_color='#111b25', border_color='#28394a', button_color='#28394a')
        widget.pack(side='left', padx=(0, 10), pady=8)
        widget.set(selected if selected in choices else next(iter(choices)))
        return widget

    def _build_tray_settings(self, page):
        card = self.card(page, tr('Трей: показатели и управление'),
            tr('Правой кнопкой — модели, агенты, GPU и службы. Для каждой иконки можно выбрать GPU, цифры и заполнение фона независимо.'))
        prefs = self._tray_preferences()
        row = self.row(card)
        self.tray_style_choice = self._choice(row, STYLES, prefs['tray_style'], 265)
        self.tray_theme_choice = self._choice(row, THEMES, prefs['tray_theme'], 200)
        self.tray_channel_controls = []
        self.tray_sources = {'auto:0': tr('Первый обнаруженный GPU'), 'auto:1': tr('Второй обнаруженный GPU'),
                             'peak': tr('Максимум по всем GPU'), 'average': tr('Среднее по всем GPU')}
        for index, channel in enumerate(channels_for(prefs)):
            ctk.CTkLabel(card, text=tr('Показатель {number}     Устройство / цифры / фон / цвет', number=index+1),
                         anchor='w', text_color='#91a2b4').pack(fill='x', padx=20, pady=(8, 0))
            row = self.row(card)
            sources = dict(self.tray_sources)
            if channel['source'] not in sources:
                sources[channel['source']] = tr('Сохранённый GPU ({id})', id=channel['source'][-8:])
            source = self._choice(row, sources, channel['source'], 230)
            source.resolver = lambda key: self.tray_sources.get(key, 'GPU …' + key[-8:])
            self.tray_channel_controls.append({
                'source': source,
                'text_metric': self._choice(row, METRICS, channel['text_metric'], 145),
                'fill_metric': self._choice(row, METRICS, channel['fill_metric'], 145),
                'color': self._choice(row, {**COLORS, channel['color']: COLORS.get(channel['color'], channel['color'])}, channel['color'], 112)})
        row = self.row(card)
        self.tray_preview_label = ctk.CTkLabel(row, text='', width=132)
        self.tray_preview_label.pack(side='left', padx=(0, 16), pady=12)
        self.tray_preview_caption = ctk.CTkLabel(row, text='', anchor='w', justify='left', text_color='#91a2b4')
        self.tray_preview_caption.pack(side='left')
        row = self.row(card)
        self.button(row, tr('Применить к трею'), self._save_tray_preferences, True)
        self.button(row, tr('Вернуть рекомендуемые'), self._reset_tray_preferences)
        ctk.CTkLabel(card, text=tr('Заполнение: 0–100%; для температуры — 0–100 °C. Нет измерения — прочерк.\n'
            'В режимах максимума/среднего используются метрики первого показателя.'), justify='left',
            anchor='w', text_color='#91a2b4').pack(fill='x', padx=20, pady=(0, 16))
        self._preview_tray_preferences()

    def _pending_tray_preferences(self):
        if not hasattr(self, 'tray_channel_controls') or not hasattr(self, 'tray_style_choice') or not hasattr(self, 'tray_theme_choice'):
            return self._tray_preferences()
        channels = [{key: widget.get() for key, widget in row.items()} for row in self.tray_channel_controls]
        return {'tray_style': self.tray_style_choice.get(), 'tray_theme': self.tray_theme_choice.get(),
                'tray_display_mode': channels[0]['text_metric'] if channels else 'vram', 'tray_channels': channels}

    def _preview_tray_preferences(self):
        if not hasattr(self, 'tray_preview_label') or not hasattr(self, 'tray_channel_controls') or not hasattr(self, 'tray_style_choice') or not hasattr(self, 'tray_theme_choice'):
            return
        from PIL import Image
        prefs = self._pending_tray_preferences()
        rows = [d.to_dict() for d in self.topology.devices] if self.topology else []
        count = 2 if prefs['tray_style'] == 'two_icons' and self._gpu_device_count() >= 2 else 1
        preview = Image.new('RGBA', (64*count, 64))
        for i in range(count):
            preview.alpha_composite(renderer.render(rows, settings=prefs, is_running=self.backend_online,
                channel_index=i if count == 2 else None), (i*64, 0))
        self.tray_preview_image = ctk.CTkImage(preview, size=(48*count, 48))
        self.tray_preview_label.configure(image=self.tray_preview_image)
        readings = readouts(rows, prefs)
        self.tray_preview_caption.configure(text='\n'.join(f'{i+1}. ' + describe_reading(r, rows)
            for i, r in enumerate(readings)))

    def _update_tray_sources(self):
        if not hasattr(self, 'tray_sources') or not hasattr(self, 'tray_channel_controls'):
            return
        if not self.topology:
            return
        for d in self.topology.devices:
            self.tray_sources[d.uuid] = f'{d.index}: {d.name}'
        for row in self.tray_channel_controls:
            source = row['source']
            selected = source.get()
            self.tray_sources.setdefault(selected, tr('Недоступный GPU …{id}', id=selected[-8:]))
            source.configure(values=list(self.tray_sources))
            source.set(selected)

    def _save_tray_preferences(self):
        try:
            prefs = self._pending_tray_preferences()
            # Persist UUID after an explicit save, so driver reordering cannot swap cards.
            for channel in prefs['tray_channels']:
                source = channel['source']
                if source.startswith('auto:') and self.topology:
                    index = int(source[5:])
                    if index < len(self.topology.devices):
                        channel['source'] = self.topology.devices[index].uuid
            config.update(prefs)
            for row, channel in zip(self.tray_channel_controls, prefs['tray_channels']):
                row['source'].set(channel['source'])
            self._refresh_tray(rebuild=True)
            self.status_label.configure(text=tr('Настройки трея сохранены'), text_color='#79edc4')
        except Exception as exc:
            self.status_label.configure(text=tr('Не удалось сохранить: {error}', error=str(exc)), text_color='#f8ad88')

    def _reset_tray_preferences(self):
        self.tray_style_choice.set('two_icons')
        self.tray_theme_choice.set('dark_tile')
        for i, row in enumerate(self.tray_channel_controls):
            row['source'].set(f'auto:{i}')
            row['text_metric'].set('temp')
            row['fill_metric'].set('load')
            row['color'].set(('#79edc4', '#48c6e5')[i])
        self._preview_tray_preferences()
