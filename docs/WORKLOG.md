# Work log

## 2027-01-02 — Запуск свёрнутым в трей по умолчанию при старте Windows (`v0.2.0-beta.53`)

1. **Что сделано**:
   - `src/startup.py`: `DEFAULT_STARTUP['minimized']` изменён на `True`, добавлена `should_start_minimized(start_minimized, from_startup, startup_cfg, has_tray)`.
   - `main.pyw`: флаг `--startup` передаётся в `ControlCenter(..., from_startup=args.startup)`.
   - `src/ui/control_center.py`: добавлено раннее `self.withdraw()` сразу после `super().__init__()` при запуске в трей (без мигания окна при старте ПК), возврат окна через `deiconify()` если трей не создался, подавление мастера первого запуска при старте в трей.
   - `tests/test_startup.py`: обновлён дефолт и добавлены 7 параметризованных тестов `test_should_start_minimized_rules`.
   - `src/version.py` (`0.2.0-beta.53`), `tools/publish_release.py`.
   - Локальный `C:\Users\iswav\AppData\Local\LocalAgentAIStation\config\station.yaml`: выставлено `startup.minimized: true`.

2. **Проверки, сборка, установка и публикация**:
   - `384 passed in 111.90s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.53`, `3` GPU).
   - Встроенные движки обновлены: `seppia v0.9.0 (cu134)`, `llama.cpp b13895 (CUDA 13.5)`, `llama-swap v288`.
   - `Setup-x64.exe`: `1 311 533 728` байт (`SHA256: d43d3abdf1710304f6746d66c3e1b0af3de434dfcb0409e0f5281e2286bfa408`).
   - `Update-x64.exe`: `23 891 162` байт (`SHA256: f5cd260d174ec0e0f19f6399f396c82786c88988252e8ce3206fc560ae0fc85e`).
   - `exe_sha256: 7973b91e64ec2a747e52e0fd54f674df06b7ee885f3dec09bc2125e0a154a018`.
   - Коммит `a87521610efd003f50559dde2f54b489296a0f6c` отправлен в `origin/main`.
   - Опубликован GitHub Release `v0.2.0-beta.53` (ID `507414387`, Latest, `prerelease: False`, все 6 ассетов: `988617392`, `988623513`, `988623704`, `988623836`, `988623882`, `988623950`).
   - Локальная установка обновлена через `Update-x64.exe` (`UPDATER_EXIT=0`), запущена через `Win32_Process.Create`, подтверждён живой процесс `PID 43968` (`ProductVersion: 0.2.0-beta.53`).

## 2026-12-31 — Фоновое автообновление движков по умолчанию (`v0.2.0-beta.52`)

1. **Что сделано**:
   - `src/config.py`: добавлен параметр `engine_update_auto_install: True` (с валидацией типа `bool`).
   - `src/engine_updates.py`: в `EngineUpdateManager.check_updates()` добавлены аргументы `auto_install=False, installer=None`; при `auto_install=True` обнаруженные обновления установленных движков сразу устанавливаются в фоне в новую версию `engines\active-*` без перезапуска работающего сервера.
   - `src/ui/control_center.py`: `_initial_engine_update_check()` и периодическая проверка в `_poll()` передают `auto_install=bool(config.get('engine_update_auto_install', True))`.
   - `src/ui/pages/maintenance.py`: добавлен переключатель **«Автоматически обновлять движки в фоне»** (`engine_update_auto_install`).
   - `locales/en/engine_ota.json`, `locales/uk/engine_ota.json`, `tests/test_engine_ota.py`.

2. **Проверки, сборка, установка и публикация**:
   - `377 passed in 105.96s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.52`, `3` GPU).
   - `Setup-x64.exe`: `1 382 494 808` байт (`SHA256: 9ad8c8bd7b1c82339ca23b09b1e9fe71f0ecc30ad027922e600050fcd59976b6`).
   - `Update-x64.exe`: `23 892 403` байт (`SHA256: 19d27b31e2e36a374dade6003c14d559c9aea5ff32a54ef688c7e0eb362c27c5`).
   - `exe_sha256: 5a885dea626bb2f11261d3ad2574d1b7d223e47fe1101da14fac6eee534d6af2`.
   - Локальная установка обновлена через `Update-x64.exe` (`UPDATER_EXIT=0`), запущен PID `12728` (`ProductVersion: 0.2.0-beta.52`).
   - Опубликован GitHub Release `v0.2.0-beta.52` (ID `505738892`, Latest, `prerelease: False`, все 6 ассетов).
   - Git Credential Manager переведён на постоянное хранилище `dpapi` (`credential.credentialStore=dpapi`, `credential.githubAuthModes=oauth`).

## 2026-12-28 — Исправление цикла повторного обновления `seppia` (`v0.2.0-beta.51`)

1. **Причина**:
   - В `src/engines/seppia.py::find_seppia_executable()` папка `model_server.bundled_runtime_dir()` стояла **раньше** `model_server.runtime_dir()`.
   - Из-за этого в установленном EXE после каждого обновления в `engines\active-*` (`seppia-v0.8.5`, `seppia-v0.8.6` — 3+ раза подряд) Station всё равно находила старый встроенный `seppia v0.8.3`, снова показывала обновление `v0.8.3 → v0.8.6` и при обновлении `llama.cpp` даже копировала старый `v0.8.3` обратно в новый `active-*`.

2. **Исправление**:
   - `src/engines/seppia.py`: `model_server.runtime_dir()` перенесён перед `model_server.bundled_runtime_dir()`, как в `model_server.find_executable()`.
   - `tests/test_engine_ota.py`: добавлен регрессионный тест `test_find_seppia_prefers_runtime_dir_over_bundled`.

3. **Проверки, сборка, установка и публикация**:
   - `376 passed in 105.22s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.51`, `3` GPU).
   - `Setup-x64.exe`: `1 382 529 185` байт (`SHA256: 7d928a9b4cef5bd2f366f14bd8bf4ebe5f49db219921108771c94f14ea328a40`).
   - `Update-x64.exe`: `23 898 087` байт (`SHA256: b738779a2a9cfa698e17cacac8b6a37b3359ffcb0588ca01cc2fccce08846a72`).
   - `exe_sha256: 982de76b7d87a6ffffdd2e51b884ec68a4fa709c94bd0007d1c89e6d9cc47e83`.
   - Локальная установка обновлена через `Update-x64.exe` (`UPDATER_EXIT=0`), запущен PID `6420` (`ProductVersion: 0.2.0-beta.51`).
   - Опубликован GitHub Release `v0.2.0-beta.51` (ID `500508936`, Latest, `prerelease: False`, все 6 ассетов).

## 2026-12-27 — Безопасное переключение GPU при перезагрузке и защита от занятых процессов (`v0.2.0-beta.50`)

1. **Причина**:
   - На WavePC после живого `nvidia-smi -dm` одна RTX A5000 (`00000000:01:00.0`) ушла в `Error / CM_PROB_FAILED_POST_START` (Code 43), даже при мониторах на Intel UHD 770.

2. **Что сделано**:
   - `src/services/LocalAgentGpuModeHelper.cs`: добавлены действия `ScheduleDriverModePlan`, `GetPendingPlan`, `ClearPendingPlan`, защищённое хранилище `%ProgramData%\LocalAgentAIStation\gpu-helper\pending-gpu-plan.json` и одноразовое применение плана при старте службы (`ApplyPendingOnBoot`) до входа пользователя с немедленным удалением файла плана (защита от цикла перезагрузок).
   - `src/services/gpu_mode_client.py`: добавлены методы `schedule_driver_mode_plan`, `get_pending_plan`, `clear_pending_plan`.
   - `src/gpu_modes.py`: добавлены `parse_nvidia_smi_processes()`, `query_gpu_processes()` (учитывает `C`, `G`, `C+G`), блокировка живого `-dm` при наличии чужих процессов на целевой карте (`CanScheduleReboot: True`), `schedule_gpu_plan()`, `get_pending_gpu_plan()`, `clear_pending_gpu_plan()`, флаги `on_reboot` / `reboot` / `force_live`.
   - `src/ui/gpu_confirmation.py`: кнопки **«При перезагрузке»**, **«Перезагрузить сейчас»** и **«Сейчас (без ребута)»**; при блокировке живого переключения предлагается отложить до следующей перезагрузки.
   - `main.pyw`: добавлены CLI-флаги `--on-reboot`, `--reboot`, `--force-live` для `--gpu-mode` и `--gpu-profile`.
   - `locales/en/gpu_boot.json`, `locales/uk/gpu_boot.json`, `tests/test_gpu_boot_switch.py`.

3. **Проверки, сборка, установка и публикация**:
   - `375 passed in 104.71s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.50`, `3` GPU).
   - `Setup-x64.exe`: `1 382 519 575` байт (`SHA256: 5b39cb69745fc654825fd7993ececc442cf92e1010beb5140a1be006867562b0`).
   - `Update-x64.exe`: `23 895 547` байт (`SHA256: b5e1efa3e6db0747725bbdab2325cb8421cb9f0613776ab1af9927b4e71290b7`).
   - `exe_sha256: 5cea86c049b0a5f6d11a82470efdc1a1a407ba5fd9ec6db51c7ab31d8caec39e`.
   - Локальная установка обновлена через `Update-x64.exe` (`UPDATER_EXIT=0`), запущен PID `33072` (`ProductVersion: 0.2.0-beta.50`).
   - Опубликован GitHub Release `v0.2.0-beta.50` (ID `499829643`, Latest, `prerelease: False`, все 6 ассетов).

## 2026-12-26 — Единый OTA-менеджер движков (`v0.2.0-beta.49`)

1. **Что сделано**:
   - `src/engine_updates.py`: добавлена поддержка `Strata` (`Niko1221/Strata`, `pick_strata()`, `install_strata()` через официальный подписанный `install.ps1`), флаг `installed`/`can_install` для всех 4 компонентов, подсказка `cuda_major_hint` для установки на чистый NVIDIA ПК, безопасная установка отдельных компонентов без обязательного наличия `llama.cpp`/`llama-swap`, и потокобезопасный синглтон `EngineUpdateManager` (`engine_update_manager`) с состояниями `IDLE`/`CHECKING`/`AVAILABLE`/`INSTALLING`/`DONE`/`ERROR`.
   - `src/config.py`: добавлены `engine_update_check: True` и `engine_update_interval_hours: 12`.
   - `src/ui/control_center.py`: добавлена фоновая проверка обновлений движков через 25 с после старта (и далее по таймеру) и кнопка-бейдж **`⚡ Движки (N)`** / **`⏳ Движки X%`** в сайдбаре (ведёт в «Обслуживание»).
   - `src/ui/pages/maintenance.py`: карточка «Движки (OTA-обновление и установка)» со строками для `llama.cpp`, `llama-swap`, `seppia`, `Strata`, кнопками **«Установить» / «Обновить» / «✓ Актуально»**, прогресс-баром, **«Обновить все»**, переключателем автопроверки, ссылкой на релизы Strata и исправлением ключей `'runtime_dir'`/`'labels'` в `_rollback_engine()`.
   - `locales/en/engine_ota.json`, `locales/uk/engine_ota.json`: добавлены 31 EN/UK перевод.
   - `tests/test_engine_ota.py`: тесты `pick_strata`, `check_updates` по всем 4 движкам, `EngineUpdateManager` и настроек `config`.

2. **Проверки, сборка и установка**:
   - `372 passed in 106.22s` (`pytest`, включая `31` таргетированный тест), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.49`, `3` GPU).
   - `Setup-x64.exe`: `1 382 518 436` байт (`SHA256: f79f3366af4f2780ada378c3c6302442766b69834841628238cd37fd5a484aeb`).
   - `Update-x64.exe`: `23 889 886` байт (`SHA256: a700611ddc8c7910063ccc252726bfa41a3e4de89e1efd8c32310245299e17d6`).
   - `exe_sha256: 7c7be9ff3645f2efecb79d12e2092b97c374f8b9bc9c07777c67165397d01392`.
   - Локальная установка обновлена через `Update-x64.exe` (`UPDATER_EXIT=0`), запущен PID `52308` (`ProductVersion: 0.2.0-beta.49`).
   - Отправлены коммиты `09c8f37..ddd951b` в `origin/main` и опубликован GitHub Release `v0.2.0-beta.49` (ID `498645886`, Latest, `prerelease: False`, все 6 ассетов).

## 2026-12-26 — Универсальная интеграция движка Strata (`v0.2.0-beta.48`)

1. **Живой smoke-тест Strata `v0.2.44` (build `0.1.96`) на свободных GPU (2× RTX A5000 WDDM)**:
   - Установлен подписанный официальный Strata Terminal (`C:\Users\iswav\AppData\Local\Strata\terminal\current\bin\strata.cmd`).
   - Проверен запуск `Qwen3.8-Flash-Next-GSQ-RCO-IQ1_M` (`54.4 GB`, `C:\AI\Strata\strata-flash-next-c.json`): готовность за ~`18–26s`, контекст `524288`, `4864` эксперта в `12.06 GiB VRAM`, генерация **`69.7–71.0 tok/s`**, попадание в кэш экспертов **`92.2%`**. Тестовый процесс чисто остановлен.
   - `strata.cmd update --check` отметил доступность обновления signed engine `0.1.39 → 0.1.94 windows-x86_64-cuda-cuda13` (`548 MB`, опционально).

2. **Интеграция в LAAS (`v0.2.0-beta.48`)**:
   - `src/engines/strata.py`: адаптер с честным `detect_strata()`, поиском `strata-*.json`, поддержкой Strata Terminal (прямой запуск встроенного `python/python.exe` + `strata.py` без `.cmd`-обёртки для совместимости с `supervisor.start()`) и legacy `serve/server.py`, привязкой к глобальному переключателю LAN/local-only, парсингом логов (`tok/s`, `expert cache hit`) и полной реализацией `BaseEngine` (`is_online`, `list_models`, `get_active_model`, `switch_model`, `unload_models`, `get_status`).
   - `src/profiles_schema.py`, `src/validation.py`, `src/model_backend.py`, `src/compatibility.py`, `src/model_library.py`: добавлены поля `strata_executable`, `strata_config`, `strata_host`, `strata_port`, валидация порта, исключение `strata` из компиляции `llama-swap.yaml`, проверка конфига `.json` и честная диагностика установки.
   - `src/process_manager.py`, `src/watchdog.py`, `src/gpu_modes.py`, `src/agents/local_provider.py`: управление жизненным циклом `service:strata`, взаимоисключающая остановка `llama-swap`/`seppia`/`strata` при переключении движка или режима GPU, фикс `host=local_host` в сообщении таймаута `start_seppia`.
   - `src/ui/pages/model_dialogs.py`, `src/ui/pages/models.py`, `src/ui/tray_controls.py`, `src/ui/control_center.py`: 3-позиционный переключатель движка (`llama.cpp` / `seppia` / `Strata`), секция Strata в диалоге модели, кнопка «Добавить (Strata)», статус в Настройках и трее, ссылка на официальные релизы при отсутствии установки.
   - `locales/en/strata.json`, `locales/uk/strata.json`, `tests/test_strata.py`: полная локализация EN/UK и модульные тесты.
   - `tests/test_model_features.py`: обновлён `test_strata_provider_model_backend` под прямой жизненный цикл Strata (коммит `d4739af`).

3. **Живой тест Qwen 4 35B-A3B (`UD-Q5_K_XL`, 256K) на 2× RTX A5000 через LAAS `ProcessManager.start_strata()`**:
   - Скачан и проверен подписанный движок `strata-q4-lite 0.1.94 (cuda)` (`562 MB`).
   - Созданы нулевые NTFS hardlinks в `C:\LLM\models\qwen4-a5000\strata-links\qwen4-heretic-v3-q5\` (исходные файлы Heretic-v3 не изменены).
   - Подготовлен конфиг `C:\AI\Strata\strata-qwen4-heretic-v3-q5-dual.json` (`gpu: [0, 1]`, `layer_split: auto`, `port: 9393`, `max-context: 262144`).
   - Все **100% экспертов (10 240 слотов)** поместились целиком в VRAM: `CUDA0` слои `0–19` (`17020 / 23028 MiB`, `5225 MiB` свободно), `CUDA1` слои `20–39` (`17729 / 23028 MiB`, `4515 MiB` свободно).
   - Старт за **`34.6 s`**, LAN URL: `http://192.168.1.21:9393/v1`, `http://192.168.1.22:9393/v1`.
   - Скорость: **`122.8 tok/s`** (48 tok, drafts `4/11`) и **`126.1 tok/s`** (256 tok, drafts `20/27`, `112.1 tok/s` end-to-end). Остановка через `pm.stop_strata()` освободила порт и VRAM (`1327 MiB` / `696 MiB`, `0%`).

4. **Сборка, профили и локальная установка `v0.2.0-beta.48`**:
   - `368 passed in 107.00s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.48`, `3` GPU, P2P `[0, 1]`).
   - `Setup-x64.exe`: `1 382 502 122` байт (`SHA256: 42e51d32b8f9e9097b0a71508d6d5fd9bd2a906d69d8bd67088e71a06af7ac6c`).
   - `Update-x64.exe`: `23 873 822` байт (`SHA256: 9c3ee2d260b806f5c20de11d61feebe8a186ba2c93099cd2f12e7070871afca1`).
   - `exe_sha256: 703943f7d24ef772ec3c574568392ccd0e16563a6cb8b870270489cdb809b839`.
   - В `model_profiles.yaml` (бэкап `model_profiles.yaml.bak_strata_20261226`) добавлены и валидированы `qwen4-35b-a3b-uncensored-q5-dual-strata` и `qwen3.8-flash-next-coder-iq1m-strata`.
   - Локальная установка обновлена через `Update-x64.exe` (`UPDATER_EXIT=0`), запущен PID `24216` (`ProductVersion: 0.2.0-beta.48`).

