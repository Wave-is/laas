# Validation record

## 2026-12-06 — beta.33: действия GPU в трее

Windows: 306 pytest passed с отдельным basetemp. Включены регрессии
маршрутизации в штатное подтверждение и сохранения результатов при серии
событий и двух операциях. Реальные TCC/WDDM не переключались.
Actions 47623927300 прошёл (тестовая матрица, Windows Setup lifecycle, выпуск),
исходники 2ca72bf. GitHub Setup установлен на рабочем ПК, версия и SHA EXE
совпадают с BUILD. Окно и доступность GPU-команд в «Меню действий» проверены.

## 2026-12-05 — beta.32 на рабочем ПК

GitHub Actions 47522953988 и prerelease опубликованы. После ошибки старого
updater подтверждено пользовательское обновление beta.30 → beta.32 с Setup
exit 0. У установленного EXE SHA256 совпадает с BUILD.json, окно отвечает
на запуск с --no-startup. Ярлыки текущего пользователя указывают на beta.32.
Это проверка запуска, а не переключение GPU или полный сценарий моделей.

## 2026-12-05 — Проверка кандидата beta.32

- Windows/Python 3.13: 304 passed. Ubuntu 24.04/Python 3.12: 303 passed, 1 skipped.
- 10 helper protocol checks, PyInstaller и Inno Setup прошли. Собранный EXE
  вернул правильную версию beta.32 в doctor и реальные устройства в gpu-status.
- Публикация отклоняет старый TESTING.json. CI формирует новый после lifecycle
  теста. GitHub Actions для этих изменений ещё не запускался.
- Setup lifecycle на занятом ПК не выполнялся. Кандидат без встроенного engine.
  Артефакты и журналы: scratch/fix-beta31, локальная передача FIX_BETA31.md.

## Проверка 0.2.0-beta.31 (2026-12-05, source 7385a75)

Подробный результат: [BUILD_REVIEW_2026-12-05.md](BUILD_REVIEW_2026-12-05.md).
Это проверка существующих артефактов, без пересборки или установки.

- 302 pytest passed при полной изоляции USERPROFILE/HOME (236.14 с, exit 0).
  Обычный sandbox-прогон: 296 passed / 6 failed из-за раздачи навыков в настоящий
  home и необъявленного log в обработчике SharedServices.save. Оба дефекта
  подтверждены отдельными изолированными воспроизведениями.
- 10 compiled C# helper protocol checks passed вне sandbox; первый запуск внутри
  sandbox завершился по таймауту named pipe. Live-служба не переключала GPU.
- SHA256 артефактов и digest опубликованных installer/source/BUILD совпадают;
  ZIP CRC и выборочное побайтовое соответствие исходников проверены.
- Собранный EXE: doctor, gpu-status, отказ на неверный режим/несуществующую GPU,
  stdout generated GPU skill — успешно. GUI dashboard/hardware/startup осмотрен;
  в изолированном Windows home чтение Startup показало техническую ошибку,
  поэтому реальную автозагрузку эта проверка не подтверждает. Тестовый GUI закрыт.
- Инсталлятор и OTA содержат остановку всех одноимённых llama-процессов без
  проверки владения. Установка/обновление на занятом рабочем ПК не выполнялись.
