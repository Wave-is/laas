"""Обслуживание page: OTA engine manager, Station updates, backup/restore."""
import logging
import webbrowser
from pathlib import Path

import customtkinter as ctk

from ...i18n import tr
from ...paths import VERSION
from ... import app_updates, backup, engine_updates, model_server
from ...config import config
from ..common import BG, PANEL, EDGE, TEXT, MUTED, ACCENT, WARNING

log = logging.getLogger(__name__)


def _engine_role_label(component):
    return {
        engine_updates.LLAMA: tr('Универсальный GGUF, vision, multi-GPU'),
        engine_updates.SWAP: tr('Прокси и автопереключение моделей для llama.cpp'),
        engine_updates.SEPPIA: tr('Длинный контекст (seal2), --vram-budget, DFlash2'),
        engine_updates.STRATA: tr('MoE с экспертным кэшем и подгрузкой из RAM'),
    }.get(component, '')


class MaintenancePage:
    def _build_maintenance(self):
        page = self.page('maintenance')

        # ── Engine OTA manager ──
        card = self.card(page, tr('Движки (OTA-обновление и установка)'),
            tr('Устанавливайте недостающие движки и обновляйте установленные в один клик. Работающий сервер моделей не перезапускается автоматически.'))
        self.engine_status = ctk.CTkLabel(card, text=tr('Проверка установленных версий…'),
            anchor='w', justify='left', text_color=MUTED, wraplength=900)
        self.engine_status.pack(fill='x', padx=20, pady=(0, 6))

        self.engine_progress = ctk.CTkProgressBar(card, height=8, progress_color=ACCENT)
        self.engine_progress.set(0)
        self.engine_progress_label = ctk.CTkLabel(card, text='', anchor='w', text_color=MUTED, font=('Segoe UI', 11))

        self.engine_rows = {}
        table = ctk.CTkFrame(card, fg_color='transparent')
        table.pack(fill='x', padx=20, pady=(2, 8))
        for component in engine_updates.ALL_COMPONENTS:
            r = ctk.CTkFrame(table, fg_color='#111b25', corner_radius=8, border_color=EDGE, border_width=1)
            r.pack(fill='x', pady=3)
            info_box = ctk.CTkFrame(r, fg_color='transparent')
            info_box.pack(side='left', fill='x', expand=True, padx=12, pady=8)
            title_row = ctk.CTkFrame(info_box, fg_color='transparent')
            title_row.pack(fill='x')
            disp_name = 'Strata' if component == engine_updates.STRATA else component
            ctk.CTkLabel(title_row, text=disp_name, font=('Segoe UI', 13, 'bold'), anchor='w').pack(side='left')
            ctk.CTkLabel(title_row, text=' · ' + _engine_role_label(component), font=('Segoe UI', 11),
                         text_color=MUTED, anchor='w').pack(side='left')
            ver_label = ctk.CTkLabel(info_box, text=tr('Версия: проверка…'), font=('Consolas', 11),
                                     text_color=MUTED, anchor='w')
            ver_label.pack(fill='x', pady=(2, 0))
            btn = ctk.CTkButton(r, text=tr('Проверить'), width=155, height=32, corner_radius=6,
                                fg_color=EDGE, text_color=TEXT, hover_color='#364a60',
                                text_color_disabled='#5d6d7e',
                                command=lambda c=component: self._engine_row_action(c))
            btn.pack(side='right', padx=12, pady=8)
            self.engine_rows[component] = {'ver_label': ver_label, 'button': btn}

        row = self.row(card)
        self.engine_btn_check = self.button(row, tr('Проверить обновления'), self._check_engine_updates, primary=True, width=200)
        self.engine_btn_update_all = self.button(row, tr('Обновить все'), self._install_all_engine_updates, width=160)
        self.button(row, tr('Откатить версию'), self._rollback_engine, width=160)

        sw_eng = self.row(card)
        self.engine_auto_check_var = ctk.BooleanVar(value=config.get('engine_update_check', True))
        ctk.CTkSwitch(sw_eng, text=tr('Автоматически проверять обновления движков (OTA)'),
            variable=self.engine_auto_check_var, command=self._on_toggle_engine_auto_check).pack(side='left', padx=(0, 20), pady=(4, 6))
        self.engine_auto_install_var = ctk.BooleanVar(value=config.get('engine_update_auto_install', True))
        ctk.CTkSwitch(sw_eng, text=tr('Автоматически обновлять движки в фоне'),
            variable=self.engine_auto_install_var, command=self._on_toggle_engine_auto_install).pack(side='left', padx=(0, 20), pady=(4, 6))

        row = self.row(card)
        self.button(row, tr('Страница llama.cpp ↗'), lambda: webbrowser.open(engine_updates.RELEASES_PAGE[engine_updates.LLAMA]), width=165)
        self.button(row, tr('Страница llama-swap ↗'), lambda: webbrowser.open(engine_updates.RELEASES_PAGE[engine_updates.SWAP]), width=170)
        self.button(row, tr('Страница seppia ↗'), lambda: webbrowser.open(engine_updates.RELEASES_PAGE[engine_updates.SEPPIA]), width=155)
        self.button(row, tr('Страница Strata ↗'), lambda: webbrowser.open(engine_updates.RELEASES_PAGE[engine_updates.STRATA]), width=155)

        engine_updates.engine_update_manager.subscribe(self._on_maintenance_engine_event)
        snap = engine_updates.engine_update_manager.get_status_dict()
        self._sync_engine_update_ui(snap['state'], snap)
        if snap['current'] is None:
            engine_updates.engine_update_manager.refresh_installed(background=True)

        # ── Station updates ──
        card = self.card(page, tr('Обновления Station'),
            tr('Проверка новых версий Local Agent AI Station на GitHub. Текущая версия: {version}.', version=VERSION))
        self.station_update_status = ctk.CTkLabel(card, text='', anchor='w', justify='left', text_color=MUTED, wraplength=900)
        self.station_update_status.pack(fill='x', padx=20, pady=(0, 6))

        self.station_update_progress = ctk.CTkProgressBar(card, height=8, progress_color=ACCENT)
        self.station_update_progress.set(0)

        self.station_buttons_row = self.row(card)
        self.station_btn_check = self.button(self.station_buttons_row, tr('Проверить обновления Station'),
            self._check_station_updates, primary=True, width=220)
        self.station_btn_download = self.button(self.station_buttons_row, tr('Скачать обновление'),
            self._download_station_update, width=170)
        self.station_btn_apply = self.button(self.station_buttons_row, tr('Перезапустить и обновить'),
            self._apply_station_update, primary=True, width=200)
        self.station_btn_cancel = self.button(self.station_buttons_row, tr('Отмена загрузки'),
            self._cancel_station_download, width=150)
        self.station_btn_releases = self.button(self.station_buttons_row, tr('Официальные релизы ↗'),
            self._open_station_releases, width=170)

        sw_row = self.row(card)
        self.station_auto_check_var = ctk.BooleanVar(value=config.get('app_update_check', True))
        ctk.CTkSwitch(sw_row, text=tr('Автоматически проверять обновления'), variable=self.station_auto_check_var,
            command=self._on_toggle_auto_check).pack(side='left', padx=(0, 20), pady=(4, 8))
        self.station_auto_download_var = ctk.BooleanVar(value=config.get('app_update_auto_download', False))
        ctk.CTkSwitch(sw_row, text=tr('Автоматически скачивать обновления'), variable=self.station_auto_download_var,
            command=self._on_toggle_auto_download).pack(side='left', padx=(0, 20), pady=(4, 8))

        self._station_release_url = None
        app_updates.update_manager.subscribe(self._on_station_update_event)
        self._sync_station_update_ui(app_updates.update_manager.state, app_updates.update_manager.get_status_dict())

        # ── Backups ──
        card = self.card(page, tr('Резервные копии и перенос'),
            tr('Экспортируйте настройки Station и профили моделей в ZIP-файл. Импорт восстанавливает конфигурацию из ранее созданного архива, сохраняя локальные пути и секреты.'))
        self.backup_status = ctk.CTkLabel(card, text='', anchor='w', justify='left', text_color=MUTED, wraplength=900)
        self.backup_status.pack(fill='x', padx=20, pady=(0, 8))
        row = self.row(card)
        self.button(row, tr('Экспортировать настройки'), self._export_backup, primary=True, width=200)
        self.button(row, tr('Импортировать из архива'), self._import_backup, width=200)
        self._refresh_backup_list()

    # ── Engine OTA ──
    def _on_maintenance_engine_event(self, state, data):
        try:
            stop_evt = getattr(self, 'stop_event', None)
            if stop_evt is not None and stop_evt.is_set():
                return
            if hasattr(self, 'call_in_ui'):
                self.call_in_ui(lambda s=state, d=data: self._sync_engine_update_ui(s, d))
        except Exception:
            pass

    def _sync_engine_update_ui(self, state, data):
        if not hasattr(self, 'engine_status') or not self.engine_status.winfo_exists():
            return
        current = data.get('current') or {}
        updates = data.get('updates') or {}
        available = data.get('available_updates') or {}
        busy = state in (engine_updates.EngineUpdateState.CHECKING, engine_updates.EngineUpdateState.INSTALLING)

        if state == engine_updates.EngineUpdateState.CHECKING:
            self.engine_status.configure(text=tr('Проверка релизов на GitHub…'), text_color=MUTED)
            self.engine_progress.pack_forget()
            self.engine_progress_label.pack_forget()
        elif state == engine_updates.EngineUpdateState.INSTALLING:
            self.engine_status.configure(text=data.get('message') or tr('Установка движков…'), text_color=ACCENT)
            self.engine_progress.pack(fill='x', padx=20, pady=(0, 2))
            self.engine_progress.set(float(data.get('progress', 0.0)))
            self.engine_progress_label.configure(text=data.get('progress_label') or '')
            self.engine_progress_label.pack(fill='x', padx=20, pady=(0, 6))
        elif state == engine_updates.EngineUpdateState.AVAILABLE:
            names = ', '.join(f"{c} {u['latest']['label']}" for c, u in available.items())
            self.engine_status.configure(text=tr('Доступны обновления: {names}', names=names), text_color='#f59e0b')
            self.engine_progress.pack_forget()
            self.engine_progress_label.pack_forget()
        elif state == engine_updates.EngineUpdateState.DONE:
            self.engine_status.configure(text=data.get('message') or tr('Готово'), text_color=ACCENT)
            self.engine_progress.pack_forget()
            self.engine_progress_label.pack_forget()
        elif state == engine_updates.EngineUpdateState.ERROR:
            self.engine_status.configure(text=tr('Ошибка обновления движка: {error}', error=data.get('error') or ''), text_color=WARNING)
            self.engine_progress.pack_forget()
            self.engine_progress_label.pack_forget()
        else:
            msg = data.get('message') or tr('Нажмите «Проверить обновления», чтобы сверить версии с GitHub.')
            self.engine_status.configure(text=msg, text_color=ACCENT if data.get('last_checked') else MUTED)
            self.engine_progress.pack_forget()
            self.engine_progress_label.pack_forget()

        if hasattr(self, 'engine_btn_check'):
            self.engine_btn_check.configure(state='disabled' if busy else 'normal')
        if hasattr(self, 'engine_btn_update_all'):
            self.engine_btn_update_all.configure(state='normal' if (available and not busy) else 'disabled')

        for component, widgets in getattr(self, 'engine_rows', {}).items():
            c_info = current.get(component) or {}
            u_row = updates.get(component) or {}
            is_installed = bool(c_info.get('installed') if 'installed' in c_info else c_info.get('path'))
            cur_ver = (c_info.get('version') or {}).get('label')
            latest = u_row.get('latest') or {}
            latest_ver = latest.get('label')
            err = u_row.get('error') or c_info.get('error')

            if not current:
                ver_text = tr('Версия: проверка…')
            elif is_installed:
                ver_text = tr('Установлено: {version}', version=cur_ver or tr('версия не распознана'))
            else:
                ver_text = tr('Не установлен')
            if latest_ver:
                ver_text += '  ·  ' + tr('последняя: {latest}', latest=latest_ver)
            if err and not latest_ver:
                ver_text += f'  ·  {err}'
            widgets['ver_label'].configure(text=ver_text, text_color=MUTED if not err else WARNING)

            btn = widgets['button']
            if busy:
                btn.configure(state='disabled', text=tr('Выполняется…'), fg_color='#1f2b37', text_color=TEXT)
            elif not is_installed:
                btn.configure(state='normal', text=tr('Установить'), fg_color=ACCENT, text_color=BG, hover_color='#71e2c2')
            elif u_row.get('update') and latest_ver:
                btn.configure(state='normal', text=tr('Обновить'), fg_color='#f59e0b', text_color='#111827', hover_color='#fbbf24')
            elif updates:
                btn.configure(state='disabled', text=tr('✓ Актуально'), fg_color='#1f2b37', text_color=ACCENT)
            else:
                btn.configure(state='normal', text=tr('Проверить'), fg_color=EDGE, text_color=TEXT, hover_color='#364a60')

    def _on_toggle_engine_auto_check(self):
        config.update({'engine_update_check': bool(self.engine_auto_check_var.get())})

    def _on_toggle_engine_auto_install(self):
        config.update({'engine_update_auto_install': bool(self.engine_auto_install_var.get())})

    def _check_engine_updates(self):
        engine_updates.engine_update_manager.check_updates(background=True)

    def _engine_row_action(self, component):
        snap = engine_updates.engine_update_manager.get_status_dict()
        if not snap.get('updates'):
            engine_updates.engine_update_manager.check_updates(background=True)
            return
        engine_updates.engine_update_manager.install_components([component], background=True)

    def _install_all_engine_updates(self):
        snap = engine_updates.engine_update_manager.get_status_dict()
        avail = list((snap.get('available_updates') or {}).keys())
        if not avail:
            self.status_label.configure(text=tr('Нет доступных обновлений для установленных движков.'), text_color=MUTED)
            return
        engine_updates.engine_update_manager.install_components(avail, background=True)

    def _rollback_engine(self):
        runtime = model_server.runtime_dir()
        bundled = model_server.bundled_runtime_dir()
        choices = [c for c in engine_updates.rollback_choices(runtime, bundled) if c.get('available', True)]
        if not choices:
            self.status_label.configure(text=tr('Нет доступных версий для отката.'), text_color=MUTED)
            return
        def _fmt(c):
            labels = ', '.join(f'{k}={v}' for k, v in (c.get('labels') or {}).items() if v)
            tag = tr('текущая') if c.get('current') else c.get('kind', '')
            where = c.get('runtime_dir') or tr('встроенный движок Station')
            return f'[{tag}] {where}' + (f' ({labels})' if labels else '')
        content = '\n'.join(_fmt(c) for c in choices)
        target_choice = next((c for c in choices if not c.get('current')), choices[0])
        def apply():
            target = target_choice.get('runtime_dir') or ''
            engine_updates.select_runtime(target, explicit=target_choice.get('explicit'), update_config=config.update)
            engine_updates.engine_update_manager.refresh_installed(background=True)
            return {'Success': True, 'Message': tr('Движок переключён на: {path}. Перезапустите сервер моделей.', path=target or tr('встроенный движок Station'))}
        self.review(tr('Откат версии движка'), content, apply, label=tr('Откат движка'))

    # ── Station updates ──
    def _on_station_update_event(self, state, data):
        try:
            stop_evt = getattr(self, 'stop_event', None)
            if stop_evt is not None and stop_evt.is_set():
                return
            if hasattr(self, 'call_in_ui'):
                self.call_in_ui(lambda s=state, d=data: self._sync_station_update_ui(s, d))
        except Exception:
            pass

    def _sync_station_update_ui(self, state, data):
        if not hasattr(self, 'station_update_status') or not self.station_update_status.winfo_exists():
            return
        for btn in (self.station_btn_download, self.station_btn_apply, self.station_btn_cancel):
            btn.pack_forget()

        rel = data.get('release') or {}
        if rel and rel.get('url'):
            self._station_release_url = rel['url']
        else:
            self._station_release_url = None

        if state == app_updates.UpdateState.CHECKING:
            self.station_btn_check.configure(state='disabled')
            self.station_update_status.configure(text=tr('Проверка…'), text_color=MUTED)
            self.station_update_progress.pack_forget()
        elif state == app_updates.UpdateState.AVAILABLE:
            self.station_btn_check.configure(state='normal')
            ver = rel.get('tag_name', '').lstrip('v') or rel.get('version', '')
            size_mb = (rel.get('installer_size') or 0) / (1024 * 1024)
            msg = tr('Доступна новая версия Local Agent AI Station') + f': v{ver}'
            if size_mb > 0:
                msg = msg + ' (' + tr('Размер обновления: {size:.1f} МБ', size=size_mb) + ')'
            self.station_update_status.configure(text=msg, text_color=ACCENT)
            self.station_update_progress.pack_forget()
            self.station_btn_download.pack(side='left', padx=(0, 10), pady=(5, 6))
        elif state == app_updates.UpdateState.DOWNLOADING:
            self.station_btn_check.configure(state='disabled')
            progress = data.get('progress', 0.0)
            self.station_update_progress.pack(fill='x', padx=20, pady=(0, 8))
            self.station_update_progress.set(progress)
            dl = data.get('downloaded_bytes', 0) / (1024 * 1024)
            tot = data.get('total_bytes', 1) / (1024 * 1024)
            pct = int(progress * 100)
            self.station_update_status.configure(
                text=tr('Скачано: {downloaded:.1f} из {total:.1f} МБ ({pct}%)', downloaded=dl, total=tot, pct=pct),
                text_color=MUTED)
            self.station_btn_cancel.pack(side='left', padx=(0, 10), pady=(5, 6))
        elif state == app_updates.UpdateState.READY:
            self.station_btn_check.configure(state='normal')
            self.station_update_progress.pack(fill='x', padx=20, pady=(0, 8))
            self.station_update_progress.set(1.0)
            self.station_update_status.configure(text=tr('Обновление готово к установке'), text_color=ACCENT)
            self.station_btn_apply.pack(side='left', padx=(0, 10), pady=(5, 6))
        elif state == app_updates.UpdateState.INSTALLING:
            self.station_btn_check.configure(state='disabled')
            self.station_update_status.configure(text=tr('Обновление запущено. Приложение перезапускается…'), text_color=ACCENT)
        elif state == app_updates.UpdateState.ERROR:
            self.station_btn_check.configure(state='normal')
            err = data.get('error') or ''
            self.station_update_status.configure(text=tr('Ошибка обновления: {error}', error=err), text_color=WARNING)
            self.station_update_progress.pack_forget()
        else:
            self.station_btn_check.configure(state='normal')
            self.station_update_progress.pack_forget()

    def _check_station_updates(self):
        app_updates.update_manager.check_updates(background=True)

    def _download_station_update(self):
        app_updates.update_manager.start_download()

    def _cancel_station_download(self):
        app_updates.update_manager.cancel_download()

    def _apply_station_update(self):
        success, msg = app_updates.update_manager.apply_update(silent=True)
        if success:
            if hasattr(self, 'quit_app'):
                self.after(500, self.quit_app)
        else:
            self.station_update_status.configure(text=msg, text_color=WARNING)

    def _open_station_releases(self):
        webbrowser.open(self._station_release_url or 'https://github.com/Wave-is/laas/releases')

    def _on_toggle_auto_check(self):
        val = bool(self.station_auto_check_var.get())
        config.update({'app_update_check': val})

    def _on_toggle_auto_download(self):
        val = bool(self.station_auto_download_var.get())
        config.update({'app_update_auto_download': val})

    # ── Backups ──
    def _refresh_backup_list(self):
        try:
            backups = backup.list_backups(5)
        except Exception:
            backups = []
        if backups:
            lines = [tr('Последние резервные копии:')]
            for b in backups:
                lines.append(f'  {b["stamp"]}  {b["size"]}')
            self.backup_status.configure(text='\n'.join(lines))
        else:
            self.backup_status.configure(text=tr('Резервных копий пока нет.'))

    def _export_backup(self):
        def action():
            adapters = dict(getattr(self.controller, 'adapters', {}) or {})
            path = backup.export_backup(include_agents=True, adapters=adapters)
            return {'Success': True, 'Message': tr('Резервная копия создана: {path}', path=path), 'path': str(path)}
        def done(result):
            self._refresh_backup_list()
            if result.get('path'):
                self._open_path(Path(result['path']).parent)
        self.worker(action, done, label=tr('Экспорт настроек'))

    def _import_backup(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=self, title=tr('Выберите архив резервной копии'),
            filetypes=[(tr('ZIP-архивы'), '*.zip')])
        if not path:
            return
        adapters = dict(getattr(self.controller, 'adapters', {}) or {})
        try:
            preview = backup.preview_import(path, adapters=adapters)
        except Exception as exc:
            self.status_label.configure(text=tr('Ошибка: ') + str(exc)[:200], text_color=WARNING)
            return
        description = backup.describe_preview(preview)
        def apply():
            backup.apply_import(preview)
            return {'Success': True, 'Message': tr('Настройки восстановлены из резервной копии. Перезапустите Station для применения.')}
        self.review(tr('Импорт резервной копии'), description, apply, label=tr('Импорт резервной копии'))