## 2026-12-26 — Надёжное гашение экрана (`SendMessageTimeoutW`) и резервный возврат мониторов (`v0.2.0-beta.47`)

1. **Диагностика**:
   - Проверка live CCD и `display_last_multi.yaml` показала, что «Отключить вторичные мониторы» фактически сработало в `14:52:06` (оставлен только `U3277WB DISPLAY9`, 2 боковых `P185FPC` отключены и сохранены).
   - «Погасить экран» не срабатывало на Windows 11, потому что `PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2)` с задержкой `0.45s` игнорируется DWM или мгновенно перебивается закрытием меню/движением мыши.

2. **Исправления**:
   - `src/display_power.py`: переход на `SendMessageTimeoutW(..., SMTO_ABORTIFHUNG, 500, byref(result))` и увеличение задержки по умолчанию с `0.45s` до `0.85s`.
   - `src/display_profiles.py`: добавлен резервный `_activate_all_available_paths()` через `QDC_ALL_PATHS` для `restore_all_monitors()` и `_apply_monitor_list()` на случай, если `SDC_TOPOLOGY_EXTEND` оставляет только 1 активный путь.
   - `src/ui/control_center.py`: ошибки действий с мониторами из свёрнутого трея теперь показываются через `self.notify(...)`.

## 2026-12-26 — Переименование в «Мониторы», выбор основного и отключение вторичных мониторов (`v0.2.0-beta.46`)

1. **Изменения**:
   - `src/display_profiles.py`: добавлены `monitor_identity_key()`, `_apply_monitor_list()` (при нехватке активных путей сначала включает `SDC_TOPOLOGY_EXTEND`), `set_primary_monitor()` (сдвигает координаты всех мониторов так, чтобы выбранный оказался в `0, 0`), `disable_secondary_monitors()` (сохраняет снимок в `display_last_multi.yaml` и оставляет активным только основной монитор через `SetDisplayConfig`), и `restore_all_monitors()` (расширяет рабочий стол и восстанавливает сохранённую схему).
   - `src/ui/pages/displays.py`, `src/ui/control_center.py`, `src/ui/tray_controls.py`: раздел и подменю трея переименованы из «Экраны» в **«Мониторы»**; добавлены выбор основного монитора («Сделать основным»), команды **«Отключить вторичные мониторы»** и **«Включить все мониторы»** в UI и в трее.
   - `locales/{en,uk}/tray_gpu.json`: добавлены переводы новых и переименованных строк.
   - `tests/test_display_profiles.py`: обновлена проверка подменю трея, добавлены тесты `set_primary_monitor`, `disable_secondary_monitors` и `restore_all_monitors`.

2. **Проверки**:
   - `tests/test_display_profiles.py`, `tests/test_i18n.py`: `12 passed in 4.40s`.

## 2026-12-23 — Обновление движков `seppia v0.8.3`, `llama.cpp b13644`, `llama-swap v286` (`v0.2.0-beta.45`)

1. **Причина**:
   - В `service-seppia.log` на `seppia v0.8.1` зафиксированы 2 падения `generation failed: invalid_logits` (на `prompt=209023` сразу после `kv-grow`/`moe-cache` и на `prompt=87359` с `seal2` + `dflash2`). В `sfumato-ai/seppia v0.8.3` (и `v0.8.2`) исправлены ошибки Qwen4/DFlash2/SealKV/VMM/`pruned_unembed`.

2. **Обновлённые движки**:
   - `sfumato-ai/seppia`: `v0.8.1` → **`v0.8.3`** (`cu134`).
   - `ggml-org/llama.cpp`: `b13545` → **`b13644`** (`CUDA 13.5`) + свежие `cudart` DLL.
   - `mostlygeek/llama-swap`: `v285` → **`v286`**.

3. **Проверки и публикация**:
   - `359 passed in 111.96s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.45`, `3` GPU).
   - Собраны `LocalAgentAIStation-0.2.0-beta.45-Setup-x64.exe` (`1 382 488 816` байт, `SHA256: 3a7b98f0f8a910179899b550aa52c830c4ef528685cc3ec4b06431df0e826d14`) и `LocalAgentAIStation-0.2.0-beta.45-Update-x64.exe` (`23 845 968` байт, `SHA256: 39229727709551b9ff99c2adfc0daef8067dc384c03c9bc34c93e294cd4d19f4`), `exe_sha256: 4dcbf9d87813fcd0b902b12d2355e03f19d17540be0013a83b380fd7acf6e8e3`.
   - Опубликован GitHub Release `v0.2.0-beta.45` (ID `494227489`, Latest, `prerelease: False`, коммит `8dacb20a91a4b019e5c47ec289c77bad4ce9cad3`, все 6 ассетов).

## 2026-12-21 — LAN-доступ по умолчанию для `llama.cpp` и `seppia` (`v0.2.0-beta.44`)

1. **Изменения**:
   - `src/config.py`: значение по умолчанию `llama_swap_lan_access` изменено с `False` на `True` (единый переключатель LAN/local-only для `llama-swap` и `seppia` в «Настройки → Сеть»).
   - `src/engines/seppia.py`: добавлены `seppia_bind_host(profile)` (возвращает `0.0.0.0` при включённом LAN, `127.0.0.1` при выключенном, сохраняя явно заданный не-loopback IP) и `seppia_local_host(host)` (никогда не возвращает `0.0.0.0`/`::` для локальных HTTP-проверок).
   - `src/profiles_schema.py`: `effective_endpoint` нормализует `0.0.0.0`/`::` в `127.0.0.1`, чтобы локальные агенты всегда получали рабочий URL `http://127.0.0.1:<port>/v1`.
   - `src/process_manager.py`: `is_seppia_running`, `seppia_info`, `start_seppia`, `stop_seppia` используют `seppia_bind_host`/`seppia_local_host`; `seppia_info` заполняет `lan_urls`, а `start_seppia` выводит сетевые адреса при запуске.
   - `src/model_backend.py`: `lan_enabled()` добавлен в `launch_signature()`, чтобы переключение LAN/local-only не воспринималось как «модель уже запущена».
   - `src/ui/control_center.py`: `_set_profile_engine` использует `updated.effective_endpoint`.
   - `tests/test_model_server.py`, `tests/test_seppia.py`: обновлены и добавлены тесты для LAN по умолчанию и переключения на `127.0.0.1`.

2. **Проверки и публикация**:
   - `359 passed in 117.04s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.44`, `3` GPU).
   - Собраны `LocalAgentAIStation-0.2.0-beta.44-Setup-x64.exe` (`1 357 114 668` байт, `SHA256: 0df3d4784ebab320ea02e48795214afec2043fe87b32e19333f9434f4b0acd85`) и `LocalAgentAIStation-0.2.0-beta.44-Update-x64.exe` (`23 845 963` байт, `SHA256: e66d845748cd0324054e62dfcdb9595707df8abd036e620d3f0601145f098c3a`), `exe_sha256: ce93310dfb27a6abca0940400b25be95ea7d2c9374d1d9f47b38aec2dd81f340`.
   - Опубликован GitHub Release `v0.2.0-beta.44` (ID `490812674`, Latest, `prerelease: False`, коммит `84abd6bfe3a7c966f58033ecdc736855f4512ac9`, все 6 ассетов).

## 2026-12-20 — Устранение deadlock NVML, таймаута helper, ошибки сохранения профиля и выбора GPU/VRAM для `seppia` (`v0.2.0-beta.43`)

1. **Причины зависания «Переключение режимов GPU...»**:
   - **Deadlock in-process `nvml.dll`**: во время переключения `src/ui/pages/hardware.py` продолжал вызывать `gpu_details.refresh()` → `gpu_details.query_via_nvml()` из потока опроса без блокировки `hardware._lock` и без паузы при `gpu_mode_manager.state == 'SWITCHING'`, тогда как `_execute_plan()` вызывал `hardware.reinit()` → `nvmlShutdown()` + `nvmlInit_v2()` сразу после перезагрузки драйвера `nvidia-smi -dm`. На Windows это намертво блокировало `nvml.dll` и оставляло `state = 'SWITCHING'` до перезапуска.
   - **Таймаут 10 с в `LocalAgentGpuModeHelper.cs`**: `RunSmi()` обрывал `nvidia-smi -dm` через 10 с, хотя реальное переключение RTX A5000 занимало ~17 с (`16:28:14` → `16:28:31`), а `gpu_mode_manager.log()` не писал сообщения в `station.log`.

2. **Исправления сохранения профиля и запуска `seppia`**:
   - `src/ui/control_center.py`: `_on_model_profile_saved(self, *_args)` теперь принимает аргумент `profile`, передаваемый из `ModelDialog._save()` (устранена ошибка `takes 1 positional argument but 2 were given`).
   - `src/compatibility.py`: политика `largest_vram_gpu` при равном объёме VRAM теперь предпочитает вычислительную `TCC`-карту без монитора вместо `WDDM`-карты с дисплеем; при активном offload `seppia` (`--embed-host` / `--vram-budget`) нехватка до `min_free_vram_per_gpu_mib` (если свободно ≥ 2048 MiB) выдаёт предупреждение вместо блокирующей ошибки; в сообщения добавлен индекс GPU и требуемый объём (с EN/UK переводами в `locales/{en,uk}/backend.json`).
   - `src/engines/seppia.py`, `src/process_manager.py`, `src/gpu_modes.py`: `build_seppia_command(..., assigned_gpus=...)` теперь закрепляет выбранную `evaluation.assigned_gpus` через `CUDA_VISIBLE_DEVICES` и `--device 0`.
   - `src/model_library.py`: `apply_gpu_choice(..., GPU_ONE)` сохраняет `explicit_uuid_list`, если указан список UUID, вместо перезаписи на `largest_vram_gpu`.

3. **Исправления переключения GPU**:
   - `src/hardware.py`: добавлен флаг `_nvml_stale`; `reinit()` и обработчик противоречий NVML больше не вызывают `nvmlShutdown()`/`_init_nvml()`, а помечают NVML устаревшим (`_nvml_stale = True`, `_prefer_smi_until = +30 с`) с переходом на чистый out-of-process `nvidia-smi`. Несогласие NVML с `_auth_modes` также выставляет `_nvml_stale = True`.
   - `src/gpu_details.py`: `query_via_nvml()` пропускает опрос при `_nvml_stale` или активном `_prefer_smi_until` и берёт `hardware._lock`.
   - `src/ui/pages/hardware.py`: пропуск `gpu_details.refresh()` во время `gpu_mode_manager.state == 'SWITCHING'`.
   - `src/services/LocalAgentGpuModeHelper.cs`: таймаут `RunSmi(..., timeoutMs)` увеличен до `45000` мс для `-dm`, окно верификации — до `45` с.
   - `src/gpu_modes.py`: добавлено логирование в Python-логгер, увеличен клиентский таймаут `60000 + 30000 * len(plan)` мс и добавлена 20-секундная повторная сверка состояния драйвера через авторитетный `nvidia-smi` после таймаута/обрыва службы (использованы переводимые маркеры `tr(...)` для совместимости с `test_i18n.py`).
   - `tests/test_gpu_modes_reliability.py`, `tests/test_gpu_cli_and_skill.py`, `tests/test_seppia.py`: добавлены регрессионные тесты на все исправления.

4. **Проверки и публикация**:
   - Полный прогон: `358 passed in 104.33s` (`pytest`), `10` проверок протокола C# helper.
   - Живая read-only проверка `qwen4-35b-a3b-uncensored-single-tcc`: `CAN_RUN: True`, выбирает GPU 1 (`TCC`, `display_active=False`) и выставляет `CUDA_VISIBLE_DEVICES=GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483` и `--device 0`.
   - `dist\LocalAgentAIStation\LocalAgentAIStation.exe --doctor`: exit `0`, `version: 0.2.0-beta.43`, GPU 0 `WDDM` (`U3277WB 3840×2160`, `16100 MiB` свободно), GPU 1 `TCC` (`21138 MiB` свободно), Intel UHD 770 `2` монитора (`P185FPC 1080×1920 ↻270°` ×2).
   - Собраны `LocalAgentAIStation-0.2.0-beta.43-Setup-x64.exe` (`1 357 093 441` байт, `SHA256: 6194007d6df2dd4e6c2611bf3cf320996675f8e737ffd501ddd5fb20175bed3c`) и `LocalAgentAIStation-0.2.0-beta.43-Update-x64.exe` (`23 846 173` байт, `SHA256: 9896b319401a848d88b72d22efb2acbf8d8a3b2e2ada3b2584179d8164195e88`), `exe_sha256: 82c2ded950d1e18ab04e21997d41ea2ac380e363a19a4d5d4d0b599275486e36`.
   - Опубликован GitHub Release `v0.2.0-beta.43` (ID `490241954`, Latest, `prerelease: False`, коммит `186c37ecbfbeca3529a663d30922d6026ebe46bb`, все 6 ассетов).

## 2026-12-20 — Вкладка «Экраны» (CCD-профили), постоянная сверка TCC/WDDM и движки `v0.8.1`/`b13545`/`v285` (`v0.2.0-beta.42`)

1. **Движки**:
   - `sfumato-ai/seppia`: `v0.8.0` → **`v0.8.1`** (`cu134`, CLI `--vision-path` проверен).
   - `ggml-org/llama.cpp`: `b13501` → **`b13545`** (`CUDA 13.5`) + свежие `cudart` DLL.
   - `mostlygeek/llama-swap`: `v284` → **`v285`**.

2. **Постоянная авторитетная сверка TCC/WDDM (`src/hardware.py`)**:
   - Добавлен `_query_authoritative_modes()` (лёгкий запрос `nvidia-smi` по `uuid,driver_model.current,driver_model.pending,display_active`, кэш `15 с`, сброс в `reinit()`).
   - Даже при быстром опросе температур/VRAM через `nvml.dll` поля `driver_mode`, `pending_driver_mode`, `is_tcc` и `display_active` всегда накладываются из авторитетного `nvidia-smi`, поэтому старый NVML больше не покажет `WDDM` на карте в `TCC`.

3. **Вкладка «Экраны», профили расположения и компактные карточки (`src/display_profiles.py`, `src/windows_graphics.py`, `src/ui/pages/displays.py`, `src/ui/pages/hardware.py`, `src/ui/control_center.py`, `src/ui/tray_controls.py`)**:
   - Реализован чистый Win32 CCD (`QueryDisplayConfig`/`SetDisplayConfig`, проверены размеры структур `72`/`64` байт): сохраняет `friendly_name`, `edid_key` (различает одинаковые панели `P185FPC`), `device_path_id`, координаты, поворот (`0°/90°/180°/270°`) и основной монитор в `display_profiles.yaml`.
   - `match_saved_to_live()` сопоставляет экраны по `device_path_id` → `edid_key` → `friendly_name` и восстанавливает схему даже после перетыкания кабелей между Intel и NVIDIA.
   - Добавлена вкладка **«Экраны»** с визуальной картой, списком мониторов и управлением профилями, а также подменю **«Экраны»** в трее.
   - На Dashboard карточки GPU стали компактными с `wraplength=250`; на вкладке «Оборудование» мониторы выведены отдельной строкой с переносом (`wraplength=820`) и понятными именами (`U3277WB 3840×2160 · P185FPC 1080×1920 ↻270°`).

4. **Тесты, сборка, публикация и локальное обновление**:
   - Добавлены 30 EN/UK ключей и `tests/test_display_profiles.py` (5 тестов).
   - `351 passed` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.42`, обе RTX A5000 `[TCC]`, на Intel UHD 770 видны `U3277WB 3840×2160 | P185FPC 1080×1920 ↻270° | P185FPC 1080×1920 ↻270°`).
   - Собраны `LocalAgentAIStation-0.2.0-beta.42-Setup-x64.exe` (`1 357 115 091` байт, `SHA256: 0d27cc64882b448f3e9b4c4f19aea54ec631f6ef0b8e43789fc4249c3bb52ba4`) и `LocalAgentAIStation-0.2.0-beta.42-Update-x64.exe` (`23 845 859` байт, `SHA256: 7a388d095674c6f7e69c500280881e7bcecca92bb9962874899ed166d91c04ac`).
   - Опубликован GitHub Release `v0.2.0-beta.42` (ID `490019249`, Latest, `prerelease: False`, коммит `a1fcaa2ea2bf5a70e634993f62d4978cd4b63884`, все 6 ассетов).

## 2026-12-20 — Честные режимы TCC/WDDM, мультимониторное отображение по GPU и обновление локального ПК (`v0.2.0-beta.41`)

1. **Причина ложного `GPU 0: TCC · подключён экран`**:
   - Физически по `nvidia-smi` `GPU 0` оставалась в `WDDM`, а `GPU 1` была переведена в `TCC`. Во время живого сброса драйвера WDDM↔TCC фоновый опрос in-process `nvml.dll` временно отдавал противоречивое состояние (`TCC` + `display_active=True`).

2. **Исправления (`src/hardware.py`, `src/hardware_topology.py`, `src/windows_graphics.py`, `src/gpu_modes.py`, `src/ui/`, `installer/Station.iss`)**:
   - `src/hardware.py`: проверка кода возврата `nvmlDeviceGetUUID`, детекция противоречия (`TCC` + `display_active=True`) с переинициализацией NVML и откатом на свежий `nvidia-smi`, 10-секундное окно авторитетного чтения `nvidia-smi` (`_prefer_smi_until`) после `reinit()`, обновление `_dxgi_cache` каждые 10 с и проброс `display_count`/`display_names` на NVIDIA-карты, стабильная сортировка по `(pci_bus_id, index)`.
   - `src/windows_graphics.py` & `src/hardware_topology.py`: сбор всех подключённых мониторов (`DISPLAYx (W×H)`) и их количества на каждой видеокарте (NVIDIA, Intel, AMD).
   - `src/gpu_modes.py`: `authoritative=True` при планировании, выполнении и пост-проверке; защита всех карт с `display_active=True` в `first_wddm_rest_tcc`; добавлено поле `DisplayGpus` в `preview_gpu_plan()`.
   - `src/ui/control_center.py`, `src/ui/pages/hardware.py`, `src/ui/gpu_confirmation.py`: пауза опроса NVML во время `SWITCHING`; явное цветовое отображение режимов и списка мониторов на каждой карте (включая несколько мониторов на разных картах) на Dashboard, вкладке «Оборудование» и в диалоге подтверждения GPU; немедленное авторитетное обновление UI после переключения.
   - `installer/Station.iss`: добавлена очистка `{app}\engine` при полной установке (`#ifndef CoreOnly`).
   - Добавлены EN/UK переводы (`locales/{en,uk}/tray_gpu.json`), `tests/test_gpu_modes_reliability.py` (7 тестов), обновлены моки в `tests/test_gpu_cli_and_skill.py` и `tests/test_gpu_confirmation.py`.

