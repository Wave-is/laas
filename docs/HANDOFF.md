# Development handoff

## Текущая работа — запуск свёрнутым в трей по умолчанию (`v0.2.0-beta.53`, 2027-01-02)
- **Цель**: Сделать запуск свёрнутым в трей поведением по умолчанию при старте Windows (`--startup`), убрать мигание окна при запуске ПК, сохранить обычное открытие окна при ручном запуске, собрать и опубликовать `v0.2.0-beta.53` на GitHub как **Latest** и обновить локальный ПК.
- **Этап**: **Завершено**. Коммит `a87521610efd003f50559dde2f54b489296a0f6c` отправлен в `origin/main`. Релиз `v0.2.0-beta.53` (Release ID `507414387`) опубликован на GitHub как **Latest** (`prerelease: False`) с 6 ассетами: https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.53. **`v0.2.0-beta.53` установлена и запущена локально (`PID 43968`)**. Встроенные движки обновлены до `seppia v0.9.0 (cu134)`, `llama.cpp b13895 (CUDA 13.5)`, `llama-swap v288`.
- **Следующий конкретный шаг**: При следующей перезагрузке ПК убедиться, что Station сразу уходит в трей без мигания окна (а ручной запуск ярлыком открывает окно).
- **Критерий завершения**: `384 passed in 111.90s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`0.2.0-beta.53`, `3` GPU), `Setup-x64.exe` `1 311 533 728` байт (`SHA256: d43d3abdf1710304f6746d66c3e1b0af3de434dfcb0409e0f5281e2286bfa408`), `Update-x64.exe` `23 891 162` байт (`SHA256: f5cd260d174ec0e0f19f6399f396c82786c88988252e8ce3206fc560ae0fc85e`), `exe_sha256: 7973b91e64ec2a747e52e0fd54f674df06b7ee885f3dec09bc2125e0a154a018`, все 6 ассетов загружены.

## История — фоновое автообновление движков по умолчанию (`v0.2.0-beta.52`, 2026-12-31)
- **Цель**: Включить фоновую автоустановку обновлений движков (`llama.cpp`, `llama-swap`, `seppia`, `Strata`) по умолчанию (`engine_update_auto_install: true`), чтобы не дёргать пользователя бейджем и ручным подтверждением (работающий сервер моделей не перезапускается — новая версия попадает в новую папку `engines\active-*` и подхватывается при следующем запуске).
- **Этап**: **Завершено**. Коммит `c916d16` отправлен в `origin/main`. Релиз `v0.2.0-beta.52` (Release ID `505738892`) опубликован на GitHub как **Latest** (`prerelease: False`) с 6 ассетами: https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.52. **`v0.2.0-beta.52` установлена и запущена локально (`PID 12728`)**. Git Credential Manager переведён на постоянное хранилище `dpapi` (`%USERPROFILE%\.gcm\dpapi_store\...`).
- **Следующий конкретный шаг**: Пользовательская проверка фонового автообновления движков (при необходимости можно выключить в «Обслуживание → Движки»).
- **Критерий завершения**: `377 passed in 105.96s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`0.2.0-beta.52`), `Setup-x64.exe` `1 382 494 808` байт (`SHA256: 9ad8c8bd7b1c82339ca23b09b1e9fe71f0ecc30ad027922e600050fcd59976b6`), `Update-x64.exe` `23 892 403` байт (`SHA256: 19d27b31e2e36a374dade6003c14d559c9aea5ff32a54ef688c7e0eb362c27c5`), `exe_sha256: 5a885dea626bb2f11261d3ad2574d1b7d223e47fe1101da14fac6eee534d6af2`, все 6 ассетов загружены.

## История — исправление цикла обновления `seppia` (`v0.2.0-beta.51`, 2026-12-28)
- **Цель**: Устранить повторную загрузку `seppia` в OTA-менеджере движков: `src/engines/seppia.py::find_seppia_executable()` проверял `bundled_runtime_dir()` (старый `v0.8.3` из `{app}\engine\`) **раньше** `model_server.runtime_dir()` (управляемый `active-*` с `v0.8.6`).
- **Этап**: **Завершено**. Коммит `a77b246` отправлен в `origin/main`. Релиз `v0.2.0-beta.51` (Release ID `500508936`) опубликован на GitHub как **Latest** (`prerelease: False`) с 6 ассетами: https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.51. **`v0.2.0-beta.51` установлена и запущена локально (`PID 6420`)**.
- **Следующий конкретный шаг**: В «Обслуживание → Движки» убедиться, что `seppia v0.8.6` отображается как **`✓ Актуально`** (а обновление `llama.cpp` до `b13743` — это реальный новый суточный билд).
- **Критерий завершения**: `376 passed in 105.22s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`0.2.0-beta.51`), `Setup-x64.exe` `1 382 529 185` байт (`SHA256: 7d928a9b4cef5bd2f366f14bd8bf4ebe5f49db219921108771c94f14ea328a40`), `Update-x64.exe` `23 898 087` байт (`SHA256: b738779a2a9cfa698e17cacac8b6a37b3359ffcb0588ca01cc2fccce08846a72`), `exe_sha256: 982de76b7d87a6ffffdd2e51b884ec68a4fa709c94bd0007d1c89e6d9cc47e83`, все 6 ассетов загружены.

