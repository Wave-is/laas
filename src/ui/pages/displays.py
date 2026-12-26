"""Displays page: visual monitor layout map, per-GPU monitor details, and layout profiles."""
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

from ...display_profiles import (
    display_profile_manager,
    capture_current_layout,
    format_monitor_short,
    monitor_identity_key,
)
from ...i18n import tr
from ...paths import APP_NAME
from ..common import BG, PANEL, EDGE, TEXT, MUTED, ACCENT, WARNING

GPU_PALETTE = ['#56d6b1', '#7aa7ff', '#f8ad88', '#d58cf0', '#f2d06b']


class DisplaysPage:
    """Mixin for ControlCenter providing the 'Мониторы' page."""

    def _build_displays(self):
        page = self.page('displays')
        header = self.card(
            page,
            tr('Схема мониторов и профили'),
            tr('Сохраните текущее расположение, ориентацию (поворот) и основной монитор. '
               'При переподключении кабелей между Intel и NVIDIA схему можно вернуть в 1 клик здесь или из трея.'),
        )
        ctrl = self.row(header)
        self.display_profile_name = ctk.CTkEntry(
            ctrl,
            width=300,
            placeholder_text=tr('Название профиля (например: Все 3 монитора)'),
        )
        self.display_profile_name.pack(side='left', padx=(0, 10), pady=6)
        self.button(ctrl, tr('Сохранить текущую схему'), self._save_display_profile, True, width=220)
        self.button(ctrl, tr('Обновить'), self._refresh_displays_page, width=110)

        primary_card = self.card(
            page,
            tr('Основной монитор и отключение вторичных'),
            tr('Выберите основной монитор Windows. Команда «Отключить вторичные мониторы» убирает расширение рабочего стола и полностью гасит остальные мониторы; текущая схема автоматически сохраняется для возврата.'),
        )
        prow = self.row(primary_card)
        self._monitor_label_to_key = {}
        self.primary_monitor_combo = ctk.CTkOptionMenu(
            prow,
            values=['—'],
            width=310,
            height=34,
            fg_color='#111b25',
            button_color=EDGE,
            dropdown_fg_color=PANEL,
        )
        self.primary_monitor_combo.pack(side='left', padx=(0, 10), pady=(0, 10))
        ctk.CTkButton(
            prow, text=tr('Сделать основным'), width=160, height=34, fg_color=EDGE,
            command=self._set_selected_primary_monitor,
        ).pack(side='left', padx=(0, 8), pady=(0, 10))
        ctk.CTkButton(
            prow, text=tr('Отключить вторичные мониторы'), width=230, height=34,
            fg_color='#3a2428', hover_color='#553036',
            command=self._disable_secondary_monitors,
        ).pack(side='left', padx=(0, 8), pady=(0, 10))
        ctk.CTkButton(
            prow, text=tr('Включить все мониторы'), width=190, height=34,
            fg_color=ACCENT, text_color=BG,
            command=self._restore_all_monitors,
        ).pack(side='left', pady=(0, 10))

        self.display_canvas_card = ctk.CTkFrame(page, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
        self.display_canvas_card.pack(fill='x', pady=(0, 10))
        ctk.CTkLabel(
            self.display_canvas_card,
            text=tr('Текущее расположение мониторов'),
            font=('Segoe UI', 14, 'bold'),
            anchor='w',
        ).pack(fill='x', padx=18, pady=(10, 4))
        self.display_canvas = tk.Canvas(
            self.display_canvas_card,
            height=210,
            bg='#0f151d',
            highlightthickness=1,
            highlightbackground=EDGE,
        )
        self.display_canvas.pack(fill='x', padx=18, pady=(0, 8))
        self.display_canvas.bind('<Configure>', lambda _e: self._draw_display_canvas(getattr(self, '_current_monitors', [])))
        self.display_list_label = ctk.CTkLabel(
            self.display_canvas_card,
            text='',
            text_color=MUTED,
            anchor='w',
            justify='left',
            wraplength=820,
            font=('Segoe UI', 12),
        )
        self.display_list_label.pack(fill='x', padx=18, pady=(0, 12))

        self.display_profiles_container = ctk.CTkFrame(page, fg_color='transparent')
        self.display_profiles_container.pack(fill='x', pady=(0, 10))

        self._current_monitors = []
        self._refresh_displays_page()

    def _adapter_name_map(self):
        names = {}
        top = getattr(self, 'topology', None)
        for d in (getattr(top, 'devices', None) or []):
            if getattr(d, 'dxgi_luid', None):
                names[d.dxgi_luid] = d.name
        return names

    def _refresh_displays_page(self):
        if not hasattr(self, 'display_canvas') or not self.display_canvas.winfo_exists():
            return
        try:
            monitors = capture_current_layout(self._adapter_name_map())
        except Exception as exc:
            monitors = []
            self.display_list_label.configure(text=tr('Не удалось прочитать схему мониторов: {error}', error=exc), text_color=WARNING)
        self._current_monitors = monitors
        self._draw_display_canvas(monitors)
        self._refresh_primary_combo(monitors)
        if monitors:
            lines = []
            for m in monitors:
                star = '★ ' if m.get('primary') else '• '
                gpu = f" · {m['gpu_name']}" if m.get('gpu_name') else ''
                hz = f" · {m['refresh_hz']:g} Hz" if m.get('refresh_hz') else ''
                lines.append(
                    f"{star}{format_monitor_short(m)}{hz}{gpu}  [pos {m['pos_x']}, {m['pos_y']}]"
                )
            self.display_list_label.configure(text='\n'.join(lines), text_color=TEXT)
        elif not self.display_list_label.cget('text'):
            self.display_list_label.configure(text=tr('Активные мониторы не обнаружены.'), text_color=MUTED)
        self._render_display_profiles()

    def _refresh_primary_combo(self, monitors):
        combo = getattr(self, 'primary_monitor_combo', None)
        if combo is None or not combo.winfo_exists():
            return
        mapping = {}
        labels = []
        primary_label = None
        for m in monitors:
            star = '★ ' if m.get('primary') else ''
            gdi = f" ({m['gdi_name']})" if m.get('gdi_name') else ''
            label = f"{star}{format_monitor_short(m)}{gdi}"
            # Guarantee unique labels for identical panels.
            base_label = label
            idx = 2
            while label in mapping:
                label = f'{base_label} #{idx}'
                idx += 1
            mapping[label] = monitor_identity_key(m)
            labels.append(label)
            if m.get('primary') and primary_label is None:
                primary_label = label
        self._monitor_label_to_key = mapping
        if labels:
            combo.configure(values=labels, state='normal')
            combo.set(primary_label or labels[0])
        else:
            combo.configure(values=['—'], state='disabled')
            combo.set('—')

    def _selected_primary_key(self):
        combo = getattr(self, 'primary_monitor_combo', None)
        if combo is None or not combo.winfo_exists():
            return None
        return getattr(self, '_monitor_label_to_key', {}).get(combo.get())

    def _set_selected_primary_monitor(self):
        key = self._selected_primary_key()
        if not key:
            messagebox.showwarning(APP_NAME, tr('Выберите активный монитор.'), parent=self)
            return
        res = display_profile_manager.set_primary_monitor(key)
        self.status_label.configure(text=res.get('Message', ''), text_color=ACCENT if res.get('Success') else WARNING)
        if res.get('Success'):
            self.after(700, self._refresh_displays_page)

    def _disable_secondary_monitors(self):
        key = self._selected_primary_key()
        res = display_profile_manager.disable_secondary_monitors(primary_key=key)
        self.status_label.configure(text=res.get('Message', ''), text_color=ACCENT if res.get('Success') else WARNING)
        if res.get('Success'):
            self.after(700, self._refresh_displays_page)

    def _restore_all_monitors(self):
        res = display_profile_manager.restore_all_monitors()
        self.status_label.configure(text=res.get('Message', ''), text_color=ACCENT if res.get('Success') else WARNING)
        if res.get('Success'):
            self.after(700, self._refresh_displays_page)

    def _draw_display_canvas(self, monitors):
        canvas = getattr(self, 'display_canvas', None)
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.delete('all')
        w = max(320, int(canvas.winfo_width() or 800))
        h = max(180, int(canvas.winfo_height() or 210))
        if not monitors:
            canvas.create_text(w // 2, h // 2, text=tr('Нет данных о мониторах'), fill=MUTED, font=('Segoe UI', 12))
            return

        min_x = min(m['pos_x'] for m in monitors)
        min_y = min(m['pos_y'] for m in monitors)
        max_x = max(m['pos_x'] + max(1, m['logical_width']) for m in monitors)
        max_y = max(m['pos_y'] + max(1, m['logical_height']) for m in monitors)
        span_x = max(1, max_x - min_x)
        span_y = max(1, max_y - min_y)
        pad = 22
        scale = min((w - 2 * pad) / span_x, (h - 2 * pad) / span_y)
        offset_x = (w - span_x * scale) / 2
        offset_y = (h - span_y * scale) / 2

        luids = sorted({m.get('adapter_luid', '') for m in monitors})
        color_by_luid = {luid: GPU_PALETTE[idx % len(GPU_PALETTE)] for idx, luid in enumerate(luids)}

        for m in monitors:
            x1 = offset_x + (m['pos_x'] - min_x) * scale
            y1 = offset_y + (m['pos_y'] - min_y) * scale
            x2 = x1 + max(1, m['logical_width']) * scale
            y2 = y1 + max(1, m['logical_height']) * scale
            accent = color_by_luid.get(m.get('adapter_luid', ''), ACCENT)
            canvas.create_rectangle(x1 + 2, y1 + 2, x2 - 2, y2 - 2, fill='#192432', outline=accent, width=2)
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            star = '★ ' if m.get('primary') else ''
            rot = f" ↻{m['rotation']}°" if m.get('rotation') in (90, 180, 270) else ''
            canvas.create_text(cx, cy - 10, text=f"{star}{m.get('friendly_name', 'Display')}", fill=TEXT, font=('Segoe UI', 10, 'bold'))
            canvas.create_text(cx, cy + 8, text=f"{m['logical_width']}×{m['logical_height']}{rot}", fill=accent, font=('Segoe UI', 9))

    def _render_display_profiles(self):
        container = getattr(self, 'display_profiles_container', None)
        if container is None or not container.winfo_exists():
            return
        for child in container.winfo_children():
            child.destroy()
        profiles = display_profile_manager.list_profiles()
        if not profiles:
            ctk.CTkLabel(
                container,
                text=tr('Сохранённых профилей мониторов пока нет. Настройте мониторы в Windows и нажмите «Сохранить текущую схему».'),
                text_color=MUTED,
                anchor='w',
                wraplength=820,
            ).pack(fill='x', padx=4, pady=6)
            return
        for p in profiles:
            monitors = p.get('monitors') or []
            desc = ' · '.join(format_monitor_short(m) for m in monitors)
            card = self.card(container, p.get('name', p.get('id', '')), desc)
            row = self.row(card)
            pid = p['id']
            ctk.CTkButton(
                row, text=tr('Применить'), width=130, height=32, fg_color=ACCENT, text_color=BG,
                command=lambda target=pid: self._apply_display_profile(target),
            ).pack(side='left', padx=(0, 8), pady=(0, 10))
            ctk.CTkButton(
                row, text=tr('Обновить из текущей'), width=190, height=32, fg_color=EDGE,
                command=lambda target=pid, pname=p.get('name', pid): self._update_display_profile(target, pname),
            ).pack(side='left', padx=(0, 8), pady=(0, 10))
            ctk.CTkButton(
                row, text=tr('Удалить'), width=110, height=32, fg_color='#3a2428', hover_color='#553036',
                command=lambda target=pid: self._delete_display_profile(target),
            ).pack(side='left', pady=(0, 10))

    def _save_display_profile(self):
        name = self.display_profile_name.get().strip()
        if not name:
            messagebox.showwarning(APP_NAME, tr('Введите название профиля мониторов.'), parent=self)
            return
        try:
            saved = display_profile_manager.save_profile(name, self._current_monitors or None)
            self.display_profile_name.delete(0, 'end')
            self.status_label.configure(text=tr('Профиль мониторов «{name}» сохранён.', name=saved['name']), text_color=ACCENT)
            self._render_display_profiles()
            self._refresh_tray(rebuild=True)
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _update_display_profile(self, profile_id, name):
        try:
            monitors = capture_current_layout(self._adapter_name_map())
            display_profile_manager.save_profile(name, monitors, profile_id=profile_id)
            self.status_label.configure(text=tr('Профиль мониторов «{name}» обновлён.', name=name), text_color=ACCENT)
            self._refresh_displays_page()
            self._refresh_tray(rebuild=True)
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _delete_display_profile(self, profile_id):
        if display_profile_manager.delete_profile(profile_id):
            self._render_display_profiles()
            self._refresh_tray(rebuild=True)

    def _apply_display_profile(self, profile_id):
        res = display_profile_manager.apply_profile(profile_id)
        color = ACCENT if res.get('Success') else WARNING
        self.status_label.configure(text=res.get('Message', ''), text_color=color)
        if res.get('Success'):
            self.after(700, self._refresh_displays_page)