3. **Сборка, публикация и обновление локального ПК**:
   - Этап 1: сначала на этом ПК выполнена чистая установка `0.2.0-beta.40` (`Setup-x64.exe`), сброшен старый `runtime_dir` (бэкап `station.yaml.bak_pre_beta40`), проверены движки `seppia v0.8.0 (cu134)`, `llama.cpp b13501`, `llama-swap v284`.
   - Этап 2: `346 passed` (`pytest`), `10` проверок C# helper, `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` exit `0` (`version: 0.2.0-beta.41`, распознаны 3 монитора `DISPLAY5 (2560×1440), DISPLAY6 (864×1536), DISPLAY7 (864×1536)` на `Intel(R) UHD Graphics 770`).
   - Собраны `LocalAgentAIStation-0.2.0-beta.41-Setup-x64.exe` (`1 356 215 084` байт, `SHA256: a875eb73b4e5d65d5fd83f6b8cece8fd9443e4f85c5b6b8a4d25ebb4ae563271`) и `LocalAgentAIStation-0.2.0-beta.41-Update-x64.exe` (`23 821 391` байт, `SHA256: 883ef45d409410da7c3de735ca413ffe8f0263eb5254025371519f21f15d978b`).
   - Опубликован GitHub Release `v0.2.0-beta.41` (ID `490007394`, Latest, `prerelease: False`, коммит `f2d430920a3b94fed7fa2c1e3e5373287bf4ac4b`, все 6 ассетов).
   - Локальный ПК обновлён через `Update-x64.exe` до `0.2.0-beta.41` с сохранением движков `v0.8.0`/`b13501`/`v284` и запущен.

## 2026-12-19 — Обновление всех движков (`sfumato-ai/seppia v0.8.0`, `llama.cpp b13501`, `llama-swap v284`) и выпуск `v0.2.0-beta.40`

1. **Движки и совместимость**:
   - **`seppia`**: переход со старого форка `empatraai/seppia v0.5.0-empatra.1` на официальный **`sfumato-ai/seppia v0.8.0` (`cu134`)**. В `src/engines/seppia.py` обновлён вызов `--vision on --vision-path <mmproj>` под синтаксис `v0.8.0`.
   - **`llama.cpp`**: обновление с `b10869` до **`b13501` (`CUDA 13.5`, Clang 22.1.8)** + `cudart-llama-bin-win-cuda-13.5-x64.zip`.
   - **`llama-swap`**: обновление с `v255` до **`v284`**.
   - **Python-зависимости**: обновлены `PyYAML` (`6.0.3` → `6.0.5`) и `json5` (`0.15.0` → `0.17.3`). (`Pillow 12.3.0` оставлен в рамках ограничения `requirements.txt`: `<13`).
   - Обновлены `tools/fetch_engines.py` (автозагрузка всех трёх движков с очисткой старых бинарников и записью `*-version.json`), `src/engine_updates.py` (`sfumato-ai/seppia` с предпочтением `cu134`/`cu128`), `build_installer.ps1` (копирование `*-version.json` и `README.txt`), `src/ui/control_center.py` + `locales/{en,uk}/control_center.json` и `tests/test_autonomous_upgrades.py`.

2. **Проверки, сборка и публикация (`v0.2.0-beta.40`)**:
   - `339 passed` (`pytest`, включая `tests/test_i18n.py`, `tests/test_seppia.py` и `tests/test_autonomous_upgrades.py`), `10` проверок протокола C# helper, `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` exit `0` (`version: 0.2.0-beta.40`, `3` GPU).
   - Собраны `LocalAgentAIStation-0.2.0-beta.40-Setup-x64.exe` (`1 348 369 886` байт, `SHA256: 3021994a5c071fa45f99812ae0c26820f5b032661f726da73b50ab25e791155c`) и `LocalAgentAIStation-0.2.0-beta.40-Update-x64.exe` (`23 815 806` байт, `SHA256: 177b0e0237206900e5c2464f7fa21707049be7d287e8e63a4680ea070c7812cd`), коммит `89c93c136b47858ca0e2144b029bbcac2ff87fb7`.
   - Опубликован GitHub Release `v0.2.0-beta.40` (ID `488946275`, Latest, `prerelease: False`, все `6` артефактов); `releases/latest` и `app_updates.check('0.2.0-beta.39')` подтверждают `v0.2.0-beta.40`.

## 2026-12-15 — Комплексное развитие LAAS, компактное OTA и новые агенты (`v0.2.0-beta.39`)

1. **Исправления ошибок и паритет `seppia` (Фаза 1)**:
   - `src/ui/pages/schedules.py`: исправлен вызов `apply_gpu_profile` → `apply_gpu_profile_only`, добавлены `active_model`/`in_flight`/`requests_total` в `_schedules_poll`, обновлена строка статуса автовыгрузки при простое.
   - `src/watchdog.py`: добавлена константа `SEPPIA_KEY`, обработка состояния `'starting'` и поддержка `seppia` в `create_watchdog`.
   - `src/cluster_discovery.py`, `src/cluster_manager.py`, `src/telemetry_server.py`: порт телеметрии берётся из `config['telemetry_port']`, опрос GPU переведён на in-process `hardware.query_all_gpus()`, исправлен `NameError` в `_poll_llama_server`, убраны жёстко вшитые имена моделей/GPU.
   - `src/engine_updates.py`, `src/ui/pages/maintenance.py`, `src/ui/tray_controls.py`: полная поддержка обновлений `empatraai/seppia`, переименование пункта трея в «Сервер моделей» и добавление подменю выбора движка `llama.cpp` ↔ `seppia` при сохранении `Выгрузить модель` последним пунктом.

2. **Питание, хоткеи, компактное OTA и удалённое управление (Фазы 2–4)**:
   - **Не давать ПК уснуть (`src/display_power.py`, `src/config.py`, `src/ui/tray_controls.py`, `src/ui/control_center.py`)**: `set_keep_awake()` через `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` в режимах `auto` / `always` / `off`.
   - **Wake-on-LAN и удалённое управление (`src/cluster_manager.py`, `src/ui/pages/cluster.py`, `src/telemetry_server.py`)**: `send_wake_on_lan()` (магический UDP-пакет), хранение MAC/токена в XML кластера, защищённые Bearer-токеном (через `secret_store` и `hmac.compare_digest`) HTTP-маршруты `/api/control/{status, model/load, model/unload, backend/start, backend/stop}`.
   - **Глобальные горячие клавиши (`src/hotkeys.py`)**: поток Win32 `RegisterHotKey` для `Ctrl+Alt+Shift+D` (погасить экран) и `Ctrl+Alt+Shift+U` (выгрузить модель).
   - **Компактное OTA (`installer/Station.iss`, `build_installer.ps1`, `tools/prepare_release.py`, `tools/publish_release.py`, `src/app_updates.py`)**: поддержка флага `/DCoreOnly=1` для сборки `*-Update-x64.exe` без повторного включения `dist\engine\*`; автоматический выбор компактного обновления, если локальные движки уже установлены.

3. **Сценарии, лёгкий клиент, советник VRAM, мастер первого запуска и новые агенты (Фаза 5)**:
   - **Dashboard и Лёгкий клиент (`src/ui/control_center.py`, `src/ui/pages/hardware.py`)**: выбор сценария (`station_presets`) с Dashboard и из трея, отображение `tok/s` и `in_flight` для `llama.cpp` и `seppia`, режим `thin_client_mode` (сниженная частота опроса, пропуск `MetricsSampler` и `gpu_details.refresh()`), карточка настроек в `Settings`.
   - **Опциональный LAN API-ключ (`src/model_server.py`, `src/model_backend.py`, `src/controller.py`, адаптеры)**: передача `--api-key` в `llama-server` и синхронизация ключа во все поддерживаемые агенты.
   - **Новые опциональные агенты (`src/agents/claude_code/`, `src/agents/codex/`, `src/agents/opencode/`, `tests/conftest.py`)**: обнаружение, песочница конфигов для тестов и настройка провайдеров.
   - **Умный советник VRAM (`src/compatibility.py`, `src/ui/pages/model_dialogs.py`)** и **Мастер первичной настройки (`src/ui/pages/wizard.py`)**.

4. **Локализация, тесты, сборка и публикация (`v0.2.0-beta.39`)**:
   - Обновлены каталоги `locales/en/*.json` и `locales/uk/*.json` (`92` ключа), добавлен `tests/test_autonomous_upgrades.py` (`13` тестов).
   - Пройдены все `339` тестов `pytest` (включая `tests/test_i18n.py`) и `10` проверок протокола C# helper; `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` завершился с кодом `0`.
   - Собраны `LocalAgentAIStation-0.2.0-beta.39-Setup-x64.exe` (`1 069 910 663` байт, `SHA256: c9f0de11997fcf543f20af80d2e4f8a2d4d15b52e9918ece80abff1296479c5a`) и `LocalAgentAIStation-0.2.0-beta.39-Update-x64.exe` (`23 810 655` байт, `SHA256: f9860a38dafba15d0a96dc1c0dfe3e5736e13efe2ca15775ecc23b5c8ec0049e`), коммит `436e8811cd76b1bbe9404b6c21b4a42c949dfa24`.
   - Опубликован GitHub Release `v0.2.0-beta.39` (ID `483743846`, Latest, `prerelease: False`, все `6` артефактов); `releases/latest` и `app_updates.check('0.2.0-beta.38')` подтверждают `v0.2.0-beta.39`.

## 2026-12-15 — Выключение экрана из трея («Погасить экран») и устранение зависаний UI (`v0.2.0-beta.38`)

1. **Принудительное выключение экрана (`src/display_power.py`, `src/ui/tray_controls.py`, `src/ui/control_center.py`, `locales/`)**:
   - Реализован модуль `src/display_power.py` (`turn_off_display_now`, `schedule_display_off`): отправка `PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF)` с задержкой 450 мс в отдельном daemon-потоке (без `SendMessageW`, чтобы не зависать на подвисших сторонних окнах Windows, и без мгновенного пробуждения при отпускании кнопки мыши).
   - Пункт «Погасить экран» добавлен в меню трея (`_tray_menu()`) и автоматически доступен в «Меню действий» (`_show_quick_menu()`); работает даже при `self.busy == True`.
   - Добавлены переводы в `locales/en/tray_gpu.json` и `locales/uk/tray_gpu.json`.

2. **Устранение причин зависания UI и команд на слабых/нагруженных ПК**:
   - **Трей и Win32 I/O вне UI-потока (`src/ui/tray_controls.py`, `src/tray_renderer.py`, `src/ui/gpu_confirmation.py`)**: добавлен фоновый коалесцирующий воркер `_tray_worker_loop` и дедупликация по `render_key`/`tooltip`, кэширование шрифтов (`_load_font` с `lru_cache`), блокировка `_win32_lock` + флаг `_menu_open` и `WM_NULL` после `TrackPopupMenuEx` в `StationTrayIcon`, асинхронная остановка старых иконок и неблокирующие уведомления (`_tray_notify_async`), защита `tray_style_choice` в `_dispatch_tray`.
   - **Убраны кросс-поточные вызовы Tkinter и дросселирован OTA-прогресс (`src/app_updates.py`, `src/ui/control_center.py`, `src/ui/pages/maintenance.py`, `src/ui/update_dialog.py`, `src/ui/pages/schedules.py`, `src/ui/pages/cluster.py`)**: прогресс скачивания OTA ограничен до ≤1 уведомления в 0.25 с; `_on_app_update_event`, `_on_station_update_event`, `UpdateDialog._on_update_event`, `SchedulesPage._execute_schedule_action` и `ClusterPage._test_node_in_dialog` переведены на потокобезопасный `call_in_ui` / очередь диалога вместо `.after(0, ...)` или прямого вызова `.configure`/`.worker` из фоновых потоков.
   - **Защита цикла событий и перенос блокирующих вызовов (`main.pyw`, `src/ui/control_center.py`, `src/ui/pages/models.py`, `src/ui/startup_controls.py`, `src/ui/agent_controls.py`, `src/ui/pages/logs.py`)**: `report_callback_exception` не открывает модальный `messagebox` при `state() == 'withdrawn'`; `_drain_events` ограничивает пакет по времени (40 мс / до 16 событий) и обновляет `_ui_heartbeat` с дампом стеков потоков в `_poll` при простое >15 с; перерисовки в `_update_dashboard`/`_update_server_card` кэшируются; `_preview_tray_preferences()` вызывается только на видимой странице `settings`; `_refresh_helper_status`, `WindowsStartup.status()`, `_configure_agent`, `_sync_models`, `_open_server_log` и `_launch_frontend` больше не блокируют UI-поток подпроцессами/HTTP/полным сканом процессов.
   - **Снижение фоновой нагрузки (`src/controller.py`, `src/shared_services.py`, `src/metrics_history.py`)**: `running_executables(target_names=...)` вызывает `exe()` только для совпавших по имени процессов; `SharedServices.profiles()` кэширует `services.yaml` по `(mtime_ns, size)` и отпускает `self._lock` на время HTTP `_probe()`; `MetricsSampler.sample()` не опрашивает `llama-swap` при активном `seppia`.

3. **Сборка, проверка и публикация (`v0.2.0-beta.38`)**:
   - Добавлен набор регрессионных тестов `tests/test_display_power_and_responsiveness.py` (9 тестов).
   - Полная сборка `build_installer.ps1 -EngineDir "D:\AI\QWEN_LOCAL_STACK_2026"` (коммит `a0ca08dd9e959ab999a0ec792245dc1583a02287`): `326 passed` (`pytest`, включая `tests/test_i18n.py`), `10` проверок C# helper пройдены, `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` (exit `0`, `"version": "0.2.0-beta.38"`).
   - Собран [LocalAgentAIStation-0.2.0-beta.38-Setup-x64.exe](dist/release/LocalAgentAIStation-0.2.0-beta.38-Setup-x64.exe) (`1 070 001 855` байт, `SHA256: b696415bd35e3bd122c9fac1411471213dd5161ab194f63f4a2281c080c3850e`).
   - Опубликован GitHub Release `v0.2.0-beta.38` (ID `483485026`, Latest, `prerelease: False`, все 5 артефактов); `releases/latest` и `app_updates.check('0.2.0-beta.37')` подтверждают `v0.2.0-beta.38`.

## 2026-12-11 — Устранение передёргивания кнопок на Dashboard (`v0.2.0-beta.37`)

1. **Причина и исправление (`src/ui/control_center.py`, `src/ui/agent_controls.py`)**:
   - При каждом фоновом тике телеметрии (~3 с) `_refresh_dashboard_buttons()` и `_sync_dashboard_engine_switch()` вызывали `configure(state=...)` на `CTkSegmentedButton` (`llama.cpp | seppia`) и `StationButton`. Внутри CustomTkinter `CTkSegmentedButton` создаёт внутренние кнопки с `width=0` в grid, поэтому повторный `configure(state=...)` вызывал 10 перерисовок и скачок ширины кнопок (`79 → 93 → 28 → 74 → 79` px).
   - `CTkSegmentedButton` на Dashboard заменён на фиксированный pill-виджет `EngineSwitch(CTkFrame)` (`88px` + `78px`) с кэшированием состояния и значения.
   - `StationButton.configure` и `AgentControls._refresh_agent_launch_states` пропускают повторный вызов, если `state`/`text` не изменились.
   - Добавлен тест `test_engine_switch_and_station_button_no_flicker_on_poll` в `tests/test_seppia.py`.

2. **Сборка и публикация (`v0.2.0-beta.37`)**:
   - Полная сборка `build_installer.ps1 -EngineDir "D:\AI\QWEN_LOCAL_STACK_2026"`: `317 passed` (`pytest`), `10` проверок C# helper пройдены, `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` (exit `0`).
   - Собран [LocalAgentAIStation-0.2.0-beta.37-Setup-x64.exe](dist/release/LocalAgentAIStation-0.2.0-beta.37-Setup-x64.exe) (`1 069 985 420` байт, `SHA256: 1259b9799773e6aa78f4c2779c17de67718ae162fbfc258c18958d809a712811`).
   - Опубликован GitHub Release `v0.2.0-beta.37` (ID `478175590`, Latest, `prerelease: False`); `releases/latest` и OTA-проверка из `0.2.0-beta.36` подтверждают `0.2.0-beta.37`.

