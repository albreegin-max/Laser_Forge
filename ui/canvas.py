"""
LaserForge - Холст для отображения объектов на столе
"""

from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsRectItem,
    QGraphicsPixmapItem, QGraphicsTextItem, QGraphicsItem
)
from PyQt5.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt5.QtGui import (
    QPen, QBrush, QColor, QPainter, QPixmap, QImage, QFont
)
from pathlib import Path
from typing import Optional, Dict

from core.models import LaserObject, Project


class ObjectItem(QGraphicsRectItem):
    """Графический элемент объекта на холсте"""

    def __init__(self, obj: LaserObject, scale: float = 2.0):
        # scale: пикселей на мм
        self.obj = obj
        self.px_per_mm = scale

        w = obj.width * scale
        h = obj.height * scale
        super().__init__(0, 0, w, h)

        self.setPos(obj.x * scale, obj.y * scale)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)

        self._update_style()
        self._add_label()
        self._try_load_preview()

    def _update_style(self):
        if self.obj.object_type == "vector":
            color = QColor(30, 120, 220, 180)
            border = QColor(20, 80, 180)
        else:
            color = QColor(60, 60, 60, 160)
            border = QColor(30, 30, 30)

        if self.isSelected():
            border = QColor(255, 140, 0)
            border_width = 2.5
        else:
            border_width = 1.5

        self.setBrush(QBrush(color))
        self.setPen(QPen(border, border_width))

    def _add_label(self):
        self.label = QGraphicsTextItem(self.obj.name, self)
        self.label.setDefaultTextColor(QColor(255, 255, 255))
        font = QFont("Segoe UI", 8)
        self.label.setFont(font)
        self.label.setPos(4, 2)

    def _try_load_preview(self):
        """Попробовать загрузить превью изображения"""
        if self.obj.object_type != "raster" or not self.obj.source_path:
            return
        path = Path(self.obj.source_path)
        if not path.exists():
            return
        try:
            pix = QPixmap(str(path))
            if pix.isNull():
                return
            # Масштабируем под размер объекта
            w = int(self.rect().width())
            h = int(self.rect().height())
            if w < 2 or h < 2:
                return
            pix = pix.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.preview = QGraphicsPixmapItem(pix, self)
            self.preview.setPos(0, 0)
            self.preview.setOpacity(0.85)
            # Прячем заливку, показываем картинку
            self.setBrush(QBrush(Qt.NoBrush))
        except Exception:
            pass

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self._update_style()
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            # Обновляем координаты объекта (мм)
            pos = self.pos()
            self.obj.x = pos.x() / self.px_per_mm
            self.obj.y = pos.y() / self.px_per_mm
        return super().itemChange(change, value)

    def sync_from_object(self):
        """Синхронизировать позицию/размер с данными объекта"""
        self.setPos(self.obj.x * self.px_per_mm, self.obj.y * self.px_per_mm)
        self.setRect(0, 0, self.obj.width * self.px_per_mm, self.obj.height * self.px_per_mm)
        self._update_style()


class CanvasView(QGraphicsView):
    """
    Холст рабочего стола.
    Клик по пустому месту → сигнал go_to(x_mm, y_mm)
    """

    go_to_requested = pyqtSignal(float, float)      # x_mm, y_mm
    object_selected = pyqtSignal(str)               # obj_id
    object_moved = pyqtSignal(str)                  # obj_id

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        self.px_per_mm = 2.0          # масштаб: 2 пикселя = 1 мм
        self.bed_width = 400.0
        self.bed_height = 300.0

        self._items: Dict[str, ObjectItem] = {}
        self._drawing = False

        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setBackgroundBrush(QBrush(QColor(40, 40, 45)))

        self._draw_bed()

    def set_bed_size(self, width_mm: float, height_mm: float):
        self.bed_width = width_mm
        self.bed_height = height_mm
        self._draw_bed()

    def _draw_bed(self):
        """Нарисовать рамку рабочего поля"""
        # Удаляем старую рамку
        for item in self.scene.items():
            if getattr(item, "_is_bed", False):
                self.scene.removeItem(item)

        w = self.bed_width * self.px_per_mm
        h = self.bed_height * self.px_per_mm

        bed = QGraphicsRectItem(0, 0, w, h)
        bed.setPen(QPen(QColor(100, 100, 110), 2))
        bed.setBrush(QBrush(QColor(50, 50, 55)))
        bed.setZValue(-100)
        bed._is_bed = True
        self.scene.addItem(bed)

        # Сетка каждые 50 мм
        pen_grid = QPen(QColor(70, 70, 75), 0.5)
        for x in range(0, int(self.bed_width) + 1, 50):
            line = self.scene.addLine(
                x * self.px_per_mm, 0,
                x * self.px_per_mm, h, pen_grid
            )
            line.setZValue(-99)
            line._is_bed = True
        for y in range(0, int(self.bed_height) + 1, 50):
            line = self.scene.addLine(
                0, y * self.px_per_mm,
                w, y * self.px_per_mm, pen_grid
            )
            line.setZValue(-99)
            line._is_bed = True

        self.scene.setSceneRect(-20, -20, w + 40, h + 40)
        self.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)

    def refresh(self, project: Project):
        """Обновить все объекты на холсте"""
        # Удаляем старые объекты
        for item in list(self._items.values()):
            self.scene.removeItem(item)
        self._items.clear()

        self.set_bed_size(project.bed_width, project.bed_height)

        for obj in project.objects:
            if not obj.visible:
                continue
            item = ObjectItem(obj, scale=self.px_per_mm)
            self.scene.addItem(item)
            self._items[obj.id] = item

    def select_object(self, obj_id: str):
        """Выделить объект по id"""
        for item in self._items.values():
            item.setSelected(item.obj.id == obj_id)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.pos())
            item = self.scene.itemAt(scene_pos, self.transform())

            # Клик по пустому месту стола → ехать туда
            if item is None or getattr(item, "_is_bed", False):
                x_mm = scene_pos.x() / self.px_per_mm
                y_mm = scene_pos.y() / self.px_per_mm
                # Ограничиваем полем
                x_mm = max(0, min(self.bed_width, x_mm))
                y_mm = max(0, min(self.bed_height, y_mm))
                self.go_to_requested.emit(x_mm, y_mm)
            elif isinstance(item, ObjectItem):
                self.object_selected.emit(item.obj.id)
            elif item.parentItem() and isinstance(item.parentItem(), ObjectItem):
                self.object_selected.emit(item.parentItem().obj.id)

        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        # После перетаскивания сообщаем об изменении
        for item in self._items.values():
            if item.isSelected():
                self.object_moved.emit(item.obj.id)
