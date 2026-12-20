"""
LaserForge - Главное окно интерфейса
"""

import sys
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QListWidget, QListWidgetItem, QGroupBox,
    QComboBox, QDoubleSpinBox, QSpinBox, QFileDialog, QMessageBox,
    QSplitter, QFrame, QStatusBar, QAbstractItemView, QSlider
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

# Добавляем корень проекта в путь
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.project_manager import ProjectManager
from core.grbl_controller import GRBLController
from core.gcode_generator import GCodeGenerator
from core.job_sender import JobSender
from ui.canvas import CanvasView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LaserForge")
        self.resize(1100, 700)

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

        # Таймер статуса
        self.status_timer = QTimer()
        self.status_timer.timeout.connect(self._poll_status)
        self.status_timer.start(500)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)

        # ===== ЛЕВАЯ ПАНЕЛЬ =====
        left = QVBoxLayout()

        # --- Подключение ---
        conn_box = QGroupBox("Подключение")
        conn_layout = QVBoxLayout(conn_box)

        port_row = QHBoxLayout()
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(180)
        port_row.addWidget(self.port_combo)
        btn_refresh = QPushButton("↻")
        btn_refresh.setFixedWidth(32)
        btn_refresh.clicked.connect(self._refresh_ports)
        port_row.addWidget(btn_refresh)
        conn_layout.addLayout(port_row)

        btn_row = QHBoxLayout()
        self.btn_connect = QPushButton("Подключить")
        self.btn_connect.clicked.connect(self._toggle_connect)
        btn_row.addWidget(self.btn_connect)
        conn_layout.addLayout(btn_row)

        self.lbl_status = QLabel("Не подключено")
        self.lbl_status.setStyleSheet("color: #888;")
        conn_layout.addWidget(self.lbl_status)
        left.addWidget(conn_box)

        # --- Управление ---
        ctrl_box = QGroupBox("Управление станком")
        ctrl_layout = QVBoxLayout(ctrl_box)

        self.btn_home = QPushButton("🏠  Дом ($H)")
        self.btn_home.clicked.connect(self._home)
        ctrl_layout.addWidget(self.btn_home)

        # Джог
        jog_label = QLabel("Джог (шаг):")
        ctrl_layout.addWidget(jog_label)

        self.jog_step = QDoubleSpinBox()
        self.jog_step.setRange(0.1, 100)
        self.jog_step.setValue(10)
        self.jog_step.setSuffix(" мм")
        ctrl_layout.addWidget(self.jog_step)

        # Кнопки джога
        jog_grid = QHBoxLayout()
        col1 = QVBoxLayout()
        col2 = QVBoxLayout()
        col3 = QVBoxLayout()

        btn_y_plus = QPushButton("Y+")
        btn_y_plus.clicked.connect(lambda: self._jog(0, 1))
        col2.addWidget(btn_y_plus)

        btn_x_minus = QPushButton("X−")
        btn_x_minus.clicked.connect(lambda: self._jog(-1, 0))
        col1.addWidget(btn_x_minus)

        btn_x_plus = QPushButton("X+")
        btn_x_plus.clicked.connect(lambda: self._jog(1, 0))
        col3.addWidget(btn_x_plus)

        btn_y_minus = QPushButton("Y−")
        btn_y_minus.clicked.connect(lambda: self._jog(0, -1))
        col2.addWidget(btn_y_minus)

        jog_grid.addLayout(col1)
        jog_grid.addLayout(col2)
        jog_grid.addLayout(col3)
        ctrl_layout.addLayout(jog_grid)

        z_row = QHBoxLayout()
        btn_z_plus = QPushButton("Z+")
        btn_z_plus.clicked.connect(lambda: self._jog_z(1))
        btn_z_minus = QPushButton("Z−")
        btn_z_minus.clicked.connect(lambda: self._jog_z(-1))
        z_row.addWidget(btn_z_plus)
        z_row.addWidget(btn_z_minus)
        ctrl_layout.addLayout(z_row)

        self.lbl_pos = QLabel("X: 0.0  Y: 0.0  Z: 0.0")
        self.lbl_pos.setFont(QFont("Consolas", 10))
        ctrl_layout.addWidget(self.lbl_pos)

        left.addWidget(ctrl_box)

        # --- Задание ---
        job_box = QGroupBox("Задание")
        job_layout = QVBoxLayout(job_box)

        self.btn_generate = QPushButton("⚙  Сгенерировать G-code")
        self.btn_generate.clicked.connect(self._generate_gcode)
        job_layout.addWidget(self.btn_generate)

        self.btn_save_gcode = QPushButton("💾  Сохранить G-code")
        self.btn_save_gcode.clicked.connect(self._save_gcode)
        job_layout.addWidget(self.btn_save_gcode)

        self.btn_start = QPushButton("▶  Старт")
        self.btn_start.clicked.connect(self._start_job)
        self.btn_start.setStyleSheet("background-color: #2a5; color: white; font-weight: bold;")
        job_layout.addWidget(self.btn_start)

        pause_stop = QHBoxLayout()
        self.btn_pause = QPushButton("⏸ Пауза")
        self.btn_pause.clicked.connect(self._pause_job)
        self.btn_stop = QPushButton("⏹ Стоп")
        self.btn_stop.clicked.connect(self._stop_job)
        self.btn_stop.setStyleSheet("background-color: #c33; color: white;")
        pause_stop.addWidget(self.btn_pause)
        pause_stop.addWidget(self.btn_stop)
        job_layout.addLayout(pause_stop)

        self.lbl_progress = QLabel("Готово")
        job_layout.addWidget(self.lbl_progress)

        left.addWidget(job_box)
        left.addStretch()
        root.addLayout(left, 1)

        # ===== ЦЕНТР — холст + список объектов =====
        center = QVBoxLayout()

        # Холст
        canvas_box = QGroupBox("Рабочее поле (клик — ехать в точку, перетаскивание — двигать объект)")
        canvas_layout = QVBoxLayout(canvas_box)
        self.canvas = CanvasView()
        self.canvas.go_to_requested.connect(self._on_canvas_go_to)
        self.canvas.object_selected.connect(self._on_canvas_select)
        self.canvas.object_moved.connect(self._on_canvas_moved)
        canvas_layout.addWidget(self.canvas)
        center.addWidget(canvas_box, 3)

        # Список объектов
        obj_box = QGroupBox("Объекты на столе")
        obj_layout = QVBoxLayout(obj_box)

        btn_add_row = QHBoxLayout()
        btn_add = QPushButton("+ Добавить файл (SVG / JPG)")
        btn_add.clicked.connect(self._add_file)
        btn_add_row.addWidget(btn_add)
        btn_remove = QPushButton("Удалить")
        btn_remove.clicked.connect(self._remove_object)
        btn_add_row.addWidget(btn_remove)
        obj_layout.addLayout(btn_add_row)

        self.obj_list = QListWidget()
        self.obj_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.obj_list.currentRowChanged.connect(self._on_object_selected)
        obj_layout.addWidget(self.obj_list)

        # Порядок
        order_row = QHBoxLayout()
        btn_up = QPushButton("↑ Выше")
        btn_up.clicked.connect(self._move_up)
        btn_down = QPushButton("↓ Ниже")
        btn_down.clicked.connect(self._move_down)
        order_row.addWidget(btn_up)
        order_row.addWidget(btn_down)
        obj_layout.addLayout(order_row)

        center.addWidget(obj_box, 1)
        root.addLayout(center, 3)

        # ===== ПРАВАЯ ПАНЕЛЬ — свойства =====
        right = QVBoxLayout()

        props_box = QGroupBox("Свойства объекта")
        props_layout = QVBoxLayout(props_box)

        props_layout.addWidget(QLabel("Позиция X (мм):"))
        self.spin_x = QDoubleSpinBox()
        self.spin_x.setRange(-1000, 1000)
        self.spin_x.setDecimals(2)
        self.spin_x.valueChanged.connect(self._apply_position)
        props_layout.addWidget(self.spin_x)

        props_layout.addWidget(QLabel("Позиция Y (мм):"))
        self.spin_y = QDoubleSpinBox()
        self.spin_y.setRange(-1000, 1000)
        self.spin_y.setDecimals(2)
        self.spin_y.valueChanged.connect(self._apply_position)
        props_layout.addWidget(self.spin_y)

        props_layout.addWidget(QLabel("Ширина (мм):"))
        self.spin_w = QDoubleSpinBox()
        self.spin_w.setRange(0.1, 1000)
        self.spin_w.setDecimals(2)
        self.spin_w.valueChanged.connect(self._apply_size)
        props_layout.addWidget(self.spin_w)

        props_layout.addWidget(QLabel("Высота (мм):"))
        self.spin_h = QDoubleSpinBox()
        self.spin_h.setRange(0.1, 1000)
        self.spin_h.setDecimals(2)
        self.spin_h.valueChanged.connect(self._apply_size)
        props_layout.addWidget(self.spin_h)

        props_layout.addWidget(QLabel("Мощность (%):"))
        self.spin_power = QDoubleSpinBox()
        self.spin_power.setRange(0, 100)
        self.spin_power.setDecimals(1)
        self.spin_power.valueChanged.connect(self._apply_power)
        props_layout.addWidget(self.spin_power)

        props_layout.addWidget(QLabel("Скорость (мм/мин):"))
        self.spin_speed = QDoubleSpinBox()
        self.spin_speed.setRange(10, 20000)
        self.spin_speed.setDecimals(0)
        self.spin_speed.valueChanged.connect(self._apply_speed)
        props_layout.addWidget(self.spin_speed)

        props_layout.addWidget(QLabel("Проходы:"))
        self.spin_passes = QSpinBox()
        self.spin_passes.setRange(1, 50)
        self.spin_passes.valueChanged.connect(self._apply_passes)
        props_layout.addWidget(self.spin_passes)

        props_layout.addWidget(QLabel("Профиль:"))
        self.profile_combo = QComboBox()
        self._fill_profiles()
        self.profile_combo.currentIndexChanged.connect(self._apply_profile)
        props_layout.addWidget(self.profile_combo)

        btn_go = QPushButton("➡ Ехать к объекту")
        btn_go.clicked.connect(self._go_to_object)
        props_layout.addWidget(btn_go)

        right.addWidget(props_box)
        right.addStretch()
        root.addLayout(right, 1)

        # Статусбар
        self.statusBar().showMessage("LaserForge готов")

    # ==================== ПОДКЛЮЧЕНИЕ ====================

    def _refresh_ports(self):
        self.port_combo.clear()
        ports = GRBLController.list_port_names()
        if not ports:
            self.port_combo.addItem("(нет портов)")
        else:
            self.port_combo.addItems(ports)

    def _toggle_connect(self):
        if self.grbl.connected:
            self.grbl.disconnect()
            self.btn_connect.setText("Подключить")
            self.lbl_status.setText("Не подключено")
            self.lbl_status.setStyleSheet("color: #888;")
        else:
            port = self.port_combo.currentText()
            if not port or port.startswith("("):
                QMessageBox.warning(self, "Порт", "Выберите COM-порт")
                return
            ok = self.grbl.connect(port)
            if ok:
                self.btn_connect.setText("Отключить")
                self.lbl_status.setText(f"Подключено: {port}")
                self.lbl_status.setStyleSheet("color: #2a2;")
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось подключиться")

    def _on_grbl_message(self, msg: str):
        self.statusBar().showMessage(msg, 3000)

    def _poll_status(self):
        if self.grbl.connected:
            self.grbl.request_status()
            self.lbl_pos.setText(
                f"X: {self.grbl.pos_x:.2f}  Y: {self.grbl.pos_y:.2f}  Z: {self.grbl.pos_z:.2f}"
            )

    # ==================== УПРАВЛЕНИЕ ====================

    def _home(self):
        if not self.grbl.connected:
            QMessageBox.warning(self, "Станок", "Сначала подключитесь")
            return
        self.grbl.home()

    def _jog(self, dir_x: int, dir_y: int):
        if not self.grbl.connected:
            return
        step = self.jog_step.value()
        self.grbl.jog(dx=dir_x * step, dy=dir_y * step)

    def _jog_z(self, direction: int):
        if not self.grbl.connected:
            return
        step = min(self.jog_step.value(), 5.0)
        self.grbl.jog(dz=direction * step, feed=500)

    def _go_to_object(self):
        obj = self._current_object()
        if not obj or not self.grbl.connected:
            return
        self.grbl.go_to_xy(obj.x, obj.y)

    # ==================== ОБЪЕКТЫ ====================

    def _refresh_object_list(self):
        self.obj_list.clear()
        for obj in self.pm.list_objects_ordered():
            status = "✓" if obj.enabled else "✗"
            text = f"{status}  {obj.name}  [{obj.object_type}]  ({obj.x:.0f}, {obj.y:.0f})  {obj.power:.0f}%"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, obj.id)
            self.obj_list.addItem(item)
        # Обновляем холст
        self.canvas.refresh(self.pm.project)

    def _current_object(self):
        item = self.obj_list.currentItem()
        if not item:
            return None
        obj_id = item.data(Qt.UserRole)
        return self.pm.project.get_object(obj_id)

    def _on_object_selected(self, row: int):
        obj = self._current_object()
        if not obj:
            return
        # Блокируем сигналы, чтобы не зациклиться
        for w in (self.spin_x, self.spin_y, self.spin_w, self.spin_h,
                  self.spin_power, self.spin_speed, self.spin_passes):
            w.blockSignals(True)

        self.spin_x.setValue(obj.x)
        self.spin_y.setValue(obj.y)
        self.spin_w.setValue(obj.width)
        self.spin_h.setValue(obj.height)
        self.spin_power.setValue(obj.power)
        self.spin_speed.setValue(obj.speed)
        self.spin_passes.setValue(obj.passes)

        for w in (self.spin_x, self.spin_y, self.spin_w, self.spin_h,
                  self.spin_power, self.spin_speed, self.spin_passes):
            w.blockSignals(False)

        # Выделяем на холсте
        self.canvas.select_object(obj.id)

    def _on_canvas_go_to(self, x_mm: float, y_mm: float):
        """Клик по пустому месту холста → ехать в точку"""
        self.statusBar().showMessage(f"Едем в ({x_mm:.1f}, {y_mm:.1f})", 2000)
        if self.grbl.connected:
            self.grbl.go_to_xy(x_mm, y_mm)

    def _on_canvas_select(self, obj_id: str):
        """Клик по объекту на холсте → выделить в списке"""
        for i in range(self.obj_list.count()):
            item = self.obj_list.item(i)
            if item.data(Qt.UserRole) == obj_id:
                self.obj_list.setCurrentRow(i)
                break

    def _on_canvas_moved(self, obj_id: str):
        """Объект передвинули на холсте → обновить поля"""
        obj = self.pm.project.get_object(obj_id)
        if not obj:
            return
        for w in (self.spin_x, self.spin_y):
            w.blockSignals(True)
        self.spin_x.setValue(obj.x)
        self.spin_y.setValue(obj.y)
        for w in (self.spin_x, self.spin_y):
            w.blockSignals(False)
        self._refresh_object_list()
        self.canvas.select_object(obj_id)

    def _add_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите файл",
            "",
            "Изображения и SVG (*.jpg *.jpeg *.png *.bmp *.svg);;Все файлы (*)"
        )
        if path:
            obj = self.pm.add_file(path)
            if obj:
                self._refresh_object_list()
                self.statusBar().showMessage(f"Добавлен: {obj.name}", 3000)

    def _remove_object(self):
        obj = self._current_object()
        if obj:
            self.pm.remove(obj.id)
            self._refresh_object_list()

    def _move_up(self):
        obj = self._current_object()
        if obj:
            self.pm.move_up(obj.id)
            self._refresh_object_list()

    def _move_down(self):
        obj = self._current_object()
        if obj:
            self.pm.move_down(obj.id)
            self._refresh_object_list()

    def _apply_position(self):
        obj = self._current_object()
        if obj:
            self.pm.set_position(obj.id, self.spin_x.value(), self.spin_y.value())
            self._refresh_object_list()
            self.canvas.select_object(obj.id)

    def _apply_size(self):
        obj = self._current_object()
        if obj:
            self.pm.set_size(obj.id, self.spin_w.value(), self.spin_h.value())
            self._refresh_object_list()
            self.canvas.select_object(obj.id)

    def _apply_power(self):
        obj = self._current_object()
        if obj:
            self.pm.set_power(obj.id, self.spin_power.value())
            self._refresh_object_list()

    def _apply_speed(self):
        obj = self._current_object()
        if obj:
            self.pm.set_speed(obj.id, self.spin_speed.value())

    def _apply_passes(self):
        obj = self._current_object()
        if obj:
            self.pm.set_passes(obj.id, self.spin_passes.value())

    def _fill_profiles(self):
        self.profile_combo.clear()
        self.profile_combo.addItem("— не выбран —", None)
        for p in self.pm.profiles.get_all():
            self.profile_combo.addItem(p.name, p.id)

    def _apply_profile(self):
        obj = self._current_object()
        profile_id = self.profile_combo.currentData()
        if obj and profile_id:
            self.pm.apply_profile(obj.id, profile_id)
            self._on_object_selected(self.obj_list.currentRow())
            self._refresh_object_list()

    # ==================== G-CODE И ЗАДАНИЕ ====================

    def _generate_gcode(self):
        if not self.pm.project.objects:
            QMessageBox.information(self, "G-code", "Нет объектов на столе")
            return
        self._last_gcode = self.gcode_gen.generate(self.pm.project)
        n = len(self.gcode_gen.lines)
        self.lbl_progress.setText(f"G-code: {n} строк")
        self.statusBar().showMessage(f"G-code сгенерирован ({n} строк)", 4000)
        QMessageBox.information(self, "G-code", f"Готово!\nСтрок: {n}\n\nМожно сохранить или запустить.")

    def _save_gcode(self):
        if not self._last_gcode:
            self._generate_gcode()
        if not self._last_gcode:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить G-code", "job.nc",
            "G-code (*.nc *.gcode);;Все файлы (*)"
        )
        if path:
            Path(path).write_text(self._last_gcode, encoding="utf-8")
            self.statusBar().showMessage(f"Сохранено: {path}", 4000)

    def _start_job(self):
        if not self.grbl.connected:
            QMessageBox.warning(self, "Станок", "Сначала подключитесь к станку")
            return
        if not self._last_gcode:
            self._generate_gcode()
        if not self._last_gcode:
            return

        reply = QMessageBox.question(
            self, "Старт",
            "Запустить задание на станке?\nУбедитесь, что фокус и материал на месте.",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        self.job.load_gcode(self._last_gcode)
        self.job.start()
        self.lbl_progress.setText("Выполняется...")
        self.btn_start.setEnabled(False)

    def _pause_job(self):
        if self.job.running:
            if self.job.paused:
                self.job.resume()
                self.btn_pause.setText("⏸ Пауза")
                self.lbl_progress.setText("Выполняется...")
            else:
                self.job.pause()
                self.btn_pause.setText("▶ Далее")
                self.lbl_progress.setText("Пауза")

    def _stop_job(self):
        if self.job.running:
            self.job.stop()
            self.lbl_progress.setText("Остановлено")
            self.btn_start.setEnabled(True)
            self.btn_pause.setText("⏸ Пауза")

    def _on_job_progress(self, current: int, total: int, line: str):
        pct = 100.0 * current / total if total else 0
        self.lbl_progress.setText(f"{current}/{total} ({pct:.0f}%)")

    def _on_job_finished(self, success: bool):
        self.btn_start.setEnabled(True)
        self.btn_pause.setText("⏸ Пауза")
        if success:
            self.lbl_progress.setText("Готово ✓")
            self.statusBar().showMessage("Задание выполнено", 5000)
        else:
            self.lbl_progress.setText("Остановлено")
            self.statusBar().showMessage("Задание прервано", 5000)

    def _on_job_error(self, msg: str):
        QMessageBox.critical(self, "Ошибка задания", msg)
        self.btn_start.setEnabled(True)


def run():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    run()