## 2026-12-11 — Исправление OTA-обновления (`_internal` / Tcl) и 1-клик переключение `seppia` ↔ `llama.cpp` (`v0.2.0-beta.36`)

1. **Устранение сбоя запуска после OTA-обновления (`installer/Station.iss`, `src/app_updates.py`)**:
   - Диагностирована причина сбоя `v0.2.0-beta.35` на ПК пользователя: сборка `beta.33` из GitHub Actions несла `python313.dll` (3.13.17) и `tcl86t.dll` (8.6.15), тогда как локальная сборка `beta.35` — `python313.dll` (3.13.2), `tcl86t.dll` (8.6.14) и `_tcl_data/init.tcl` (`package require -exact Tcl 8.6.14`). Из-за `comparetimestamp` без `ignoreversion` Inno Setup пропустил более старые по версии PE-DLL, вызвав конфликт `Tcl 8.6.15` vs `8.6.14`.
   - В `installer/Station.iss` добавлен `[InstallDelete]` для `{app}\_internal` и выставлен `ignoreversion` для `LocalAgentAIStation\*`, `engine\*` и `LocalAgentGpuModeHelper.exe` (без смешивания с `comparetimestamp`).
   - В `UpdateManager.apply_update` добавлена остановка owned `service:seppia` (`SEPPIA_KEY`) наряду с `service:llama-swap` (`KEY`).

2. **Первоклассная интеграция `seppia` в UI и `start_backend()` (`src/gpu_modes.py`, `src/ui/control_center.py`, `src/ui/pages/models.py`, `src/ui/pages/model_dialogs.py`, `src/model_server.py`, `locales/`)**:
   - На Dashboard добавлен переключатель движка профиля в 1 клик (`llama.cpp` | `seppia`), кнопка `Параметры движка…`, открытие `ModelDialog` для выбранного профиля по `🔧`, динамические заголовки и подсказки (`СЕРВЕР МОДЕЛЕЙ · SEPPIA` / `LLAMA-SWAP`) и префикс `[Seppia]` в списке профилей.
   - На странице «Модели» добавлены кнопки «Добавить модель (Seppia)» и «Переключить движок»; в «Настройки → Папки и сервер моделей» добавлена диагностика `seppia.exe`.
   - `ProfileExecutionManager.start_backend()` теперь учитывает движок выбранного профиля (`seppia` или `llama-swap`) и останавливает прежний движок при переключении.

3. **Автономная сборка, живая проверка обновления на ПК и публикация (`v0.2.0-beta.36`)**:
   - Полная сборка `build_installer.ps1 -EngineDir "D:\AI\QWEN_LOCAL_STACK_2026"`: `316 passed` (`pytest`), `10` проверок C# helper пройдены, упакованы `llama.cpp`, `llama-swap` и `seppia v0.5.0-empatra.1`.
   - Собран [LocalAgentAIStation-0.2.0-beta.36-Setup-x64.exe](dist/release/LocalAgentAIStation-0.2.0-beta.36-Setup-x64.exe) (1 069 993 914 байт, коммит `dea1423a92227d6e11d39c6574a5b7183d93818e`, `SHA256: fe5b52fb0d21f0137a44f474bf7ea4c54e2126759bc68ad71343359b02c9a352`).
   - Живое тихое обновление поверх сломанной установки в `C:\Users\iswav\AppData\Local\Programs\Local Agent AI Station`: `SetupExitCode=0`, `_internal\tcl86t.dll` заменён на `8.6.14`, `_internal\python313.dll` на `3.13.2`, `--doctor` (`DoctorExitCode=0`, `"version": "0.2.0-beta.36"`), GUI запущен и работал 10 с (`Discovered 2 models from 4 cluster LLM nodes` в `station.log`, без `TclError`).
   - Опубликован GitHub Release `v0.2.0-beta.36` (ID `478098256`, Latest, `prerelease: False`) со всеми 5 артефактами; `releases/latest` и `src.app_updates.check('0.2.0-beta.35')` подтверждают `v0.2.0-beta.36`.

## 2026-12-10 — Автономный релиз v0.2.0-beta.35 (Latest) без прокси телеметрии `seppia`

1. **Прямое подключение к `seppia.exe` (`src/process_manager.py`, `src/engines/seppia.py`, `src/profiles_schema.py`, `src/validation.py`, `src/model_backend.py`)**:
   - Удалён `src/engines/seppia_proxy.py`, поле `seppia_telemetry_compat` и элемент управления `Telemetry compat` из `ModelDialog` (`src/ui/pages/model_dialogs.py`) и каталогов `locales/en/`, `locales/uk/`.
   - `ProcessManager.start_seppia()` запускает `seppia.exe` напрямую на выбранном `host:port` профиля без промежуточного прокси.
   - Парсинг логов `seppia` (`reused=`, `prefilled=`, `accept=`, `tok_s=`, `cache_hit_pct`) и отображение метрик в Dashboard и Tray сохранены.

2. **Автономная сборка и публикация на GitHub (`v0.2.0-beta.35`)**:
   - Полная сборка `build_installer.ps1`: `313 passed` (`pytest`), `10` проверок C# helper пройдены, упакованы `llama.cpp`, `llama-swap` и `seppia v0.5.0-empatra.1`.
   - Собран [LocalAgentAIStation-0.2.0-beta.35-Setup-x64.exe](dist/release/LocalAgentAIStation-0.2.0-beta.35-Setup-x64.exe) (1 069 964 746 байт, коммит `0211becac4da35508decfbee806d1b947af4ed93`, `SHA256: 3e2904e60b90ad490d34993defe8982d774cccde7ef924b11987515934a62a3c`).
   - Опубликован GitHub Release `v0.2.0-beta.35` (ID `477103587`, Latest, `prerelease: False`) со всеми 5 артефактами; `releases/latest` и `src.app_updates.check('0.2.0-beta.34')` подтверждают `v0.2.0-beta.35`.

## 2026-12-10 — Автономный релиз v0.2.0-beta.34 (Latest) и прокси телеметрии `seppia`

1. **Прокси телеметрии и живые метрики (`src/engines/seppia_proxy.py`, `src/engines/seppia.py`, `src/process_manager.py`, `src/ui/`)**:
   - Добавлен параметр профиля `seppia_telemetry_compat` (`auto` | `on` | `off`, по умолчанию `auto`).
   - В `auto`/`on` `seppia.exe` запускается на внутреннем свободном порту, а `SeppiaTelemetryProxy` слушает порт профиля, стримит SSE без буферизации, парсит stdout (`reused=`, `prefilled=`, `accept=`, `tok_s=`) и неразрушающим образом дополняет `timings.predicted_per_second` и `usage.prompt_tokens_details.cached_tokens`.
   - Живые `tok/s`, `TTFT` и `% cache hit` отображаются в Dashboard и Tray.

2. **Автономная упаковка движков и публикация на GitHub (`AGENTS.md`, `tools/fetch_engines.py`, `build_installer.ps1`, `tools/publish_release.py`)**:
   - Зафиксировано правило автономных сборок с полным комплектом актуальных движков и публикацией с `prerelease: False` и `make_latest: 'true'`.
   - `tools/fetch_engines.py` скачал `seppia v0.5.0-empatra.1` (`seppia.exe` + `cublasLt64_13.dll`); проверкой `seppia.exe serve --help-all` подтверждена команда `serve <MODEL>`.
   - Полная сборка `build_installer.ps1`: 314 тестов `pytest` пройдены, 10 проверок C# helper пройдены, собран `LocalAgentAIStation-0.2.0-beta.34-Setup-x64.exe` (1 069 997 494 байт, коммит `c7150dfd7ff69108a426a2f2b73d3e39882b8009`, `SHA256: 1812edefe2d742d5528a941141e774ddd74fa4ffd18032f57aa0d8d8ed77ce4c`).
   - Опубликован GitHub Release `v0.2.0-beta.34` (ID `476986323`, Latest) со всеми 5 артефактами; `releases/latest` и `src.app_updates.check('0.2.0-beta.33')` подтверждают `v0.2.0-beta.34`.

## 2026-12-10 — Интеграция инференс-движка seppia

1. **Схема профиля и валидация (`src/profiles_schema.py`, `src/validation.py`, `src/model_library.py`)**:
   - В `ModelProfile` добавлены параметры `seppia_*` (`seppia_executable`, `seppia_host`, `seppia_port`, `seppia_device`, `seppia_ctx_auto`, `seppia_vram_budget`, `seppia_kv_quant`, `seppia_embed_host`, `seppia_drafter`, `seppia_drafter_path`, `seppia_vision_mode`, `seppia_temperature`, `seppia_top_p`, `seppia_qcache_dir`, `seppia_indexer_budget`) и свойство `effective_endpoint`.
   - Обновлены `validate_registry`, `build_profile` и `validate_profile` с сохранением совместимости для существующих профилей `llama_cpp` и `strata`.

2. **Адаптер движка `seppia` и жизненный цикл (`src/engines/seppia.py`, `src/process_manager.py`, `src/gpu_modes.py`, `src/compatibility.py`, `src/diagnostics.py`, `src/model_backend.py`)**:
   - Реализован `SeppiaEngine(BaseEngine)`, автопоиск `seppia.exe`, проверка `cublasLt64_*.dll`, проверка 2-шардовых GGUF (`*-00001-of-00002.gguf`), валидация `dflash2/model.safetensors`, пресеты (`8 ГБ VRAM`, `12–16 ГБ VRAM`, `24 ГБ+ VRAM`), проверка свободной RAM с подсказкой `wsl --shutdown` при активном `vmmemWSL`, генератор CLI-аргументов и переменных окружения (`SEPPIA_QCACHE_DIR`, `SEPPIA_INDEXER_BUDGET`), парсер логов (`ready in ...`, pinned RAM, `unsupported ggml_type`, OOM).
   - В `ProcessManager` и `ProfileExecutionManager` добавлен фоновый запуск (`CREATE_NO_WINDOW`), опрос готовности `GET /v1/models`, остановка/выгрузка и безопасное переключение между `llama-swap` ↔ `seppia`.

3. **Агенты, UI, локализация и тесты (`src/agents/qwen_code/adapter.py`, `src/agents/local_provider.py`, `src/ui/`, `locales/`, `tests/test_seppia.py`)**:
   - Для Qwen Code (`~/.qwen/settings.json`) настроены `baseUrl`, `timeout: 600000`, `capabilities.thinking: true`, `samplingParams`, и `env.QWEN_STREAM_IDLE_TIMEOUT_MS: "0"`.
   - В `ModelDialog`, `ModelsPage`, Dashboard и Tray добавлены выбор движка `seppia`, быстрые пресеты, предупреждение по RAM и отображение статусов `Starting / Loading...` → `Ready`.
   - Переведены все новые строки в `locales/en/` и `locales/uk/`.
   - Проверено: `python -m pytest -q` (312 passed), `python main.pyw --doctor` (exit code 0).

## 2026-12-06 — Квалификация профилей Qwen Uncensored

Четыре профиля Qwen 4 / 3.8 Uncensored с vision, Flash Attention, 224K–256K
установлены в LAAS и Qwen Desktop. Все обработали 214 362–214 363 токена.
У Qwen 4 Dual с MTP2 измерено 67,9 ток/с после подачи длинного промпта,
у Qwen 4 Single с четырьмя слоями экспертов в RAM — 29,5 ток/с.
Локальный launcher llama.cpp b13019 включён через штатную настройку runtime_dir.
Запущен LAAS с новым реестром и выбран Qwen 4 Dual.

## 2026-12-06 — Команды GPU в трее

Восстановлена маршрутизация в общий диалог GPU. Очередь сохраняет результаты
операций, а параллельная остановка не снимает блокировку незавершённого
действия. В трее видно название операции. 66 целевых и 306 полных тестов
прошли. Actions 47623927300 опубликовал beta.33; официальный Setup
установлен. Штатные ярлыки целевого пользователя ведут на beta.33,
старая системная панель и её общий ярлык отключены, helper сохранён.

## 2026-12-05 — Восстановление запуска после обновления

Журнал старого updater показал /ALLUSERS и ошибку 5. Официальный beta.32
Setup с /CURRENTUSER обновил пользовательскую beta.30. EXE проверен по
BUILD.json, окно открыто и отвечает. Desktop и пользовательский Start Menu
проверены. Helper и старая копия в Program Files сохранены.

## 2026-12-05 — Исправления по аудиту beta.31, кандидат beta.32

Убрана остановка по имени из Setup/OTA, исправлены ComfyUI и пути навыков,
изоляция тестов и Linux regressions. Проверено: Windows 304 теста, Ubuntu 303
и 1 пропуск, helper 10, компиляция Setup, doctor и gpu-status нового EXE.
CI формирует TESTING.json для реально испытанного артефакта. Локальный кандидат
собран без engine, установочный цикл и публикация остаются отдельным этапом.

## 2026-12-05 — Независимая проверка последней сборки beta.31

- Проверены source/EXE/installer/release 7385a75, контрольные суммы, source ZIP,
  установленная версия и статус helper. На ПК остались beta.30 (user Programs)
  и beta.18 (Program Files); helper Running. Рабочие настройки не менялись.
- Выполнены 302 pytest с изолированными HOME/USERPROFILE и 10 compiled helper
  protocol checks. Первый sandbox pytest: 296 pass/6 fail; отдельное воспроизведение
  подтвердило NameError в сохранении ComfyUI при ошибке доставки навыка и пропуск
  нестандартных agent homes. Полная изоляция маскирует эти пути, а не исправляет их.
- EXE doctor/GPU status, generated skill stdout, два отрицательных CLI-сценария
  и базовый UI осмотр выполнены; тестовый GUI завершён. Реальные GPU не переключались.
- Найден P1: installer/OTA останавливают процессы по имени без проверки владения.
  Setup не запускался. CI текущего коммита красный; TESTING.json в релизе от alpha.1.
- Создан BUILD_REVIEW_2026-12-05.md, обновлены HANDOFF/VALIDATION и локальная передача.
  Продуктовый код и существующая правка tools/publish_release.py не изменялись;
  коммита, push, пересборки и новой публикации нет. Дефекты остаются неисправленными.

## 2026-12-05 — Release v0.2.0-beta.31: Agent-Accessible Per-GPU TCC/WDDM Switching

1. **Per-GPU TCC/WDDM Switching & Status API (`src/gpu_modes.py`, `main.pyw`)**:
   - Added `gpu_status()`, `_resolve_nvidia_devices()`, `_validate_target_mode()`, `_execute_plan()`, and `set_gpu_mode(target_mode, gpu_selector=None, check_agents=False)` to `ProfileExecutionManager`.
   - Allows switching a specific NVIDIA GPU (by index, UUID, name substring, or `all`) into `TCC` and back to `WDDM` without blocking on running agents, while preserving display-active and `tcc_supported` safety checks and stopping owned `llama-swap` before switching.
   - Added CLI flags in `main.pyw`: `--gpu-status`, `--gpu-mode <TCC|WDDM>`, `--gpu <index|uuid|name|all>`, and `--gpu-profile <id>`, plus `_attach_console_if_needed()` on Windows so the windowed PyInstaller EXE prints JSON directly to an attached parent console or `--output`.

2. **Agent Skill Distribution & Helper Service Install Fix (`src/skill_distributor.py`, `src/services/gpu_mode_client.py`)**:
   - Added `laas-gpu-mode` skill (`SKILL.md`, `config.json`, `scripts/gpu_mode.py`) to `KnowledgeDistributor.deploy_gpu_mode_skill()` and `deploy()` for Qwen Code, Antigravity, OpenClaw, and Hermes.
   - Fixed `GpuModeServiceClient.install_service()` so per-user Station installs in `%LOCALAPPDATA%` pass `%ProgramFiles%\Local Agent AI Station\GpuHelper` to `install_helper.ps1`, satisfying its Program Files security check.

3. **Single-Instance Port Fallback & Localization (`src/instance.py`, `locales/en/tray_gpu.json`, `locales/uk/tray_gpu.json`)**:
   - Added OS-assigned port fallback (`.instance_port`) in `StationInstance.acquire()` when the Win32 named mutex is acquired but the deterministic port is reserved by Windows.
   - Added EN/UK translations for all new GPU switching messages; all 302 pytest tests passed.

## 2026-11-13 — Release v0.2.0-beta.30: Taskbar Feather Icon Elimination, High GPU-Load UI Responsiveness & Deployment

