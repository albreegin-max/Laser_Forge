"""
LaserForge - Главное окно (компактный интерфейс)
"""

import sys
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QListWidget, QListWidgetItem, QGroupBox,
    QComboBox, QDoubleSpinBox, QSpinBox, QFileDialog, QMessageBox,
    QAbstractItemView, QDialog, QFormLayout, QDialogButtonBox, QLineEdit
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.project_manager import ProjectManager
from core.grbl_controller import GRBLController
from core.gcode_generator import GCodeGenerator
from core.job_sender import JobSender
from ui.canvas import CanvasView


class ProfileDialog(QDialog):
    def __init__(self, parent=None, profile=None):
        super().__init__(parent)
        self.setWindowTitle("Профиль" if profile else "Новый профиль")
        self.setMinimumWidth(300)
        layout = QFormLayout(self)
        self.ed_name = QLineEdit(profile.name if profile else "")
        self.ed_material = QLineEdit(profile.material if profile else "")
        self.sp_power = QDoubleSpinBox(); self.sp_power.setRange(0, 100)
        self.sp_power.setValue(profile.power if profile else 50)
        self.sp_speed = QDoubleSpinBox(); self.sp_speed.setRange(10, 20000)
        self.sp_speed.setValue(profile.speed if profile else 2000)
        self.sp_passes = QSpinBox(); self.sp_passes.setRange(1, 50)
        self.sp_passes.setValue(profile.passes if profile else 1)
        self.cmb_action = QComboBox(); self.cmb_action.addItems(["engrave", "cut"])
        if profile:
            act = str(getattr(profile.action, "value", profile.action))
            self.cmb_action.setCurrentIndex(0 if act == "engrave" else 1)
        layout.addRow("Название:", self.ed_name)
        layout.addRow("Материал:", self.ed_material)
        layout.addRow("Действие:", self.cmb_action)
        layout.addRow("Мощность %:", self.sp_power)
        layout.addRow("Скорость:", self.sp_speed)
        layout.addRow("Проходы:", self.sp_passes)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self):
        return {
            "name": self.ed_name.text().strip() or "Профиль",
            "material": self.ed_material.text().strip(),
            "action": self.cmb_action.currentText(),
            "power": self.sp_power.value(),
            "speed": self.sp_speed.value(),
            "passes": self.sp_passes.value(),
        }


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LaserForge")
        self.resize(1200, 750)
        self.pm = ProjectManager(bed_width=400, bed_height=300)
        self.grbl = GRBLController()
        self.grbl.on_message = self._on_grbl_message
        self.gcode_gen = GCodeGenerator()
        self.job = JobSender(self.grbl)
        self.job.on_progress = self._on_job_progress
        self.job.on_finished = self._on_job_finished
        self.job.on_error = self._on_job_error
        self._last_gcode = ""
        self._build_ui()
        self._refresh_ports()
        self._refresh_object_list()
        self._fill_profiles()
        self.status_timer = QTimer()
        self.status_timer.timeout.connect(self._poll_status)
        self.status_timer.start(500)

    def _btn(self, text, slot, h=18):
        b = QPushButton(text)
        b.setFixedHeight(h)
        b.setStyleSheet('padding:1px 4px; font-size:11px;')
        b.clicked.connect(slot)
        return b

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setSpacing(4)
        root.setContentsMargins(4, 4, 4, 4)

        left = QVBoxLayout(); left.setSpacing(4)
        g = QGroupBox("Подключение")
        gl = QVBoxLayout(g); gl.setSpacing(2); gl.setContentsMargins(3, 4, 3, 3)
        row = QHBoxLayout()
        self.port_combo = QComboBox(); self.port_combo.setMinimumWidth(100)
        row.addWidget(self.port_combo)
        row.addWidget(self._btn("R", self._refresh_ports, 18))
        gl.addLayout(row)
        self.btn_connect = self._btn("Подключить", self._toggle_connect)
        gl.addWidget(self.btn_connect)
        self.lbl_status = QLabel("Не подключено")
        self.lbl_status.setStyleSheet("color:#888;font-size:11px;")
        gl.addWidget(self.lbl_status)
        left.addWidget(g)

        g = QGroupBox("Станок")
        gl = QVBoxLayout(g); gl.setSpacing(2); gl.setContentsMargins(3, 4, 3, 3)
        gl.addWidget(self._btn("Дом ($H)", self._home))
        self.jog_step = QDoubleSpinBox()
        self.jog_step.setRange(0.1, 100); self.jog_step.setValue(10)
        self.jog_step.setSuffix(" мм"); self.jog_step.setFixedHeight(18)
        gl.addWidget(self.jog_step)
        grid = QHBoxLayout()
        c1, c2, c3 = QVBoxLayout(), QVBoxLayout(), QVBoxLayout()
        c2.addWidget(self._btn("Y+", lambda: self._jog(0, 1), 18))
        c1.addWidget(self._btn("X-", lambda: self._jog(-1, 0), 18))
        c3.addWidget(self._btn("X+", lambda: self._jog(1, 0), 18))
        c2.addWidget(self._btn("Y-", lambda: self._jog(0, -1), 18))
        grid.addLayout(c1); grid.addLayout(c2); grid.addLayout(c3)
        gl.addLayout(grid)
        zr = QHBoxLayout()
        zr.addWidget(self._btn("Z+", lambda: self._jog_z(1), 18))
        zr.addWidget(self._btn("Z-", lambda: self._jog_z(-1), 18))
        gl.addLayout(zr)
        self.lbl_pos = QLabel("X:0 Y:0 Z:0")
        self.lbl_pos.setFont(QFont("Consolas", 9))
        gl.addWidget(self.lbl_pos)
        left.addWidget(g)

        g = QGroupBox("Задание")
        gl = QVBoxLayout(g); gl.setSpacing(2); gl.setContentsMargins(3, 4, 3, 3)
        gl.addWidget(self._btn("G-code", self._generate_gcode))
        gl.addWidget(self._btn("Сохранить", self._save_gcode))
        self.btn_start = self._btn("Старт", self._start_job, 20)
        self.btn_start.setStyleSheet("background:#2a5;color:white;font-weight:bold;")
        gl.addWidget(self.btn_start)
        ps = QHBoxLayout()
        self.btn_pause = self._btn("Пауза", self._pause_job, 18)
        self.btn_stop = self._btn("Стоп", self._stop_job, 18)
        self.btn_stop.setStyleSheet("background:#c33;color:white;")
        ps.addWidget(self.btn_pause); ps.addWidget(self.btn_stop)
        gl.addLayout(ps)
        self.lbl_progress = QLabel("Готово")
        self.lbl_progress.setStyleSheet("font-size:11px;")
        gl.addWidget(self.lbl_progress)
        left.addWidget(g)
        
        g = QGroupBox("Заготовка")
        gl = QVBoxLayout(g); gl.setSpacing(2); gl.setContentsMargins(3, 4, 3, 3)
        self.spin_stock_w = QDoubleSpinBox(); self.spin_stock_w.setRange(1, 2000)
        self.spin_stock_w.setValue(300); self.spin_stock_w.setSuffix(" мм")
        self.spin_stock_w.setFixedHeight(18); self.spin_stock_w.setDecimals(0)
        self.spin_stock_h = QDoubleSpinBox(); self.spin_stock_h.setRange(1, 2000)
        self.spin_stock_h.setValue(200); self.spin_stock_h.setSuffix(" мм")
        self.spin_stock_h.setFixedHeight(18); self.spin_stock_h.setDecimals(0)
        r = QHBoxLayout(); r.addWidget(QLabel("W")); r.addWidget(self.spin_stock_w); gl.addLayout(r)
        r = QHBoxLayout(); r.addWidget(QLabel("H")); r.addWidget(self.spin_stock_h); gl.addLayout(r)
        gl.addWidget(self._btn("Показать", self._apply_workpiece, 18))
        left.addWidget(g)

        left.addStretch()
        left_w = QWidget(); left_w.setLayout(left); left_w.setFixedWidth(130)
        root.addWidget(left_w)

        center = QVBoxLayout(); center.setSpacing(2)
        self.canvas = CanvasView()
        self.canvas.go_to_requested.connect(self._on_canvas_go_to)
        self.canvas.object_selected.connect(self._on_canvas_select)
        self.canvas.object_moved.connect(self._on_canvas_moved)
        center.addWidget(self.canvas, 5)
        obj_row = QHBoxLayout()
        obj_row.addWidget(self._btn("+ SVG/JPG", self._add_file, 18))
        obj_row.addWidget(self._btn("Save", self._save_project, 18))
        obj_row.addWidget(self._btn("Load", self._load_project, 18))
        obj_row.addWidget(self._btn("Удалить", self._remove_object, 18))
        obj_row.addWidget(self._btn("Up", self._move_up, 18))
        obj_row.addWidget(self._btn("Dn", self._move_down, 18))
        obj_row.addWidget(self._btn("Сброс точек", lambda: self.canvas.clear_markers(), 18))
        center.addLayout(obj_row)
        self.obj_list = QListWidget()
        self.obj_list.setMaximumHeight(70)
        self.obj_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.obj_list.currentRowChanged.connect(self._on_object_selected)
        center.addWidget(self.obj_list)
        root.addLayout(center, 1)

        right = QVBoxLayout(); right.setSpacing(2)
        g = QGroupBox("Объект")
        gl = QVBoxLayout(g); gl.setSpacing(1); gl.setContentsMargins(3, 4, 3, 3)
        def spin_row(label, spin):
            r = QHBoxLayout()
            lb = QLabel(label); lb.setFixedWidth(28)
            r.addWidget(lb); r.addWidget(spin)
            gl.addLayout(r)
        self.spin_x = QDoubleSpinBox(); self.spin_x.setRange(-1000, 1000); self.spin_x.setDecimals(1)
        self.spin_x.setFixedHeight(18); self.spin_x.valueChanged.connect(self._apply_position)
        spin_row("X", self.spin_x)
        self.spin_y = QDoubleSpinBox(); self.spin_y.setRange(-1000, 1000); self.spin_y.setDecimals(1)
        self.spin_y.setFixedHeight(18); self.spin_y.valueChanged.connect(self._apply_position)
        spin_row("Y", self.spin_y)
        self.spin_w = QDoubleSpinBox(); self.spin_w.setRange(0.1, 1000); self.spin_w.setDecimals(1)
        self.spin_w.setFixedHeight(18); self.spin_w.valueChanged.connect(self._apply_size)
        spin_row("W", self.spin_w)
        self.spin_h = QDoubleSpinBox(); self.spin_h.setRange(0.1, 1000); self.spin_h.setDecimals(1)
        self.spin_h.setFixedHeight(18); self.spin_h.valueChanged.connect(self._apply_size)
        spin_row("H", self.spin_h)
        self.lbl_obj_size = QLabel("— x — мм")
        self.lbl_obj_size.setStyleSheet("color:#fa0;font-size:11px;font-weight:bold;")
        gl.addWidget(self.lbl_obj_size)
        self.spin_power = QDoubleSpinBox(); self.spin_power.setRange(0, 100); self.spin_power.setDecimals(0)
        self.spin_power.setFixedHeight(18); self.spin_power.valueChanged.connect(self._apply_power)
        spin_row("P%", self.spin_power)
        self.spin_speed = QDoubleSpinBox(); self.spin_speed.setRange(10, 20000); self.spin_speed.setDecimals(0)
        self.spin_speed.setFixedHeight(18); self.spin_speed.valueChanged.connect(self._apply_speed)
        spin_row("F", self.spin_speed)
        self.spin_passes = QSpinBox(); self.spin_passes.setRange(1, 50)
        self.spin_passes.setFixedHeight(18); self.spin_passes.valueChanged.connect(self._apply_passes)
        spin_row("N", self.spin_passes)
        
        gl.addWidget(QLabel("Привязка:"))
        self.anchor_combo = QComboBox()
        self.anchor_combo.setFixedHeight(18)
        for code, name in [
            ("tl","↖ лев.верх"), ("tc","↑ верх"), ("tr","↗ прав.верх"),
            ("ml","← лево"), ("mc","● центр"), ("mr","→ право"),
            ("bl","↙ лев.низ"), ("bc","↓ низ"), ("br","↘ прав.низ"),
        ]:
            self.anchor_combo.addItem(name, code)
        self.anchor_combo.setCurrentIndex(4)  # center
        gl.addWidget(self.anchor_combo)
        gl.addWidget(self._btn("Поставить XY", self._place_by_anchor, 18))
        gl.addWidget(self._btn("Сместить dX dY", self._offset_object, 18))
        self.spin_dx = QDoubleSpinBox(); self.spin_dx.setRange(-1000, 1000); self.spin_dx.setDecimals(1)
        self.spin_dx.setFixedHeight(18); self.spin_dx.setPrefix("dX ")
        self.spin_dy = QDoubleSpinBox(); self.spin_dy.setRange(-1000, 1000); self.spin_dy.setDecimals(1)
        self.spin_dy.setFixedHeight(18); self.spin_dy.setPrefix("dY ")
        gl.addWidget(self.spin_dx)
        gl.addWidget(self.spin_dy)
        gl.addWidget(self._btn("К объекту", self._go_to_object, 18))
        right.addWidget(g)

        g = QGroupBox("Профили")
        gl = QVBoxLayout(g); gl.setSpacing(2); gl.setContentsMargins(3, 4, 3, 3)
        self.profile_combo = QComboBox(); self.profile_combo.setFixedHeight(18)
        self.profile_combo.currentIndexChanged.connect(self._apply_profile)
        gl.addWidget(self.profile_combo)
        gl.addWidget(self._btn("Применить", self._apply_profile, 18))
        pr = QHBoxLayout()
        pr.addWidget(self._btn("+", self._profile_add, 18))
        pr.addWidget(self._btn("Edit", self._profile_edit, 18))
        pr.addWidget(self._btn("Del", self._profile_delete, 18))
        gl.addLayout(pr)
        right.addWidget(g)
        right.addStretch()
        right_w = QWidget(); right_w.setLayout(right); right_w.setFixedWidth(125)
        root.addWidget(right_w)
        self.statusBar().showMessage("LaserForge готов")

    def _apply_workpiece(self):
        """Показать габариты заготовки на рабочем поле."""
        width = self.spin_stock_w.value()
        height = self.spin_stock_h.value()
        if width <= 0 or height <= 0:
            QMessageBox.warning(self, "Заготовка", "Размеры должны быть больше нуля.")
            return
        self.canvas.set_workpiece(width, height)
        self.statusBar().showMessage(
            f"Заготовка: {width:.0f} × {height:.0f} мм", 3000
        )

    def _refresh_ports(self):
        self.port_combo.clear()
        ports = GRBLController.list_port_names()
        self.port_combo.addItems(ports if ports else ["(нет портов)"])

    def _toggle_connect(self):
        if self.grbl.connected:
            self.grbl.disconnect()
            self.btn_connect.setText("Подключить")
            self.lbl_status.setText("Не подключено")
            self.lbl_status.setStyleSheet("color:#888;font-size:11px;")
        else:
            port = self.port_combo.currentText()
            if not port or port.startswith("("):
                QMessageBox.warning(self, "Порт", "Выберите COM-порт"); return
            if self.grbl.connect(port):
                self.btn_connect.setText("Отключить")
                self.lbl_status.setText(port)
                self.lbl_status.setStyleSheet("color:#2a2;font-size:11px;")
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось подключиться")

    def _on_grbl_message(self, msg):
        self.statusBar().showMessage(msg, 3000)

    def _poll_status(self):
        if self.grbl.connected:
            self.grbl.request_status()
            self.lbl_pos.setText(f"X:{self.grbl.pos_x:.1f} Y:{self.grbl.pos_y:.1f} Z:{self.grbl.pos_z:.1f}")

    def _home(self):
        if not self.grbl.connected:
            QMessageBox.warning(self, "Станок", "Подключитесь"); return
        self.grbl.home()

    def _jog(self, dx, dy):
        if self.grbl.connected:
            s = self.jog_step.value()
            self.grbl.jog(dx=dx * s, dy=dy * s)

    def _jog_z(self, d):
        if self.grbl.connected:
            self.grbl.jog(dz=d * min(self.jog_step.value(), 5), feed=500)

    def _go_to_object(self):
        obj = self._current_object()
        if obj and self.grbl.connected:
            self.grbl.go_to_xy(obj.x, obj.y)
            self.canvas.add_goto_marker(obj.x, obj.y)

    def _refresh_object_list(self):
        self.obj_list.clear()
        for obj in self.pm.list_objects_ordered():
            t = f"{'Y' if obj.enabled else 'N'} {obj.name} [{obj.object_type}] ({obj.x:.0f},{obj.y:.0f}) {obj.power:.0f}%"
            item = QListWidgetItem(t)
            item.setData(Qt.UserRole, obj.id)
            self.obj_list.addItem(item)
        self.canvas.refresh(self.pm.project)

    def _current_object(self):
        item = self.obj_list.currentItem()
        if not item: return None
        return self.pm.project.get_object(item.data(Qt.UserRole))

    def _on_object_selected(self, row):
        obj = self._current_object()
        if not obj: return
        for w in (self.spin_x, self.spin_y, self.spin_w, self.spin_h, self.spin_power, self.spin_speed, self.spin_passes):
            w.blockSignals(True)
        self.spin_x.setValue(obj.x); self.spin_y.setValue(obj.y)
        self.spin_w.setValue(obj.width); self.spin_h.setValue(obj.height)
        self.spin_power.setValue(obj.power); self.spin_speed.setValue(obj.speed)
        self.spin_passes.setValue(obj.passes)
        if hasattr(self, "lbl_obj_size"):
            self.lbl_obj_size.setText("%.1f x %.1f мм" % (obj.width, obj.height))
        for w in (self.spin_x, self.spin_y, self.spin_w, self.spin_h, self.spin_power, self.spin_speed, self.spin_passes):
            w.blockSignals(False)
        self.canvas.select_object(obj.id)

    def _on_canvas_go_to(self, x, y):
        self.statusBar().showMessage(f"-> ({x:.1f}, {y:.1f})", 2000)
        if self.grbl.connected:
            self.grbl.go_to_xy(x, y)

    def _on_canvas_select(self, obj_id):
        for i in range(self.obj_list.count()):
            if self.obj_list.item(i).data(Qt.UserRole) == obj_id:
                self.obj_list.setCurrentRow(i); break

    def _on_canvas_moved(self, obj_id):
        obj = self.pm.project.get_object(obj_id)
        if not obj: return
        self.spin_x.blockSignals(True); self.spin_y.blockSignals(True)
        self.spin_x.setValue(obj.x); self.spin_y.setValue(obj.y)
        self.spin_x.blockSignals(False); self.spin_y.blockSignals(False)
        self._refresh_object_list()
        self.canvas.select_object(obj_id)

    def _add_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Файл", "",
            "Изображения и SVG (*.jpg *.jpeg *.png *.bmp *.svg);;JPEG (*.jpg *.jpeg);;PNG (*.png);;SVG (*.svg);;Все (*)"
        )
        if path:
            obj = self.pm.add_file(path)
            if obj:
                self._refresh_object_list()
                self.statusBar().showMessage(f"+ {obj.name}", 3000)
            else:
                QMessageBox.warning(self, "Импорт", "Не удалось загрузить файл")

    def _remove_object(self):
        obj = self._current_object()
        if obj:
            self.pm.remove(obj.id)
            self._refresh_object_list()

    def _move_up(self):
        obj = self._current_object()
        if obj: self.pm.move_up(obj.id); self._refresh_object_list()

    def _move_down(self):
        obj = self._current_object()
        if obj: self.pm.move_down(obj.id); self._refresh_object_list()

    def _apply_position(self):
        obj = self._current_object()
        if obj:
            self.pm.set_position(obj.id, self.spin_x.value(), self.spin_y.value())
            self._refresh_object_list(); self.canvas.select_object(obj.id)

    def _apply_size(self):
        obj = self._current_object()
        if obj:
            self.pm.set_size(obj.id, self.spin_w.value(), self.spin_h.value())
            if hasattr(self, "lbl_obj_size"):
                self.lbl_obj_size.setText("%.1f x %.1f мм" % (self.spin_w.value(), self.spin_h.value()))
            self._refresh_object_list(); self.canvas.select_object(obj.id)

    def _apply_power(self):
        obj = self._current_object()
        if obj: self.pm.set_power(obj.id, self.spin_power.value()); self._refresh_object_list()

    def _apply_speed(self):
        obj = self._current_object()
        if obj: self.pm.set_speed(obj.id, self.spin_speed.value())

    def _apply_passes(self):
        obj = self._current_object()
        if obj: self.pm.set_passes(obj.id, self.spin_passes.value())

    def _fill_profiles(self):
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItem("- не выбран -", None)
        for p in self.pm.profiles.get_all():
            self.profile_combo.addItem(p.name, p.id)
        self.profile_combo.blockSignals(False)

    def _apply_profile(self):
        obj = self._current_object()
        pid = self.profile_combo.currentData()
        if obj and pid:
            self.pm.apply_profile(obj.id, pid)
            self._on_object_selected(self.obj_list.currentRow())
            self._refresh_object_list()

    def _profile_add(self):
        dlg = ProfileDialog(self)
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        self.pm.profiles.create_custom(**v)
        self._fill_profiles()
        self.statusBar().showMessage(f"Профиль {v['name']} создан", 3000)

    def _profile_edit(self):
        pid = self.profile_combo.currentData()
        if not pid:
            QMessageBox.information(self, "Профиль", "Выберите профиль"); return
        p = self.pm.profiles.get(pid)
        if not p: return
        dlg = ProfileDialog(self, profile=p)
        if dlg.exec_() != QDialog.Accepted: return
        v = dlg.values()
        self.pm.profiles.update_profile(pid, **v)
        self.pm.profiles.rename(pid, v["name"])
        self._fill_profiles()

    def _profile_delete(self):
        pid = self.profile_combo.currentData()
        if not pid: return
        p = self.pm.profiles.get(pid)
        if not p: return
        if QMessageBox.question(self, "Удалить", f"Удалить {p.name}?") != QMessageBox.Yes: return
        self.pm.profiles.delete(pid)
        self._fill_profiles()

    def _generate_gcode(self):
        if not self.pm.project.objects:
            QMessageBox.information(self, "G-code", "Нет объектов"); return
        self._last_gcode = self.gcode_gen.generate(self.pm.project)
        n = len(self.gcode_gen.lines)
        self.lbl_progress.setText(f"{n} строк")
        self.statusBar().showMessage(f"G-code: {n} строк", 4000)

    def _save_gcode(self):
        if not self._last_gcode: self._generate_gcode()
        if not self._last_gcode: return
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить", "job.nc", "G-code (*.nc *.gcode)")
        if path:
            Path(path).write_text(self._last_gcode, encoding="utf-8")
            self.statusBar().showMessage(f"Сохранено: {path}", 4000)

    def _start_job(self):
        if not self.grbl.connected:
            QMessageBox.warning(self, "Станок", "Подключитесь"); return
        if not self._last_gcode: self._generate_gcode()
        if not self._last_gcode: return
        if QMessageBox.question(self, "Старт", "Запустить задание?") != QMessageBox.Yes: return
        self.job.load_gcode(self._last_gcode)
        self.job.start()
        self.lbl_progress.setText("Работа...")
        self.btn_start.setEnabled(False)

    def _pause_job(self):
        if not self.job.running: return
        if self.job.paused:
            self.job.resume(); self.btn_pause.setText("Пауза"); self.lbl_progress.setText("Работа...")
        else:
            self.job.pause(); self.btn_pause.setText("Далее"); self.lbl_progress.setText("Пауза")

    def _stop_job(self):
        if self.job.running:
            self.job.stop()
            self.lbl_progress.setText("Стоп")
            self.btn_start.setEnabled(True)
            self.btn_pause.setText("Пауза")

    def _on_job_progress(self, cur, total, line):
        self.lbl_progress.setText(f"{cur}/{total}")

    def _on_job_finished(self, ok):
        self.btn_start.setEnabled(True)
        self.btn_pause.setText("Пауза")
        self.lbl_progress.setText("Готово" if ok else "Стоп")

    def _on_job_error(self, msg):
        QMessageBox.critical(self, "Ошибка", msg)
        self.btn_start.setEnabled(True)


def run():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    run()
