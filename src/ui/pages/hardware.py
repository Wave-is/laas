"""Hardware page: GPU profile selection and per-device state."""
import json
import logging
import os
from pathlib import Path
from tkinter import filedialog, messagebox
import customtkinter as ctk
from ...config import config
from ...i18n import tr
from ...paths import APP_NAME, data_dir
from ...profile_storage import profile_storage
from ...gpu_modes import gpu_mode_manager
from ...storage import atomic_write
from ...agent_sync import apply_preview
from ... import model_server
from ..common import BG, PANEL, EDGE, TEXT, MUTED, ACCENT, WARNING, number


class HardwarePage:
    def _build_hardware(self):
        page = self.page('hardware')
        from ...gpu_details import gpu_details
        self.poll_hooks.append(lambda *_: gpu_details.refresh() if not config.get('thin_client_mode') and gpu_mode_manager.state != 'SWITCHING' else None)
        self.gpu_detail_widgets = {}
        card = self.card(page, tr('Профиль оборудования'), tr('Выберите режимы GPU. Перед переключением появится список изменений, если подтверждение не отключено. При совпадении режимов переключение не выполняется.'))
        row = self.row(card)
        self.gpu_combo = self.combo(row, list(profile_storage.gpu_profiles), config.get('active_gpu_profile'))
        self.button(row, tr('Применить GPU-профиль'),self._preview_gpu, True, width=190)
        self.gpu_area = ctk.CTkFrame(page, fg_color='transparent')
        self.gpu_area.pack(fill='x')
        self.topology_label = ctk.CTkLabel(page, text='', text_color=MUTED, anchor='w', justify='left', wraplength=790)
        self.topology_label.pack(fill='x', pady=8)

    def _update_hardware(self, top):
        if not hasattr(self, 'gpu_area') or not self.gpu_area.winfo_exists():
            return
        from ...gpu_details import gpu_details
        ids = tuple(d.uuid for d in top.devices)
        if tuple(self.gpu_widgets) != ids:
            for child in self.gpu_area.winfo_children():
                child.destroy()
            self.gpu_widgets = {}
            self.gpu_detail_widgets = {}
            for device in top.devices:
                card = self.card(self.gpu_area, device.name, device.uuid)
                label = ctk.CTkLabel(card, text='', anchor='w', justify='left', wraplength=820, font=('Segoe UI', 14))
                label.pack(fill='x', padx=20, pady=(0, 3))
                monitors_lbl = ctk.CTkLabel(card, text='', anchor='w', justify='left', wraplength=820, font=('Segoe UI', 12), text_color=MUTED)
                monitors_lbl.pack(fill='x', padx=20, pady=(0, 3))
                detail = ctk.CTkLabel(card, text='', anchor='w', justify='left', wraplength=820, font=('Segoe UI', 12), text_color=MUTED)
                detail.pack(fill='x', padx=20, pady=(0, 12))
                self.gpu_widgets[device.uuid] = label
                self.gpu_detail_widgets[device.uuid] = (monitors_lbl, detail)
        display_summary = []
        for d in top.devices:
            names = list(getattr(d, 'display_names', None) or [])
            disp_count = int(getattr(d, 'display_count', 0) or (len(names) if names else (1 if d.display_active else 0)))
            if d.display_active is True:
                disp_info = ' · '.join(names) if names else (tr('{count} монитора', count=disp_count) if disp_count > 1 else tr('подключён'))
                monitors_line_text = (
                    tr('🖥 Мониторы ({count}): {info} — TCC запрещён', count=max(1, disp_count), info=disp_info)
                    if d.vendor == 'NVIDIA'
                    else tr('🖥 Мониторы ({count}): {info}', count=max(1, disp_count), info=disp_info)
                )
                monitors_color = WARNING
                label_color = WARNING
                display_summary.append(f'GPU {d.index} ({d.name}): {disp_info}')
            elif d.display_active is False:
                monitors_line_text = tr('Без подключённых мониторов')
                monitors_color = MUTED
                label_color = ACCENT if d.driver_mode == 'TCC' else TEXT
            else:
                monitors_line_text = ''
                monitors_color = MUTED
                label_color = ACCENT if d.driver_mode == 'TCC' else TEXT
            pending_text = ('    ' + tr('ожидает {mode}', mode=d.pending_driver_mode)) if d.pending_driver_mode not in ('UNKNOWN', d.driver_mode) else ''
            self.gpu_widgets[d.uuid].configure(
                text=f'{d.driver_mode}    {number(d.temp_c, "°C")}    '
                + tr('Нагрузка {load}', load=number(d.load_percent, '%')) + '    '
                + tr('VRAM свободно {free} / {total} MiB', free=number(d.vram_free_mib), total=number(d.vram_total_mib))
                + pending_text,
                text_color=label_color,
            )
            extra = gpu_details.get(d.uuid)
            items = []
            if extra.get('power.draw') is not None:
                limit = f" / {number(extra.get('power.limit'), ' W')}" if extra.get('power.limit') else ''
                items.append(tr('Мощность: {draw}{limit}', draw=number(extra.get('power.draw'), ' W'), limit=limit))
            if extra.get('fan.speed') is not None:
                items.append(tr('Вентилятор: {fan}', fan=number(extra.get('fan.speed'), '%')))
            gen = extra.get('pcie.link.gen.current')
            width = extra.get('pcie.link.width.current')
            if gen and width:
                items.append(f'PCIe Gen{gen} x{width}')
            if extra.get('throttle'):
                active_throttle = [r for r in extra['throttle'] if r not in ('idle', 'display_clock')]
                if active_throttle:
                    items.append(tr('Троттлинг: {reasons}', reasons=', '.join(active_throttle)))
            if hasattr(self, 'gpu_detail_widgets') and d.uuid in self.gpu_detail_widgets:
                monitors_lbl, detail_lbl = self.gpu_detail_widgets[d.uuid]
                monitors_lbl.configure(text=monitors_line_text, text_color=monitors_color)
                detail_lbl.configure(text='   ·   '.join(items))
        p2p = str(top.cuda_p2p_cliques) if top.cuda_p2p_cliques else tr('нет') if top.p2p_verified else tr('неизвестно')
        nvlink = str(top.physical_nvlink_cliques) if top.physical_nvlink_cliques else tr('нет') if top.nvlink_verified else tr('неизвестно')
        monitors_line = ('\n' + tr('Мониторы сейчас подключены к: {list}', list='\n• '.join([''] + display_summary))) if display_summary else ''
        self.topology_label.configure(text=f'GPU: {top.gpu_count}  ·  CUDA P2P: {p2p}  ·  NVLink: {nvlink}{monitors_line}\n' + tr('Трафик NVLink не измерялся.') +
            ('\n' + top.discovery_error if top.discovery_error else '') + ('\n' + tr('Видеокарты не обнаружены: доступен только CPU.') if not top.devices else ''))