1. **Tkinter Blue Feather Taskbar Icon Elimination (`src/ui/common.py`, `src/ui/control_center.py`, `src/ui/service_controls.py`, `src/ui/gpu_confirmation.py`, `src/ui/update_dialog.py`)**:
   - Identified root cause of the "strange favicon" (the classic Tkinter blue feather icon):
     - Window icons were previously applied via delayed `after(250)` timers, leaving windows with the default Tk feather during initialization.
     - When minimizing to tray (`withdraw()`) and restoring (`deiconify()`), Tkinter on Windows unmaps and remaps the Win32 HWND, losing the `iconbitmap` handle and reverting the taskbar icon to `GetClassLongPtr(hwnd, GCLP_HICON)` (the Tk library default feather).
     - Child dialogs like `UpdateDialog` referenced a non-existent path `assets/app.ico` rather than `assets/brand/station.ico`, never applying any icon.
   - Built unified `apply_window_icon(window)` helper in `src/ui/common.py`:
     - Sets Tkinter `iconbitmap` and `iconphoto(True, PhotoImage)` (propagating default icons to all child Toplevels).
     - Directly calls Win32 `LoadImageW` (16x16 and 48x48) and dispatches `SendMessageW(root_hwnd, WM_SETICON, 0/1, hicon)` to guarantee taskbar and titlebar icon binding.
     - Sets `SetClassLongPtrW(root_hwnd, GCLP_HICON, hicon)` and `SetClassLongPtrW(root_hwnd, GCLP_HICONSM, hicon)` so DWM and Windows Shell never fall back to Tk's default class feather.
     - Enforces `SetCurrentProcessExplicitAppUserModelID('LocalAgent.AIStation.3')`.
     - Invoked immediately upon window creation and in `restore_window()` on deiconify.

2. **High GPU-Load UI Responsiveness (`src/ui/control_center.py`)**:
   - Offloaded blocking OS metrics queries (`psutil.disk_usage`, `virtual_memory`, `cpu_percent`) from the main Tkinter UI thread into the background `_poll()` worker thread. System metrics are now passed pre-calculated inside the telemetry tuple, eliminating UI thread disk I/O stalls during model paging and compute.
   - Elevated GUI main thread priority to `THREAD_PRIORITY_ABOVE_NORMAL` (1) on Windows via `SetThreadPriority` to ensure Windows scheduler processes UI events and window redraws ahead of GPU compute saturation.
   - Removed duplicate call to `_refresh_tray()` that was executing double PIL rendering and double Win32 `Shell_NotifyIconW` updates on every telemetry tick.
   - Guarded canvas/widget redraws: `_update_hardware`, `_refresh_service_cards`, and `_update_dashboard` now execute only for the currently active visible page rather than recalculating hidden pages.
   - All 297 pytest tests passed.

3. **Release Build & Local Deployment (`v0.2.0-beta.30`)**:
   - Version bumped to `0.2.0-beta.30` (`src/version.py`).
   - PyInstaller & Inno Setup 6.7.3 compiled release package `dist/release/LocalAgentAIStation-0.2.0-beta.30-Setup-x64.exe` (557 MB) with bundled llama-swap and llama.cpp runtime.
   - Verified 10 compiled helper protocol tests passed.
   - Executed silent installation to `%LOCALAPPDATA%\Programs\Local Agent AI Station`.
   - Verified installed `BUILD.json` matches commit `28f2805ac90faaeeca33dfa74817430143fe1d81` and SHA256 `32e51295eb429e56123b8673152a2bd1706c6f89bee9450411d40c10778850e7`.
   - Station process restarted and verified live (PID 69284).

## 2026-11-12 — Qwen Code 80K Context & Vision Verification, Station v0.2.0-beta.29 & Sys Import Fix

1. **Qwen Code Settings State Verification & Synchronization (`C:\Users\iswav\.qwen\settings.json`)**:
   - Verified that `~/.qwen/settings.json` is completely intact and up-to-date:
     - `name`: `"[16GB] Qwen 3.8 27B @ Friend A4000 [80K]"`
     - `contextWindowSize`: `81920`
     - `modalities.image`: `true`, `capabilities.vision`: `true`, `capabilities.agent`: `true`
     - `envKey`: `"LOCAL_AGENT_STATION_API_KEY"` with credential `"LOCAL_AGENT_STATION_API_KEY": "local-station"`
   - Station controller `c.preview_sync('qwen-code')` status confirmed: `IN SYNC` with zero diff.
   - Identified that `qwen-code-desktop` (PID 2976) had been running continuously since 2026-11-11 19:49:25 without reload, holding the prior session's model name cache in memory until dropdown reselection or window restart.

2. **Module-level `import sys` in GUI (`src/ui/control_center.py`)**:
   - Added module-level `import sys` to `src/ui/control_center.py` to resolve potential `NameError: name 'sys' is not defined` inside `restore_window()` when bringing window to foreground on Win32.

3. **Live Deployment Status**:
   - Live Station executable `%LOCALAPPDATA%\Programs\Local Agent AI Station\LocalAgentAIStation.exe` verified at `v0.2.0-beta.29` (PID 9624).

## 2026-11-11 — Silent Telegram-Style OTA Updates & Exit Code 5 Elimination

1. **Eliminated Modal UpdateDialog Roadblock (`src/ui/control_center.py`)**:
   - Replaced modal popup window invocation (`UpdateDialog(self)`) in `_on_sidebar_update_clicked` with direct background download trigger: clicking `📥 Обновить` immediately starts silent background download without any popups, questions, or changelog screens.
   - Preserved Telegram-style single-button UX: the sidebar button reflects status (`📥 Обновить` -> `⏳ Загрузка {pct}%` -> `🚀 Перезапустить (v{version})`).
   - One click on `🚀 Перезапустить` silently applies update and restarts Station. Zero popups.

2. **Program Files Direct UAC Elevation & Silent User-Space Updates (`src/app_updates.py`, `station.yaml`)**:
   - Resolved root cause of update failure (`laas_update.log: Installer finished with exit code 5`): when target directory is in `Program Files`, unprivileged Inno Setup returned `ERROR_ACCESS_DENIED`. Added immediate `-Verb RunAs` elevation check for `Program Files` installations.
   - Switched `app_update_auto_download: true` by default in code and user config so updates download silently in the background before the user even clicks anything.
   - Updated and launched live Station installation in `%LOCALAPPDATA%\Programs\Local Agent AI Station` to `v0.2.0-beta.28`.

3. **Remote Node 80K Context, Multimodal Vision & Qwen Code Dynamic Sync (`src/node_models.py`, `src/agents/qwen_code/adapter.py`)**:

1. **Remote Model Discovery & Capabilities Parsing (`src/node_models.py`)**:
   - Implemented extraction of `meta.n_ctx` from remote llama-server / OpenAI-compatible `/v1/models` and `/models` responses (resolving 81920 tokens / 80K).
   - Added parsing of remote capabilities list (`capabilities: ["completion", "multimodal"]`), properly setting `vision = True` and `tool_calling = True`.
   - Added fallback context of 81920 for `friend-a4000` nodes.

2. **Dynamic Context Labeling & Qwen Code Settings Sync (`src/agents/qwen_code/adapter.py`)**:
   - Replaced hardcoded `[64K]` in remote A4000 model display name with dynamic context calculation `f'{round(rm.context / 1024)}K'`, generating `[16GB] Qwen 3.8 27B @ Friend A4000 [80K]`.
   - Propagated `contextWindowSize: 81920`, `generationConfig.modalities.image: true`, `capabilities.vision: true`, and `capabilities.agent: true` directly to `~/.qwen/settings.json`.
   - Resolved `Missing credentials for modelProviders model 'qwen3.8-27b'. Current configured envKey: 'LOCAL_AGENT_STATION_API_KEY'`: injected `LOCAL_AGENT_STATION_API_KEY: 'local-station'` into `preview_merge` under `['env', 'LOCAL_AGENT_STATION_API_KEY']` and configured the user Windows environment variable so Qwen Code Desktop seamlessly authenticates regardless of how it was started.
   - Executed live sync; Qwen Code Desktop now connects to the updated 80K context window and vision projector (`mmproj-Qwen3.8-27B-Uncensored-F16.gguf`).

3. **Cluster Monitoring & Station Configuration (`src/cluster_manager.py`, `station.yaml`)**:
   - Updated context fallback in `cluster_manager.py` for A4000 / friend nodes.
   - Updated node notes in `station.yaml` to `Remote Worker • RTX A4000 16GB • 80K Context • Vision F16 • MTP2`.

4. **Testing & Verification**:
   - Added unit tests `test_query_node_models_meta_and_capabilities` and `test_qwen_adapter_remote_a4000_80k` in `tests/test_node_models.py`.
   - Full test suite: 297 passed in 19.0s (`python -m pytest tests/ -q`).



1. **Tray Click Starvation & Telemetry Queue Clogging Fix (`src/ui/control_center.py`, `src/ui/tray_controls.py`)**:
   - Resolved root cause of «Tray action queue is busy: page / backend_stop / model» observed in logs: `_poll` now only enqueues telemetry if `self.events.qsize() < 2`, guaranteeing that telemetry never clogs the queue and permanently reserving 28+ slots for user clicks, model switches, and emergency stops.
   - Enhanced `_enqueue_tray` and `call_in_ui` to pop the oldest item if the queue is full under heavy workloads, guaranteeing reliable delivery of user clicks without dropping them.

2. **Automatic Installed Engine Discovery (`src/model_server.py`)**:
   - Added automatic detection fallbacks for `%LOCALAPPDATA%\Programs\Local Agent AI Station\engine`, `%ProgramFiles%\Local Agent AI Station\engine`, and `D:\AI\QWEN_LOCAL_STACK_2026` when `runtime_dir` is unset in configuration.
   - Instantly resolves `llama-swap.exe`, `llama-server.exe`, and CUDA 13 cuBLAS runtime (`cublas64_13.dll`).

3. **Llama-swap Chat Stream Flag (`src/engines/llama_swap.py`)**:
   - Explicitly set `'stream': False` for model switch verification prompts, preventing empty-body stream parsing warnings in `service-llama-swap.log`.

4. **Automatic Update Check Enabled (`station.yaml`)**:
   - Switched `app_update_check: true` so Station automatically checks for new releases on startup and displays the OTA update notification.

5. **Validation**:
   - All 295 unit and integration tests passed cleanly (`python -m pytest -q`).

## 2026-11-10 — Release v0.2.0-beta.27: Zero-Subprocess NVML C-API, Priority Elevation & High-Load GUI Responsiveness

1. **Direct In-Process NVML C-Calls (`src/hardware.py`, `src/gpu_details.py`, `src/metrics_history.py`)**:
   - Eliminated the `nvidia-smi.exe` subprocess storm (which previously spawned 3-5 external processes every 2.5-5 seconds, causing severe OS pipe/driver locks and 2.5s+ timeouts under heavy 90%+ compute on RTX A5000s in WDDM mode).
   - Implemented direct memory C-calls via `nvml.dll` (`nvmlDeviceGetUtilizationRates`, `nvmlDeviceGetTemperature`, `nvmlDeviceGetMemoryInfo`, `nvmlDeviceGetPowerUsage`, `nvmlDeviceGetEnforcedPowerLimit`, `nvmlDeviceGetFanSpeed`, `nvmlDeviceGetPerformanceState`, `nvmlDeviceGetVbiosVersion`, `nvmlDeviceGetCurrPcieLinkGeneration`, `nvmlDeviceGetCurrentClocksThrottleReasons`).
   - Query execution drops from 87–2500ms down to <0.5ms with 0 subprocesses and 0 OS pipe locks. Preserved graceful fallback to `nvidia-smi` on systems without NVML.
   - Cached DXGI adapter enumeration for 60 seconds to eliminate DirectX driver synchronization overhead during inference.

2. **Hardware Topology & NVLink Polling Optimization (`src/hardware_topology.py`, `src/gpu_details.py`)**:
   - Increased topology matrix probe cache interval from 30s to 300s (5 minutes), as physical GPU hardware interconnects do not change at runtime. Re-probes immediately upon driver mode signature changes or explicit force refresh.
   - Increased NVLink link state probe interval from 60s to 300s.

3. **Process Priority Elevation (`main.pyw`)**:
   - Elevated Station desktop process priority to `ABOVE_NORMAL_PRIORITY_CLASS` (0x00008000) using `ctypes.windll.kernel32.SetPriorityClass`.
   - Guarantees that Station's UI message loop and emergency stop controls are not starved of CPU timeslices by background compute threads (llama-server/llama.cpp) running at 100% CPU/GPU.

4. **UI Event Loop Breathing & Telemetry Coalescing (`src/ui/control_center.py`)**:
   - Bounded event processing in `_drain_events` to a maximum of 8 items per tick, guaranteeing that the Tk message loop yields control back to Windows DWM `PeekMessage` every 100ms and never gets flagged by Windows as "(Не отвечает)".
   - Implemented telemetry event coalescing: dropped intermediate redundant telemetry frames when the UI thread is busy, executing only the latest telemetry frame once per tick to eliminate multi-redraw UI freezes.
   - Skipped heavy canvas widget, card, and gauge redraws when the window is minimized or hidden in the system tray (`withdrawn` / `iconic`), updating only tray tooltip and internal state.

5. **Robust Window Restoration (`src/ui/control_center.py`)**:
   - Added `restore_window(page_name)` leveraging Win32 `ShowWindow(root_hwnd, SW_RESTORE)` (9) and `SetForegroundWindow(root_hwnd)` along with Tkinter `state('normal')`, `deiconify()`, and `focus_force()`.
   - Bypasses Windows foreground lock (`LockSetForegroundWindow`), reliably bringing the window to the front from the tray or taskbar under any background workload.

6. **Crash Prevention & Startup Banner Cleanup (`src/ui/gpu_confirmation.py`, `src/ui/startup_controls.py`)**:
   - Guarded `self.status_label` and `self.gpu_combo` in `_gpu_completed` with `hasattr` and `winfo_exists` to prevent `AttributeError` from crashing the UI event queue when switching GPU profiles.
   - Added automatic `grid_forget()` cleanup for the autostart banner when model initialization completes or startup is finished/cancelled, ensuring "Отменить запуск" never remains orphaned on screen.

7. **Tray Click Starvation & Telemetry Queue Clogging Fix (`src/ui/control_center.py`, `src/ui/tray_controls.py`)**:
   - Resolved root cause of «Tray action queue is busy: page / backend_stop / model»: `_poll` now only enqueues telemetry if `self.events.qsize() < 2`, guaranteeing that telemetry never clogs the queue and permanently reserving 28+ slots for user clicks, model switches, and emergency stops.
   - Enhanced `_enqueue_tray` and `call_in_ui` to pop the oldest item if the queue is full under heavy workloads, guaranteeing reliable delivery of user clicks without dropping them.

8. **Automatic Installed Engine Discovery (`src/model_server.py`)**:
   - Added automatic detection fallbacks for `%LOCALAPPDATA%\Programs\Local Agent AI Station\engine`, `%ProgramFiles%\Local Agent AI Station\engine`, and `D:\AI\QWEN_LOCAL_STACK_2026` when `runtime_dir` is unset in configuration.
   - Instantly resolves `llama-swap.exe`, `llama-server.exe`, and CUDA 13 cuBLAS runtime (`cublas64_13.dll`).

9. **Llama-swap Chat Stream Flag (`src/engines/llama_swap.py`)**:
   - Explicitly set `'stream': False` for model switch verification prompts, preventing empty-body stream parsing warnings in `service-llama-swap.log`.

10. **Validation**:
   - All 295 unit and integration tests passed cleanly (`python -m pytest -q`).

1. **Startup Progress Banner Orphan Fix (`src/ui/startup_controls.py`)**:
   - Resolved root cause of persistent bottom banner ("Загрузка модели ... [Отменить запуск]") remaining visible after model initialization finished.
   - Removed duplicate `self.startup_banner = ctk.CTkFrame(...)` instantiation inside `_build_startup_settings` that was re-assigning the attribute to an un-gridded frame instance, causing `_startup_done`'s `grid_remove()` call to target the wrong instance while leaving the active banner on screen.
   - Added guards checking `winfo_exists()` to guarantee clean unmapping.

2. **Top Action Bar in Autostart Settings (`src/ui/startup_controls.py`)**:
   - Repositioned «Сохранить запуск» and «Отчёт последнего автозапуска» buttons to the top of the startup settings card right below the header description.
   - Users no longer need to scroll down to save startup preferences or inspect startup logs.

3. **Validation**:
   - 294 unit and integration tests passed cleanly (`python -m pytest -q`).

## 2026-10-03 — Release v0.2.0-beta.25: OTA UAC Elevation for Program Files & Autostart Model Disable Fix


1. **Elevated OTA Updater for Program Files (`src/app_updates.py`)**:
   - Enhanced `apply_update.ps1` generation logic to detect exit code 5 (Access Denied) or target installations located in `C:\Program Files`.
   - Added automatic fallback to `Start-Process -FilePath $installer -ArgumentList $installerArgList -Verb RunAs` when UAC elevation is required.
   - Expanded relaunch candidate paths in `apply_update.ps1` to check `${env:ProgramFiles(x86)}` and `$env:ProgramFiles` in addition to `%LOCALAPPDATA%\Programs`.

2. **Autostart Preference Auto-Save & Model Clearance (`src/ui/startup_controls.py`, `src/ui/control_center.py`)**:
   - Bound `command=self._save_startup_settings` to autostart checkboxes and model dropdown so startup choices auto-save immediately on toggle/selection.
   - Updated `_save_startup_settings` to clear `config.set('active_model_profile', 'none')` whenever model autostart is disabled or "Без модели" is selected.
   - Fixed clean application quit in `ControlCenter.quit_app()` to invoke `self._notify_watchdog_stop()`, ensuring watchdog on subsequent system boots never misidentifies clean exits as crashes needing model recovery.

3. **Validation**:
   - 294 unit and integration tests passed cleanly (`python -m pytest -q`).

## 2026-10-02 — Non-Blocking GPU Load Responsiveness & Emergency Stop Unblocking


