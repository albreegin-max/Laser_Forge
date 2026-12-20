"""
LaserForge - Генерация G-code из объектов проекта
"""

from pathlib import Path
from typing import List, Optional, Tuple
from PIL import Image
import math

from .models import LaserObject, Project, ProcessMode, ActionType


class GCodeGenerator:
    """
    Генерирует G-code для GRBL из объектов проекта.
    Поддерживает:
      - Растровую гравировку (JPG/PNG → линии)
      - Векторную резку/гравировку (SVG → контуры, упрощённо)
    """

    def __init__(self, laser_max_s: int = 1000):
        """
        laser_max_s: максимальное значение S в GRBL (обычно 1000)
        """
        self.laser_max_s = laser_max_s
        self.lines: List[str] = []

    def generate(self, project: Project) -> str:
        """Сгенерировать G-code для всего проекта в порядке реза"""
        self.lines = []
        self._header()

        objects = project.objects_in_cut_order()
        for obj in objects:
            if not obj.enabled:
                continue
            self._comment(f"=== {obj.name} ===")
            if obj.object_type == "raster":
                self._generate_raster(obj)
            elif obj.object_type == "vector":
                self._generate_vector(obj)
            else:
                self._comment(f"(пропуск: неизвестный тип {obj.object_type})")

        self._footer()
        return "\n".join(self.lines)

    def save(self, project: Project, filepath: str) -> str:
        """Сгенерировать и сохранить в файл"""
        gcode = self.generate(project)
        Path(filepath).write_text(gcode, encoding="utf-8")
        print(f"[GCode] Сохранено: {filepath} ({len(self.lines)} строк)")
        return gcode

    # ==================== СЛУЖЕБНЫЕ ====================

    def _header(self):
        self.lines.append("; LaserForge G-code")
        self.lines.append("; Generated for GRBL")
        self.lines.append("G21         ; мм")
        self.lines.append("G90         ; абсолютные координаты")
        self.lines.append("G94         ; мм/мин")
        self.lines.append("M5          ; лазер выключен")
        self.lines.append("G0 Z0       ; подъём (если есть Z)")
        self.lines.append("")

    def _footer(self):
        self.lines.append("")
        self.lines.append("M5          ; лазер выключен")
        self.lines.append("G0 X0 Y0    ; в начало")
        self.lines.append("M2          ; конец программы")

    def _comment(self, text: str):
        self.lines.append(f"; {text}")

    def _power_to_s(self, power_percent: float) -> int:
        """Мощность 0-100% → S-значение"""
        return int(max(0, min(self.laser_max_s, power_percent / 100.0 * self.laser_max_s)))

    # ==================== РАСТР ====================

    def _generate_raster(self, obj: LaserObject):
        """Растровая гравировка — построчное сканирование"""
        if not obj.source_path or not Path(obj.source_path).exists():
            self._comment("(файл изображения не найден)")
            return

        try:
            img = Image.open(obj.source_path).convert("L")
        except Exception as e:
            self._comment(f"(ошибка открытия изображения: {e})")
            return

        # Размер объекта в мм
        width_mm = obj.width * obj.scale
        height_mm = obj.height * obj.scale

        # Интервал между линиями
        interval = max(0.05, obj.line_interval)

        # Сколько линий по Y
        n_lines = max(1, int(height_mm / interval))

        # Масштаб пикселей
        img_w, img_h = img.size
        pixels = img.load()

        self._comment(f"Растр {img_w}x{img_h} px → {width_mm:.1f}x{height_mm:.1f} мм, interval={interval}")
        self._comment(f"Мощность {obj.power_min:.0f}-{obj.power_max:.0f}%, скорость {obj.speed:.0f}")

        for pass_num in range(obj.passes):
            if obj.passes > 1:
                self._comment(f"Проход {pass_num + 1}/{obj.passes}")

            for i in range(n_lines):
                # Y координата линии
                y = obj.y + i * interval
                # Соответствующая строка пикселей
                py = int((i / max(1, n_lines - 1)) * (img_h - 1)) if n_lines > 1 else 0
                py = max(0, min(img_h - 1, py))

                # Направление: чётные строки слева направо, нечётные — обратно (быстрее)
                left_to_right = (i % 2 == 0)

                # Собираем сегменты с одинаковой мощностью
                segments = self._build_segments(
                    pixels, img_w, py, obj, width_mm, left_to_right
                )

                for seg in segments:
                    x1, x2, power = seg
                    if power < 0.5:
                        # Пропускаем почти белые участки
                        continue

                    s_val = self._power_to_s(power)
                    abs_x1 = obj.x + x1
                    abs_x2 = obj.x + x2

                    # Подъехать с выключенным лазером
                    self.lines.append(f"G0 X{abs_x1:.3f} Y{y:.3f}")
                    self.lines.append(f"M3 S{s_val}")
                    self.lines.append(f"G1 X{abs_x2:.3f} F{obj.speed:.0f}")
                    self.lines.append("M5")

        self.lines.append("M5")
        self.lines.append("")

    def _build_segments(self, pixels, img_w: int, py: int, obj: LaserObject,
                        width_mm: float, left_to_right: bool) -> List[Tuple[float, float, float]]:
        """
        Разбить строку на сегменты непрерывной мощности.
        Возвращает список (x_start_mm, x_end_mm, power%).
        """
        # Собираем мощность по пикселям
        powers = []
        for px in range(img_w):
            brightness = pixels[px, py]  # 0=чёрный, 255=белый
            # Инвертируем: чёрный = максимальная мощность
            intensity = 1.0 - (brightness / 255.0)
            power = obj.power_min + intensity * (obj.power_max - obj.power_min)
            # Если power_max не задан отдельно — используем power
            if obj.power_max <= obj.power_min:
                power = obj.power * intensity
            powers.append(power)

        # Группируем в сегменты
        segments = []
        if not powers:
            return segments

        mm_per_px = width_mm / img_w
        threshold = 2.0  # объединять, если мощность отличается меньше чем на 2%

        i = 0
        while i < img_w:
            p0 = powers[i]
            j = i + 1
            while j < img_w and abs(powers[j] - p0) < threshold:
                j += 1

            x1 = i * mm_per_px
            x2 = j * mm_per_px
            if not left_to_right:
                # Для обратного хода меняем порядок позже
                pass
            segments.append((x1, x2, p0))
            i = j

        if not left_to_right:
            # Разворачиваем сегменты и координаты
            segments = [(width_mm - x2, width_mm - x1, p) for x1, x2, p in reversed(segments)]

        return segments

    # ==================== ВЕКТОР ====================

    def _generate_vector(self, obj: LaserObject):
        """
        Векторная обработка.
        Упрощённо: если SVG — пытаемся извлечь пути,
        иначе рисуем прямоугольник по bounds (контур).
        """
        paths = self._extract_svg_paths(obj)

        if not paths:
            # Fallback — контур прямоугольника
            self._comment("Вектор (контур объекта)")
            paths = [self._rect_path(obj)]

        s_val = self._power_to_s(obj.power)

        for pass_num in range(obj.passes):
            if obj.passes > 1:
                self._comment(f"Проход {pass_num + 1}/{obj.passes}")

            for path in paths:
                if len(path) < 2:
                    continue

                # Переехать к началу
                x0, y0 = path[0]
                self.lines.append(f"G0 X{x0:.3f} Y{y0:.3f}")
                self.lines.append(f"M3 S{s_val}")

                for x, y in path[1:]:
                    self.lines.append(f"G1 X{x:.3f} Y{y:.3f} F{obj.speed:.0f}")

                self.lines.append("M5")

        self.lines.append("")

    def _rect_path(self, obj: LaserObject) -> List[Tuple[float, float]]:
        """Прямоугольник по bounds объекта"""
        x, y = obj.x, obj.y
        w = obj.width * obj.scale
        h = obj.height * obj.scale
        return [
            (x, y),
            (x + w, y),
            (x + w, y + h),
            (x, y + h),
            (x, y),
        ]

    def _extract_svg_paths(self, obj: LaserObject) -> List[List[Tuple[float, float]]]:
        """Извлечь пути из SVG (упрощённо через svgpathtools)"""
        if not obj.source_path or not Path(obj.source_path).exists():
            return []

        try:
            from svgpathtools import svg2paths
            paths, _ = svg2paths(obj.source_path)
        except Exception:
            return []

        result = []
        # Масштаб: SVG-координаты → мм объекта
        # Берём bounding box всех путей
        all_x, all_y = [], []
        sampled = []

        for path in paths:
            pts = []
            length = path.length()
            if length < 0.01:
                continue
            n = max(4, int(length / 0.5))  # точка каждые ~0.5 ед.
            for i in range(n + 1):
                t = i / n
                try:
                    pt = path.point(t)
                    px, py = pt.real, pt.imag
                    pts.append((px, py))
                    all_x.append(px)
                    all_y.append(py)
                except Exception:
                    continue
            if pts:
                sampled.append(pts)

        if not all_x:
            return []

        min_x, max_x = min(all_x), max(all_x)
        min_y, max_y = min(all_y), max(all_y)
        svg_w = max(max_x - min_x, 0.001)
        svg_h = max(max_y - min_y, 0.001)

        target_w = obj.width * obj.scale
        target_h = obj.height * obj.scale

        for pts in sampled:
            mapped = []
            for px, py in pts:
                mx = obj.x + (px - min_x) / svg_w * target_w
                my = obj.y + (py - min_y) / svg_h * target_h
                mapped.append((mx, my))
            result.append(mapped)

        return result


# ==================== ТЕСТ ====================
if __name__ == "__main__":
    from .models import Project, LaserObject, ProcessMode

    project = Project(name="Тест G-code", bed_width=400, bed_height=300)

    # Тестовый растр
    raster = LaserObject(
        name="Тест JPG",
        source_path="assets/test_bw.jpg",
        object_type="raster",
        x=10, y=10,
        width=40, height=30,
        power=40, power_min=0, power_max=50,
        speed=3000, passes=1,
        line_interval=0.2,
        mode=ProcessMode.GRAYSCALE,
    )
    project.add_object(raster)

    # Тестовый вектор (без файла — будет контур)
    vector = LaserObject(
        name="Контур",
        object_type="vector",
        x=60, y=10,
        width=30, height=20,
        power=100, speed=500, passes=1,
        mode=ProcessMode.VECTOR,
    )
    project.add_object(vector)

    gen = GCodeGenerator()
    gcode = gen.generate(project)
    print(gcode[:1500])
    print(f"\n... всего {len(gen.lines)} строк")

    gen.save(project, "assets/test_output.nc")
