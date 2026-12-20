# LaserForge

Программа для управления диодным лазерным гравером (GRBL / ZBAITU и аналоги).

**Workflow:** загрузить объекты → расставить на столе → выбрать профиль → запустить.

## Возможности

- Подключение к станку по COM-порту (CH340)
- Дом, джог, клик по полю → ехать в точку
- Загрузка **SVG** и **JPG/PNG**
- Список объектов, перетаскивание на холсте
- Порядок реза, профили мощности/скорости
- Генерация G-code и отправка на станок

## Скачать готовую сборку (Windows)

1. Открой вкладку **Actions** в репозитории
2. Выбери workflow **Build Windows**
3. Нажми **Run workflow** → **Run workflow**
4. Дождись окончания (зелёная галочка)
5. Скачай артефакт **LaserForge-Windows** (там `LaserForge.exe`)

Или создай тег `v1.0.0` — тогда .exe автоматически появится в **Releases**.

## Запуск из исходников

```bash
pip install -r requirements.txt
python run.py
```

Или двойной клик по `start.bat`.

Нужен Python 3.10+ и драйвер CH340.

## Сборка .exe локально

```bash
build_exe.bat
```

Результат: `dist\LaserForge.exe`

## GitHub Actions

Файл: `.github/workflows/build-windows.yml`

- Собирает на `windows-latest`
- При push в `main` / `master` или вручную
- При теге `v*` — создаёт Release с .exe

## Структура

```
LaserForge/
├── run.py
├── start.bat / build_exe.bat
├── requirements.txt
├── core/          # GRBL, G-code, объекты
├── ui/            # интерфейс + холст
├── profiles/      # пресеты материалов
└── .github/workflows/build-windows.yml
```

## Требования

- Windows 10/11
- Драйвер CH340
- Станок с GRBL

## Лицензия

Свободное использование.
