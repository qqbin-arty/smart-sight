# Разработка, обновление под патчи и сборка Smart Sight (Linux)

Компактное руководство для разработчиков и AI-агентов по работе в репозитории **Smart Sight** («Мир танков» `1.46–1.47+`, Python `2.7`).

---

## 1. Окружение и `.env`

- **Обязательно:** Linux, `python2.7` (байткод клиента `magic 03f30d0a`, тесты, компиляция), `python3` (скрипты в `tools/`).
- **Опционально:** `pycdc` (Decompyle++ — нужен только для декомпиляции `scripts.pkg`), Docker `python:2.7-slim` (если на хосте нет системного `python2.7`).
- **Локальные пути:** `cp .env.example .env` (в `.gitignore`).
  ```ini
  TANKI_GAME_DIR=/path/to/Tanki
  PYCDC_BIN=pycdc
  ```
  Приоритет [env_config.py](../tools/env_config.py): CLI-флаг (`--game-dir`, `--pycdc`) → переменная окружения → `.env` → `PATH`.

---

## 2. Карта проекта

- `src/mod_smart_sight.py` — точка входа (`init()` / `fini()`), логи `[SmartSight]`.
- `src/smart_sight/`:
  - `__init__.py` — `__version__`.
  - `core/hooks.py`, `core/loader.py` — `HookManager` (`unhook_all`), режимы, ввод, `reload_mod()` (`F10`).
  - `aiming/` — `arcade.py`, `sniper.py`, `strategic.py`, `info.py` (`AimingInfo`).
  - `scanner/` — `vehicle_info.py`, `bounds.py`, `scanners.py` (`Standard`/`XRay`/`BBox`/`BEllipse`), `target_info.py`, `tracker.py`.
  - `math/` — `vectors.py` (`Vec3`/`Mat4`), `geometry.py`, `collision.py`, `vehicle.py`, `ballistics.py`.
  - `plugins/` — `advanced_arty.py`, `gun_marker_fix.py`.
  - `ui/` — `hud_panel.py`, `hud_controller.py` (чистый BigWorld `GUI.Text` + `GUI.Simple`, без `.swf`).
  - `config/settings.py` — `DEFAULT_CONFIG`, `load_config` (`deep_merge`), `save_config`.
  - `utils/` — `callbacks.py`, `keyboard.py`, `messages.py`, `text.py`.
- `tests/` — офлайн юнит-тесты (`python2.7 -m unittest discover -s tests -v`).
- `tools/` — `extract_client_scripts.py`, `check_client_update.py`, `deploy_dev.py`, `build_mtmod.py`, `watch_scripts.txt`.

---

## 3. Обязательные правила для кода и агентов

1. **Только Python 2.7 в `src/` и `tests/`:** `# -*- coding: utf-8 -*-`, `object`-классы, `super(Cls, self)`, никаких f-строк и синтаксиса Py3. Модули должны импортироваться офлайн без `BigWorld`/`Math`/`GUI`.
2. **Не угадывать API клиента:** перед правкой хуков проверять декомпилированный клиент в `.client_scripts/<версия>/src/`. При перехвате нового клиентского `.pyc` добавлять его путь в `tools/watch_scripts.txt`.
3. **Чистый `F10` hot-reload и `fini()`:** все хуки только через `HookManager`; каждый `CallbackLoop` останавливать в `on_aih_before_start`/`on_aih_stop`/`fini()`; узлы `GUI` удалять через `destroy()`.
4. **Тесты и конфиг:** изменения логики покрывать тестами в `tests/`, новые ключи `DEFAULT_CONFIG` документировать в [docs/config.md](config.md).

---

## 4. Рабочие сценарии

### А. Вышел новый патч игры (`<old>` → `<new>`)

*(Один раз до обновления сделайте базовый снимок: `python3 tools/extract_client_scripts.py`.)*

1. Сравнить отслеживаемые модули клиента:
   ```bash
   python3 tools/check_client_update.py --prev 1.47.0.0 --diff
   ```
2. Если все файлы `[UNCHANGED]` — адаптация кода не нужна, сразу проверьте игру и пересоберите релиз под новую версию.
3. Если есть `[CHANGED]` — обновите хуки/адаптеры по `.client_scripts/<new>/src/`, затем прогоните сценарии **Б** и **В**.

### Б. Доработки и живая отладка (`res_mods/` + `F10`)

```bash
# 1. Офлайн-тесты (обязательно перед деплоем)
python2.7 -m unittest discover -s tests -v

# 2. Компиляция и деплой в res_mods/<версия>/ (+ синхронизация config.json)
python3 tools/deploy_dev.py            # --compile-only без клиента; --reset-config для сброса конфига
```
3. В открытом клиенте нажмите **`F10`** для горячей перезагрузки и проверьте лог:
   ```bash
   tail -f "$TANKI_GAME_DIR/python.log" | grep --line-buffered SmartSight
   ```
   *(По умолчанию в `python.log` выводятся только ошибки/криты. Для подробной диагностики переключений режимов, хуков и захвата цели временно включите `"debug": true` в `mods/configs/SmartSight/config.json` и нажмите `F10`. Реплей — для быстрой проверки загрузки и отсутствия `Traceback`; тренировочная комната — для живого наведения и плавности.)*

### В. Сборка и выпуск релиза (`.mtmod` + `.zip`)

1. Обновите `__version__` в [src/smart_sight/__init__.py](../src/smart_sight/__init__.py) и прогоните тесты:
   ```bash
   python2.7 -m unittest discover -s tests -v
   ```
2. Соберите `.mtmod`, дефолтный `config.json` и готовый архив под патч клиента (работает офлайн):
   ```bash
   python3 tools/build_mtmod.py --release-zip --client-version 1.47.0.0
   ```
   В `output/release/` создаются:
   - `SmartSight_<ver>.mtmod` (`ZIP_STORED`, `meta.xml` без BOM, только `.pyc` с `03f30d0a`);
   - `config.json` (из `DEFAULT_CONFIG`, можно править до первого запуска);
   - `SmartSight_<ver>_tanki_<client_ver>.zip` (`mods/<client_ver>/SmartSight_<ver>.mtmod` + `mods/configs/SmartSight/config.json`).
   *(Флаги: `--version <ver>`, `--out-dir <dir>`, `--no-config`, `--install`, `--game-dir`.)*
3. **Проверка на чистом клиенте** (клиент грузит `res_mods/` выше `mods/`):
   ```bash
   rm -rf "$TANKI_GAME_DIR/res_mods/<ver>/scripts/client/gui/mods/mod_smart_sight.pyc" \
          "$TANKI_GAME_DIR/res_mods/<ver>/scripts/client/smart_sight"
   python3 tools/build_mtmod.py --install
   ```
   Запустите реплей/бой, проверьте отсутствие ошибок `[SmartSight]` в `python.log`.
4. **Публикация:**
   ```bash
   git add -A && git commit -m "Release v<ver>"
   git push && git tag -a v<ver> -m "Smart Sight v<ver>" && git push origin v<ver>
   ```
   В GitHub **Releases → Draft a new release** прикрепите один `SmartSight_<ver>_tanki_<client_ver>.zip` (папка `output/` в `.gitignore`, в Git не коммитится).
