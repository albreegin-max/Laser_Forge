"""
LaserForge - Material Profile Manager
"""

import json
from pathlib import Path
from typing import List, Optional, Dict
from .models import MaterialProfile, ActionType, ProcessMode


class ProfileManager:
    def __init__(self, profiles_path: Optional[str] = None):
        if profiles_path is None:
            # Путь относительно корня проекта
            base = Path(__file__).parent.parent
            profiles_path = base / "profiles" / "materials.json"

        self.profiles_path = Path(profiles_path)
        self.profiles: Dict[str, MaterialProfile] = {}
        self.load()

    def load(self):
        """Загрузить профили из JSON"""
        self.profiles.clear()

        if not self.profiles_path.exists():
            print(f"[ProfileManager] Файл профилей не найден: {self.profiles_path}")
            return

        try:
            with open(self.profiles_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            for item in data.get("profiles", []):
                profile = MaterialProfile.from_dict(item)
                self.profiles[profile.id] = profile

            print(f"[ProfileManager] Загружено профилей: {len(self.profiles)}")
        except Exception as e:
            print(f"[ProfileManager] Ошибка загрузки: {e}")

    def save(self):
        """Сохранить профили в JSON"""
        data = {
            "version": 1,
            "profiles": [p.to_dict() for p in self.profiles.values()]
        }

        self.profiles_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.profiles_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"[ProfileManager] Сохранено профилей: {len(self.profiles)}")

    def get_all(self) -> List[MaterialProfile]:
        return list(self.profiles.values())

    def get(self, profile_id: str) -> Optional[MaterialProfile]:
        return self.profiles.get(profile_id)

    def get_by_name(self, name: str) -> Optional[MaterialProfile]:
        for p in self.profiles.values():
            if p.name == name:
                return p
        return None

    def add(self, profile: MaterialProfile):
        self.profiles[profile.id] = profile

    def remove(self, profile_id: str):
        if profile_id in self.profiles:
            del self.profiles[profile_id]

    def get_grouped_by_material(self) -> Dict[str, List[MaterialProfile]]:
        """Группировка профилей по материалу"""
        groups: Dict[str, List[MaterialProfile]] = {}
        for p in self.profiles.values():
            key = p.material or "Прочее"
            if key not in groups:
                groups[key] = []
            groups[key].append(p)
        return groups

    def create_custom(self, name: str, material: str = "", action: str = "engrave",
                      power: float = 50, power_min: float = 0, power_max: float = 100,
                      speed: float = 2000, passes: int = 1,
                      line_interval: float = 0.1, dpi: int = 254,
                      mode: str = "grayscale", remarks: str = "") -> MaterialProfile:
        """Создать пользовательский профиль"""
        import uuid
        profile = MaterialProfile(
            id=str(uuid.uuid4()),
            name=name,
            material=material or name,
            action=ActionType(action) if action in ("engrave", "cut") else ActionType.ENGRAVE,
            power=power,
            power_min=power_min,
            power_max=power_max,
            speed=speed,
            passes=passes,
            line_interval=line_interval,
            dpi=dpi,
            mode=ProcessMode(mode) if mode in [m.value for m in ProcessMode] else ProcessMode.GRAYSCALE,
            remarks=remarks,
        )
        self.add(profile)
        self.save()
        return profile

    def rename(self, profile_id: str, new_name: str) -> bool:
        p = self.get(profile_id)
        if not p:
            return False
        p.name = new_name
        self.save()
        return True

    def update_profile(self, profile_id: str, **kwargs) -> bool:
        p = self.get(profile_id)
        if not p:
            return False
        for k, v in kwargs.items():
            if hasattr(p, k) and v is not None:
                setattr(p, k, v)
        self.save()
        return True

    def delete(self, profile_id: str) -> bool:
        if profile_id not in self.profiles:
            return False
        del self.profiles[profile_id]
        self.save()
        return True


# Глобальный экземпляр для удобства
profile_manager = ProfileManager()


if __name__ == "__main__":
    # Быстрый тест
    pm = ProfileManager()
    print("\n=== Доступные профили ===")
    for p in pm.get_all():
        print(f"  • {p.name}")
        print(f"    Материал: {p.material} | Мощность: {p.power}% | Скорость: {p.speed} мм/мин | Проходы: {p.passes}")
        if p.remarks:
            print(f"    ({p.remarks})")
        print()
