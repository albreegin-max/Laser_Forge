"""
LaserForge - Управление порядком реза
"""

from typing import List
from .models import Project, LaserObject


class OrderManager:
    """
    Управляет порядком выполнения объектов.

    Правила:
    - Меньший cut_order = выполняется раньше
    - Можно двигать объекты вверх/вниз
    - Можно задать порядок вручную
    - Можно отключать объекты (enabled=False)
    """

    def __init__(self, project: Project):
        self.project = project

    def get_ordered_list(self) -> List[LaserObject]:
        """Список объектов в порядке реза"""
        return self.project.objects_in_cut_order()

    def move_up(self, obj_id: str):
        """Сделать объект раньше в очереди"""
        self.project.move_object_up(obj_id)

    def move_down(self, obj_id: str):
        """Сделать объект позже в очереди"""
        self.project.move_object_down(obj_id)

    def move_to_top(self, obj_id: str):
        """Поставить первым"""
        obj = self.project.get_object(obj_id)
        if not obj:
            return
        min_order = min((o.cut_order for o in self.project.objects), default=0)
        obj.cut_order = min_order - 1
        self.project._normalize_order()

    def move_to_bottom(self, obj_id: str):
        """Поставить последним"""
        obj = self.project.get_object(obj_id)
        if not obj:
            return
        max_order = max((o.cut_order for o in self.project.objects), default=0)
        obj.cut_order = max_order + 1
        self.project._normalize_order()

    def toggle_enabled(self, obj_id: str):
        """Включить / выключить объект из задания"""
        obj = self.project.get_object(obj_id)
        if obj:
            obj.enabled = not obj.enabled

    def print_order(self):
        """Показать текущий порядок (для отладки)"""
        print("\n=== Порядок реза ===")
        ordered = self.get_ordered_list()
        if not ordered:
            print("  (нет объектов)")
            return
        for i, obj in enumerate(ordered, 1):
            status = "✓" if obj.enabled else "✗"
            print(f"  {i}. [{status}] {obj.name}  (order={obj.cut_order})")
        print()


# Быстрый тест
if __name__ == "__main__":
    from .models import LaserObject, Project

    project = Project(name="Тест порядка")
    project.add_object(LaserObject(name="Гравировка логотипа"))
    project.add_object(LaserObject(name="Резка контура"))
    project.add_object(LaserObject(name="Гравировка текста"))
    project.add_object(LaserObject(name="Резка отверстий"))

    om = OrderManager(project)
    om.print_order()

    print("→ Поднимаем 'Резка контура' наверх")
    contour = next(o for o in project.objects if "контура" in o.name)
    om.move_to_top(contour.id)
    om.print_order()

    print("→ Опускаем 'Гравировка логотипа' вниз")
    logo = next(o for o in project.objects if "логотипа" in o.name)
    om.move_to_bottom(logo.id)
    om.print_order()