## История — безопасное переключение GPU при перезагрузке и защита от занятых процессов (`v0.2.0-beta.50`, 2026-12-27)
- **Цель**: Исключить зависания и `Code 43` (`CM_PROB_FAILED_POST_START`) при живом переключении WDDM↔TCC: добавить одноразовый отложенный план в `LocalAgentGpuModeHelper.cs` (применяется службой `SYSTEM` до входа пользователя и сразу удаляется во избежание цикла ребутов), проверку активных `C`/`G`/`C+G` процессов через `nvidia-smi` перед живым `-dm`, 3 кнопки в диалоге подтверждения (**«При перезагрузке»**, **«Перезагрузить сейчас»**, **«Сейчас (без ребута)»**) и флаги CLI `--on-reboot` / `--reboot` / `--force-live`.
- **Этап**: **Завершено**. Коммиты `aeeb22d` и `5dcd53f` отправлены в `origin/main`. Релиз `v0.2.0-beta.50` (Release ID `499829643`) опубликован на GitHub как **Latest** (`prerelease: False`) с 6 ассетами: https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.50. **`v0.2.0-beta.50` установлена и запущена локально (`PID 33072`)**.
- **Следующий конкретный шаг**: Переустановить/обновить службу `LocalAgentGpuModeHelper` из «Настройки → Управление режимами GPU» (чтобы подхватить новый бинарник с `ApplyPendingOnBoot`) и вернуть первую RTX A5000 из `Code 43` перезагрузкой ПК, затем проверить `--gpu-mode TCC --gpu 1 --on-reboot`.
- **Критерий завершения**: `375 passed in 104.71s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`0.2.0-beta.50`), `Setup-x64.exe` `1 382 519 575` байт (`SHA256: 5b39cb69745fc654825fd7993ececc442cf92e1010beb5140a1be006867562b0`), `Update-x64.exe` `23 895 547` байт (`SHA256: b5e1efa3e6db0747725bbdab2325cb8421cb9f0613776ab1af9927b4e71290b7`), `exe_sha256: 5cea86c049b0a5f6d11a82470efdc1a1a407ba5fd9ec6db51c7ab31d8caec39e`, все 6 ассетов загружены.

## История — единый OTA-менеджер движков (`v0.2.0-beta.49`, 2026-12-26)
- **Цель**: Объединить установку и OTA-обновление всех 4 движков (`llama.cpp`, `llama-swap`, `seppia`, `Strata`) по аналогии с OTA-обновлением Station: автоматическая фоновая проверка при старте (`engine_update_check: true`, раз в 12 ч), бейдж **`⚡ Движки (N)`** в сайдбаре, карточки движков с кнопками **«Установить» / «Обновить» / «✓ Актуально»** в разделе «Обслуживание», общий прогресс-бар, **«Обновить все»**, исправленный диалог отката и EN/UK переводы.
- **Этап**: **Завершено**. Коммиты `beta.46–49` отправлены в `origin/main` (`09c8f37..ddd951b`). Релиз `v0.2.0-beta.49` (Release ID `498645886`, коммит `3785f3a8380942a1efb55be31661aa3410280648`) опубликован на GitHub как **Latest** (`prerelease: False`) с 6 ассетами: https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.49. **`v0.2.0-beta.49` установлена и запущена локально (`PID 52308`)**.
- **Следующий конкретный шаг**: Пользовательская проверка автопроверки движков, бейджа `⚡ Движки (N)` и кнопок установки/обновления в «Обслуживание → Движки».
- **Критерий завершения**: `372 passed in 106.22s` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`0.2.0-beta.49`), `Setup-x64.exe` `1 382 518 436` байт (`SHA256: f79f3366af4f2780ada378c3c6302442766b69834841628238cd37fd5a484aeb`), `Update-x64.exe` `23 889 886` байт (`SHA256: a700611ddc8c7910063ccc252726bfa41a3e4de89e1efd8c32310245299e17d6`), `exe_sha256: 7c7be9ff3645f2efecb79d12e2092b97c374f8b9bc9c07777c67165397d01392`, все 6 ассетов загружены, `releases/latest` указывает на `v0.2.0-beta.49`.

## История — универсальная поддержка движка Strata (`v0.2.0-beta.48`, 2026-12-26)
- **Цель**: Добавить полноценную поддержку **Strata** (`Niko1221/Strata`, официальный Strata Terminal `strata.cmd` и legacy `serve/server.py`) как третьего независимого движка LAAS наряду с `llama.cpp` и `seppia`, включая все правки мониторов из `beta.46` и `beta.47`, провести живые тесты Qwen 4 на 2× RTX A5000 и обновить локальную установку.
- **Этап**: **Завершено локально** (коммит `d4739af`, `368 passed` в `pytest`, `10` проверок C# helper, `--doctor` exit `0` на `0.2.0-beta.48`). **`v0.2.0-beta.48` установлена и запущена локально (`PID 24216`)**. В локальный `model_profiles.yaml` добавлены два проверенных профиля Strata (`qwen4-35b-a3b-uncensored-q5-dual-strata` и `qwen3.8-flash-next-coder-iq1m-strata`, резервная копия `model_profiles.yaml.bak_strata_20261226`). Осталась только публикация `beta.46–48` на GitHub (ждёт интерактивной авторизации `git-credential-manager`).
- **Следующий конкретный шаг**: В терминале с доступом к GitHub-авторизации выполнить `git push origin main` и `python tools/publish_release.py`. При желании — решить, встроить ли в LAAS кнопку 1-клик установки/обновления Strata (рекомендуется) или бандлить сам Strata Terminal (~212 MB распакованный).
- **Критерий завершения**: Локальный ПК работает на `0.2.0-beta.48` (`Setup-x64.exe` `1 382 502 122` байт, `SHA256: 42e51d32b8f9e9097b0a71508d6d5fd9bd2a906d69d8bd67088e71a06af7ac6c`; `Update-x64.exe` `23 873 822` байт, `SHA256: 9c3ee2d260b806f5c20de11d61feebe8a186ba2c93099cd2f12e7070871afca1`; `exe_sha256: 703943f7d24ef772ec3c574568392ccd0e16563a6cb8b870270489cdb809b839`); после push и публикации `v0.2.0-beta.48` на GitHub как Latest задачу можно закрывать полностью.

## История — надёжное гашение экрана (`SendMessageTimeoutW`) и резервное восстановление мониторов (`v0.2.0-beta.47`, 2026-12-26)
- **Цель**: Исправить «Погасить экран» на Windows 11 (перевести `PostMessageW` → ограниченный `SendMessageTimeoutW` с `SMTO_ABORTIFHUNG` и задержкой `0.85s`), добавить резервный путь активации всех подключённых мониторов через `QDC_ALL_PATHS` в `restore_all_monitors()`/`_apply_monitor_list()` и уведомления в трее при ошибках из свёрнутого окна.
- **Этап**: Включено в `v0.2.0-beta.48` (коммит `c5614e9`, сборка `beta.47` успешно завершилась).

## История — раздел «Мониторы», выбор основного и отключение вторичных мониторов (`v0.2.0-beta.46`, 2026-12-26)
- **Цель**: Переименовать раздел и подменю трея «Экраны» → «Мониторы», добавить выбор основного монитора Windows (`set_primary_monitor`) и команды «Отключить вторичные мониторы» / «Включить все мониторы» через Windows CCD (`SetDisplayConfig`) с автосохранением предыдущей многомониторной схемы.
- **Этап**: Код проверен (`362 passed` в `pytest`, `10` проверок C# helper, `--doctor` exit `0` на `0.2.0-beta.46`), установщики собраны, **`v0.2.0-beta.46` установлена и запущена локально** (`PID 19312`). Осталась только публикация на GitHub (`git push` и `python tools/publish_release.py` зависли на `git-credential-manager get` — в Windows Credential Manager нет интерактивной сессии/токена).
- **Следующий конкретный шаг**: В терминале с доступом к GitHub-авторизации выполнить `git push origin main` (коммит `96c5a61`) и `python tools/publish_release.py`, затем обновить этот раздел на «Завершено».
- **Критерий завершения**: Коммит `96c5a61` отправлен в `origin/main`, релиз `v0.2.0-beta.46` опубликован как Latest (`prerelease: False`) с 6 ассетами (`Setup-x64.exe` `SHA256: a7951faa7483c3350f61b7f56845ad5572d09484fce6362883aaac4e8ad79e8b`, `Update-x64.exe` `SHA256: 9da89d744784d8ea87c40748c3850139db994e8e9b596203917e6d74d60b7714`, `exe_sha256: 41b482b15b6a1ffde868037fbcafaf528f7977bed44f713e055c0d8ca3497f26`).

## История — обновление движков `seppia v0.8.3`, `llama.cpp b13644`, `llama-swap v286` (`v0.2.0-beta.45`, 2026-12-23)
- **Цель**: Обновить движки на этом ПК и в автономном релизе на GitHub до актуальных версий (`sfumato-ai/seppia v0.8.3 cu134` для устранения `invalid_logits` и багов Qwen4/DFlash2/SealKV/VMM, `ggml-org/llama.cpp b13644 CUDA 13.5`, `mostlygeek/llama-swap v286`).
- **Этап**: Завершено. Релиз `v0.2.0-beta.45` (коммит `8dacb20a91a4b019e5c47ec289c77bad4ce9cad3`, Release ID `494227489`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.45.
- **Следующий конкретный шаг**: Запустить профиль `qwen4-35b-a3b-uncensored-single-tcc` на `seppia v0.8.3` и убедиться в отсутствии `invalid_logits` на длинном контексте (при повторении — сменить `seppia_kv_quant` с `seal2` на `seal4`/`fp8`).
- **Критерий завершения**: `359 passed` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.45`, `3` GPU), собраны `LocalAgentAIStation-0.2.0-beta.45-Setup-x64.exe` (`1 382 488 816` байт, `SHA256: 3a7b98f0f8a910179899b550aa52c830c4ef528685cc3ec4b06431df0e826d14`) и `LocalAgentAIStation-0.2.0-beta.45-Update-x64.exe` (`23 845 968` байт, `SHA256: 39229727709551b9ff99c2adfc0daef8067dc384c03c9bc34c93e294cd4d19f4`), `exe_sha256: 4dcbf9d87813fcd0b902b12d2355e03f19d17540be0013a83b380fd7acf6e8e3`, все 6 ассетов загружены, локальный ПК обновлён полным `Setup-x64.exe`.

