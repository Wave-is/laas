"""First-run onboarding wizard for Local Agent AI Station."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
import customtkinter as ctk

from ...config import config
from ...i18n import tr
from ..common import ACCENT, BG, EDGE, MUTED, PANEL, TEXT, WARNING, apply_window_icon


class FirstRunWizard:
    """Mixin for ControlCenter providing a 3-step first-run onboarding dialog."""

    def _open_first_run_wizard(self):
        existing = getattr(self, '_wizard_window', None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.focus()
                    return
            except Exception:
                pass

        win = ctk.CTkToplevel(self)
        self._wizard_window = win
        win.title(tr('Мастер первичной настройки LAAS'))
        win.geometry('720x500')
        win.configure(fg_color=BG)
        apply_window_icon(win)
        try:
            win.transient(self)
        except Exception:
            pass

        step_index = [0]
        role_var = tk.StringVar(value='thin' if config.get('thin_client_mode') else 'station')
        models_dir_var = tk.StringVar(value=str(config.get('models_dir') or ''))
        lan_var = tk.BooleanVar(value=bool(config.get('llama_swap_lan_access')))
        agent_ids = sorted(self.controller.adapters.keys()) if getattr(self, 'controller', None) else ['qwen-code']
        current_agent = config.get('primary_agent_runtime') or (agent_ids[0] if agent_ids else 'qwen-code')
        if current_agent not in agent_ids and agent_ids:
            current_agent = agent_ids[0]
        agent_var = tk.StringVar(value=current_agent)

        header = ctk.CTkFrame(win, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
        header.pack(fill='x', padx=20, pady=(16, 10))
        title_label = ctk.CTkLabel(header, text='', font=('Segoe UI', 18, 'bold'), text_color=TEXT, anchor='w')
        title_label.pack(fill='x', padx=16, pady=(12, 2))
        subtitle_label = ctk.CTkLabel(header, text='', font=('Segoe UI', 12), text_color=MUTED, anchor='w')
        subtitle_label.pack(fill='x', padx=16, pady=(0, 12))

        body = ctk.CTkFrame(win, fg_color=PANEL, corner_radius=12, border_color=EDGE, border_width=1)
        body.pack(fill='both', expand=True, padx=20, pady=4)

        footer = ctk.CTkFrame(win, fg_color='transparent')
        footer.pack(fill='x', padx=20, pady=(10, 16))
        back_btn = ctk.CTkButton(footer, text=tr('← Назад'), width=120, fg_color='#1b2735', hover_color='#243447')
        back_btn.pack(side='left')
        skip_btn = ctk.CTkButton(footer, text=tr('Пропустить'), width=130, fg_color='#1b2735', hover_color='#243447')
        skip_btn.pack(side='left', padx=(8, 0))
        next_btn = ctk.CTkButton(footer, text=tr('Далее →'), width=160, fg_color=ACCENT, text_color='#081318')
        next_btn.pack(side='right')

        def _gpu_summary():
            devices = list(getattr(getattr(self, 'topology', None), 'devices', None) or [])
            if not devices:
                return tr('GPU не обнаружены — можно работать в режиме лёгкого клиента (через кластер) или на CPU.')
            lines = []
            for d in devices:
                vram = f'{(d.vram_total_mib or 0) / 1024:.1f} GiB' if d.vram_total_mib else 'VRAM ?'
                mode = getattr(d, 'driver_mode', 'Unknown')
                lines.append(f'• {d.name} ({vram}, {mode})')
            return '\n'.join(lines)

        def _render():
            for child in body.winfo_children():
                child.destroy()
            idx = step_index[0]
            if idx == 0:
                title_label.configure(text=tr('Шаг 1 из 3 — Оборудование и роль ПК'))
                subtitle_label.configure(text=tr('Выберите, будет ли этот ПК запускать локальные модели или подключаться к серверу в сети.'))
                ctk.CTkLabel(body, text=tr('Обнаруженные видеокарты:'), font=('Segoe UI', 14, 'bold'),
                             text_color=TEXT, anchor='w').pack(fill='x', padx=16, pady=(14, 4))
                ctk.CTkLabel(body, text=_gpu_summary(), font=('Consolas', 12), text_color=ACCENT,
                             anchor='w', justify='left').pack(fill='x', padx=16, pady=(0, 14))
                ctk.CTkLabel(body, text=tr('Режим работы Station:'), font=('Segoe UI', 14, 'bold'),
                             text_color=TEXT, anchor='w').pack(fill='x', padx=16, pady=(4, 6))
                ctk.CTkRadioButton(body, text=tr('Основная станция — локальный сервер моделей (llama.cpp / seppia) + агенты'),
                                   variable=role_var, value='station', text_color=TEXT).pack(fill='x', padx=20, pady=4)
                ctk.CTkRadioButton(body, text=tr('Лёгкий клиент — экономия ресурсов UI и подключение к узлам кластера'),
                                   variable=role_var, value='thin', text_color=TEXT).pack(fill='x', padx=20, pady=4)
            elif idx == 1:
                title_label.configure(text=tr('Шаг 2 из 3 — Папка моделей и сеть'))
                subtitle_label.configure(text=tr('Укажите папку с файлами .gguf или настройте сетевой доступ к API.'))
                ctk.CTkLabel(body, text=tr('Папка локальных моделей (.gguf):'), font=('Segoe UI', 14, 'bold'),
                             text_color=TEXT, anchor='w').pack(fill='x', padx=16, pady=(16, 6))
                row = ctk.CTkFrame(body, fg_color='transparent')
                row.pack(fill='x', padx=16, pady=(0, 12))
                entry = ctk.CTkEntry(row, textvariable=models_dir_var, width=460)
                entry.pack(side='left', fill='x', expand=True, padx=(0, 8))

                def _browse():
                    picked = filedialog.askdirectory(parent=win, title=tr('Папка моделей'))
                    if picked:
                        models_dir_var.set(str(Path(picked)))

                ctk.CTkButton(row, text=tr('Выбрать…'), width=110, command=_browse).pack(side='left')
                ctk.CTkSwitch(body, text=tr('Разрешить доступ к API моделей из локальной сети (LAN 0.0.0.0)'),
                              variable=lan_var).pack(fill='x', padx=16, pady=(8, 8))
                if role_var.get() == 'thin':
                    ctk.CTkLabel(body, text=tr('Для лёгкого клиента папку моделей можно оставить пустой и добавить сервер на вкладке «LLM-кластер».'),
                                 text_color=WARNING, anchor='w', justify='left', wraplength=640).pack(fill='x', padx=16, pady=(4, 0))
            else:
                title_label.configure(text=tr('Шаг 3 из 3 — Основной агент и завершение'))
                subtitle_label.configure(text=tr('Выберите coding-агента по умолчанию для запуска из панели и трея.'))
                ctk.CTkLabel(body, text=tr('Основной агент:'), font=('Segoe UI', 14, 'bold'),
                             text_color=TEXT, anchor='w').pack(fill='x', padx=16, pady=(16, 6))
                ctk.CTkOptionMenu(body, variable=agent_var, values=agent_ids or ['qwen-code'], width=280).pack(anchor='w', padx=16, pady=(0, 12))
                ctk.CTkLabel(body, text=tr('После нажатия «Готово» настройки сохранятся. Запустить мастер повторно можно в «Настройки».'),
                             text_color=MUTED, anchor='w', justify='left', wraplength=640).pack(fill='x', padx=16, pady=(8, 0))

            back_btn.configure(state='normal' if idx > 0 else 'disabled')
            next_btn.configure(text=tr('Готово ✓') if idx == 2 else tr('Далее →'))

        def _finish():
            folder = models_dir_var.get().strip()
            config.update({
                'models_dir': folder,
                'thin_client_mode': role_var.get() == 'thin',
                'llama_swap_lan_access': bool(lan_var.get()),
                'primary_agent_runtime': agent_var.get(),
                'first_run_completed': True,
            })
            try:
                win.destroy()
            except Exception:
                pass
            path_entries = getattr(self, 'path_entries', None) or {}
            models_entry = path_entries.get('models_dir')
            if models_entry is not None:
                try:
                    models_entry.delete(0, 'end')
                    models_entry.insert(0, folder)
                except Exception:
                    pass

        def _skip():
            config.set('first_run_completed', True)
            try:
                win.destroy()
            except Exception:
                pass

        def _next():
            if step_index[0] < 2:
                step_index[0] += 1
                _render()
            else:
                _finish()

        def _back():
            if step_index[0] > 0:
                step_index[0] -= 1
                _render()

        back_btn.configure(command=_back)
        skip_btn.configure(command=_skip)
        next_btn.configure(command=_next)
        _render()
