# Сборка релизного пакета `.mtmod`

Инструкция по офлайн-сборке модификации **Smart Sight** в пакет `.mtmod` и проверке готовых артефактов на чистом клиенте игры.

---

## 1. Подготовка и проверка кода

1. Убедитесь, что актуальная версия указана в [src/smart_sight/__init__.py](../src/smart_sight/__init__.py) (`__version__ = '1.0.0'`).
2. Прогоните полный набор юнит-тестов на Python 2.7:
   ```bash
   python2.7 -m unittest discover -s tests -v
   ```
   Все тесты должны завершиться со статусом `OK`.

---

## 2. Команды сборки

Сборка выполняется полностью офлайн — установленный клиент игры не требуется (нужны только `python2.7` и `python3`):

- **Сборка `.mtmod` и эталонного `config.json`:**
  ```bash
  python3 tools/build_mtmod.py
  ```
- **Сборка вместе с готовым `.zip`-архивом под конкретную версию клиента** (содержит и `.mtmod`, и `config.json` в нужных путях `mods/`):
  ```bash
  python3 tools/build_mtmod.py --release-zip --client-version 1.47.0.0
  ```

### Доступные флаги `tools/build_mtmod.py`

| Флаг | Назначение |
|---|---|
| `--version <ver>` | Переопределить версию пакета и `<version>` в `meta.xml` (по умолчанию берётся из `smart_sight.__version__`) |
| `--out-dir <dir>` | Каталог сохранения артефактов (по умолчанию `output/release/`) |
| `--release-zip` | Дополнительно собрать архив `SmartSight_<ver>_tanki_<client_ver>.zip` |
| `--client-version <ver>` | Целевая версия клиента для структуры `mods/<ver>/` внутри `.zip` (например, `1.47.0.0`) |
| `--no-config` | Не экспортировать `config.json` и не включать его в `.zip` |
| `--install` | Скопировать собранный `.mtmod` в `<TANKI_GAME_DIR>/mods/<версия_клиента>/` (берёт путь из `.env`, переменной окружения или `--game-dir`) |
| `--game-dir <path>` | Явно указать путь к корневой папке клиента для `--install` |

---

## 3. Структура собранных артефактов

После выполнения `python3 tools/build_mtmod.py --release-zip --client-version 1.47.0.0` в `output/release/` создаются файлы:

1. **`SmartSight_<ver>.mtmod`** — архив **строго без сжатия (`ZIP_STORED`)** со структурой:
   ```text
   meta.xml
   res/scripts/client/gui/mods/mod_smart_sight.pyc
   res/scripts/client/smart_sight/.../*.pyc
   ```
   - `meta.xml` в кодировке UTF-8 без BOM (`<id>SmartSight</id>`, `<version>...</version>`, `<name>Smart Sight</name>`).
   - Только байткод Python 2.7 (`magic 03f30d0a`), без исходников `.py` и тестов.
2. **`config.json`** — эталонный файл настроек по умолчанию, сгенерированный напрямую из `smart_sight.config.settings.DEFAULT_CONFIG`. Можно положить в `<папка_игры>/mods/configs/SmartSight/config.json` и отредактировать до первого запуска клиента.
3. **`SmartSight_<ver>_tanki_<client_ver>.zip`** — готовый к распаковке архив для игроков:
   ```text
   mods/<client_ver>/SmartSight_<ver>.mtmod
   mods/configs/SmartSight/config.json
   ```

---

## 4. Локальная проверка `.mtmod` на чистом клиенте

Клиент «Мир танков» загружает распакованные файлы из `res_mods/` с более высоким приоритетом, чем пакеты в `mods/*.mtmod`. Чтобы проверить именно собранный `.mtmod`:

1. Временно удалите dev-файлы мода из `res_mods/<версия>/scripts/client/` (например, `gui/mods/mod_smart_sight.pyc` и каталог `smart_sight/`).
2. Установите `.mtmod`:
   ```bash
   python3 tools/build_mtmod.py --install
   ```
3. Запустите клиент и откройте реплей или тренировочную комнату:
   - В `python.log` должна появиться строка `[SmartSight] Loaded Smart Sight v1.0.0.` и не должно быть `Traceback`.
   - Проверьте работу прицеливания (`Arcade` / `Sniper` / `Strategic` / `Arty`), `LAlt`-фиксации, `TargetScanner`, HUD-панелей (`F6`, `Ctrl+F6`, `V`) и перечитывание `mods/configs/SmartSight/config.json` по `F10`.
