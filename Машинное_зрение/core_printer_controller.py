#!/usr/bin/env python3
"""
core_printer_controller.py - УПРАВЛЕНИЕ USB ПРИНТЕРОМ И CURA
"""

import subprocess
import serial
import serial.tools.list_ports
import time


class PrinterController:
    """Управление 3D принтером через USB и Cura"""

    def __init__(self):
        self.serial_port = None
        self.baud_rate = 115200
        self._detect_printer_port()

    def _detect_printer_port(self) -> str:
        """Автоматически найти порт принтера"""
        ports = serial.tools.list_ports.comports()
        
        for port in ports:
            # Типичные VID:PID для 3D принтеров
            if port.vid and port.pid:
                self.serial_port = port.device
                print(f"✅ Найден принтер на {self.serial_port}")
                return self.serial_port
        
        print("⚠️ Принтер не найден. Попытаюсь подключиться к COM3...")
        self.serial_port = "COM3"
        return self.serial_port

    def _send_gcode_command(self, command: str) -> bool:
        """Отправить G-код команду на принтер"""
        try:
            if not self.serial_port:
                print("⚠️ COM порт не найден")
                return False

            ser = serial.Serial(self.serial_port, self.baud_rate, timeout=2)
            time.sleep(2)

            ser.write((command + "\n").encode())
            time.sleep(0.5)

            response = ser.readline().decode('utf-8', errors='ignore')
            ser.close()

            print(f"✅ Отправлена команда: {command}")
            print(f"   Ответ: {response.strip()}")

            return True

        except Exception as e:
            print(f"❌ Ошибка отправки команды: {e}")
            return False

    def stop_print(self) -> bool:
        """Остановить печать"""
        print("🛑 Попытка остановки печати...")

        # СПОСОБ 1: Закрыть Cura процесс
        try:
            subprocess.Popen("taskkill /IM Cura.exe /F", shell=True)
            print("✅ Процесс Cura завершен")
        except Exception as e:
            print(f"⚠️ Не удалось закрыть Cura: {e}")

        # СПОСОБ 2: Отправить M112 (Emergency Stop)
        self._send_gcode_command("M112")
        time.sleep(0.5)

        # СПОСОБ 3: Выключить экструдер и стол
        self._send_gcode_command("M104 S0")  # Выключить экструдер
        time.sleep(0.2)
        self._send_gcode_command("M140 S0")  # Выключить стол
        time.sleep(0.2)
        self._send_gcode_command("M84")      # Отключить моторы

        print("✅ Все команды остановки отправлены")
        return True

    def pause_print(self) -> bool:
        """Пауза печати"""
        return self._send_gcode_command("M25")

    def resume_print(self) -> bool:
        """Продолжить печать"""
        return self._send_gcode_command("M24")

    def set_nozzle_temp(self, temp: int) -> bool:
        """Установить температуру экструдера"""
        return self._send_gcode_command(f"M104 S{temp}")

    def set_bed_temp(self, temp: int) -> bool:
        """Установить температуру стола"""
        return self._send_gcode_command(f"M140 S{temp}")
