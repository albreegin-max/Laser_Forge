"""
LaserForge - Управление станком GRBL
Подключение, Homing, Jog, перемещение в точку
"""

import serial
import serial.tools.list_ports
import time
import threading
from typing import Optional, Callable, List, Tuple
from enum import Enum


class MachineState(str, Enum):
    DISCONNECTED = "disconnected"
    IDLE = "Idle"
    RUN = "Run"
    HOLD = "Hold"
    JOG = "Jog"
    ALARM = "Alarm"
    HOME = "Home"
    CHECK = "Check"
    DOOR = "Door"
    UNKNOWN = "unknown"


class GRBLController:
    """
    Контроллер для работы с GRBL-станком.
    Поддерживает: подключение, Homing, Jog, перемещение в точку.
    """

    def __init__(self):
        self.serial: Optional[serial.Serial] = None
        self.port: Optional[str] = None
        self.baudrate: int = 115200
        self.state: MachineState = MachineState.DISCONNECTED
        self.connected: bool = False

        # Текущая позиция (мм)
        self.pos_x: float = 0.0
        self.pos_y: float = 0.0
        self.pos_z: float = 0.0

        # Размер рабочего поля (мм) — можно менять
        self.bed_width: float = 300.0
        self.bed_height: float = 200.0

        # Callbacks
        self.on_status: Optional[Callable] = None
        self.on_message: Optional[Callable] = None

        self._reader_thread: Optional[threading.Thread] = None
        self._running: bool = False
        self._lock = threading.Lock()

    # ==================== ПОДКЛЮЧЕНИЕ ====================

    @staticmethod
    def list_ports() -> List[str]:
        """Список доступных COM-портов"""
        ports = serial.tools.list_ports.comports()
        result = []
        for p in ports:
            desc = f"{p.device}"
            if p.description:
                desc += f" — {p.description}"
            result.append(desc)
        return result

    @staticmethod
    def list_port_names() -> List[str]:
        """Только имена портов (COM3, /dev/ttyUSB0 и т.д.)"""
        return [p.device for p in serial.tools.list_ports.comports()]

    def connect(self, port: str, baudrate: int = 115200, timeout: float = 2.0) -> bool:
        """Подключиться к станку"""
        if self.connected:
            self.disconnect()

        try:
            self.serial = serial.Serial(
                port=port,
                baudrate=baudrate,
                timeout=timeout,
                write_timeout=timeout,
            )
            self.port = port
            self.baudrate = baudrate
            time.sleep(2.0)  # GRBL инициализируется ~1-2 сек

            # Очистка буфера
            self.serial.reset_input_buffer()
            self.serial.reset_output_buffer()

            # Мягкий сброс
            self._send_realtime(b"\x18")  # Ctrl-X
            time.sleep(1.0)
            self.serial.reset_input_buffer()

            self.connected = True
            self.state = MachineState.IDLE
            self._running = True

            # Поток чтения ответов
            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._reader_thread.start()

            # Запрос статуса
            self.request_status()
            self._log(f"Подключено к {port} @ {baudrate}")
            return True

        except Exception as e:
            self._log(f"Ошибка подключения: {e}")
            self.connected = False
            self.state = MachineState.DISCONNECTED
            return False

    def disconnect(self):
        """Отключиться"""
        self._running = False
        if self.serial and self.serial.is_open:
            try:
                self.serial.close()
            except Exception:
                pass
        self.serial = None
        self.connected = False
        self.state = MachineState.DISCONNECTED
        self._log("Отключено")

    # ==================== ОТПРАВКА КОМАНД ====================

    def _send(self, cmd: str, wait_ok: bool = False) -> bool:
        """Отправить текстовую команду"""
        if not self.connected or not self.serial:
            self._log("Не подключено")
            return False
        try:
            with self._lock:
                line = cmd.strip() + "\n"
                self.serial.write(line.encode("utf-8"))
                self.serial.flush()
            self._log(f">> {cmd}")
            return True
        except Exception as e:
            self._log(f"Ошибка отправки: {e}")
            return False

    def _send_realtime(self, data: bytes):
        """Отправить realtime-команду (без \n)"""
        if not self.connected or not self.serial:
            return
        try:
            with self._lock:
                self.serial.write(data)
                self.serial.flush()
        except Exception as e:
            self._log(f"Ошибка realtime: {e}")

    def _log(self, msg: str):
        if self.on_message:
            self.on_message(msg)
        else:
            print(f"[GRBL] {msg}")

    # ==================== ЧТЕНИЕ ОТВЕТОВ ====================

    def _reader_loop(self):
        """Фоновый поток чтения ответов от GRBL"""
        buffer = ""
        while self._running and self.serial and self.serial.is_open:
            try:
                if self.serial.in_waiting:
                    data = self.serial.read(self.serial.in_waiting).decode("utf-8", errors="ignore")
                    buffer += data
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        if line:
                            self._handle_line(line)
                else:
                    time.sleep(0.02)
            except Exception as e:
                if self._running:
                    self._log(f"Ошибка чтения: {e}")
                break

    def _handle_line(self, line: str):
        """Обработка одной строки ответа"""
        if line.startswith("<") and line.endswith(">"):
            # Статус: <Idle|MPos:0.000,0.000,0.000|FS:0,0>
            self._parse_status(line)
        elif line == "ok":
            pass
        elif line.startswith("error:"):
            self._log(f"Ошибка GRBL: {line}")
        elif line.startswith("ALARM:"):
            self.state = MachineState.ALARM
            self._log(f"ALARM: {line}")
        else:
            self._log(f"<< {line}")

        if self.on_status:
            self.on_status(self.state, self.pos_x, self.pos_y, self.pos_z)

    def _parse_status(self, line: str):
        """Разбор строки статуса"""
        try:
            content = line[1:-1]  # убрать < >
            parts = content.split("|")
            if parts:
                state_str = parts[0]
                try:
                    self.state = MachineState(state_str)
                except ValueError:
                    self.state = MachineState.UNKNOWN

            for part in parts[1:]:
                if part.startswith("MPos:") or part.startswith("WPos:"):
                    coords = part.split(":")[1].split(",")
                    if len(coords) >= 3:
                        self.pos_x = float(coords[0])
                        self.pos_y = float(coords[1])
                        self.pos_z = float(coords[2])
        except Exception as e:
            self._log(f"Ошибка разбора статуса: {e}")

    def request_status(self):
        """Запросить текущий статус (?)"""
        self._send_realtime(b"?")

    # ==================== ОСНОВНЫЕ КОМАНДЫ ====================

    def home(self) -> bool:
        """Отправить в дом ($H)"""
        if not self.connected:
            return False
        self._log("Homing...")
        return self._send("$H")

    def unlock(self) -> bool:
        """Снять блокировку ($X)"""
        return self._send("$X")

    def soft_reset(self):
        """Мягкий сброс"""
        self._send_realtime(b"\x18")
        time.sleep(1.0)

    def feed_hold(self):
        """Пауза (! )"""
        self._send_realtime(b"!")

    def resume(self):
        """Продолжить (~)"""
        self._send_realtime(b"~")

    # ==================== ДЖОГ ====================

    def jog(self, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0,
            feed: float = 2000.0) -> bool:
        """
        Относительное перемещение (джог).
        dx, dy, dz — смещение в мм
        feed — скорость мм/мин
        """
        if not self.connected:
            return False

        parts = []
        if dx != 0:
            parts.append(f"X{dx:.3f}")
        if dy != 0:
            parts.append(f"Y{dy:.3f}")
        if dz != 0:
            parts.append(f"Z{dz:.3f}")

        if not parts:
            return False

        # $J=G91 G21 X10 Y0 F2000
        cmd = f"$J=G91 G21 {' '.join(parts)} F{feed:.0f}"
        return self._send(cmd)

    def jog_x_plus(self, step: float = 10.0, feed: float = 2000.0):
        return self.jog(dx=step, feed=feed)

    def jog_x_minus(self, step: float = 10.0, feed: float = 2000.0):
        return self.jog(dx=-step, feed=feed)

    def jog_y_plus(self, step: float = 10.0, feed: float = 2000.0):
        return self.jog(dy=step, feed=feed)

    def jog_y_minus(self, step: float = 10.0, feed: float = 2000.0):
        return self.jog(dy=-step, feed=feed)

    def jog_z_plus(self, step: float = 1.0, feed: float = 500.0):
        return self.jog(dz=step, feed=feed)

    def jog_z_minus(self, step: float = 1.0, feed: float = 500.0):
        return self.jog(dz=-step, feed=feed)

    def cancel_jog(self):
        """Отменить текущий джог (0x85)"""
        self._send_realtime(b"\x85")

    # ==================== ПЕРЕМЕЩЕНИЕ В ТОЧКУ ====================

    def go_to(self, x: Optional[float] = None, y: Optional[float] = None,
              z: Optional[float] = None, feed: float = 3000.0) -> bool:
        """
        Абсолютное перемещение в точку (клик по полю).
        Координаты в мм, рабочая система координат.
        """
        if not self.connected:
            return False

        parts = []
        if x is not None:
            parts.append(f"X{x:.3f}")
        if y is not None:
            parts.append(f"Y{y:.3f}")
        if z is not None:
            parts.append(f"Z{z:.3f}")

        if not parts:
            return False

        # G90 — абсолютные координаты, G21 — мм
        cmd = f"G90 G21 G0 {' '.join(parts)} F{feed:.0f}"
        return self._send(cmd)

    def go_to_xy(self, x: float, y: float, feed: float = 3000.0) -> bool:
        """Переместиться в точку на плоскости (клик по полю)"""
        return self.go_to(x=x, y=y, feed=feed)

    def set_work_zero(self, x: bool = True, y: bool = True, z: bool = False) -> bool:
        """Установить текущую позицию как ноль рабочей системы (G92)"""
        parts = []
        if x:
            parts.append("X0")
        if y:
            parts.append("Y0")
        if z:
            parts.append("Z0")
        if not parts:
            return False
        return self._send(f"G92 {' '.join(parts)}")

    # ==================== ЛАЗЕР ====================

    def laser_on(self, power: float = 1.0):
        """Включить лазер на низкой мощности (для фокусировки)"""
        # S — мощность 0-1000 (обычно), M3/M4 — включить
        s_val = int(max(0, min(1000, power * 10)))  # 1% = S10
        self._send(f"M3 S{s_val}")

    def laser_off(self):
        """Выключить лазер"""
        self._send("M5")

    def set_laser_power(self, power_percent: float):
        """Установить мощность (0-100%) без включения"""
        s_val = int(max(0, min(1000, power_percent * 10)))
        self._send(f"S{s_val}")


# ==================== ТЕСТ ====================
if __name__ == "__main__":
    print("=== LaserForge GRBL Controller ===")
    print("\nДоступные порты:")
    ports = GRBLController.list_ports()
    if not ports:
        print("  (порты не найдены — это нормально, если станок не подключен)")
    else:
        for p in ports:
            print(f"  • {p}")

    print("\nМодуль управления станком готов.")
    print("Функции:")
    print("  • connect / disconnect")
    print("  • home()")
    print("  • jog_x_plus / jog_x_minus / jog_y_plus / jog_y_minus")
    print("  • go_to_xy(x, y)  ← клик по полю")
    print("  • laser_on / laser_off")
