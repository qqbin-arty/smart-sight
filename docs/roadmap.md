# Дорожная карта (Roadmap) — Smart Sight

## Текущий статус

- **Актуальная версия:** `1.0.0`
- **Целевой клиент:** «Мир танков» (tanki.su, Lesta Games) **v.1.46.0.0–1.47.0.0+**.
- **Архитектура:** полностью автономный Python 2.7 пакет `src/smart_sight/` (без внешних библиотек и без Flash `.swf`).

---

## Реализованные этапы

### Этап 1. Ядро и базовая коррекция САУ
- [x] Каркас `src/smart_sight/`, точка входа `mod_smart_sight.py`, `HookManager` с поддержкой `unhook_all()` и `F10` перезагрузки.
- [x] Коррекция артиллерийского прицела по земле и высоте цели (`StrategicAimCorrection`), расчёт габаритной высоты из `typeDescriptor` и вектора высоты с учётом наклона корпуса.
- [x] Ручная фиксация абсолютной высоты (`LAlt`) для стрельбы под крыши и мосты, регулировка `heightMultiplier` (`J` / `L`), внешний JSON-конфиг и боевые уведомления.

### Этап 2. Полная поддержка артиллерии
- [x] Поддержка режима «от траектории» (`ArtyControlMode` и `OnlyArtyControlMode` по клавише `G`).
- [x] Плагин `AdvancedArtyPlugin`: настройка интерполяции `ArtyCamera`, отключение высокого угла, ортогональный вид по клавише `P`.

### Этап 3. Аркадный и снайперский режимы + полный сканер целей
- [x] `ArcadeAimCorrection` и `SniperAimCorrection` (ручной дальномер по `LAlt` + коррекция по цели в диапазоне `minDistance..maxDistance`).
- [x] `GunMarkerFixPlugin`: остановка виртуального маркера орудия `VehicleGunRotator` на скорректированной дистанции (7-tuple API клиента 1.47) с сохранением индикатора бронепробития.
- [x] Многоступенчатый `TargetScanner`: `StandardScanner` → `XRayScanner` → `BBoxScanner` / `BEllipseScanner`, широкая отсечка кандидатов, кэш локальных габаритов, таймауты `relockTimeout` / `expiryTimeout`, ручной захват по `K` и сброс при гибели техники.

### Этап 4. Баллистика, хоткеи и боевой HUD
- [x] `BallisticsMath` и `AimingInfo`: расчёт сведения и баллистики по актуальному API клиента 1.47 (`_PlayerAvatar__aimingInfo` + `_PlayerAvatar__dispersionInfo` и `gunRotator.getShotParams`).
- [x] Единая система конфигурации (`deep_merge`) и хоткеев (одиночные клавиши, модификаторы `Ctrl`/`Alt`/`Shift`, `KEY_NONE`) + шаблоны и транслитерация.
- [x] Чистый Python HUD (`BattleHudController` / `HudTextPanel` поверх BigWorld `GUI.Text` и `GUI.Simple`): настраиваемые hex/RGBA цвета и подложки, скрытие по `V`, переключение по `F6`, перетаскивание мышкой (`LCtrl + ЛКМ`) и режим раскладки `Ctrl + F6`.
- [x] Проверка в живом бою (`1.47.0.0`, 0 ошибок в `python.log`).

### Этап 5. Релиз 1.0.0 (`.mtmod`)
- [x] Офлайн-сборщик `tools/build_mtmod.py` -> `SmartSight_1.0.0.mtmod` (`ZIP_STORED` + `meta.xml`, только `.pyc` Python 2.7).
- [ ] Финальная проверка `SmartSight_1.0.0.mtmod` на чистом клиенте (без файлов в `res_mods/`).

---

## Сопровождение под новые патчи игры

При выходе обновления «Мира танков» актуализация выполняется по стандартному циклу (см. также [docs/development.md](development.md)):

1. **Сравнение отслеживаемых скриптов клиента:**
   ```bash
   python3 tools/check_client_update.py --prev <предыдущая_версия> --diff
   ```
   Скрипт извлекает модули из `tools/watch_scripts.txt` в `.client_scripts/<новая_версия>/src/` и показывает изменения.
2. **Точечная адаптация адаптеров/хуков** при изменении сигнатур в `watch_scripts.txt`.
3. **Прогон юнит-тестов:**
   ```bash
   python2.7 -m unittest discover -s tests -v
   ```
4. **Дымовая проверка в игре:** `python3 tools/deploy_dev.py`, запуск реплея/тренировочного боя и проверка `python.log` на отсутствие `Traceback`.
5. **Пересборка релиза:** `python3 tools/build_mtmod.py --release-zip --client-version <новая_версия>`.
