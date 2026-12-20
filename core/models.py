"""
LaserForge - Core data models
"""

from dataclasses import dataclass, field
from typing import Optional, List, Tuple
from enum import Enum
import uuid
from pathlib import Path


class ProcessMode(str, Enum):
    GRAYSCALE = "grayscale"      # Растровая гравировка (фото)
    DITHERING = "dithering"      # 1-bit dithering
    VECTOR = "vector"            # Векторная резка/гравировка
    THRESHOLD = "threshold"      # Чёрно-белая по порогу


class ActionType(str, Enum):
    ENGRAVE = "engrave"
    CUT = "cut"


@dataclass
class MaterialProfile:
    """Профиль настроек для материала"""
    id: str
    name: str
    material: str
    action: ActionType
    power: float = 50.0           # основная мощность 0–100 %
    power_min: float = 0.0        # мин. мощность (растр)
    power_max: float = 100.0      # макс. мощность (растр)
    speed: float = 2000.0         # мм/мин
    passes: int = 1
    line_interval: float = 0.1    # мм (для растра)
    dpi: int = 254
    mode: ProcessMode = ProcessMode.GRAYSCALE
    remarks: str = ""

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "material": self.material,
            "action": self.action.value if isinstance(self.action, ActionType) else self.action,
            "power": self.power,
            "power_min": self.power_min,
            "power_max": self.power_max,
            "speed": self.speed,
            "passes": self.passes,
            "line_interval": self.line_interval,
            "dpi": self.dpi,
            "mode": self.mode.value if isinstance(self.mode, ProcessMode) else self.mode,
            "remarks": self.remarks,
        }

    @classmethod
    def from_dict(cls, data: dict):
        return cls(
            id=data["id"],
            name=data["name"],
            material=data.get("material", ""),
            action=ActionType(data.get("action", "engrave")),
            power=float(data.get("power", 50)),
            power_min=float(data.get("power_min", 0)),
            power_max=float(data.get("power_max", 100)),
            speed=float(data.get("speed", 2000)),
            passes=int(data.get("passes", 1)),
            line_interval=float(data.get("line_interval", 0.1)),
            dpi=int(data.get("dpi", 254)),
            mode=ProcessMode(data.get("mode", "grayscale")),
            remarks=data.get("remarks", ""),
        )


