# Руководство разработчика (Linux)

Полная инструкция по устройству кодовой базы **Smart Sight**, настройке рабочего окружения на Linux, анализу клиентских скриптов, тестированию, отладке с горячей перезагрузкой (`F10`) и подготовке изменений.

---

## 1. Требования и первичная настройка

### Необходимые инструменты (Linux)
- **`python2.7`** — обязателен: клиент «Мир танков» исполняет байткод Python 2.7 (`magic 03f30d0a`). На нём же запускаются все юнит-тесты и компиляция `.pyc`.
- **`python3`** (3.8+) — используется всеми утилитами в `tools/`.
- **`pycdc` (Decompyle++)** — требуется только при декомпиляции скриптов из `scripts.pkg` клиента (`extract_client_scripts.py` / `check_client_update.py`). Для написания кода, прогона тестов и сборки `.mtmod` он не нужен.
- *(Опционально)* Docker с образом `python:2.7-slim`, если в вашем дистрибутиве Linux нет нативного пакета `python2.7`.

### Настройка локального `.env`
Локальные пути к установленному клиенту игры и декомпилятору никогда не коммитятся в репозиторий — они задаются через `.env` (в `.gitignore`):

```bash
cp .env.example .env
```

Содержимое `.env`:
```ini
# Корневая папка установленного клиента «Мир танков» (содержит version.xml, res/, mods/, res_mods/)
TANKI_GAME_DIR=/path/to/Tanki

# Путь к бинарнику pycdc или имя команды, если он уже в PATH
PYCDC_BIN=pycdc
```

Приоритет загрузки настроек в [tools/env_config.py](../tools/env_config.py):
1. CLI-флаг (`--game-dir`, `--pycdc`);
2. Переменная окружения (`TANKI_GAME_DIR`, `PYCDC_BIN`);
3. Файл `.env` в корне репозитория;
4. Поиск `pycdc` в системном `PATH` (`shutil.which`).

---

## 2. Архитектура репозитория и назначение модулей

```text
smart-sight/
├── src/
│   ├── mod_smart_sight.py            # Точка входа клиента: init() / fini()
│   └── smart_sight/
│       ├── __init__.py               # __version__ мода ('1.0.0')
│       ├── core/
│       │   ├── hooks.py              # HookManager (hook_before/after/around, unhook_all)
│       │   └── loader.py             # Инициализация компонентов, хуки режимов, клавиши/мышь, reload_mod (F10)
│       ├── aiming/
│       │   ├── arcade.py             # ArcadeAimCorrection (плоская проекция, ручной LAlt)
│       │   ├── sniper.py             # SniperAimCorrection (3D-проекция, ручной LAlt)
│       │   ├── strategic.py          # StrategicAimCorrection (игнор техники, высота цели, ручной Y)
│       │   └── info.py               # AimingInfo (телеметрия сведения и траектории)
│       ├── scanner/
│       │   ├── vehicle_info.py       # Проверки is_vehicle / is_alive / is_enemy / speed / shortName
│       │   ├── bounds.py             # Локальные габариты техники (с кэшем по typeDescriptor.name)
│       │   ├── scanners.py           # Broad-phase отсечка + Standard / XRay / BBox / BEllipse сканеры
│       │   ├── target_info.py        # Состояние захваченной цели, кэш высоты, relock / expiry таймеры
│       │   └── tracker.py            # TargetScanner (оркестратор сканирования, авто/ручной захват)
│       ├── math/
│       │   ├── vectors.py            # Чистый Vec3 / 4x4 Mat4 (BigWorld row-major) и векторная алгебра
│       │   ├── geometry.py           # AABB, UnitBoundingBox, BoundingSphere, UnitBoundingEllipsoid
│       │   ├── collision.py          # collide_static, collide_vehicle(s), compute_trajectory_points
│       │   ├── vehicle.py            # Расчёт габаритной высоты танка и мирового вектора высоты
│       │   └── ballistics.py         # Математика сведения и баллистики (адаптер под API 1.47)
│       ├── plugins/
│       │   ├── advanced_arty.py      # AdvancedArtyPlugin (ArtyCamera: интерполяция, питч, орто-вид)
│       │   └── gun_marker_fix.py     # GunMarkerFixPlugin (7-tuple хук VehicleGunRotator)
│       ├── ui/
│       │   ├── hud_panel.py          # HudTextPanel поверх BigWorld GUI.Text + GUI.Simple (с кэшем подложки)
│       │   └── hud_controller.py     # BattleHudController (обновление, скрытие по V, drag'n'drop и editMode)
│       ├── config/
│       │   └── settings.py           # DEFAULT_CONFIG, resolve_config_path, load_config (deep_merge), save_config
│       └── utils/
│           ├── callbacks.py          # CallbackLoop поверх BigWorld.callback / cancelCallback
│           ├── keyboard.py           # KeyEvent (от BigWorld), Shortcut, ShortcutHandle, parse_shortcut
│           ├── messages.py           # Боевые уведомления (battlePlayerMessages) и SystemMessages в ангаре
│           └── text.py               # Безопасное форматирование шаблонов ({if|...}) и транслитерация для .font
├── tests/                            # Полностью офлайн юнит-тесты (не требуют запущенного клиента)
├── tools/                            # Инструменты сборки, деплоя и анализа патчей (Python 3)
└── docs/                             # Документация проекта
```

---

## 3. Правила и стандарты разработки

