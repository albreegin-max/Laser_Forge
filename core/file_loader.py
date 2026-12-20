"""
LaserForge - Загрузка SVG и растровых изображений (JPG/PNG)
"""

from pathlib import Path
from typing import Optional, Tuple, List, Union
from PIL import Image
import io

from .models import LaserObject, ProcessMode


class FileLoader:
    """
    Загрузка файлов в объекты LaserForge.
    Поддерживает:
      - SVG (векторы)
      - JPG / PNG / BMP (растр, предпочтительно чёрно-белый)
    """

    SUPPORTED_RASTER = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff"}
    SUPPORTED_VECTOR = {".svg"}

    def __init__(self, default_dpi: int = 254):
        self.default_dpi = default_dpi

    def load(self, filepath: str, name: Optional[str] = None) -> Optional[LaserObject]:
        """Загрузить файл и создать LaserObject"""
        path = Path(filepath)
        if not path.exists():
            print(f"[FileLoader] Файл не найден: {filepath}")
            return None

        ext = path.suffix.lower()
        obj_name = name or path.stem

        if ext in self.SUPPORTED_RASTER:
            return self._load_raster(path, obj_name)
        elif ext in self.SUPPORTED_VECTOR:
            return self._load_svg(path, obj_name)
        else:
            print(f"[FileLoader] Неподдерживаемый формат: {ext}")
            return None

    def _load_raster(self, path: Path, name: str) -> Optional[LaserObject]:
        """Загрузка растрового изображения"""
        try:
            img = Image.open(path)

            # Конвертируем в чёрно-белый (grayscale)
            if img.mode != "L":
                img = img.convert("L")

            width_px, height_px = img.size

            # Размер в мм при заданном DPI
            # 1 дюйм = 25.4 мм
            width_mm = (width_px / self.default_dpi) * 25.4
            height_mm = (height_px / self.default_dpi) * 25.4

            obj = LaserObject(
                name=name,
                source_path=str(path),
                object_type="raster",
                x=0.0,
                y=0.0,
                width=width_mm,
                height=height_mm,
                original_width_px=width_px,
                original_height_px=height_px,
                dpi=self.default_dpi,
                mode=ProcessMode.GRAYSCALE,
            )

            print(f"[FileLoader] Растр: {name} — {width_px}×{height_px} px → {width_mm:.1f}×{height_mm:.1f} мм")
            return obj

        except Exception as e:
            print(f"[FileLoader] Ошибка загрузки растра: {e}")
            return None

    def _load_svg(self, path: Path, name: str) -> Optional[LaserObject]:
        """Загрузка SVG (вектор)"""
        try:
            # Пробуем получить размер через svgpathtools или простой парсинг
            width_mm, height_mm = self._get_svg_size(path)

            obj = LaserObject(
                name=name,
                source_path=str(path),
                object_type="vector",
                x=0.0,
                y=0.0,
                width=width_mm,
                height=height_mm,
                mode=ProcessMode.VECTOR,
            )

            print(f"[FileLoader] SVG: {name} — {width_mm:.1f}×{height_mm:.1f} мм")
            return obj

        except Exception as e:
            print(f"[FileLoader] Ошибка загрузки SVG: {e}")
            return None

    def _get_svg_size(self, path: Path) -> Tuple[float, float]:
        """Получить размер SVG в мм"""
        try:
            from svgpathtools import svg2paths
            paths, attributes = svg2paths(str(path))

            # Пробуем найти width/height в атрибутах SVG
            import xml.etree.ElementTree as ET
            tree = ET.parse(path)
            root = tree.getroot()

            width = root.get("width", "100")
            height = root.get("height", "100")

            def parse_length(val: str) -> float:
                val = val.strip().lower()
                if val.endswith("mm"):
                    return float(val[:-2])
                elif val.endswith("cm"):
                    return float(val[:-2]) * 10
                elif val.endswith("in"):
                    return float(val[:-2]) * 25.4
                elif val.endswith("px"):
                    return float(val[:-2]) * 0.264583  # 96 dpi ≈ 0.2646 mm/px
                else:
                    # предполагаем пиксели или единицы viewBox
                    try:
                        return float(val) * 0.264583
                    except ValueError:
                        return 100.0

            w = parse_length(width)
            h = parse_length(height)

            # Если есть viewBox — можно уточнить
            viewbox = root.get("viewBox")
            if viewbox and (w <= 0 or h <= 0):
                parts = viewbox.replace(",", " ").split()
                if len(parts) >= 4:
                    w = float(parts[2]) * 0.264583
                    h = float(parts[3]) * 0.264583

            return max(w, 1.0), max(h, 1.0)

        except Exception:
            # Fallback
            return 50.0, 50.0

    def load_to_project(self, project, filepath: str, name: Optional[str] = None):
        """Загрузить файл и сразу добавить в проект"""
        obj = self.load(filepath, name)
        if obj:
            project.add_object(obj)
        return obj


# ==================== ТЕСТ ====================
if __name__ == "__main__":
    from .models import Project

    loader = FileLoader()
    project = Project(name="Тест загрузки")

    print("=== FileLoader готов ===")
    print(f"Поддерживаемые растры: {FileLoader.SUPPORTED_RASTER}")
    print(f"Поддерживаемые векторы: {FileLoader.SUPPORTED_VECTOR}")
    print("\nИспользование:")
    print("  obj = loader.load('image.jpg')")
    print("  obj = loader.load('design.svg')")
    print("  loader.load_to_project(project, 'file.png')")
