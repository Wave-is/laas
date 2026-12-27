"""GPU confirmation shared by the hardware page and both tray menus."""
import logging
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from .common import apply_window_icon
from ..config import config
from ..gpu_modes import gpu_mode_manager
from ..i18n import tr
from ..paths import APP_NAME, resource_path


TCC_WARNING = tr('Отключите все мониторы от карт, переводимых в TCC. Подключите их '
    'к другой видеокарте или встроенной графике, остающейся в WDDM. '
    'В режиме TCC видеовыходы этих карт не работают. Не подключайте к ним мониторы, '
    'пока не вернёте WDDM.')


def change_lines(preview):
    details = {c['gpu_stable_id']: c for c in preview.get('Changes', [])}
    lines = []
    for entry in preview['Plan']:
        d = details.get(entry['gpu_stable_id'], {})
        name = f"GPU {d['index']} · {d['name']}" if d else entry['gpu_stable_id']
        current = d.get('current_mode', 'UNKNOWN')
        current = tr('режим неизвестен') if current == 'UNKNOWN' else current
        line = f"{name}\n{current} → {entry['target_mode']}"
        pending = d.get('pending_mode', 'UNKNOWN')
        if pending not in ('UNKNOWN', d.get('current_mode')):
            line += tr(' · отложенный режим: {mode}', mode=pending)
        lines.append(line)
    return lines


class GpuConfirmDialog(ctk.CTkToplevel):
    def __init__(self, parent, preview, on_confirm):
        super().__init__(parent)
        self.on_confirm = on_confirm
        self.title(tr('Переключение режимов GPU'))
        self.geometry('680x600')
        self.minsize(640, 550)
        self.configure(fg_color='#10161e')
        self.transient(parent)
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.bind('<Escape>', lambda event: self.destroy())
        apply_window_icon(self)
        self.after(50, self._set_icon)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(self, text=tr('Переключить режимы GPU?'), font=('Segoe UI', 23, 'bold'),
            anchor='w').grid(row=0, column=0, sticky='ew', padx=24, pady=(20, 4))
        ctk.CTkLabel(self, text=preview.get('ProfileName', preview['Profile']),
            font=('Segoe UI', 14), text_color='#91a2b4', anchor='w').grid(
                row=1, column=0, sticky='ew', padx=24, pady=(0, 12))
        body = ctk.CTkScrollableFrame(self, fg_color='#18222e', corner_radius=10)
        body.grid(row=2, column=0, sticky='nsew', padx=24)
        for line in change_lines(preview):
            ctk.CTkLabel(body, text=line, font=('Segoe UI', 15), justify='left',
                anchor='w', wraplength=570).pack(fill='x', padx=14, pady=10)
        display_gpus = preview.get('DisplayGpus') or []
        if display_gpus:
            disp_lines = []
            for dg in display_gpus:
                names = list(dg.get('display_names') or [])
                count = int(dg.get('display_count') or (len(names) if names else 1))
                info = ', '.join(names) if names else (tr('{count} монитора', count=count) if count > 1 else tr('подключён'))
                disp_lines.append(f"• GPU {dg['index']} · {dg['name']} ({dg['driver_mode']}): {info}")
            ctk.CTkLabel(body, text=tr('Мониторы сейчас подключены к:'), font=('Segoe UI', 14, 'bold'),
                text_color='#56d6b1', anchor='w').pack(fill='x', padx=14, pady=(10, 2))
            ctk.CTkLabel(body, text='\n'.join(disp_lines), font=('Segoe UI', 13), justify='left',
                text_color='#e6eef6', anchor='w', wraplength=570).pack(fill='x', padx=14, pady=(0, 8))
        if any(p['target_mode'] == 'TCC' for p in preview['Plan']):
            ctk.CTkLabel(body, text=tr('Важно: мониторы и TCC'), font=('Segoe UI', 16, 'bold'),
                text_color='#f8bd80', anchor='w').pack(fill='x', padx=14, pady=(14, 4))
            ctk.CTkLabel(body, text=TCC_WARNING, font=('Segoe UI', 14), justify='left',
                text_color='#f8bd80', anchor='w', wraplength=570).pack(fill='x', padx=14, pady=(0, 10))
        notes = [tr('Перед переключением завершите задачи агентов. Station выгрузит модель и остановит сервер моделей llama-swap, если запускала его сама. '
                 'Если драйвер потребует перезагрузку, приложение сообщит об этом.')]
        notes.extend(preview.get('Warnings', []))
        ctk.CTkLabel(body, text='\n\n'.join(notes), font=('Segoe UI', 13), justify='left',
            text_color='#91a2b4', anchor='w', wraplength=570).pack(fill='x', padx=14, pady=10)
        self.dont_show = tk.BooleanVar(self, value=False)
        ctk.CTkCheckBox(self, text=tr('Больше не показывать'), variable=self.dont_show,
            font=('Segoe UI', 14)).grid(row=3, column=0, sticky='w', padx=24, pady=(18, 6))
        ctk.CTkLabel(self, text=tr('Вернуть это окно: Настройки → Управление режимами GPU → «Снова спрашивать перед переключением»'),
            text_color='#91a2b4', font=('Segoe UI', 12), anchor='w').grid(
                row=4, column=0, sticky='ew', padx=24, pady=(0, 12))
        row = ctk.CTkFrame(self, fg_color='transparent')
        row.grid(row=5, column=0, sticky='ew', padx=24, pady=(0, 24))
        ctk.CTkButton(row, text=tr('Отмена'), fg_color='#28394a', height=38, width=100,
            command=self.destroy).pack(side='left')
        ctk.CTkButton(row, text=tr('Перезагрузить сейчас'), fg_color='#f59e0b', text_color='#10161e',
            hover_color='#fbbf24', height=38, width=175,
            command=lambda: self._confirm('reboot_now')).pack(side='right', padx=(8, 0))
        ctk.CTkButton(row, text=tr('При перезагрузке'), fg_color='#56d6b1', text_color='#10161e',
            hover_color='#71e2c2', height=38, width=155,
            command=lambda: self._confirm('on_reboot')).pack(side='right', padx=(8, 0))
        ctk.CTkButton(row, text=tr('Сейчас (без ребута)'), fg_color='#28394a', height=38, width=155,
            command=lambda: self._confirm('live')).pack(side='right')
        self.grab_set()
        self.focus_set()

    def _set_icon(self):
        apply_window_icon(self)

    def _confirm(self, mode='live'):
        try:
            self.on_confirm(self.dont_show.get(), mode)
        except TypeError:
            self.on_confirm(self.dont_show.get())
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self.destroy()


