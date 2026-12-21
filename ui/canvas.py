# -*- coding: utf-8 -*-
"""LaserForge canvas"""
from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsRectItem,
    QGraphicsPixmapItem, QGraphicsTextItem, QGraphicsItem,
    QGraphicsEllipseItem
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPen, QBrush, QColor, QPainter, QPixmap, QFont, QCursor
from pathlib import Path
from core.models import LaserObject, Project

HANDLE_SIZE = 7


class HandleItem(QGraphicsRectItem):
    def __init__(self, role, parent_item):
        super().__init__(-HANDLE_SIZE/2, -HANDLE_SIZE/2, HANDLE_SIZE, HANDLE_SIZE, parent_item)
        self.role = role
        self.parent_obj = parent_item
        self.setBrush(QBrush(QColor(255, 200, 50)))
        self.setPen(QPen(QColor(30, 30, 30), 1))
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setZValue(1000)
        self.setCursor(QCursor(Qt.SizeAllCursor))
        self._dragging = False

    def mousePressEvent(self, event):
        self._dragging = True
        o = self.parent_obj.obj
        self._obj_start = (o.x, o.y, o.width, o.height)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self._dragging:
            return super().mouseMoveEvent(event)
        super().mouseMoveEvent(event)
        pos = self.pos()
        scale = self.parent_obj.px_per_mm
        obj = self.parent_obj.obj
        ox, oy, ow, oh = self._obj_start
        hx = pos.x() / scale
        hy = pos.y() / scale
        min_size = 1.0
        x, y, w, h = ox, oy, ow, oh
        role = self.role
        if role in ("tl", "ml", "bl"):
            new_w = ow - hx
            if new_w >= min_size:
                x = ox + hx
                w = new_w
        if role in ("tr", "mr", "br"):
            w = max(min_size, hx)
        if role in ("tl", "tc", "tr"):
            new_h = oh - hy
            if new_h >= min_size:
                y = oy + hy
                h = new_h
        if role in ("bl", "bc", "br"):
            h = max(min_size, hy)
        if role == "tc":
            new_h = oh - hy
            if new_h >= min_size:
                y = oy + hy
                h = new_h
            w, x = ow, ox
        elif role == "bc":
            h = max(min_size, hy)
            w, x = ow, ox
        elif role == "ml":
            new_w = ow - hx
            if new_w >= min_size:
                x = ox + hx
                w = new_w
            h, y = oh, oy
        elif role == "mr":
            w = max(min_size, hx)
            h, y = oh, oy
        obj.x, obj.y, obj.width, obj.height = x, y, w, h
        self.parent_obj.sync_from_object()
        for v in self.scene().views():
            if hasattr(v, "object_moved"):
                v.object_moved.emit(obj.id)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)
        self.parent_obj._place_handles()


class ObjectItem(QGraphicsRectItem):
    def __init__(self, obj, scale=2.0):
        self.obj = obj
        self.px_per_mm = scale
        w = max(obj.width * scale, 2)
        h = max(obj.height * scale, 2)
        super().__init__(0, 0, w, h)
        self.setPos(obj.x * scale, obj.y * scale)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.handles = {}
        self.preview = None
        self._update_style()
        self._add_label()
        self._try_load_preview()
        self._create_handles()

    def _update_style(self):
        if self.obj.object_type == "vector":
            color, border = QColor(30, 120, 220, 100), QColor(20, 90, 200)
        else:
            color, border = QColor(70, 70, 70, 80), QColor(40, 40, 40)
        if self.isSelected():
            border, bw = QColor(255, 160, 0), 1.8
        else:
            bw = 1.2
        self.setBrush(QBrush(color))
        self.setPen(QPen(border, bw))
        for h in self.handles.values():
            h.setVisible(self.isSelected())

    def _add_label(self):
        self.label = QGraphicsTextItem(self.obj.name[:18], self)
        self.label.setDefaultTextColor(QColor(240, 240, 240))
        self.label.setFont(QFont("Segoe UI", 7))
        self.label.setPos(3, 1)

    def _try_load_preview(self):
        if self.obj.object_type != "raster" or not self.obj.source_path:
            return
        path = Path(self.obj.source_path)
        if not path.exists():
            return
        try:
            pix = QPixmap(str(path))
            if pix.isNull():
                return
            w, h = int(self.rect().width()), int(self.rect().height())
            if w < 2 or h < 2:
                return
            pix = pix.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self.preview = QGraphicsPixmapItem(pix, self)
            self.preview.setPos(0, 0)
            self.preview.setOpacity(0.9)
            self.preview.setZValue(-1)
            self.setBrush(QBrush(Qt.NoBrush))
        except Exception:
            pass

    def _create_handles(self):
        for role in ("tl", "tc", "tr", "ml", "mr", "bl", "bc", "br"):
            self.handles[role] = HandleItem(role, self)
        self._place_handles()
        for h in self.handles.values():
            h.setVisible(False)

    def _place_handles(self):
        w = self.rect().width()
        h = self.rect().height()
        positions = {
            "tl": (0, 0), "tc": (w/2, 0), "tr": (w, 0),
            "ml": (0, h/2), "mr": (w, h/2),
            "bl": (0, h), "bc": (w/2, h), "br": (w, h),
        }
        for role, (px, py) in positions.items():
            if role in self.handles:
                self.handles[role].setPos(px, py)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self._update_style()
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            dragging = any(getattr(h, "_dragging", False) for h in self.handles.values())
            if not dragging:
                pos = self.pos()
                self.obj.x = pos.x() / self.px_per_mm
                self.obj.y = pos.y() / self.px_per_mm
        return super().itemChange(change, value)

    def sync_from_object(self):
        self.setPos(self.obj.x * self.px_per_mm, self.obj.y * self.px_per_mm)
        self.setRect(0, 0, max(self.obj.width * self.px_per_mm, 2), max(self.obj.height * self.px_per_mm, 2))
        self._place_handles()
        self._update_style()