## История — LAN-доступ по умолчанию для `llama.cpp` и `seppia` с переключателем local-only (`v0.2.0-beta.44`, 2026-12-21)
- **Цель**: Сделать доступ по локальной сети включённым по умолчанию для обоих движков (`llama-swap` и `seppia`) с возможностью переключения обратно в режим «только этот ПК» (`127.0.0.1`) одним флажком в «Настройки → Сеть».
- **Этап**: Завершено. Релиз `v0.2.0-beta.44` (коммит `84abd6bfe3a7c966f58033ecdc736855f4512ac9`, Release ID `490812674`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.44.
- **Следующий конкретный шаг**: Перезапустить `seppia` в запущенной `v0.2.0-beta.44`, чтобы она начала слушать `0.0.0.0:8080` и стала доступна с других ПК в локальной сети (`http://192.168.1.22:8080/v1`, `http://192.168.1.21:8080/v1`).
- **Критерий завершения**: `359 passed` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.44`), собраны `LocalAgentAIStation-0.2.0-beta.44-Setup-x64.exe` (`1 357 114 668` байт, `SHA256: 0df3d4784ebab320ea02e48795214afec2043fe87b32e19333f9434f4b0acd85`) и `LocalAgentAIStation-0.2.0-beta.44-Update-x64.exe` (`23 845 963` байт, `SHA256: e66d845748cd0324054e62dfcdb9595707df8abd036e620d3f0601145f098c3a`), `exe_sha256: ce93310dfb27a6abca0940400b25be95ea7d2c9374d1d9f47b38aec2dd81f340`, все 6 ассетов загружены, локальный ПК обновлён.

## История — исправление переключения GPU, сохранения профиля движка и выбора GPU/VRAM для `seppia` (`v0.2.0-beta.43`, 2026-12-20)
- **Цель**: Устранить все выявленные ошибки `v0.2.0-beta.42`:
  1. Зависание переключения WDDM↔TCC (deadlock `nvml.dll` при вызове `hardware.reinit()` параллельно с `gpu_details.query_via_nvml()` + 10-секундный таймаут `nvidia-smi -dm` в `LocalAgentGpuModeHelper.cs`).
  2. Падение сохранения настроек профиля из окна «Параметры движка…» на Dashboard (`ControlCenter._on_model_profile_saved() takes 1 positional argument but 2 were given`).
  3. Ложный отказ запуска `seppia` («недостаточно свободной VRAM»): `largest_vram_gpu` выбирал GPU 0 (`WDDM` с монитором) вместо GPU 1 (`TCC`), `compatibility.evaluate()` жёстко блокировал по `min_free_vram_per_gpu_mib` даже при `--vram-budget auto --embed-host`, `build_seppia_command()` не пробрасывал выбранную GPU через `CUDA_VISIBLE_DEVICES`, а `apply_gpu_choice(GPU_ONE)` перезаписывал `explicit_uuid_list`.
- **Этап**: Завершено. Релиз `v0.2.0-beta.43` (коммит `186c37ecbfbeca3529a663d30922d6026ebe46bb`, Release ID `490241954`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.43.
- **Следующий конкретный шаг**: Проверить переключение режимов GPU, сохранение параметров движка на Dashboard и запуск `seppia` на `TCC` GPU 1 в запущенной `v0.2.0-beta.43`. При желании можно также нажать «Установить службу GPU» в Настройках, чтобы обновить бинарник службы в `Program Files` до 45-секундного таймаута (`v0.2.0-beta.43` уже автоматически перепроверяет драйвер 20 с и со старой службой).
- **Критерий завершения**: `358 passed` (`pytest`), `10` проверок C# helper, `--doctor` exit `0` (`version: 0.2.0-beta.43`, GPU 0 `WDDM` `U3277WB 3840×2160`, GPU 1 `TCC`, Intel UHD 770 `2` монитора), собраны `LocalAgentAIStation-0.2.0-beta.43-Setup-x64.exe` (`1 357 093 441` байт, `SHA256: 6194007d6df2dd4e6c2611bf3cf320996675f8e737ffd501ddd5fb20175bed3c`) и `LocalAgentAIStation-0.2.0-beta.43-Update-x64.exe` (`23 846 173` байт, `SHA256: 9896b319401a848d88b72d22efb2acbf8d8a3b2e2ada3b2584179d8164195e88`), `exe_sha256: 82c2ded950d1e18ab04e21997d41ea2ac380e363a19a4d5d4d0b599275486e36`, все 6 ассетов загружены, локальный ПК обновлён.

## История — профили экранов, свежие движки и постоянная сверка TCC/WDDM (`v0.2.0-beta.42`, 2026-12-20)
- **Цель**: Обновить движки (`seppia v0.8.1 cu134`, `llama.cpp b13545 CUDA 13.5`, `llama-swap v285`), гарантировать постоянную авторитетную сверку `driver_mode`/`display_active` с `nvidia-smi` (кэш 15 с), добавить вкладку «Экраны» с визуальной картой и профилями расположения/ориентации через Windows CCD (и подменю в трее), сделать отображение мониторов компактным и переносимым, опубликовать `v0.2.0-beta.42` и полностью обновить этот ПК.
- **Этап**: Завершено. Релиз `v0.2.0-beta.42` (коммит `a1fcaa2ea2bf5a70e634993f62d4978cd4b63884`, Release ID `490019249`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.42. Полный установщик `Setup-x64.exe` устанавливается/запущен на этом ПК.
- **Следующий конкретный шаг**: Сохранить эталонный профиль экранов во вкладке «Экраны» (например, `Все 3 экрана`) и проверить восстановление из трея после переподключения кабеля; для записи экрана без переключения монитора на NVIDIA рекомендовано использовать **Intel Quick Sync (QSV)** через OBS Studio (`Ctrl+F9` + Replay Buffer) или `ffmpeg` (`hevc_qsv`).
- **Критерий завершения**: `351` тест `pytest` и `10` проверок C# helper пройдены, собраны `LocalAgentAIStation-0.2.0-beta.42-Setup-x64.exe` (`1 357 115 091` байт, `SHA256: 0d27cc64882b448f3e9b4c4f19aea54ec631f6ef0b8e43789fc4249c3bb52ba4`) и `LocalAgentAIStation-0.2.0-beta.42-Update-x64.exe` (`23 845 859` байт, `SHA256: 7a388d095674c6f7e69c500280881e7bcecca92bb9962874899ed166d91c04ac`), `exe_sha256: 9b4b92e4a831f1faf6efcef860e640a3a7f98af549aa085e3f0f0936b1c208a4`, `--doctor` exit `0` (обе RTX A5000 `[TCC]`, на Intel UHD 770 видны `U3277WB 3840×2160 | P185FPC 1080×1920 ↻270° | P185FPC 1080×1920 ↻270°`), `releases/latest` и OTA-проверка из `0.2.0-beta.41` указывают на `v0.2.0-beta.42`.

## История — честные режимы TCC/WDDM и отображение мониторов на каждой GPU (`v0.2.0-beta.41`, 2026-12-20)
- **Цель**: Гарантировать достоверное отображение режимов WDDM/TCC (детекция противоречий NVML + 10-секундное окно авторитетного `nvidia-smi` после сброса + пауза опроса во время `SWITCHING`), сортировку по PCI Bus ID и защиту всех карт с активным дисплеем в `first_wddm_rest_tcc`, отображать все подключённые мониторы (`DISPLAY1 (2560×1440)` и т. д.) на каждой видеокарте (NVIDIA/Intel/AMD) на Dashboard, вкладке «Оборудование» и в окне подтверждения, очищать старый `{app}\engine` при полной установке, собрать и опубликовать `v0.2.0-beta.41`, затем обновить этот ПК.
- **Этап**: Завершено. Релиз `v0.2.0-beta.41` (коммит `f2d430920a3b94fed7fa2c1e3e5373287bf4ac4b`, Release ID `490007394`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.41. Локальная установка на этом ПК обновлена до `0.2.0-beta.41` с сохранёнными движками `seppia v0.8.0 (cu134)`, `llama.cpp b13501`, `llama-swap v284` и запущена.
- **Следующий конкретный шаг**: Пользовательская проверка отображения мониторов и переключения режимов GPU в запущенной `v0.2.0-beta.41`.
- **Критерий завершения**: `346` тестов `pytest` и `10` проверок C# helper пройдены, собраны `LocalAgentAIStation-0.2.0-beta.41-Setup-x64.exe` (`1 356 215 084` байт, `SHA256: a875eb73b4e5d65d5fd83f6b8cece8fd9443e4f85c5b6b8a4d25ebb4ae563271`) и `LocalAgentAIStation-0.2.0-beta.41-Update-x64.exe` (`23 821 391` байт, `SHA256: 883ef45d409410da7c3de735ca413ffe8f0263eb5254025371519f21f15d978b`), `exe_sha256: e34062d7f8d76b56529599b156add53dad0f0e31a2e53d8cebc7d949f490b9b7`, `--doctor` exit `0` (видит 3 монитора `DISPLAY5`, `DISPLAY6`, `DISPLAY7` на `Intel(R) UHD Graphics 770`), `releases/latest` и OTA-проверка из `0.2.0-beta.40` указывают на `v0.2.0-beta.41`, локальный ПК обновлён.

## История — обновление всех движков и компонентов (`v0.2.0-beta.40`, 2026-12-19)
- **Цель**: Обновить устаревшие движки (`seppia` `empatraai v0.5.0-empatra.1` → `sfumato-ai/seppia v0.8.0 cu134`, `llama.cpp b10869` → `b13501 CUDA 13.5`, `llama-swap v255` → `v284`) и Python-зависимости (`PyYAML 6.0.5`, `json5 0.17.3`), исправить `--vision-path` для `seppia v0.8.0`, перевести `fetch_engines.py` и `engine_updates.py` на актуальный upstream, собрать `Setup-x64.exe` и `Update-x64.exe` и опубликовать `v0.2.0-beta.40` как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.40` (коммит `89c93c136b47858ca0e2144b029bbcac2ff87fb7`, Release ID `488946275`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.40.
- **Следующий конкретный шаг**: Для получения новых движков (`seppia v0.8.0`, `llama.cpp b13501`, `llama-swap v284`) на установленных ПК использовать полный автономный установщик `Setup-x64.exe` (так как компактный `Update-x64.exe` обновляет только ядро без `engine/`), либо нажать проверку обновлений движка в разделе «Обслуживание».
- **Критерий завершения**: `339` тестов `pytest` и `10` проверок C# helper пройдены, собраны `LocalAgentAIStation-0.2.0-beta.40-Setup-x64.exe` (`1 348 369 886` байт, `SHA256: 3021994a5c071fa45f99812ae0c26820f5b032661f726da73b50ab25e791155c`) и `LocalAgentAIStation-0.2.0-beta.40-Update-x64.exe` (`23 815 806` байт, `SHA256: 177b0e0237206900e5c2464f7fa21707049be7d287e8e63a4680ea070c7812cd`), `exe_sha256: be015104882b671f2862f25a1baa058bc352f25ec25bd6d278636f0599525949`, `--doctor` exit `0`, все `6` артефактов загружены и доступны через `releases/latest` и OTA-проверку.

## История — комплексное развитие LAAS (v0.2.0-beta.39, 2026-12-15)
- **Цель**: Исправить скрытые ошибки (расписания GPU/idle-unload, watchdog для `seppia`, порты/парсеры кластера и `telemetry_server`, обновление `seppia` в движках, паритет `seppia` в трее), добавить режим «Не давать ПК уснуть», Wake-on-LAN, глобальные горячие клавиши, компактный OTA-апдейт (`Update-x64.exe`), удалённое управление кластером, режим лёгкого клиента, сценарии на Dashboard/в трее, живую телеметрию инференса, адаптеры `Claude Code` / `Codex CLI` / `OpenCode`, опциональный LAN API-ключ, мастер первого запуска и советник VRAM, затем выпустить `v0.2.0-beta.39` на GitHub как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.39` (коммит `436e8811cd76b1bbe9404b6c21b4a42c949dfa24`, Release ID `483743846`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.39.
- **Следующий конкретный шаг**: Обновить работающие экземпляры LAAS через встроенное OTA-обновление (скачает компактный `Update-x64.exe`, `23 810 655` байт вместо полного `1.07` ГБ) или через полный автономный установщик `Setup-x64.exe`.
- **Критерий завершения**: `339` тестов `pytest` (включая `tests/test_autonomous_upgrades.py` и `tests/test_i18n.py`) и `10` проверок C# helper пройдены, собраны `LocalAgentAIStation-0.2.0-beta.39-Setup-x64.exe` (`1 069 910 663` байт, `SHA256: c9f0de11997fcf543f20af80d2e4f8a2d4d15b52e9918ece80abff1296479c5a`) и `LocalAgentAIStation-0.2.0-beta.39-Update-x64.exe` (`23 810 655` байт, `SHA256: f9860a38dafba15d0a96dc1c0dfe3e5736e13efe2ca15775ecc23b5c8ec0049e`), `exe_sha256: 05bfbdf3fe1b0eb097c7f58d8473e92f7429b748ffcbe832e9c954f57843a667`, `--doctor` exit `0`, все `6` артефактов загружены и доступны через `releases/latest` и OTA-проверку.

## История — принудительное выключение экрана из трея и устранение зависаний UI (v0.2.0-beta.38, 2026-12-15)
- **Цель**: Добавить в меню трея и быстрое меню LAAS действие «Погасить экран» (`SC_MONITORPOWER` через `PostMessageW` с короткой задержкой), устранить причины зависания интерфейса и команд на слабых/нагруженных ПК, собрать автономный релиз `v0.2.0-beta.38` и опубликовать на GitHub как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.38` (коммит `a0ca08dd9e959ab999a0ec792245dc1583a02287`, Release ID `483485026`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.38.
- **Следующий конкретный шаг**: Обновить работающие экземпляры на ноутбуке / ПК через встроенную кнопку OTA-обновления или установщик `0.2.0-beta.38` и проверить пункт «Погасить экран» в трее и отзывчивость UI под нагрузкой.
- **Критерий завершения**: `326` тестов `pytest` (включая `tests/test_display_power_and_responsiveness.py` и `tests/test_i18n.py`) и `10` проверок C# helper пройдены, собран `LocalAgentAIStation-0.2.0-beta.38-Setup-x64.exe` (`1 070 001 855` байт, `SHA256: b696415bd35e3bd122c9fac1411471213dd5161ab194f63f4a2281c080c3850e`), `exe_sha256: f32976cef53a8ac4ae59c335ee633e35571836ed18eb470f42697b9ca0bf957f`, `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` exit `0`, `releases/latest` и OTA-проверка из `0.2.0-beta.37` указывают на `v0.2.0-beta.38`.

## История — устранение дребезга кнопок переключателя на Dashboard (v0.2.0-beta.37, 2026-12-11)
- **Цель**: Устранить периодическое передёргивание/мерцание кнопок на Dashboard (`llama.cpp | seppia` и кнопок управления) каждые 3 с при опросе телеметрии, добавить регрессионный тест и выпустить `v0.2.0-beta.37` на GitHub как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.37` (коммит `0f83e075ff791e321fd0b2b43a6ec1fa39628bcd`, Release ID `478175590`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.37.
- **Следующий конкретный шаг**: Обновить работающие экземпляры на ноутбуке / ПК через встроенную кнопку OTA-обновления или установщик `0.2.0-beta.37` и убедиться в отсутствии передёргивания кнопок на Dashboard.
- **Критерий завершения**: `317` тестов `pytest` (включая `test_engine_switch_and_station_button_no_flicker_on_poll`) и `10` проверок C# helper пройдены, собран `LocalAgentAIStation-0.2.0-beta.37-Setup-x64.exe` (`1 069 985 420` байт, `SHA256: 1259b9799773e6aa78f4c2779c17de67718ae162fbfc258c18958d809a712811`), `dist/LocalAgentAIStation/LocalAgentAIStation.exe --doctor` exit `0`, `releases/latest` и OTA-проверка указывают на `v0.2.0-beta.37`.

## История — исправление OTA-обновления Tcl/Tk (_internal) и 1-клик переключение seppia / llama.cpp (v0.2.0-beta.36, 2026-12-11)
- **Цель**: Исправить критический сбой запуска после OTA-обновления `v0.2.0-beta.35` (`tcl86t.dll 8.6.15` vs `init.tcl 8.6.14`), сделать выбор и переключение движков `llama.cpp` ↔ `seppia` наглядным и доступным в 1 клик на Dashboard и в разделе Модели, проверить реальное обновление локальной установки, собрать автономный релиз `v0.2.0-beta.36` и опубликовать на GitHub как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.36` (коммит `dea1423a92227d6e11d39c6574a5b7183d93818e`, Release ID `478098256`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.36. Локальная установка в `C:\Users\iswav\AppData\Local\Programs\Local Agent AI Station` обновлена на `0.2.0-beta.36` и проверена.
- **Следующий конкретный шаг**: При работе с `seppia` выбрать нужный профиль на Dashboard («Обзор станции»), переключить «Движок профиля: seppia» и нажать `▶` для живого запуска модели.
- **Критерий завершения**: `316` тестов `pytest` и `10` проверок протокола C# helper пройдены, собран `LocalAgentAIStation-0.2.0-beta.36-Setup-x64.exe` (1 069 993 914 байт, `SHA256: fe5b52fb0d21f0137a44f474bf7ea4c54e2126759bc68ad71343359b02c9a352`), локальная установка заменена (`tcl86t.dll 8.6.14`, `python313.dll 3.13.2`, `seppia.exe`), `--doctor` exit 0, GUI запускается без ошибок (`station.log`: `Discovered 2 models from 4 cluster LLM nodes`), `releases/latest` и OTA-проверка указывают на `v0.2.0-beta.36`.

## История — выпуск автономного релиза v0.2.0-beta.35 без прокси телеметрии seppia (2026-12-10)
- **Цель**: Убрать лишний HTTP/SSE-прокси `seppia_proxy.py` (прямое подключение `seppia.exe` к порту профиля с сохранением парсинга логов для Dashboard/Tray), пересобрать автономный релиз `v0.2.0-beta.35` и опубликовать на GitHub как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.35` (коммит `0211becac4da35508decfbee806d1b947af4ed93`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.35.
- **Следующий конкретный шаг**: При установке на целевом ПК проверить работу `seppia.exe` с моделью напрямую на порту профиля.
- **Критерий завершения**: 313 тестов `pytest` и 10 проверок протокола C# helper пройдены, собран `LocalAgentAIStation-0.2.0-beta.35-Setup-x64.exe` (`SHA256: 3e2904e60b90ad490d34993defe8982d774cccde7ef924b11987515934a62a3c`, 1 069 964 746 байт), `releases/latest` и OTA-проверка указывают на `v0.2.0-beta.35`.

## Текущая работа — выпуск автономного релиза v0.2.0-beta.34 с движком seppia и прокси телеметрии (2026-12-10)
- **Цель**: Добавить полноценную поддержку инференс-движка `seppia` (включая `empatraai/seppia` с `--vram-budget`), HTTP/SSE-прокси телеметрии (`Telemetry compat: auto | on | off`), автономное пакетирование движков (`llama.cpp`, `llama-swap`, `seppia v0.5.0-empatra.1`), собрать инсталлятор `v0.2.0-beta.34` и опубликовать на GitHub как **Latest**.
- **Этап**: Завершено. Релиз `v0.2.0-beta.34` (коммит `c7150dfd7ff69108a426a2f2b73d3e39882b8009`) опубликован на GitHub как Latest (`prerelease: False`): https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.34.
- **Следующий конкретный шаг**: При установке на целевом ПК выполнить живую проверку инференса `seppia.exe` с GGUF-моделью и прокси телеметрии в клиенте.
- **Критерий завершения**: 314 тестов `pytest` и 10 проверок протокола C# helper пройдены, `seppia.exe v0.5.0-empatra.1` (`serve --help-all`) проверен и упакован в `LocalAgentAIStation-0.2.0-beta.34-Setup-x64.exe` (`SHA256: 1812edefe2d742d5528a941141e774ddd74fa4ffd18032f57aa0d8d8ed77ce4c`), `releases/latest` и OTA-проверка указывают на `v0.2.0-beta.34`.

## Текущая работа — локальные профили Qwen Uncensored (2026-12-06)

В LAAS и Qwen Desktop записаны четыре одинаково именованных профиля Qwen 4 /
3.8 Uncensored на одной и двух RTX A5000. Все прошли фактический промпт с
214 тысячами токенов, vision и тест вызова инструментов. Штатный сервер
localhost:9292 запущен Station с Qwen 4 Dual Q4_K_M, Flash Attention и MTP2.
Однокарточные профили используют UUID второй GPU. Схема GPU0 WDDM / GPU1 TCC
проверена симуляцией поверх текущих данных, физический режим обеих GPU — TCC.
Локальная контрольная точка и возврат в handoff-local/QWEN_UNCENSORED.md.

## Текущая работа — beta.33 выпущена и установлена (2026-12-06)

После восстановления beta.32 запущена старая копия из Program Files.
В текущих исходниках найдена независимая регрессия: команды GPU из трея
не доходят до обработчика, а переполненная очередь может удалить результат
фоновой операции. Маршрутизация и учёт фоновых операций исправлены.
66 целевых и 306 полных тестов прошли в отдельных temp. GitHub Actions
47623927300 прошёл и опубликовал beta.33 (2ca72bf). Официальный Setup проверен
по SHA256 и установлен в пользовательский каталог, EXE совпадает с BUILD.
Окно отвечает, пункты GPU в «Меню действий» доступны. Desktop, Пуск и Startup
ведут на beta.33. Старая beta.18 закрыта, её EXE и общий ярлык отключены
с возможностью возврата. Старая запись удаления и файлы рядом с helper
сохранены. GPU helper работает. Режимы GPU не менялись. Локальные сведения,
журналы и возврат: handoff-local/TRAY_BETA33.md.

## Текущая работа — запуск после неудачного обновления восстановлен (2026-12-05)

Опубликованная beta.32 соответствует b5ca3b5 и Actions 47522953988.
Старый updater из установки Program Files вызвал per-user Setup с /ALLUSERS
и получил exit 5. Перед восстановлением оставались пользовательская beta.30
и системная beta.18. Подлинный Setup beta.32 скачан и проверен по SHA256.
Восстановлена пользовательская установка с /CURRENTUSER. Setup exit 0,
установленный EXE совпадает с BUILD.json; запущен с --no-startup, окно
«центр управления» отвечает. Desktop и пользовательский Start Menu ведут на
beta.32. Общий Start Menu ещё содержит ярлык beta.18. Helper Running / Auto.
Данные, режимы GPU и модели не менялись. Изменения только в заметках.
Следующий шаг при повторении: проверить, какой ярлык запустил legacy-копию.
Журнал Setup и детали в scratch/recovery-beta32 и handoff-local/RECOVERY_BETA32.md.

## История — исправления beta.32 (2026-12-05)

Владелец поручил отправлять каждую готовую версию на GitHub. Правило и выпуск
через CI описаны в [RELEASING.md](RELEASING.md). Текущий этап: отправка beta.32
и проверка результата GitHub Actions; локальный кандидат не используется как
официальный артефакт. Критерий: опубликован тег и проверенный набор файлов.

Запрос «так почини». Исправлены дефекты из [аудита beta.31](BUILD_REVIEW_2026-12-05.md).
Убрана остановка по имени в Setup/OTA. Setup блокирует установку по mutex
активного GUI. OTA останавливает только проверенный собственный llama-swap
и ждёт штатного выхода GUI. Сохранение ComfyUI переживает ошибку раздачи
навыков. Навыки используют каталоги адаптеров и настройки Station.
Изолированы test homes, исправлены Linux regressions и 64-bit Win32 mutex.
Публикация валидирует TESTING.json и контрольные суммы до сетевых изменений.
CI формирует отчёт из теста конкретного установщика.

Проверки: Windows 304 passed, Ubuntu 24.04 Python 3.12 — 303 passed/1 skipped,
C# helper — 10, PyInstaller и Inno Setup собрали beta.32, EXE doctor/gpu-status
успешны. Старый TESTING.json отклоняется локально. Журналы и кандидат:
scratch/fix-beta31. BUILD кандидата обозначает незакоммиченное рабочее дерево,
а не официальный source commit. Официальные файлы dist всё ещё beta.31.

Следующий шаг выпуска: зафиксировать проверенное дерево, дождаться GitHub Actions
и пройти Setup lifecycle в чистой Windows (включая сохранение чужих llama-процессов).
Кандидат без встроенных llama-движков. Критерий выпуска: отчёт CI/lifecycle
для того же коммита/инсталлятора, проверка обновления и установочных файлов.
Текущие копии beta.30/beta.18 на ПК не заменены. Установка и публикация кандидата
не выполнялись. См. handoff-local/FIX_BETA31.md. Сведения ниже — история.

Updated: 2026-12-05. **Release v0.2.0-beta.31: Agent-Accessible Per-GPU TCC/WDDM Switching.**

## История задачи выпуска beta.31 — до проверки выше
- **Цель**: Добавить программный/агентский функционал переключения отдельной видеокарты NVIDIA в режим TCC и обратно в WDDM (CLI `--gpu-status`, `--gpu-mode`, навык `laas-gpu-mode` для агентов, исправление пути установки helper-службы в Program Files) и выпустить новый билд `v0.2.0-beta.31`.
- **Этап**: Сборка нового релиза `v0.2.0-beta.31` через `build_installer.ps1`.
- **Следующий конкретный шаг**: Зафиксировать коммит, собрать инсталлятор `LocalAgentAIStation-0.2.0-beta.31-Setup-x64.exe` и обновить `tools/handoff_snapshot.py`.
- **Критерий завершения**: Все тесты pytest и C# helper protocol checks пройдены, собран инсталлятор `dist/release/LocalAgentAIStation-0.2.0-beta.31-Setup-x64.exe` и `dist/release/BUILD.json`.
- **Подтверждённые результаты**:
  1. Реализован `apply_window_icon` в `src/ui/common.py`, устанавливающий иконку окна и класса Win32 нативно через Win32 API (`SendMessageW` WM_SETICON, `SetClassLongPtrW` GCLP_HICON/HICONSM с 64-битными argtypes) и `iconphoto(True)`. Исключено появление синего пера Tkinter при инициализации и при восстановлении из трея.
  2. В `src/ui/update_dialog.py` исправлен битый путь к `assets/app.ico` на `apply_window_icon`.
  3. `psutil.disk_usage`, `virtual_memory`, `cpu_percent` вынесены из UI-потока `_update_dashboard` в фоновый воркер `_poll()`.
  4. Удалён дублирующий вызов `_refresh_tray` на каждом тике телеметрии.
  5. UI-поток переведён на `THREAD_PRIORITY_ABOVE_NORMAL` на Windows.
  6. Отрисовка страниц изолирована (`_update_hardware`, `_refresh_service_cards`, `_update_dashboard` выполняются только для активной страницы).
  7. Версия повышена до `v0.2.0-beta.30`. Все 297 тестов pytest пройдены успешно.
  8. Инсталлятор Inno Setup 6.7.3 скомпилирован (`dist/release/LocalAgentAIStation-0.2.0-beta.30-Setup-x64.exe`, 557 МБ).
  9. Инсталляция развернута в `%LOCALAPPDATA%\Programs\Local Agent AI Station`, `BUILD.json` верифицирован, процесс Station успешно запущен (PID 69284).

Current progress:
- **Startup Progress Banner Orphan Fix (`src/ui/startup_controls.py`)**: Removed duplicate frame creation inside `_build_startup_settings` that previously overwrote `self.startup_banner`, causing `grid_remove()` in `_startup_done` to operate on an un-gridded instance while leaving the active banner visible on screen.
- **Top Action Bar in Autostart Settings (`src/ui/startup_controls.py`)**: Moved «Сохранить запуск» and «Отчёт последнего автозапуска» buttons along with the status summary label to the top of the startup settings card for instant accessibility without scrolling.

- **Elevated OTA Updater for Program Files (`src/app_updates.py`)**: Enhanced `apply_update.ps1` generation logic to trigger `-Verb RunAs` when update encounters exit code 5 (Access Denied) or target is in `Program Files`. Decoupled working directory and launcher fallback.
- **Autostart Preference Auto-Save & Clean Watchdog Exit (`src/ui/startup_controls.py`, `src/ui/control_center.py`)**: Added instant `command=self._save_startup_settings` on autostart checkboxes and model dropdown. Selecting "Без модели" clears `active_model_profile` to `'none'`. Station shutdown (`quit_app`) notifies watchdog so clean exits are never treated as crashed instances requiring model recovery.

- **Pixel-Perfect Master Dashboard Grid (`control_center.py`)**: All dashboard sections (top stats, GPU cards, bottom cards) now share a single master grid with `uniform='dash_col'` and matching symmetric margins. The right boundary of the left 2/3 cards aligns mathematically and visually with the 2nd column boundary of the top tiles and GPU cards.
- **Compare-Timestamp File Preservation (`Station.iss`)**: Replaced `ignoreversion` with `comparetimestamp` on `_internal` DLLs, dependencies, and engine files. Inno Setup skips identical DLLs, completely preventing `DeleteFile: Access Denied code 5` errors on shared libraries like `MSVCP140.dll`.
- **Force Process Tree & VRAM Cleanup (`Station.iss`, `app_updates.py`)**: `PrepareToInstall` and `apply_update.ps1` execute `taskkill /F /T` across `LocalAgentAIStation`, `llama-swap`, and `llama-server`. Completely frees all GPU VRAM before installation and eliminates orphan processes.
- **Station Self-Management of Engine**: Removed external powershell restart of `llama-swap` during update. Station starts cleanly on relaunch, starts its own model server via `supervisor.py` with proper tracking in `processes.json`, preventing "Работает (не Station)" and out-of-VRAM startup crashes.
- **Shortened Model Status (`control_center.py`, `locales/`)**: Shortened model status text to «Модель запущена: {url}, id: {ids}», and added `wraplength=520` so the text wraps neatly and never expands the card width.

- **PyInstaller `_MEI...` Cleanup Error Fixed**: Eliminated `Failed to remove temporary directory: %TEMP%\_MEI...` by setting `cwd=child_cwd` and `close_fds=True` in `supervisor.py` and `tempfile.gettempdir()` in `control_center.py` restart calls.
- **Unified Dashboard Controls**: Converted Model and llama-swap dashboard rows to 44px icon buttons (`▶`, `⏹`, `🔧`) matching the Agent row.
- **Tray Controls Lazy Initialization Guard**: Added safety checks in `src/ui/tray_controls.py` preventing `AttributeError: '_tkinter.tkapp' object has no attribute 'tray_sources'` when telemetry polls before the settings page is rendered.
- **Fixed StartupRunner Import**: Resolved `NameError: name 'StartupRunner' is not defined` during background services initialization on startup in `ControlCenter`.
- **Elevated Updater for Program Files**: `src/app_updates.py` automatically passes `-Verb RunAs` and decouples working directory from temporary folders when updating installations in `C:\Program Files`.
- **VM Performance & UI Responsiveness (Lazy Loading)**: Implemented on-demand lazy page creation in `ControlCenter`. Only the initial `station` page is built at startup, deferring all other 11 heavy pages (~400+ canvas widgets) until requested by the user.
- **Non-GPU Hardware Probe Bypass**: Instant return in `GpuDetailsCache.refresh()` when `nvidia-smi` is absent.
- **Single-Instance Mutex Canonicalization**: Normalized directory paths and Win32 named mutex hashing to prevent duplicate executions.
- **Vision Model Backend CLI Parameters**: Added `--no-mmproj-offload`, `--image-min-tokens <N>`, and `--image-max-tokens <N>`.
- **CUDA 13 Runtime DLLs Bundled**: `cublas64_13.dll` (50MB), `cublasLt64_13.dll` (477MB), and `nvcudart_hybrid64.dll` (1.1MB) placed into `D:\AI\QWEN_LOCAL_STACK_2026\llama.cpp` and packaged into `{app}\engine\llama.cpp` by `build_installer.ps1`. Full GPU compute out of the box on remote PCs.
- **Model Qualification Import Fixed**: corrected relative import in `src/ui/pages/models.py` (`from ...qualification import qualify_model`), eliminating `No module named 'src.ui.qualification'` error.
- **Purged Legacy 3.0.0-alpha.1 & Hardened OTA**: deleted obsolete release and tag `v3.0.0-alpha.1` from GitHub; added major version guard in SemVer comparisons; enhanced `apply_update.ps1` with `%TEMP%\laas_update.log`, codes 0/6, and fallback launcher.
- **Agent Settings Sync & Test Sandboxing**: `tests/conftest.py` now sandboxes `QWEN_HOME`, `HERMES_HOME`, `PI_CODING_AGENT_DIR`, `OPENCLAW_HOME`, and `LOCALAPPDATA` so tests never overwrite user agent settings. Station silently keeps agent configurations in sync before launch and on boot.
- **Compact Icon Agent Controls**: replaced massive text buttons with clean 44px symbol buttons: Play (`▶`), Stop (`⏹`), and Settings (`🔧`) on Dashboard and Agents page.
- **Direct Agent Launch**: `▶` launches agent directly without blocking diff or review modals. Dedicated `🔧` button opens configuration review dialog to preview and synchronize model endpoints with agent configs.
- **OTA Auto-Download by Default**: `app_update_auto_download: True` in config; 1-click restart immediately applies update and relaunches Station.
- **Legacy Release Tag Filter**: `src/app_updates.py` ignores legacy `3.0.0-alpha.1` release so SemVer comparison targets the active `0.2.0-beta.*` release line.

## Current state

The official release is published at
[Wave-is/laas](https://github.com/Wave-is/laas/releases/tag/v0.2.0-beta.13).
Repository visibility is public. Setup, release notes, README, quick-start,
and application UI are fully localized in English, Russian and Ukrainian.

Release source: `e7e55584da25164f9b8c005f7e7c805eb38cbddb`.
Later documentation-only commits do not change the built installer or executable.
BUILD.json, TESTING.json and SHA256SUMS.txt accompany the installer and source archive.
All five uploaded assets were downloaded and verified by SHA256.

Completed on the development machine: standard per-user installation, data transfer
with verified backup, old Station launcher/build cleanup and old GPU-service removal.
Hermes remains installed, without Windows startup entries. Machine-specific details
and exact paths belong in handoff-local. Application and component startup are off.
The normal application is now installed under LOCALAPPDATA/Programs; its data is in
LOCALAPPDATA/LocalAgentAIStation. Models and external agents remain separate.

## Verified

186 Python tests + 10 compiled C# helper protocol checks passed. Installer installation,
EN/RU/UK repair, installed diagnostics, running-app update refusal, normal exit,
uninstall, owned Startup cleanup and data preservation passed. Standard Start/Desktop
shortcuts, installed dashboard and startup settings were checked on the development PC.
All five [GitHub CI jobs](https://github.com/Wave-is/laas/actions/runs/34756285739)
passed, including installer lifecycle checks on a hosted Windows runner.
See VALIDATION.md and the release TESTING.json for boundaries.

## Next product work

- Complete acceptance of the separately installed privileged GPU helper. Setup does
  not install it; GPU monitoring does not require it. Do not claim live switching verified.
- Other physical Windows machines/GPU counts; prolonged agent/max-context sessions.
- Full English/Ukrainian GUI and agent-side image-generation tool integration.
- Cross-version upgrade acceptance for each later release; this release tested repair.

This installer/publication task is complete; the broader roadmap is not.

## Continuing safely

Follow the checkpoint protocol in AGENTS.md before long operations. Stop only owned
processes; keep GPU modes, model selection and agent selection independent. Do not
contact paused remote services automatically. Preserve user data and private evidence.

The shared main history starts with an audited root snapshot. Old local historical
branches must not be pushed. Use src/version.py for both semantic and Windows versions;
follow RELEASING.md for each new release. Do not change repository visibility implicitly.

Commands: `python -m pytest -q`, `build_installer.ps1`, `python tools/handoff_snapshot.py`.
The installer test refuses an existing installation: do not force it over a user's
working copy. Source map: ARCHITECTURE.md. Public validation: VALIDATION.md.