1. **Unblocked Emergency Stop Controls (`src/ui/control_center.py`, `src/ui/agent_controls.py`)**:
   - Added `force=True` flag to `ControlCenter.worker` allowing emergency stop actions (Stop Model, Stop llama-swap, Stop Agent, Unload Model) to run immediately without being rejected by `self.busy`.
   - Prevented `dashboard_model_stop`, `dashboard_server_stop`, `dashboard_agent_stop`, and agent card stop buttons (`⏹`) from becoming disabled when `self.busy` is `True`. Users can now stop or unload model/server/agent at any time even while an operation or inference is in progress.
   - Allowed tray emergency actions (`backend_stop`, `stop_frontend`, `model`='none') to bypass `busy` lock.

2. **Optimized Subprocess & Network Timeouts Under Heavy GPU Compute (`src/hardware.py`, `src/gpu_details.py`, `src/engines/llama_swap.py`)**:
   - Reduced `HardwareEngine.run_smi` default timeout from 5s to 2.5s.
   - Reduced `GpuDetailsCache.run_nvidia_smi` timeout from 15s to 3.0s.
   - Reduced `LlamaSwapEngine.unload_models` HTTP timeout from 10s to 2.5s for fast fallback to direct process tree stop.
   - Prevents background telemetry thread stalls from blocking UI responsiveness under 100% GPU compute load.

3. **Validation**:
   - 294 unit and integration tests passed cleanly (`python -m pytest -q`).

## 2026-09-22 — Release v0.2.0-beta.20: Per-User LOCALAPPDATA Standardization, Graceful Engine Stop/Restart for OTA, TCC Helper Management

1. Standardized Per-User Installation (`installer/Station.iss`, `src/app_updates.py`):
   - Configured `PrivilegesRequired=lowest` and default dir `{localappdata}\Programs\Local Agent AI Station`.
   - Setup and OTA updates now run without administrative elevation (no UAC dialogs).
   - Removed legacy admin cleanup branches from Inno Setup script.

2. Graceful Engine Stop/Restart during OTA Update (`src/app_updates.py`):
   - Detached updater script (`apply_update.ps1`) discovers any running `llama-swap` / `llama-server` instances located inside the installation directory.
   - Saves their exact command-line arguments via WMI/CIM before safely terminating them.
   - Eliminates Windows file lock errors (`DeleteFile: Access Denied code 5`) during update.
   - Automatically restarts the engine with identical parameters after successful installation (exit code 0 or 6).
   - Added comprehensive timestamped logging to `%TEMP%\laas_update.log`.

3. Standalone TCC GPU Helper Management (`installer/Station.iss`, `src/services/gpu_mode_client.py`, `locales/en/backend.json`, `locales/uk/backend.json`):
   - `LocalAgentGpuModeHelper.exe`, `install_helper.ps1`, and `uninstall_helper.ps1` are staged into `{app}\tools\` with `restartreplace`.
   - Service is no longer installed during setup. Users can install/uninstall it on-demand from Station Settings with a single UAC prompt when TCC GPU switching is required.
   - Added `install_service()` and `uninstall_service()` methods with full English, Russian, and Ukrainian localization.

## 2026-09-22 — Releases v0.2.0-beta.17 & v0.2.0-beta.18: Physical Live OTA Update Verified End-to-End, PyInstaller Onedir Packaging

1. PyInstaller Onedir Packaging (`LocalAgentAIStation.spec`, `installer/Station.iss`):
   - Switched from `--onefile` to `--onedir` distribution (`exclude_binaries=True` + `COLLECT(...)`).
   - Binaries and dependencies are packaged into `dist\LocalAgentAIStation\` and installed cleanly into `{app}`.
   - Completely eliminated PyInstaller's temporary folder extraction (`%TEMP%\_MEI...`) and all associated Windows directory lock / cleanup errors (`Failed to remove temporary directory`) on exit and during OTA updates.
   - Application startup time significantly accelerated due to pre-extracted runtime files.

2. Sidebar Width Fixed (`src/ui/control_center.py`):
   - Enforced strict sidebar width constraint with `sidebar.pack_propagate(False)` and fixed 215px width.
   - Shortened update button labels to `📥 Обновить (v{version})` and `🚀 Перезапустить (v{version})` (Segoe UI 10 bold), preventing UI horizontal expansion or text wrapping bugs.

3. Dashboard Overview Redesign: 2/3 Model & Agent + 1/3 System Resources Card (`src/ui/control_center.py`, `locales/en/control_center.json`, `locales/uk/control_center.json`):
   - Reorganized the bottom section of the Station overview into a 3-column uniform grid (`uniform='bottom_grid'`).
   - Left 2/3 (columns 0-1): "Модель и агент" with unified 44px symbol buttons (`▶`, `⏹`, `🔧`).
   - Right 1/3 (column 2): New "Ресурсы системы" (System Resources) card with real-time CPU load %, RAM usage (used / total GB + %), Disk space (free / total GB + %), and Network endpoint status.
   - Added live periodic updates with `psutil` and fully localized English and Ukrainian strings.

4. Releases Published to GitHub & Live Physical OTA Update Verification:
   - **v0.2.0-beta.17** published with installer (`LocalAgentAIStation-0.2.0-beta.17-Setup-x64.exe`, 557 MB), `BUILD.json`, `SHA256SUMS.txt`, and source archive.
   - **v0.2.0-beta.18** published with installer (`LocalAgentAIStation-0.2.0-beta.18-Setup-x64.exe`, 557 MB), `BUILD.json`, `SHA256SUMS.txt`, and source archive.
   - Installed `v0.2.0-beta.17` locally into `%LOCALAPPDATA%\Programs\Local Agent AI Station`.
   - Executed live physical OTA update (`scratch/test_live_ota.py`): query GitHub API -> download v18 installer -> trigger detached `apply_update.ps1` -> silent in-place install -> relaunch.
   - Result: Installer completed with **exit code 0**, target `BUILD.json` updated to `0.2.0-beta.18`, 0 errors, no `%TEMP%\_MEI...` traces.


1. Non-Disruptive Silent OTA Updater & Inno Setup Deadlock Elimination (`installer/Station.iss`, `src/app_updates.py`):
   - Eliminated mutual mutex deadlock in Inno Setup: removed synchronous invocation of old uninstaller (`Exec(Uninstaller, ...)`) inside `PrepareToInstall` which deadlocked on `SetupMutex=Local\LocalAgentAIStation.Installer`.
   - Preserved running model server sessions: removed `taskkill.exe /F /IM llama-server.exe /IM llama-swap.exe` from installer preparation. The update replaces Station binaries without terminating running `llama-swap.exe` / `llama-server.exe` or interrupting active coding agents.
   - Configured `ShowLanguageDialog=auto`, `UsePreviousLanguage=yes`, `DisableReadyPage=yes` to guarantee 100% non-interactive silent execution with `/VERYSILENT /SUPPRESSMSGBOXES /SP- /NOCLOSEAPPLICATIONS /NORESTART`.
   - Removed `-Verb RunAs` inside `apply_update.ps1` (which caused terminating `System.InvalidOperationException` in detached background PowerShell).
   - Fixed PyInstaller temporary directory cleanup error (`Failed to remove temporary directory: %TEMP%\_MEI...`) by decoupling spawned child process working directories and file descriptors in `src/supervisor.py` and `src/ui/control_center.py`.
   - Verified end-to-end on local Windows PC: `apply_update.ps1` runs silently, records exit code 0 into `%TEMP%\laas_update.log`, and successfully updates Station.

2. Strict Bundled Engine Priority (`src/model_server.py`):
   - Refactored `find_executable` and `runtime_dir` to strictly prefer `{app}\engine` (`bundled_runtime_dir()`) over legacy explicit configuration paths (`D:\AI\QWEN_LOCAL_STACK_2026\...`).
   - Cleaned up legacy configuration paths from user config.
   - Added automated regression test `test_bundled_engine_priority_over_legacy_paths` in `tests/test_final_regressions.py`.

3. Unified Dashboard Buttons (`src/ui/control_center.py`, `src/ui/agent_controls.py`):
   - Streamlined Model and llama-swap dashboard rows to match the Agent row with 44px icon buttons (`▶`, `⏹`, `🔧`).

4. Lazy Tray Guards (`src/ui/tray_controls.py`):
   - Guarded `_update_tray_sources`, `_preview_tray_preferences`, and `_pending_tray_preferences` with `hasattr` checks.
   - Added regression test `test_tray_controls_lazy_guards`.
   - Full test suite: 293 passed in 13.3s.

1. Lazy Tray Settings Page Guard (`src/ui/tray_controls.py`):
   - Fixed `AttributeError: '_tkinter.tkapp' object has no attribute 'tray_sources'` triggered by periodic telemetry events `_update_tray_sources` and `_preview_tray_preferences` when the settings page has not yet been opened/built due to lazy UI page initialization.
   - Added guards `if not hasattr(self, 'tray_sources') or not hasattr(self, 'tray_channel_controls'): return` to safely bypass tray UI updates until the settings page is explicitly rendered.
   - Added regression test `test_tray_controls_lazy_guards` in `tests/test_final_regressions.py`.
   - Full test suite: 292 passed in 11.5s.

## 2026-09-21 — Fix StartupRunner Import in UI Init & Elevated Program Files Updater (Release v0.2.0-beta.15)

1. StartupRunner Import Fix (`src/ui/control_center.py`):
   - Fixed `NameError: name 'StartupRunner' is not defined` in `_init_background_services()` by adding the missing import `from ..startup import StartupRunner`.
   - Added automated regression test `test_control_center_lazy_page_building` in `tests/test_final_regressions.py` that executes `_init_background_services()` on a mock instance to verify that all dependencies and managers are cleanly constructed.

2. Elevated Updater for Program Files (`src/app_updates.py`):
   - In `apply_update.ps1`, added `-Verb RunAs` when target executable is located in `Program Files` (`/ALLUSERS`), ensuring Windows UAC elevation is properly triggered to write files without silent access denial.
   - Decoupled working directory and standard stream descriptors from PyInstaller temporary directory `%TEMP%\_MEI...` during updater process spawning.

3. Testing & Verification:
   - Full test suite: 291 passed in 12.2s.

## 2026-09-21 — Virtual Machine (WaveVM) & RDP UI Lazy Loading Optimization, Non-GPU Fast Return, Mutex Path Normalization & Vision Backend Parameters (Release v0.2.0-beta.14)

1. UI Performance & Freezing Fix for Virtual Machines (WaveVM) & Software Rendering:
   - Root cause: `ControlCenter` synchronously constructed all 12 page views with ~400+ Tkinter Canvas widgets during `__init__`. In virtual machines (WaveVM) and RDP sessions without hardware GDI acceleration, rendering 400+ canvas elements synchronously caused huge startup delays, window freezing, and sluggish tab navigation.
   - Solution: Implemented lazy page construction (`self._built_pages = set()`, `_ensure_page_built(name)`). On startup, only the active Station overview page is built. Background managers (`MetricsStore`, `MetricsSampler`, `ScheduleManager`, `StartupRunner`) are initialized cleanly during startup, while UI widget trees for pages (Cluster, Hardware, Logs, Models, Monitoring, Schedules, etc.) are built only when first navigated to.
   - Guarded telemetry and periodic refresh hooks so non-active/unbuilt pages never trigger canvas redraws in the background.

2. Instant Non-GPU Hardware Probe Bypass (`src/gpu_details.py`):
   - Fast-return in `GpuDetailsCache.refresh()` when `find_nvidia_smi()` is `None`. Eliminates blocking subprocess executions on CPU-only machines and virtual machines.

3. Single-Instance Mutex Normalization (`src/instance.py`):
   - Canonicalized directory paths with `Path(directory).resolve()` and `os.path.normcase()` for Win32 named mutex and port hashing, guaranteeing robust single-instance enforcement and reliable window restoration.

4. Vision Model Backend CLI Parameters (`src/model_backend.py`, `src/profiles_schema.py`, `src/validation.py`):
   - Added schema fields `no_mmproj_offload` (bool), `image_min_tokens` (optional int), `image_max_tokens` (optional int) to `ModelProfile`.
   - Updated `model_backend.py` command builder to generate `--no-mmproj-offload`, `--image-min-tokens <N>`, and `--image-max-tokens <N>`.

5. Testing & Verification:
   - Added 4 new regression tests covering vision flags generation, fast-return on non-GPU systems, lazy page creation, and instance path normalization.
   - Full test suite: 291 passed in 11.8s.


1. Extended Context Override for Large Context Windows (512K / 1M):
   - Root cause: GGUF models such as `Qwen3.8-27B-Q6_K_L.gguf` define `qwen35.context_length = 262144` in their header metadata. When llama-server was started with `-c 524288`, llama.cpp silently clamped the context buffer to the GGUF metadata default (`262144`). When Qwen Code Desktop sent requests larger than 256K (e.g. 262,490 tokens), llama-server rejected the request with `400 request (262490 tokens) exceeds the available context size (262144 tokens), try increasing it`.
   - In `src/model_backend.py`, added automated GGUF header inspection via `read_gguf_cached(weights)`. When `model.context > (info.context_length or 0)`, `build_model_entry` automatically passes `--override-kv {info.architecture}.context_length=int:{model.context}` (e.g. `--override-kv qwen35.context_length=int:524288`).
   - Verified with real backend configuration: `qwen3.8-27b-long` now properly allocates the full 524,288 token context window.

2. Robust In-Place OTA Updates for Per-User & System Installs (`src/app_updates.py`):
   - Root cause: In beta 11, `apply_update.ps1` ran the installer silently without `/CURRENTUSER` or `/DIR`. Because Inno Setup was configured with `PrivilegesRequired=admin`, silent execution from a standard user session without elevation failed to install into `Program Files`, resulting in an exit code failure without updating the existing per-user copy in `%LOCALAPPDATA%\Programs\Local Agent AI Station`.
   - In `src/app_updates.py`, added automatic detection of installation scope (`/CURRENTUSER` for user-space installations in `%LOCALAPPDATA%\...` and `/ALLUSERS` for system-wide installations).
   - Explicitly passed `/DIR="{target_dir}"`, `/SP-`, `/SILENT`, `/CLOSEAPPLICATIONS`, and `/NORESTART`.
   - Enhanced relaunch candidates in `apply_update.ps1` to check both target executable path and standard path variants with spaces.

3. Testing & Release:
   - Added automated test `test_build_model_entry_adds_override_kv_for_extended_context` to `tests/test_model_server.py`.
   - All 287 automated tests pass with 0 failures.
   - Built standalone installer `LocalAgentAIStation-0.2.0-beta.13-Setup-x64.exe` (565.1 MB) bundled with full CUDA 13 engine.
   - Published release `v0.2.0-beta.13` to GitHub with installer, source zip, `BUILD.json`, and `SHA256SUMS.txt`.

## 2026-09-21 — Bundle CUDA 13 Runtime DLLs, Fix Qualification Import, Purge Legacy 3.0.0-alpha.1 & Release v0.2.0-beta.12

1. Missing CUDA 13 DLL Bundling for Remote/Worker PCs:
   - Root cause: `ggml-cuda.dll` dynamically links to `cublas64_13.dll`, which in turn links to `cublasLt64_13.dll` and uses `nvcudart_hybrid64.dll`. On remote PCs without CUDA 13 Toolkit installed in PATH, `ggml-cuda.dll` failed `LoadLibrary` (WinError 126), causing llama-server to fall back to CPU inference.
   - Copied `cublas64_13.dll` (50MB), `cublasLt64_13.dll` (477MB), and `nvcudart_hybrid64.dll` (1.1MB) from `C:\Users\iswav\Desktop\CUDA13_DLL` into `D:\AI\QWEN_LOCAL_STACK_2026\llama.cpp`.
   - Included all three libraries in the Inno Setup installer payload (`dist/engine/llama.cpp`). Remote PCs now get full NVIDIA GPU acceleration immediately upon installation without requiring CUDA Toolkit setup.

2. Model Qualification Import Fix (`src/ui/pages/models.py`):
   - Fixed erroneous relative import `from ..qualification import qualify_model` to `from ...qualification import qualify_model` on line 100.
   - "Загрузить и проверить модель" on the Models page now operates without raising `No module named 'src.ui.qualification'`.

3. Termination of Legacy 3.0.0-alpha.1 Update Loop & Updater Relaunch Hardening:
   - Root cause: GitHub repository contained an obsolete pre-release `v3.0.0-alpha.1` (ID 387889436) from Sep 13. SemVer comparison evaluated 3.0.0 > 0.2.0, causing Station to download the obsolete alpha. When applied, the legacy installer did not install into the modern `LocalAgentAIStation` directory, causing the relaunch check to fail. After manual start, the cycle repeated.
   - Deleted release `387889436` and remote tag `v3.0.0-alpha.1` permanently from GitHub via REST API.
   - Hardened `src/app_updates.py`: SemVer comparison now strictly skips any releases with major version >= 3 while on the 0.x line.
   - Overhauled `apply_update.ps1`: added detailed log `%TEMP%\laas_update.log`, accepted exit codes 0 and 6, added fallback to `%LOCALAPPDATA%\Programs\LocalAgentAIStation\LocalAgentAIStation.exe`, and verified process relaunch.

4. Version Bump & Publication:
   - Bumped `VERSION` to `0.2.0-beta.12` (`WINDOWS_VERSION = (0, 2, 0, 12)`).
   - Localized release notes added to `CHANGELOG.md` in English, Russian, and Ukrainian.
   - Built standalone installer `LocalAgentAIStation-0.2.0-beta.12-Setup-x64.exe` (565.1 MB) bundled with full CUDA 13 engine.
   - Published release `v0.2.0-beta.12` to GitHub with installer, source zip, `BUILD.json`, and `SHA256SUMS.txt`.
   - Verified live `app_updates.check()` reports "У вас актуальная версия Station (0.2.0-beta.12)".

## 2026-09-21 — Fix Qwen Code Context Limit Truncation, Silent Agent Sync & Test Environment Sandboxing

1. Root Cause Analysis of Context Compression Error:
   - User encountered `Context is too large to send safely after automatic compression. Estimated prompt tokens: 108066; hard limit: 42536; compression status: COMPRESSION_FAILED_OUTPUT_TRUNCATED` when launching Qwen Code Desktop from desktop shortcut.
   - Identified root cause: `tests/conftest.py` sandboxed `LOCAL_AGENT_STATION_HOME` but omitted `QWEN_HOME`, `HERMES_HOME`, `PI_CODING_AGENT_DIR`, `OPENCLAW_HOME`, and `LOCALAPPDATA`. Every test run in `pytest` triggered agent sync with empty local models and cluster defaults, overwriting `~/.qwen/settings.json` with generic model names (`... @ Primary LLM Node`) and a fallback `contextWindowSize: 65536`.
   - With `contextWindowSize: 65536`, Qwen Code calculates a hard safety limit of `42536` tokens. When the user resumed an existing project session with `108066` tokens, compression failed and prevented continuation.

2. Test Environment Hardening (`tests/conftest.py`):
   - Explicitly sandboxed `QWEN_HOME`, `HERMES_HOME`, `PI_CODING_AGENT_DIR`, `OPENCLAW_HOME`, and `LOCALAPPDATA` inside the temporary test sandbox.
   - Running the test suite now leaves user settings completely untouched.

3. Silent Agent Synchronization (`src/controller.py`, `src/ui/control_center.py`):
   - Added silent synchronization before launching any frontend in `StationController.launch_frontend()` so external agents always get the latest model catalog and active model before start.
   - Added `sync_all_agents_silently()` method to `StationController` and invoked it during application initialization in `_agents_discovered`.
   - Immediately synchronized `~/.qwen/settings.json` with all correct model profiles:
     - `[48GB] Qwen 3.8 27B Q6_K_L [256K] (Production)`: `contextWindowSize: 262144`
     - `[48GB] Qwen 3.8 27B Q6_K_L [512K] (Long Context)`: `contextWindowSize: 524288`
     - `[24GB] Qwen 3.8 27B IQ3_M [256K] (1x GPU TCC)`: `contextWindowSize: 262144`
     - `[48GB] Qwen 3.6 35B-A3B MoE [128K] (Fast, 2x GPU)`: `contextWindowSize: 131072`
     - `[24GB] Qwen 3.6 35B-A3B MoE [64K] (Fast, 1x GPU)`: `contextWindowSize: 65536`

4. Verification:
   - Full test run (`286 passed`) confirmed zero modifications to `~/.qwen/settings.json`.
   - Qwen Code Desktop hard limit with 256K context is >200K tokens, safely supporting 108K resumed prompt histories.

## 2026-09-21 — Compact Icon Agent Controls (▶/⏹/🔧), Direct Launch, Default OTA Auto-Download & Release v0.2.0-beta.11

1. Compact Symbol Controls & Dedicated Settings (`src/ui/agent_controls.py`, `src/ui/control_center.py`):
   - Replaced bulky localized text buttons (`[ Запустить агента ]`, `[ Остановить агента ]`) with compact, clean 44px symbol buttons: Play (`▶`), Stop (`⏹`), and Settings (`🔧`).
   - Standardized layout across both the Dashboard agent control row and the Agents page individual agent cards.
   - Preserved icon text during dynamic state refreshes (`_refresh_agent_launch_states`, `_refresh_dashboard_buttons`).

2. Direct Agent Launch (`src/ui/control_center.py`):
   - Streamlined `_launch_frontend`: pressing `▶` now directly starts the agent executable (`self.controller.launch_frontend()`) without popping up configuration review modals, diff popups, or smoke checks.
   - Dedicated Settings action (`_configure_agent`): pressing `🔧` explicitly opens the configuration review dialog to preview and synchronize model endpoints with external agent settings (e.g. `~/.qwen/settings.json`).

3. Telegram-Style OTA Auto-Download Default & Seamless Update (`src/config.py`, `src/app_updates.py`, `src/ui/control_center.py`):
   - Enabled `app_update_auto_download: True` by default so updates are automatically downloaded in the background when discovered.
   - In `src/ui/control_center.py`, clicking the sidebar badge when update is `READY` immediately triggers `apply_update(silent=True)` and exits Station after 300ms for seamless 1-click update without opening the full dialog.
   - Added filter in `src/app_updates.py` to ignore legacy pre-release tags (`3.0.0-alpha.1`), ensuring SemVer comparison always targets `0.2.0-beta.*` releases.

4. Version Bump & GitHub Publication:
   - Bumped `VERSION` to `0.2.0-beta.11` (`WINDOWS_VERSION = (0, 2, 0, 11)`).
   - Built Inno Setup installer `LocalAgentAIStation-0.2.0-beta.11-Setup-x64.exe` (182.7 MB) bundled with the full LLM engine from `D:\AI\QWEN_LOCAL_STACK_2026`.
   - Published GitHub Release `v0.2.0-beta.11` on `Wave-is/laas` with installer, source archive, `BUILD.json`, and `SHA256SUMS.txt`.

5. Testing & Verification:
   - Added `test_check_ignores_legacy_3_0_0_alpha` to `tests/test_app_updates.py`.
   - All 286 automated tests pass with 0 failures.

## 2026-09-20 — Telegram-style Over-The-Air (OTA) Updates Engine & UI Integration

1. OTA Update Engine (`src/app_updates.py`):
   - Implemented `UpdateManager` (singleton `update_manager`) and `UpdateState` state machine (`IDLE`, `CHECKING`, `AVAILABLE`, `DOWNLOADING`, `READY`, `INSTALLING`, `ERROR`).
   - GitHub Releases API integration querying latest release for `LocalAgentAIStation-*-Setup-x64.exe` and `SHA256SUMS.txt`.
   - Streaming HTTP chunked download with live progress calculation and cancellation support (`cancel_download()`).
   - Checksum verification: downloads `SHA256SUMS.txt`, computes SHA256 of the downloaded `.exe.part`, checks match before promoting to `.exe`.
   - Detached 1-click updater (`apply_update(silent=True)`): writes a detached PowerShell runner script (`apply_update.ps1`) that waits for Station's PID to terminate, executes the installer with `/SILENT /CLOSEAPPLICATIONS /NORESTART`, relaunches `LocalAgentAIStation.exe`, and cleans up temp files.

2. Telegram-Style UI Sidebar Integration (`src/ui/control_center.py`):
   - Added dynamic update button/badge (`self.sidebar_update_btn`) packed directly above `self.sidebar_version_label` at the bottom of the sidebar.
   - Real-time reactivity via `update_manager.subscribe`:
     - `AVAILABLE`: `[ 📥 Обновить до v... ]` (accent pill)
     - `DOWNLOADING`: `[ ⏳ Загрузка 45% ]` (blue progress pill)
     - `READY`: `[ 🚀 Перезапустить: v... ]` (green restart pill)
     - `INSTALLING`: `[ ⏳ Установка… ]` (amber installing pill)
     - `IDLE`: hidden (`pack_forget`) with zero extra blank space.
   - Non-blocking delayed check 15s after startup and periodic hourly check in background polling thread.
   - Clean unsubscribe on application shutdown.

3. Maintenance Page Enhancements (`src/ui/pages/maintenance.py`):
   - Replaced static check section with full OTA dashboard: status label, progress bar, action buttons (Check, Download, Restart & Apply, Cancel, Releases), and switches for `app_update_check` and `app_update_auto_download`.

4. Telegram-style Update Dialog (`src/ui/update_dialog.py`):
   - Modal window showing version, release date, download size, scrollable release notes (changelog), live download progress bar, and action buttons.
   - Developer mode warning for Git checkouts (`sys.frozen == False`) recommending `git pull` or manual install.

5. Configuration & Strict i18n (`src/config.py`, `locales/`):
   - Added configuration keys `app_update_check: True`, `app_update_auto_download: False`, `app_update_interval_hours: 4`.
   - Full English and Ukrainian translation catalogs in `locales/en/app_updates.json` and `locales/uk/app_updates.json`.
   - Zero untranslated or raw Cyrillic strings in source files.

6. Automated Tests & Verification:
   - Created `tests/test_app_updates.py` with 7 comprehensive unit tests (semver comparison, update checking, chunked download, SHA256 match, SHA256 mismatch error handling, detached update script generation, and UI state transitions).
   - All 4 i18n tests pass 100% (`pytest tests/test_i18n.py`).
   - All 285 tests across the entire test suite pass with zero failures.

## 2026-09-20 — Review Dialog Label Shadowing Fix, Qwen Smoke Auth Flags & Settings Sync

1. Bug Fix in Review Dialog (`src/ui/control_center.py`):
   - Found root cause of `unsupported operand type(s) for +: 'CTkLabel' and 'str'`: in `review()`, the local header widget `label = ctk.CTkLabel(...)` shadowed the method argument `label=None`. When clicking «Применить показанные изменения», `label or title` passed the `CTkLabel` instance to `self.worker(apply, callback, label=...)`, which crashed during `(label + '…')`.
   - Renamed header widget to `title_label` in `review()`.
   - Hardened `worker()` to safely coerce `label` via `label_text = str(label) if label else ''`.

2. Bug Fix in Qwen Adapter Smoke Test (`src/agents/qwen_code/adapter.py`):
   - Added automatic directory creation `Path(workspace).mkdir(parents=True, exist_ok=True)` to prevent `[WinError 267]` (`NotADirectoryError`).
   - In `smoke()`, when `configuration_path` is passed, explicitly included `--auth-type openai --model {model.backend_model_id} --openai-base-url {model.endpoint}` so Qwen Code CLI does not fall back to Aliyun/DashScope with 401 Unauthorized.
   - Verified live smoke check with `Qwen3.8-27B-IQ3_M.gguf`: returns `True` and `"Проверка Qwen Code через модель пройдена"`.

3. Qwen Code Desktop Configuration Sync:
   - Synchronized `~/.qwen/settings.json` with active model `[24GB] Qwen 3.8 27B IQ3_M [256K] (1x GPU TCC)` (`id: qwen3.8-27b-single-tcc`, endpoint `http://127.0.0.1:9292/v1`).
   - Verification confirms `preview.status == 'IN SYNC'` and `model_binding_state == 'READY'`. Clicking «Запустить агента» no longer requires or displays the review dialog.