1. **Строгая совместимость с Python 2.7:**
   - В начале каждого модуля с не-ASCII строками указывайте `# -*- coding: utf-8 -*-`.
   - Используйте классы нового стиля (`class Name(object):`) и `super(ClassName, self)`.
   - Не используйте синтаксис Python 3 (никаких f-строк, type annotations, `nonlocal`, `yield from`).
   - Все модули должны без ошибок импортироваться и проходить `tests/` в чистом окружении `python2.7` без бинарников `BigWorld` / `Math` / `GUI` (в офлайн-тестах клиентские модули не требуются или подменяются моками).

2. **Не угадывайте API клиента — проверяйте декомпилят:**
   - Перед изменением или добавлением хуков обязательно извлекайте свежие скрипты клиента в `.client_scripts/<версия>/src/` через `extract_client_scripts.py` и проверяйте точные имена полей, private-mangling (`_ClassName__attr`), аргументы и возвращаемые кортежи.
   - При добавлении хуков на новый клиентский модуль обязательно впишите путь его `.pyc` в `tools/watch_scripts.txt`, чтобы `check_client_update.py` отслеживал его в будущих обновлениях игры.

3. **Поддержка чистого `F10` hot-reload и `fini()`:**
   - Все перехваты методов и функций ставьте только через `HookManager` в `loader.py` или переданный в плагин экземпляр `hooks`.
   - Любой созданный `CallbackLoop` должен останавливаться в `on_aih_before_start`, `on_aih_stop` и `fini()`.
   - Любые графические узлы `GUI` должны корректно удаляться через `destroy()` в `fini()`.
   - В `src/smart_sight/` не должно быть необработанных исключений внутри тиков сканера, HUD или `getDesiredShotPoint` — ошибки аккуратно логируются через `log()`, не роняя боевой цикл клиента.

4. **Покрытие тестами и конфигом:**
   - Новые алгоритмы математики, сканирования, конфига или UI обязательно покрывайте офлайн юнит-тестами в `tests/`.
   - Новые параметры в `DEFAULT_CONFIG` документируйте в [docs/config.md](config.md). Так как `load_config()` использует `deep_merge`, старые пользовательские `config.json` автоматически получат недостающие ключи по умолчанию без поломки совместимости.

---

## 4. Ежедневный цикл разработки

### Шаг 1. Извлечение скриптов текущего клиента (однократно на патч)
```bash
python3 tools/extract_client_scripts.py
```
Исходники сохранятся в `.client_scripts/<версия>/src/` (каталог игнорируется Git). Если `pycdc` на отдельном методе выдаёт частичный результат, проверьте лог в `.client_scripts/<версия>/errors/` и при необходимости посмотрите байткод через `python2.7 -c "import marshal, dis; ..."`.

### Шаг 2. Правки кода и офлайн-проверка
После внесения изменений в `src/smart_sight/` сразу запускайте юнит-тесты и проверку компиляции под Python 2.7:
```bash
python2.7 -m unittest discover -s tests -v
python3 tools/deploy_dev.py --compile-only
```

### Шаг 3. Деплой для живой проверки в игре (`res_mods/` + `F10`)
В режиме разработки собирать `.mtmod` каждый раз не нужно — клиент читает `res_mods/<версия>/` с приоритетом выше `mods/*.mtmod`:
```bash
python3 tools/deploy_dev.py
```
Что делает скрипт:
- компилирует `src/` через `python2.7 -m compileall` с проверкой заголовка `03f30d0a`;
- копирует `mod_smart_sight.pyc` в `<TANKI_GAME_DIR>/res_mods/<версия>/scripts/client/gui/mods/`;
- копирует пакет `smart_sight/` (и `.pyc`, и `.py`) в `<TANKI_GAME_DIR>/res_mods/<версия>/scripts/client/smart_sight/`, чтобы работал полный reload модулей по `F10`;
- создаёт или актуализирует `<TANKI_GAME_DIR>/mods/configs/SmartSight/config.json` (с флагом `--reset-config` сбрасывает на дефолт).

После следующих правок снова выполните `python3 tools/deploy_dev.py` и нажмите **`F10`** прямо в клиенте — старые хуки снимутся, код перезагрузится и новые хуки встанут без перезапуска игры.

### Шаг 4. Логи, реплеи и тренировочный бой
- Следить за логом в реальном времени:
  ```bash
  tail -f "$TANKI_GAME_DIR/python.log" | grep --line-buffered SmartSight
  ```
- *Реплей (`.mtreplay`)* подходит для быстрой проверки загрузки мода, работы HUD/сканера и отсутствия `Traceback` (включая выход из боя в ангар).
- *Тренировочная комната / бой* используется для проверки ручного наведения, `LAlt`-фиксации, маркера орудия и отзывчивости без микрофризов.

### Шаг 5. Работа с новым патчем игры
При выходе обновления клиента выполните:
```bash
python3 tools/check_client_update.py --prev <предыдущая_версия> --diff
```
Скрипт покажет добавленные/изменённые/удалённые модули из `tools/watch_scripts.txt` и единый diff. Если все отслеживаемые файлы отмечены как `[UNCHANGED]`, адаптация кода не требуется — достаточно перепроверить игру на новом патче и перевыпустить `.mtmod`.

### Шаг 6. Сборка чистого пакета `.mtmod`
Когда изменения проверены, перейдите к инструкции по сборке в [docs/release.md](release.md). Перед тестированием `.mtmod` не забудьте убрать dev-файлы из `res_mods/<версия>/scripts/client/`, чтобы клиент не подхватывал их вместо `.mtmod`.
