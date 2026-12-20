"""
LaserForge - Отправка G-code на станок
"""

import time
import threading
from typing import Optional, Callable, List
from pathlib import Path

from .grbl_controller import GRBLController, MachineState


class JobSender:
    """
    Отправляет G-code на GRBL построчно.
    Поддерживает паузу, остановку, прогресс.
    """

    def __init__(self, controller: GRBLController):
        self.ctrl = controller
        self.lines: List[str] = []
        self.current_line: int = 0
        self.running: bool = False
        self.paused: bool = False
        self._thread: Optional[threading.Thread] = None

        self.on_progress: Optional[Callable[[int, int, str], None]] = None
        self.on_finished: Optional[Callable[[bool], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None

    def load_gcode(self, gcode: str):
        """Загрузить G-code из строки"""
        raw = gcode.splitlines()
        # Убираем пустые и чистые комментарии для подсчёта, но отправляем всё нужное
        self.lines = []
        for line in raw:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith(";"):
                continue  # пропускаем комментарии
            self.lines.append(stripped)
        self.current_line = 0

    def load_file(self, filepath: str):
        """Загрузить G-code из файла"""
        text = Path(filepath).read_text(encoding="utf-8")
        self.load_gcode(text)

    def start(self):
        """Начать отправку"""
        if not self.ctrl.connected:
            if self.on_error:
                self.on_error("Станок не подключен")
            return
        if self.running:
            return
        if not self.lines:
            if self.on_error:
                self.on_error("Нет G-code для отправки")
            return

        self.running = True
        self.paused = False
        self.current_line = 0
        self._thread = threading.Thread(target=self._send_loop, daemon=True)
        self._thread.start()

    def pause(self):
        """Пауза"""
        if self.running and not self.paused:
            self.paused = True
            self.ctrl.feed_hold()

    def resume(self):
        """Продолжить"""
        if self.running and self.paused:
            self.paused = False
            self.ctrl.resume()

    def stop(self):
        """Остановить задание"""
        self.running = False
        self.paused = False
        self.ctrl.feed_hold()
        time.sleep(0.2)
        self.ctrl.soft_reset()
        # Выключить лазер на всякий случай
        try:
            self.ctrl.laser_off()
        except Exception:
            pass
        if self.on_finished:
            self.on_finished(False)

    def _send_loop(self):
        """Фоновая отправка построчно"""
        total = len(self.lines)
        try:
            while self.current_line < total and self.running:
                # Ждём если на паузе
                while self.paused and self.running:
                    time.sleep(0.1)

                if not self.running:
                    break

                line = self.lines[self.current_line]

                # Отправляем
                ok = self.ctrl._send(line)
                if not ok:
                    if self.on_error:
                        self.on_error(f"Ошибка отправки строки {self.current_line + 1}")
                    break

                if self.on_progress:
                    self.on_progress(self.current_line + 1, total, line)

                self.current_line += 1

                # Небольшая пауза, чтобы не забить буфер GRBL
                # (простой режим без ожидания ok — для надёжности можно улучшить)
                time.sleep(0.02)

            success = self.current_line >= total and self.running
            self.running = False
            if self.on_finished:
                self.on_finished(success)

        except Exception as e:
            self.running = False
            if self.on_error:
                self.on_error(str(e))
            if self.on_finished:
                self.on_finished(False)

    @property
    def progress_percent(self) -> float:
        if not self.lines:
            return 0.0
        return 100.0 * self.current_line / len(self.lines)