class CanvasView(QGraphicsView):
    go_to_requested = pyqtSignal(float, float)
    object_selected = pyqtSignal(str)
    object_moved = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.px_per_mm = 2.0
        self.bed_width = 400.0
        self.bed_height = 300.0
        self._items = {}
        self._markers = []
        self._bed_items = []
        self.workpiece_w = 0.0
        self.workpiece_h = 0.0
        self._workpiece_item = None
        self._workpiece_label = None
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setBackgroundBrush(QBrush(QColor(35, 35, 40)))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self._draw_bed()

    def set_bed_size(self, width_mm, height_mm):
        self.bed_width = width_mm
        self.bed_height = height_mm
        self._draw_bed()

    def _draw_bed(self):
        for item in self._bed_items:
            self.scene.removeItem(item)
        self._bed_items.clear()
        w = self.bed_width * self.px_per_mm
        h = self.bed_height * self.px_per_mm
        bed = QGraphicsRectItem(0, 0, w, h)
        bed.setPen(QPen(QColor(90, 90, 100), 2))
        bed.setBrush(QBrush(QColor(48, 48, 52)))
        bed.setZValue(-200)
        self.scene.addItem(bed)
        self._bed_items.append(bed)
        pen10 = QPen(QColor(60, 60, 65), 0.4)
        for x in range(0, int(self.bed_width) + 1, 10):
            line = self.scene.addLine(x * self.px_per_mm, 0, x * self.px_per_mm, h, pen10)
            line.setZValue(-190)
            self._bed_items.append(line)
        for y in range(0, int(self.bed_height) + 1, 10):
            line = self.scene.addLine(0, y * self.px_per_mm, w, y * self.px_per_mm, pen10)
            line.setZValue(-190)
            self._bed_items.append(line)
        pen50 = QPen(QColor(80, 80, 88), 0.9)
        for x in range(0, int(self.bed_width) + 1, 50):
            line = self.scene.addLine(x * self.px_per_mm, 0, x * self.px_per_mm, h, pen50)
            line.setZValue(-180)
            self._bed_items.append(line)
            if x > 0:
                t = self.scene.addText(str(x), QFont("Segoe UI", 6))
                t.setDefaultTextColor(QColor(140, 140, 150))
                t.setPos(x * self.px_per_mm + 2, -14)
                t.setZValue(-170)
                self._bed_items.append(t)
        for y in range(0, int(self.bed_height) + 1, 50):
            line = self.scene.addLine(0, y * self.px_per_mm, w, y * self.px_per_mm, pen50)
            line.setZValue(-180)
            self._bed_items.append(line)
            if y > 0:
                t = self.scene.addText(str(y), QFont("Segoe UI", 6))
                t.setDefaultTextColor(QColor(140, 140, 150))
                t.setPos(-22, y * self.px_per_mm - 6)
                t.setZValue(-170)
                self._bed_items.append(t)
        axis_x = self.scene.addLine(0, 0, min(40, w), 0, QPen(QColor(220, 60, 60), 1.5))
        axis_x.setZValue(-160)
        self._bed_items.append(axis_x)
        axis_y = self.scene.addLine(0, 0, 0, min(40, h), QPen(QColor(60, 180, 60), 1.5))
        axis_y.setZValue(-160)
        self._bed_items.append(axis_y)
        origin = QGraphicsEllipseItem(-4, -4, 8, 8)
        origin.setBrush(QBrush(QColor(255, 200, 50)))
        origin.setPen(QPen(QColor(255, 255, 255), 1))
        origin.setZValue(-150)
        self.scene.addItem(origin)
        self._bed_items.append(origin)
        t0 = self.scene.addText("0", QFont("Segoe UI", 7, QFont.Bold))
        t0.setDefaultTextColor(QColor(255, 200, 50))
        t0.setPos(-16, -16)
        t0.setZValue(-150)
        self._bed_items.append(t0)
        self.scene.setSceneRect(-30, -25, w + 50, h + 45)
        self.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)


    def set_workpiece(self, width_mm, height_mm, origin_x=0.0, origin_y=0.0):
        """Пунктирная рамка заготовки"""
        self.workpiece_w = width_mm
        self.workpiece_h = height_mm
        for old_item in (self._workpiece_item, self._workpiece_label):
            if old_item is not None:
                try:
                    self.scene.removeItem(old_item)
                except Exception:
                    pass
        self._workpiece_item = None
        self._workpiece_label = None
        if width_mm <= 0 or height_mm <= 0:
            return
        from PyQt5.QtCore import Qt as _Qt
        pen = QPen(QColor(255, 120, 40), 1.6)
        pen.setStyle(_Qt.DashLine)
        rect = QGraphicsRectItem(
            origin_x * self.px_per_mm,
            origin_y * self.px_per_mm,
            width_mm * self.px_per_mm,
            height_mm * self.px_per_mm,
        )
        rect.setPen(pen)
        rect.setBrush(QBrush(QColor(255, 120, 40, 18)))
        rect.setZValue(-100)
        self.scene.addItem(rect)
        self._workpiece_item = rect
        # label
        lab = QGraphicsTextItem("%.0f x %.0f mm" % (width_mm, height_mm))
        lab.setDefaultTextColor(QColor(255, 140, 60))
        lab.setFont(QFont("Segoe UI", 7))
        lab.setPos(origin_x * self.px_per_mm + 4, origin_y * self.px_per_mm + 2)
        lab.setZValue(-99)
        self.scene.addItem(lab)
        self._workpiece_label = lab

    def add_goto_marker(self, x_mm, y_mm):
        r = 5
        px = x_mm * self.px_per_mm
        py = y_mm * self.px_per_mm
        pen = QPen(QColor(0, 220, 255), 1.5)
        h1 = self.scene.addLine(px - r, py, px + r, py, pen)
        h2 = self.scene.addLine(px, py - r, px, py + r, pen)
        circle = QGraphicsEllipseItem(px - 3, py - 3, 6, 6)
        circle.setPen(QPen(QColor(0, 220, 255), 1.2))
        circle.setBrush(QBrush(QColor(0, 180, 220, 80)))
        self.scene.addItem(circle)
        label = self.scene.addText("%.0f,%.0f" % (x_mm, y_mm), QFont("Segoe UI", 6))
        label.setDefaultTextColor(QColor(0, 220, 255))
        label.setPos(px + 6, py - 10)
        for item in (h1, h2, circle, label):
            item.setZValue(500)
            self._markers.append(item)
        while len(self._markers) > 40:
            old = self._markers.pop(0)
            self.scene.removeItem(old)

    def clear_markers(self):
        for item in self._markers:
            self.scene.removeItem(item)
        self._markers.clear()

    def refresh(self, project):
        for item in list(self._items.values()):
            self.scene.removeItem(item)
        self._items.clear()
        self.set_bed_size(project.bed_width, project.bed_height)
        if self.workpiece_w > 0 and self.workpiece_h > 0:
            self.set_workpiece(self.workpiece_w, self.workpiece_h)
        for obj in project.objects:
            if not obj.visible:
                continue
            item = ObjectItem(obj, scale=self.px_per_mm)
            self.scene.addItem(item)
            self._items[obj.id] = item

    def select_object(self, obj_id):
        for item in self._items.values():
            item.setSelected(item.obj.id == obj_id)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.pos())
            item = self.scene.itemAt(scene_pos, self.transform())
            if isinstance(item, HandleItem):
                super().mousePressEvent(event)
                return
            is_bed = item is None or item in self._bed_items or item in self._markers
            if is_bed:
                x_mm = max(0, min(self.bed_width, scene_pos.x() / self.px_per_mm))
                y_mm = max(0, min(self.bed_height, scene_pos.y() / self.px_per_mm))
                self.add_goto_marker(x_mm, y_mm)
                self.go_to_requested.emit(x_mm, y_mm)
            else:
                obj_item = item
                while obj_item and not isinstance(obj_item, ObjectItem):
                    obj_item = obj_item.parentItem()
                if isinstance(obj_item, ObjectItem):
                    self.object_selected.emit(obj_item.obj.id)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        for item in self._items.values():
            if item.isSelected():
                self.object_moved.emit(item.obj.id)

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