@dataclass
class LaserObject:
    """Один объект на рабочей области"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "Объект"
    source_path: Optional[str] = None          # путь к исходному файлу
    object_type: str = "raster"                # raster | vector | gcode

    # Геометрия на холсте (в мм)
    x: float = 0.0
    y: float = 0.0
    width: float = 50.0
    height: float = 50.0
    rotation: float = 0.0                      # градусы
    scale: float = 1.0

    # Порядок выполнения (меньше = раньше)
    cut_order: int = 0

    # Настройки обработки
    profile_id: Optional[str] = None
    power: float = 50.0              # основная мощность 0–100 %
    power_min: float = 0.0           # мин. мощность (для растра/градиентов)
    power_max: float = 100.0         # макс. мощность (для растра/градиентов)
    speed: float = 2000.0            # мм/мин
    passes: int = 1
    line_interval: float = 0.1       # мм (для растра)
    dpi: int = 254
    mode: ProcessMode = ProcessMode.GRAYSCALE

    # Состояние
    visible: bool = True
    locked: bool = False
    selected: bool = False
    enabled: bool = True             # участвует в задании или нет

    # Для растра — оригинальный размер изображения в пикселях
    original_width_px: int = 0
    original_height_px: int = 0

    def apply_profile(self, profile: MaterialProfile):
        """Применить профиль к объекту"""
        self.profile_id = profile.id
        self.power = profile.power
        self.power_min = profile.power_min
        self.power_max = profile.power_max
        self.speed = profile.speed
        self.passes = profile.passes
        self.line_interval = profile.line_interval
        self.dpi = profile.dpi
        self.mode = profile.mode

    @property
    def bounds(self) -> Tuple[float, float, float, float]:
        """x, y, x2, y2"""
        return (self.x, self.y, self.x + self.width * self.scale, self.y + self.height * self.scale)


    def get_anchor_point(self, anchor: str) -> Tuple[float, float]:
        """9 точек габаритной рамки.
        anchor: tl,tc,tr, ml,mc,mr, bl,bc,br
        (top/mid/bottom + left/center/right)
        """
        x1, y1 = self.x, self.y
        x2 = self.x + self.width * self.scale
        y2 = self.y + self.height * self.scale
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2
        points = {
            "tl": (x1, y1), "tc": (cx, y1), "tr": (x2, y1),
            "ml": (x1, cy), "mc": (cx, cy), "mr": (x2, cy),
            "bl": (x1, y2), "bc": (cx, y2), "br": (x2, y2),
        }
        return points.get(anchor, (x1, y1))

    def set_by_anchor(self, anchor: str, target_x: float, target_y: float):
        """Переместить объект так, чтобы указанная точка рамки оказалась в (target_x, target_y)"""
        ax, ay = self.get_anchor_point(anchor)
        self.x += target_x - ax
        self.y += target_y - ay

    def offset(self, dx: float, dy: float):
        self.x += dx
        self.y += dy

    def duplicate(self, offset_x: float = 10.0, offset_y: float = 0.0) -> "LaserObject":
        """Создать копию объекта со смещением"""
        new_obj = LaserObject(
            name=f"{self.name} (копия)",
            source_path=self.source_path,
            object_type=self.object_type,
            x=self.x + offset_x,
            y=self.y + offset_y,
            width=self.width,
            height=self.height,
            rotation=self.rotation,
            scale=self.scale,
            cut_order=self.cut_order,
            profile_id=self.profile_id,
            power=self.power,
            power_min=self.power_min,
            power_max=self.power_max,
            speed=self.speed,
            passes=self.passes,
            line_interval=self.line_interval,
            dpi=self.dpi,
            mode=self.mode,
            original_width_px=self.original_width_px,
            original_height_px=self.original_height_px,
        )
        return new_obj


@dataclass
class Project:
    """Проект LaserForge — набор объектов"""
    name: str = "Новый проект"
    objects: List[LaserObject] = field(default_factory=list)
    bed_width: float = 300.0      # мм
    bed_height: float = 200.0     # мм
    unit: str = "mm"

    def add_object(self, obj: LaserObject):
        # Новый объект ставится в конец порядка
        if self.objects:
            max_order = max(o.cut_order for o in self.objects)
            obj.cut_order = max_order + 1
        else:
            obj.cut_order = 0
        self.objects.append(obj)

    def remove_object(self, obj_id: str):
        self.objects = [o for o in self.objects if o.id != obj_id]
        self._normalize_order()

    def get_object(self, obj_id: str) -> Optional[LaserObject]:
        for o in self.objects:
            if o.id == obj_id:
                return o
        return None

    def selected_objects(self) -> List[LaserObject]:
        return [o for o in self.objects if o.selected]

    def objects_in_cut_order(self) -> List[LaserObject]:
        """Объекты в порядке выполнения (только включённые)"""
        return sorted(
            [o for o in self.objects if o.enabled and o.visible],
            key=lambda o: o.cut_order
        )

    def move_object_up(self, obj_id: str):
        """Поднять объект выше в порядке реза (выполнить раньше)"""
        obj = self.get_object(obj_id)
        if not obj:
            return
        ordered = sorted(self.objects, key=lambda o: o.cut_order)
        idx = next((i for i, o in enumerate(ordered) if o.id == obj_id), None)
        if idx is None or idx == 0:
            return
        # Меняем местами cut_order
        prev = ordered[idx - 1]
        obj.cut_order, prev.cut_order = prev.cut_order, obj.cut_order

    def move_object_down(self, obj_id: str):
        """Опустить объект ниже в порядке реза (выполнить позже)"""
        obj = self.get_object(obj_id)
        if not obj:
            return
        ordered = sorted(self.objects, key=lambda o: o.cut_order)
        idx = next((i for i, o in enumerate(ordered) if o.id == obj_id), None)
        if idx is None or idx >= len(ordered) - 1:
            return
        nxt = ordered[idx + 1]
        obj.cut_order, nxt.cut_order = nxt.cut_order, obj.cut_order

    def set_cut_order(self, obj_id: str, new_order: int):
        """Установить конкретный порядок"""
        obj = self.get_object(obj_id)
        if obj:
            obj.cut_order = new_order
            self._normalize_order()

    def _normalize_order(self):
        """Привести cut_order к 0, 1, 2, 3... без дырок"""
        ordered = sorted(self.objects, key=lambda o: o.cut_order)
        for i, obj in enumerate(ordered):
            obj.cut_order = i