- CI [47503283401](https://github.com/Wave-is/laas/actions/runs/47503283401):
  failure; Linux 6 failed / 295 passed / 1 skipped, Windows artifact skipped.
  Release TESTING.json относится к alpha.1. Старые успешные lifecycle-проверки
  ниже не распространяются на текущий установщик beta.31.
- Не испытаны этой сессией: tray, реальная загрузка модели/агента, GPU switching,
  Setup lifecycle, remote ComfyUI, logout/login и другой физический компьютер.

## Release 0.2.0-beta.2 baseline (2026-09-17)

- **Installer Language Prompt**: verified `ShowLanguageDialog=yes` and `UsePreviousLanguage=no` compilation with Inno Setup 6.7.3.
- **UI Polish**: tested dynamic auto-hiding scrollbars for short/tall views and mousewheel interactions across pages.
- **Test Suite**: 245/245 Python tests passed in 5.3s; 10 compiled C# helper protocol checks passed.
- **Live State**: model server (PID 29208) on port 9292 operational and healthy.

## Release 0.2.0-beta.1 baseline (2026-09-17)

The application passed **245 Python tests** and **10 compiled C# helper protocol checks** with zero failures.
This includes:
- 4 new automated tests for `ScheduleManager` and idle auto-unload timer in `tests/test_schedules.py`.
- Dialog signature regression tests in `tests/test_model_features.py` validating `ScanDialog`, `HfDialog`, and `MoveDialog`.
- 100% i18n coverage across English, Russian, and Ukrainian catalogs.
- Live hardware telemetry verified against physical 2x NVIDIA RTX A5000 (TCC) and Intel UHD 770.
- Model server (PID 29208) verified operational on port 9292.

## Roadmap integration baseline (2026-09-17)

The modular UI architecture and all roadmap extensions passed **240 Python tests** with
zero failures. This includes 30 tests across watchdog, metrics history and diagnostics, 12 tests
across model features, maintenance operations and GPU details, and comprehensive i18n
verification ensuring 100% translation coverage across EN/RU/UK without missing keys or
differing placeholders.

## Baseline before the first installer

The internal 3.0 preview passed **186 Python tests and 10 compiled C# helper protocol
checks** on Windows. Tests cover configuration transactions, process ownership,
agent adapters, startup sequencing/cancellation, service health handling, GPU mode
confirmation and simulated 0/1/2/3/4/8-GPU topologies.

Physical development checks used one Windows PC with two NVIDIA RTX A5000 cards
and an Intel display adapter. CPU inference, one selected GPU and two GPU inference,
model load/unload and backend shutdown were exercised. Qwen Desktop opened and
completed a local dialog; Pi and OpenClaw performed a local file-tool task; OpenClaw
Gateway health and owned start/stop were checked. These are historical integration
results, not a promise for every upstream agent version.

Agent-card start/stop, startup save/reload, one-time execution and cancellation were
checked with a real local fixture process. Windows shortcut creation/read/removal was
checked through COM in an isolated folder. Real Qwen Desktop was launched and stopped
from the packaged application's card. Services were exercised against local HTTP fixtures.

## Installer release

Source **ba850335d4b4bf34effccf641a05293edd51c083** passed 186 local Python tests
and 10 compiled helper checks. The actual installer passed installation, same-version
repair in EN/RU/UK, installed EXE diagnostics, active-GUI update refusal, uninstall,
owned Startup cleanup and user-data preservation. Standard per-user installation,
Start/Desktop links, AppData configuration preservation and the installed dashboard /
startup settings were checked on the development PC.

All five [CI jobs](https://github.com/Wave-is/laas/actions/runs/34756285739) passed:
Windows/Linux logic tests on Python 3.11/3.13 and Windows installer build/lifecycle.
The installer, source archive, build manifest, test record and checksums were uploaded
to the private prerelease and downloaded again with matching SHA256 hashes.

Same-version repair does not establish all future cross-version upgrades. Automated
language execution passed; interactive Setup screenshot access timed out, so visual
inspection of the Setup text is not claimed. Raw local evidence is excluded from Git
because it contains machine details. BUILD.json and TESTING.json identify release scope.

## Not yet established

- Installed new privileged GPU-helper end-to-end acceptance and live mode switching.
- A separate clean Windows machine and physical systems with other GPU counts.
- Windows logout/login with a full model + services + agents startup sequence.
- Prolonged agent sessions, largest model contexts, every native tray interaction.
- Agent-side image-generation tool binding to a remote worker.
- Full English/Ukrainian application UI (Setup and user-facing release docs are translated).

The release is an early preview. Do not equate simulated topology coverage with
physical qualification, or compiled protocol checks with installed-service validation.