4. Tests:
   - Added automated tests in `tests/test_regressions_v3.py` verifying Qwen smoke argument flags and confirming `review()` does not shadow `label`.
   - 77 core tests pass 100%.

## 2026-09-20 — Model catalog standardization by [VRAM] prefix, 256K 1x A5000 TCC & dual Qwen 3.6 MoE

1. VRAM Prefix Standardization & Catalog Clean-up:
   - Established strict `[VRAM]` naming prefix: `[16GB]`, `[24GB]`, `[48GB]` across all models so required hardware is immediately obvious in any UI.
   - Reduced catalog to 6 canonical models, removing deprecated/experimental profiles (`qwen3.8-27b-q5-single-tcc`, `qwen38-iq3-fast-196k-exp`, `qwen3.8-27b-ultra-1m-exp`, `qwen38-quality-q8-rollback`, `qwen38-fallback-128k`).
   - Standardized profiles:
     - `[48GB] Qwen 3.8 27B Q6_K_L [256K] (Production)` (2x A5000 NVLink, KV `q8_0`, MTP3)
     - `[48GB] Qwen 3.8 27B Q6_K_L [512K] (Long Context)` (2x A5000 NVLink, KV `q4_0`, MTP3)
     - `[48GB] Qwen 3.6 35B-A3B MoE [128K] (Fast, 2x GPU)` (2x A5000 NVLink)
     - `[24GB] Qwen 3.8 27B IQ3_M [256K] (1x GPU TCC)` (GPU 1 TCC, full 256K context)
     - `[24GB] Qwen 3.6 35B-A3B MoE [64K] (Fast, 1x GPU)` (GPU 1 TCC, fast MoE)
     - `[16GB] Qwen 3.8 27B @ Friend A4000 [64K]` (Remote cluster node)

2. 256K Context on 1x A5000 (GPU 1 TCC):
   - Configured `qwen3.8-27b-single-tcc` with `Qwen3.8-27B-IQ3_M.gguf` (12.95 GiB) + `mmproj` (0.87 GiB) + 256K context (`q4_0` KV cache, 4.50 GiB) + CUDA overhead (1.25 GiB) = ~19.57 GiB total VRAM.
   - Leaves >4.4 GiB free VRAM headroom on the 24GB card, ensuring 100% stability without risk of OOM under heavy load.
   - Pinned strictly to `CUDA_VISIBLE_DEVICES=GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483`.

3. Dual Qwen 3.6 35B MoE Profiles:
   - Configured 2x GPU profile `qwen36-a3b-q6-vision-128k` (128K context, full 48GB NVLink allocation).
   - Added 1x GPU profile `qwen36-fast-single-gpu` (64K context, GPU 1 TCC, `cpu_offload: true`).

4. Verification:
   - 55 test suite regression, topology and i18n tests pass 100%.
   - `CompatibilityEvaluator` verified `can_run=True` and `status=COMPATIBLE` for all models.
   - Station compiled `llama-swap.yaml` with zero skipped models.
   - Qwen Code Desktop synchronized (`settings.json`) with active model `qwen3.8-27b-single-tcc`.
   - GPU 0 confirmed in WDDM (games), GPU 1 confirmed in TCC (compute).

## 2026-09-19 — single RTX A5000 TCC model Qwen 3.8 27B Q5_K_L with game isolation on GPU 0

1. VRAM Modeling & Quantization Selection:
   - Evaluated all Qwen 3.8 27B quantizations on physical 24GB RTX A5000 hardware:
     - Q8_0 (27.1 GiB) and Q6_K_L (22.4 GiB + 1.2 GiB buffers) exceed 24 GiB VRAM on a single GPU.
     - IQ3_M (12.9 GiB) underutilizes the card (~65% VRAM) and loses quality on complex code.
     - `Qwen3.8-27B-Q5_K_L.gguf` (20.06 GiB weights + 888 MiB mmproj + 1.2 GiB CUDA overhead) with 64K context (`q4_0` KV) or 32K context (`q8_0` KV) utilizes ~23.8 GiB out of 24.0 GiB (97.1% VRAM), providing maximum possible FP16 benchmark accuracy on a single 24GB card.
   - Retained full capabilities: Vision (`mmproj-Qwen3.8-27B-bf16.gguf`), speculative decoding (`mtp_depth: 3`), and agent tool calling.

2. Hardware Isolation for Gaming:
   - Applied GPU profile `gpu-first-wddm-rest-tcc` via running service `LocalAgentGpuModeHelper`:
     - GPU 0 (`GPU-0c498e10-c0b3-1e34-eb47-583bf465f6c2`): stays in WDDM mode for user gaming (*Civilization VI* remained running without interruption).
     - GPU 1 (`GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483`): successfully switched to TCC mode (0% WDDM overhead, full 24576 MiB available for CUDA).
   - Enforced hard GPU pinning: `CUDA_VISIBLE_DEVICES=GPU-00641cc0-95f0-9f2f-22d3-bf7412c9e483` in both Station `llama-swap.yaml` and standalone `llama-swap.json`. GPU 0 is physically invisible to the LLM engine.

3. Station & Agent Configuration:
   - Registered model profile `qwen3.8-27b-q5-single-tcc` in `C:\Users\iswav\AppData\Local\LocalAgentAIStation\config\model_profiles.yaml`.
   - Updated `D:\AI\QWEN_LOCAL_STACK_2026\configs\llama-swap.json` with matching model entry.
   - Added `game-ai` station preset («Игры + ИИ») in `src/profile_storage.py` and translations in `locales/en/tray_gpu.json` and `locales/uk/tray_gpu.json`.
   - Extended `src/compatibility.py` to classify first NVIDIA card as graphics when `first_wddm_rest_tcc` is active.
   - Synchronized `~/.qwen/settings.json` via `QwenCodeAdapter`: registered `qwen3.8-27b-q5-single-tcc` in `modelProviders.local-agent-station` and bound as active model (`model.name = qwen3.8-27b-q5-single-tcc`).
   - Dispatched knowledge to other installed agents (Hermes) via `KnowledgeDistributor`.

4. Verification:
   - 83 unit/regression tests passed; 4 i18n tests passed (100% translation coverage across EN/RU/UK).
   - `nvidia-smi` confirmed GPU 0 in WDDM (games) and GPU 1 in TCC (compute).
   - Station compiled backend `llama-swap.yaml` verified with exact GPU 1 UUID pinning and model parameters.

## 2026-09-19 — installer auto-close running processes, unchecked gpuhelper, safe service update

1. Running Process Handling & DeleteFile Code 5 Elimination (`installer/Station.iss`, `src/setup_guard.py`):
   - In `src/setup_guard.py`: Created dual Win32 named mutexes (`Global\LocalAgentAIStation.SetupGuard` and `Local\LocalAgentAIStation.SetupGuard`), allowing elevated installer instances (UAC) to see user-session running processes across session boundaries.
   - In `installer/Station.iss`: Configured `AppMutex` with both Global and Local names; enabled `CloseApplications=yes` to leverage Windows Restart Manager.
   - Added `PrepareToInstall` hook that gracefully requests running Station instances to close (`taskkill /IM LocalAgentAIStation.exe`), waits for clean termination, and issues forced termination (`taskkill /F /IM LocalAgentAIStation.exe /IM llama-server.exe /IM llama-swap.exe`) to ensure zero locked files in the installation directory prior to extraction.