class GpuControls:
    def _preview_gpu(self, id=None):
        if getattr(self, 'gpu_dialog', None) and self.gpu_dialog.winfo_exists():
            self.gpu_dialog.lift()
            return
        id = id or self.gpu_combo.get()
        def preview():
            try:
                return gpu_mode_manager.preview_gpu_plan(id)
            except Exception as exc:
                return {'Success': False, 'Message': str(exc)}
        self.worker(preview, self._gpu_plan_ready, label=tr('Проверка режимов GPU'))

    def _gpu_plan_ready(self, preview):
        if 'Plan' not in preview:
            self._gpu_completed(preview)
            return
        if not preview['Plan'] or config.get('suppress_gpu_switch_warning'):
            self._apply_gpu_plan(preview, mode='live')
            return
        self.deiconify()
        self.lift()
        self.gpu_dialog = GpuConfirmDialog(self, preview,
            lambda suppress, mode='live': self._apply_gpu_plan(preview, suppress, mode))

    def _apply_gpu_plan(self, preview, suppress=False, mode='live'):
        if self.busy:
            raise RuntimeError(tr('Дождитесь завершения: {action}.', action=self.busy_label))
        if suppress:
            config.set('suppress_gpu_switch_warning', True)
        if mode in ('on_reboot', 'reboot_now'):
            do_reboot = (mode == 'reboot_now')
            self.worker(
                lambda: gpu_mode_manager.apply_gpu_profile_only(
                    preview['Profile'], expected_plan=preview['Plan'],
                    on_reboot=True, reboot=do_reboot,
                ),
                self._gpu_completed,
                label=tr('Планирование переключения GPU'),
            )
            return
        self.worker(lambda: gpu_mode_manager.apply_gpu_profile_only(
            preview['Profile'], expected_plan=preview['Plan']), self._gpu_completed, label=tr('Переключение режимов GPU'))

    def _gpu_completed(self, result):
        from .control_center import result_message
        if result.get('CanScheduleReboot') and result.get('Plan') and self.state() != 'withdrawn':
            busy_msg = result_message(result)
            if messagebox.askyesno(
                APP_NAME,
                busy_msg + '\n\n' + tr('Отложить безопасное переключение до следующей перезагрузки Windows?'),
                parent=self,
            ):
                plan = result['Plan']
                self.worker(
                    lambda: gpu_mode_manager.schedule_gpu_plan(plan, reboot=False),
                    self._gpu_completed,
                    label=tr('Планирование переключения GPU'),
                )
                return
        message = result_message(result)
        warnings = result.get('Warnings', [])
        if warnings:
            message += '. ' + '; '.join(warnings)
        if hasattr(self, 'status_label') and getattr(self.status_label, 'winfo_exists', lambda: False)():
            self.status_label.configure(text=message[:400],
                text_color='#56d6b1' if result.get('Success') and not warnings else '#f8bd80')
        if hasattr(self, 'gpu_combo') and getattr(self.gpu_combo, 'winfo_exists', lambda: False)():
            self.gpu_combo.set(config.get('active_gpu_profile'))
        self._refresh_tray(rebuild=True)
        # Immediately push an authoritative post-switch snapshot so UI shows true TCC/WDDM state.
        if hasattr(self, 'call_in_ui') and hasattr(self, '_update_dashboard'):
            import threading
            def _refresh_now():
                try:
                    from ..hardware_topology import topology_engine
                    top = topology_engine.discover_live(force=True, authoritative=True)
                    def _apply():
                        self.topology = top
                        if hasattr(self, '_update_hardware'):
                            self._update_hardware(top)
                        if hasattr(self, 'dashboard_gpu_ids'):
                            self._update_dashboard(top, bool(getattr(self, 'backend_online', False)), list(getattr(self, 'ready_model_ids', [])))
                        self._refresh_tray(rebuild=True)
                    self.call_in_ui(_apply)
                except Exception:
                    logging.getLogger(__name__).debug('Post-switch authoritative refresh failed', exc_info=True)
            threading.Thread(target=_refresh_now, name='laas-gpu-post-refresh', daemon=True).start()
        # A no-op from the hidden tray needs feedback without opening the dashboard.
        if self.state() == 'withdrawn':
            if hasattr(self, '_tray_notify_async') and self._tray_notify_async(message, 'LAAS'):
                return
            if self.tray and self.tray.HAS_NOTIFICATION:
                try:
                    self.tray.notify(message, 'LAAS')  # Short name: notification titles are narrow.
                    return
                except Exception:
                    logging.getLogger(__name__).exception('GPU tray notification failed')
            self.deiconify()
            self.lift()

    def _reset_gpu_confirmation(self):
        try:
            config.set('suppress_gpu_switch_warning', False)
            self.status_label.configure(text=tr('Подтверждение переключения GPU снова включено'), text_color='#56d6b1')
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
