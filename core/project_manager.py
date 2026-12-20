"""
LaserForge - Менеджер проекта
Список объектов, загрузка файлов, порядок реза, позиции
"""

from pathlib import Path
from typing import Optional, List
import json

from .models import Project, LaserObject, MaterialProfile
from .file_loader import FileLoader
from .order_manager import OrderManager
from .profile_manager import ProfileManager


class ProjectManager:
    """
    Центральный менеджер:
    - Список объектов на столе
    - Загрузка SVG / JPG
    - Порядок реза
    - Позиции объектов
    - Пресеты
    """

    def __init__(self, bed_width: float = 300.0, bed_height: float = 200.0):
        self.project = Project(
            name="Новый проект",
            bed_width=bed_width,
            bed_height=bed_height,
        )
        self.loader = FileLoader()
        self.order = OrderManager(self.project)
        self.profiles = ProfileManager()

    # ==================== СПИСОК ОБЪЕКТОВ ====================

    def list_objects(self) -> List[LaserObject]:
        """Все объекты на столе"""
        return self.project.objects

    def list_objects_ordered(self) -> List[LaserObject]:
        """Объекты в порядке реза"""
        return self.order.get_ordered_list()

    def print_table(self):
        """Показать список объектов на столе"""
        print(f"\n=== Проект: {self.project.name} ===")
        print(f"Стол: {self.project.bed_width:.0f} × {self.project.bed_height:.0f} мм")
        print("-" * 60)

        objects = self.list_objects_ordered()
        if not objects:
            print("  (стол пуст)")
            return

        print(f"{'№':<3} {'Имя':<25} {'Тип':<8} {'X':>7} {'Y':>7} {'Ш':>7} {'В':>7} {'Мощн':>5}")
        print("-" * 60)
        for i, obj in enumerate(objects, 1):
            status = "✓" if obj.enabled else "✗"
            print(f"{i:<3} {status} {obj.name[:22]:<23} {obj.object_type:<8} "
                  f"{obj.x:7.1f} {obj.y:7.1f} {obj.width:7.1f} {obj.height:7.1f} "
                  f"{obj.power:5.0f}%")
        print()

    # ==================== ЗАГРУЗКА ====================

    def add_file(self, filepath: str, name: Optional[str] = None) -> Optional[LaserObject]:
        """Загрузить SVG или JPG/PNG на стол"""
        obj = self.loader.load(filepath, name)
        if obj:
            self.project.add_object(obj)
            print(f"Добавлен: {obj.name}")
        return obj

    def remove(self, obj_id: str):
        """Удалить объект со стола"""
        self.project.remove_object(obj_id)

    # ==================== ПОЗИЦИЯ ====================

    def set_position(self, obj_id: str, x: float, y: float):
        """Установить положение объекта"""
        obj = self.project.get_object(obj_id)
        if obj:
            obj.x = x
            obj.y = y

    def move_by(self, obj_id: str, dx: float, dy: float):
        """Сдвинуть объект"""
        obj = self.project.get_object(obj_id)
        if obj:
            obj.x += dx
            obj.y += dy


    def set_by_anchor(self, obj_id: str, anchor: str, x: float, y: float):
        """Установить объект по точке привязки (tl/tc/tr/ml/mc/mr/bl/bc/br)"""
        obj = self.project.get_object(obj_id)
        if obj:
            obj.set_by_anchor(anchor, x, y)

    def offset_object(self, obj_id: str, dx: float, dy: float):
        obj = self.project.get_object(obj_id)
        if obj:
            obj.offset(dx, dy)

    def set_size(self, obj_id: str, width: float, height: float):
        """Изменить размер объекта (мм)"""
        obj = self.project.get_object(obj_id)
        if obj:
            obj.width = width
            obj.height = height

    # ==================== ПОРЯДОК РЕЗА ====================

    def move_up(self, obj_id: str):
        self.order.move_up(obj_id)

    def move_down(self, obj_id: str):
        self.order.move_down(obj_id)

    def move_to_top(self, obj_id: str):
        self.order.move_to_top(obj_id)

    def move_to_bottom(self, obj_id: str):
        self.order.move_to_bottom(obj_id)

    # ==================== ПРОФИЛИ / МОЩНОСТЬ ====================

    def apply_profile(self, obj_id: str, profile_id: str):
        """Применить профиль к объекту"""
        obj = self.project.get_object(obj_id)
        profile = self.profiles.get(profile_id)
        if obj and profile:
            obj.apply_profile(profile)
            print(f"Профиль «{profile.name}» применён к «{obj.name}»")

    def set_power(self, obj_id: str, power: float, power_min: float = None, power_max: float = None):
        """Установить мощность объекта"""
        obj = self.project.get_object(obj_id)
        if obj:
            obj.power = max(0, min(100, power))
            if power_min is not None:
                obj.power_min = max(0, min(100, power_min))
            if power_max is not None:
                obj.power_max = max(0, min(100, power_max))

    def set_speed(self, obj_id: str, speed: float):
        obj = self.project.get_object(obj_id)
        if obj:
            obj.speed = speed

    def set_passes(self, obj_id: str, passes: int):
        obj = self.project.get_object(obj_id)
        if obj:
            obj.passes = max(1, passes)

    # ==================== СОХРАНЕНИЕ ПРОЕКТА ====================

    def save_project(self, filepath: str):
        """Сохранить проект в JSON"""
        data = {
            "name": self.project.name,
            "bed_width": self.project.bed_width,
            "bed_height": self.project.bed_height,
            "objects": []
        }
        for obj in self.project.objects:
            data["objects"].append({
                "id": obj.id,
                "name": obj.name,
                "source_path": obj.source_path,
                "object_type": obj.object_type,
                "x": obj.x,
                "y": obj.y,
                "width": obj.width,
                "height": obj.height,
                "rotation": obj.rotation,
                "scale": obj.scale,
                "cut_order": obj.cut_order,
                "profile_id": obj.profile_id,
                "power": obj.power,
                "power_min": obj.power_min,
                "power_max": obj.power_max,
                "speed": obj.speed,
                "passes": obj.passes,
                "line_interval": obj.line_interval,
                "dpi": obj.dpi,
                "mode": obj.mode.value if hasattr(obj.mode, "value") else obj.mode,
                "enabled": obj.enabled,
                "original_width_px": obj.original_width_px,
                "original_height_px": obj.original_height_px,
            })

        Path(filepath).parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"Проект сохранён: {filepath}")

    def load_project(self, filepath: str):
        """Загрузить проект из JSON"""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.project = Project(
            name=data.get("name", "Проект"),
            bed_width=data.get("bed_width", 300),
            bed_height=data.get("bed_height", 200),
        )

        from .models import ProcessMode
        for item in data.get("objects", []):
            obj = LaserObject(
                id=item.get("id"),
                name=item.get("name", "Объект"),
                source_path=item.get("source_path"),
                object_type=item.get("object_type", "raster"),
                x=item.get("x", 0),
                y=item.get("y", 0),
                width=item.get("width", 50),
                height=item.get("height", 50),
                rotation=item.get("rotation", 0),
                scale=item.get("scale", 1.0),
                cut_order=item.get("cut_order", 0),
                profile_id=item.get("profile_id"),
                power=item.get("power", 50),
                power_min=item.get("power_min", 0),
                power_max=item.get("power_max", 100),
                speed=item.get("speed", 2000),
                passes=item.get("passes", 1),
                line_interval=item.get("line_interval", 0.1),
                dpi=item.get("dpi", 254),
                mode=ProcessMode(item.get("mode", "grayscale")),
                enabled=item.get("enabled", True),
                original_width_px=item.get("original_width_px", 0),
                original_height_px=item.get("original_height_px", 0),
            )
            self.project.objects.append(obj)

        self.order = OrderManager(self.project)
        print(f"Проект загружен: {self.project.name} ({len(self.project.objects)} объектов)")


# ==================== ТЕСТ ====================
if __name__ == "__main__":
    pm = ProjectManager(bed_width=400, bed_height=300)
    pm.print_table()

    print("Менеджер проекта готов.")
    print("Функции:")
    print("  • add_file('image.jpg') / add_file('design.svg')")
    print("  • set_position / move_by / set_size")
    print("  • move_up / move_down / move_to_top")
    print("  • apply_profile / set_power")
    print("  • save_project / load_project")
    print("  • print_table() — список объектов на столе")