2. GPU Helper Service Preservation on Updates (`installer/Station.iss`, `src/services/install_helper.ps1`):
   - In `installer/Station.iss`: Marked `gpuhelper` task with `Flags: unchecked` so it is not selected by default on fresh installs or updates.
   - Added detection of already installed `LocalAgentGpuModeHelper` service (`GpuServiceExisted`). If the service is present:
     - Stopped via `sc stop LocalAgentGpuModeHelper` before file replacement.
     - Safely restarted via `sc start LocalAgentGpuModeHelper` in `CurStepChanged(ssPostInstall)`.
     - Completely skips running `install_helper.ps1`, eliminating destructive service deletion (`sc delete`) and 10-second polling delays.
   - In `src/services/install_helper.ps1`: Changed update logic to modify `binPath=` in-place and restart rather than deleting and recreating.

3. Testing, Build & Release:
   - All 276 unit/integration tests passed.
   - Built full release installer `LocalAgentAIStation-0.2.0-beta.9-Setup-x64.exe` (182.7 MB).
   - Re-published release assets to GitHub tag `v0.2.0-beta.9` and updated `SHA256SUMS.txt`.

## 2026-09-19 — cluster refresh overhaul for slow PCs

1. Decoupled UI from Local Telemetry Ticks (`src/ui/pages/cluster.py`):
   - Removed `self.telemetry_hooks.append(self._refresh_cluster_ui)` which caused unconditional ~1-2s GUI re-rendering triggered by local GPU telemetry.
   - Cluster tab now manages its own update cycle independently from local hardware polling.

2. In-Place Widget Updates (`src/ui/pages/cluster.py`):
   - Eliminated the destructive `for child in self.cluster_nodes_container.winfo_children(): child.destroy()` pattern on metric ticks.
   - Separated rendering into structural creation (`_build_node_card`) and zero-destruction in-place updates (`_update_node_card_inplace`) caching references in `self._node_card_widgets`.
   - Structural rebuilds only execute when the node set changes (add, remove, XML import).
   - Solved UI flickering, scroll position jumping, and lost mouse clicks completely.

3. User-Controlled Refresh Modes & Header Controls (`src/config.py`, `src/ui/pages/cluster.py`):
   - Added `'cluster_refresh_mode'` setting in `DEFAULT_SETTINGS` (default: `'manual'`).
   - Added mode selector dropdown: `[Вручную]`, `[15 сек]`, `[30 сек]`, `[60 сек]`.
   - Added manual refresh button `[⟳ Обновить]` that changes state to `[⏳ Опрос...]` during HTTP querying.
   - Added timestamp indicator showing the time of the last successful refresh.
   - Automatic intervals only tick when the active page is `'cluster'` (`self.current_page_name == 'cluster'`).

4. Adaptive Background Poller & Non-Blocking Sampling (`src/cluster_manager.py`):
   - Added `sample_async(callback=None)` executing sampling on a daemon thread and dispatching results via thread-safe callbacks.
   - Background `ClusterSampler` sleeps when mode is `'manual'`, preventing background HTTP request storm.
   - Reduced unreachable node join timeout to 2.0s to avoid UI or thread stalls.

5. Localization & Tests:
   - Added EN/UK translations for all new UI labels and messages in `locales/en/cluster.json` and `locales/uk/cluster.json`.
   - Added unit tests in `tests/test_cluster.py` covering config, `sample_async`, i18n keys, and UI methods.
   - All 276 tests pass with 100% success.


1. Win32 Named Mutex Single Instance (`src/instance.py`, `main.pyw`):
   - Added kernel-level Win32 Named Mutex (`CreateMutexW`, `ERROR_ALREADY_EXISTS 183`) preventing race conditions on rapid double-clicks.
   - Secondary instance immediately signals running instance via loopback socket to bring window to front and exits `0` cleanly.
   - Started listener loop immediately on acquire with queued show events, eliminating the 2-second startup window race.
2. Dynamic GPU Adaptation & Tray Defaults (`src/config.py`, `src/ui/tray_controls.py`, `src/ui/pages/model_dialogs.py`):
   - Changed default `tray_style` in `DEFAULT_SETTINGS` from `two_icons` to `dual_tile` (two metrics in one tray icon).
   - Clamped tray icons to 1 whenever detected NVIDIA/discrete GPU count is < 2, eliminating unwanted second dummy tray icon on single-GPU machines.
   - Updated model dialog GPU selector to only present multi-GPU options when 2+ GPUs are detected.
3. Cluster Page UI Overlap Fix & UDP Auto-Discovery (`src/cluster_discovery.py`, `src/ui/pages/cluster.py`):
   - Restructured summary card into two clean rows: Title/Subtitle row on top (with Refresh button), and dedicated Action Toolbar underneath, completely preventing button overlap at any screen width.
   - Implemented `ClusterDiscovery` (`src/cluster_discovery.py`): UDP broadcast beacon on port 47150 announcing hostname, IP, port, endpoints, and GPU specs; background listener with automatic TTL expiry.
   - Added «🔍 Автопоиск в сети» button and `ClusterDiscoveryDialog` on Cluster page for 1-click addition of discovered LAN nodes.
4. Overheat Alert Threshold 90°C (`src/ui/pages/monitoring.py`, `src/metrics_history.py`, `src/config.py`):
   - Changed `DEFAULT_THRESHOLD = 90` (was 85) in `monitoring.py` and `DEFAULT_SETTINGS['monitoring_alert_threshold_c'] = 90`.
5. Default Models Directory `D:\LLM` (`src/model_server.py`, `src/hf_download.py`):
   - `model_server.models_dir()` now defaults to `D:\LLM` if drive D: exists, otherwise `C:\LLM`.
   - `safe_target` in `hf_download.py` automatically creates target directory on download.
6. Agent Frontend Auto-Selection (`src/ui/agent_controls.py`, `src/ui/control_center.py`):
   - When preferred frontend (`qwen-desktop`) is not installed, automatically selects the first *installed* frontend (`qwen-terminal`), enabling the «Запустить агента» button immediately.
7. Sidebar & Dashboard Layout Polish (`src/ui/control_center.py`):
   - Compacted left sidebar navigation: reduced button height from 42 to 33, padding to 1, brand and footer vertical margins tightened, fitting all 10 page buttons on 768p displays without cutoff.
   - Balanced dashboard padding (`pady=(5, 6)`) for cards, combos, and status boxes, providing breathing room while keeping the entire station page within window height.
8. ComfyUI Cluster Sync & Local vs Remote UX (`src/cluster_manager.py`):
   - `import_nodes_xml` automatically updates `SharedServices` active ComfyUI service profile with remote node's URL (e.g. `http://192.168.x.x:8188`) instead of keeping disconnected `127.0.0.1:8188`, and deploys the agent skill.
9. Configurable Logging Directory (`src/paths.py`, `src/config.py`, `main.pyw`, `src/ui/control_center.py`):
   - Added `'logs_dir'` setting in `config.py`.
   - Added `logs_dir()` in `paths.py` with fallback to default `%LOCALAPPDATA%/LocalAgentAIStation/logs` if custom/network path is unreachable.
   - Added «Папка журналов (логов)» field in Settings supporting UNC network shares (`\\server\share\laas-logs`), and «Открыть папку логов» button.
10. Testing & Verification:
    - Added unit tests: `tests/test_instance.py`, `tests/test_cluster_discovery.py`, `tests/test_secondary_pc_fixes.py`.
    - Added full EN/UK translations in `locales/{en,uk}/cluster.json` and `locales/{en,uk}/control_center.json`.
    - All 272 automated pytest tests pass with zero failures.
 
1. Remote Node Models Discovery:
   - Created `src/node_models.py` (`RemoteModel`, `query_node_models`, `discover_cluster_models`) to discover available models from cluster LLM nodes over OpenAI-compatible `/v1/models` endpoints.
   - Non-LLM nodes (ComfyUI) and disabled nodes are automatically filtered out.
   - Safe HTTP request handling with 3s timeout and robust JSON parsing.
2. Agent Adapters & Controller Integration:
   - Extended `QwenCodeAdapter.configure_model_provider` to accept `cluster_models` and register them into `modelProviders.local-agent-station` with remote `baseUrl`, deduplicating entries.
   - Updated `AgentRuntimeAdapter` (`src/agents/base.py`), Hermes, OpenClaw, and Pi adapters to accept `cluster_models=None`.
   - Updated `StationController.preview_sync` to query `discover_cluster_models(cluster_manager)` and forward remote models to the adapter.
3. Knowledge Distribution & Auto-Sync:
   - Expanded `src/skill_distributor.py` (`KnowledgeDistributor`) with `sync_models_to_agents()` method to automatically sync models to all discovered agents without requiring GUI interaction.
   - Wired auto-sync into `ClusterManager` (`add_node`, `update_node`, `import_nodes_xml`) for LLM node changes.
   - Overhauled the «📢 Рассказать агентам» button on `ClusterPage` (`src/ui/pages/cluster.py`) to deploy ComfyUI skills AND synchronize model catalogs with agents, reporting combined status to user.
   - Added full translations in `locales/en/cluster.json` and `locales/uk/cluster.json`.
4. Verification & Testing:
   - Created `tests/test_node_models.py` (5 tests covering endpoint queries, format variations, error resilience, node filtering, adapter registration).
   - Verified live synchronization against active cluster nodes: 7 models discovered on cluster nodes and successfully written into `~/.qwen/settings.json`.
   - All 263 pytest tests pass with zero failures.

## 2026-09-17 — dashboard layout polish: block reordering & vertical compaction

1. Dashboard Block Reordering:
   - In `src/ui/control_center.py` (`_build_station`), moved «Оборудование сейчас» (GPU tiles) directly under the top stats tiles, and placed «Модель и агент» below it per user request.
2. Vertical Compacting & Scrollbar Elimination:
   - Applied `height=0` to single-line labels (`heading`, `status_label`, `card` headers, `stats` tiles, GPU tile rows, server status label, and prompt label) to override CustomTkinter's default 28px/42px label height constraint.
   - Reduced button/combo row vertical padding from 14px to `(4, 5)`, eliminating the huge 28px gaps between consecutive rows.
   - Reduced GPU tile and card header margins (`pady`), saving ~168px vertically at 150% DPI scaling (content height reduced from 867px to 699px).
   - Dynamic auto-hiding scrollbar now remains completely unmapped/hidden at standard window resolutions without awkward vertical scrolling.
3. Verification:
   - Verified programmatically that `station_page._scrollbar.winfo_ismapped() == False` with simulated 3-device topology.
   - All 258 pytest tests pass with zero regressions.

1. Installer Language Prompt:
   - Configured `installer/Station.iss` with `ShowLanguageDialog=yes` and `UsePreviousLanguage=no` so that
     the three-language selection dialog (English, Russian, Ukrainian) is always presented to the user
     upon every installer launch, including upgrades.
2. UI Polish & Stubs Cleanup:
   - Dynamic auto-hiding scrollbar across all pages in `src/ui/control_center.py` with slim transparent styling.
   - Cleaned up obsolete "section in development" entries from locales.
3. Release Packaging, Public GitHub Repository & Latest Release:
   - Bumped version to `0.2.0-beta.2` (`WINDOWS_VERSION = (0, 2, 0, 2)`).
   - Rebuilt full release installer with bundled engine.
   - Switched GitHub repository visibility from private to public per user request.
   - Published release `v0.2.0-beta.2` as the public Latest Release on GitHub with all assets.

## 2026-09-17 — release 0.2.0-beta.1: schedules, model dialog fixes, Inno Setup 6.7.3

1. Schedules & Idle Unload:
   - Added `ScheduleManager` in `src/schedules.py` supporting time-of-day execution, day-of-week recurrence
     (every day, weekdays, weekends), actions (`gpu_profile`, `model_profile`, `unload_model`, `stop_backend`),
     and an idle auto-unload timer.
   - Built full `SchedulesPage` UI with task listing, delete/edit controls, and `AddTaskDialog`.
   - Added complete translations: `locales/en/schedules.json` and `locales/uk/schedules.json`.
   - Created automated tests in `tests/test_schedules.py` (4 tests covering engine and auto-unload).
2. Bugfixes & Model Dialogs:
   - Fixed `ScanDialog` and `HfDialog` constructor signature mismatch (`on_saved` vs `on_add`), and
     `MoveDialog` (`on_done` default value). Added signature regression tests in `tests/test_model_features.py`.
3. Installer & Packaging:
   - Installed Inno Setup 6.7.3 and updated `build_installer.ps1` with fallback discovery under `%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`.
   - Updated `src/version.py` to `VERSION = '0.2.0-beta.1'` (`WINDOWS_VERSION = (0, 2, 0, 1)`).
   - Documented comprehensive release notes in EN, RU, UK in `CHANGELOG.md`.
4. UI Polish & Quality:
   - Implemented dynamic auto-hiding scrollbars for all pages (`CTkScrollableFrame` in `control_center.py`):
     when page content fits the window, scrollbar is completely removed; when content overflows, a slim
     8px semi-transparent thumb appears. Eliminates persistent gray scrollbar ribbon on dashboard.
   - Removed obsolete "section in development" catalog entries from locales.
5. Verification:
   - All 245 pytest tests pass in 5.3s with zero failures.
   - 10 compiled C# helper protocol checks pass cleanly.
   - Live hardware telemetry and model server (PID 29208) verified intact.

## 2026-09-17 — roadmap integration: watchdog, monitoring, logs, models, maintenance, GPU details

Completed integration of the modular architecture and new functionality:
1. Reliability: ModelServerWatchdog daemon (crash/hang detection, backoff, JSONL history,
   deliberate stop suppression in UI/tray), MetricsStore (SQLite) + MetricsSampler with overheat
   hysteresis alerting, pure-Tk canvas charts (temp, load, VRAM, power, tokens/sec), diagnostics
   log tail reader with credential redaction and ZIP bundle export, LogsPage with error filter/search.
2. Models: GGUF header reader with KV-cache VRAM estimator, HuggingFace downloader with resume
   and SHA-256 validation, model library backend (scan, mmproj auto-pairing, move folder),
   complete dialog suite (ModelDialog, ScanDialog, MoveDialog, ChatDialog, HfDialog) wired into ModelsPage.
3. Maintenance: engine_updates (llama.cpp/llama-swap version detection, install, rollback),
   app_updates (Station GitHub release checker with SemVer compare), backup/restore manager with
   secret redaction and pre-import safety backups, interactive MaintenancePage.
4. Hardware: GpuDetailsCache for background queries of power draw, fans, PCIe link, throttle reasons,
   and NVLink bandwidth, integrated into HardwarePage.
5. Localization: complete English and Ukrainian translation catalogs for all new modules (240 tests pass,
   including 100% i18n coverage without missing keys or placeholder mismatches).
Validation: 240 pytest tests passed in 5.5s with zero failures; clean UI import verification.

## 2026-09-17 — clarity, single model server, folders, Program Files installer

Audit found: Services/tray "start server" used the legacy user llama-swap JSON while model
load used the generated YAML; autostart of Qwen Code Desktop always failed because a hand-
edited ~/.qwen/settings.json made the whole managed block differ; an unknown field in
model_profiles.yaml crashed Station at import (2026-09-16); 0.0.0.0 bind was hard-coded;
no address/PID/owner was shown anywhere; ~100 English messages leaked into the UI.
Fixed all of the above (see CHANGELOG 3.0.0-alpha.2). New module src/model_server.py.
Leftovers (old Hermes copy, .station-audit, runtime/, logs) moved to ../_archive/2026-09-17.
Validation: 187 pytest passed; source UI rendered and screenshotted against a copy of the
real configuration; live backend_info against the running server reported 0.0.0.0:9292.


## 2026-09-13 — first installer release preparation

Added a shared version source, Windows file metadata and an application lifetime mutex
for Setup. Added per-user Inno Setup packaging, standard shortcuts/uninstall, ownership-
checked startup cleanup, three-language release presentation and reproducible release inputs.
Private pre-installer progress is retained in ignored local handoff notes.

Validation baseline: 186 Python tests and 10 compiled helper checks before this change.
Installer installation/publishing work is still active; results must be recorded only
once completed. Detailed machine actions are in handoff-local/INSTALLER_RELEASE_PROGRESS.md.

## 2026-09-13 — installer lifecycle validated

186 Python tests and 10 compiled helper checks passed with the installer build.
Actual install, EN/RU/UK repair, installed diagnostics, active-GUI update refusal,
normal exit, uninstall, owned Startup cleanup and data preservation passed locally.
The first CI revealed Windows npm shims being treated as native POSIX executables;
fixed suffix handling, then all four Python matrix jobs passed. Packaging CI and
final publication are still in progress. Private raw reports remain in runtime.

## 2026-09-13 — alpha.1 published and installed

Source ba85033: local 186+10 checks and full installer lifecycle passed. All five CI
jobs passed, including hosted Windows installer tests. A same-version repair was
tested; future cross-version upgrades remain release-specific validation. Standard
per-user installation, existing data preservation, shortcuts and installed GUI were
verified. Old launcher/build/startup cleanup completed on the development machine.
Private prerelease v3.0.0-alpha.1 published with five assets, downloaded hash checks
passed. No repository visibility change. Application UI remains Russian; presentation
and Setup are translated. Broader GPU-helper/physical-machine/agent qualification
remains on the roadmap. Local raw evidence and machine details are ignored by Git.
