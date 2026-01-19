#!/usr/bin/env python3
"""
ui_gui.py - ГЛАВНЫЙ GUI ИНТЕРФЕЙС (300 строк)
"""

import os
import cv2
import json
import logging
import threading
import queue
import numpy as np
from datetime import datetime
from collections import deque
import sys

# Добавить текущую директорию в PATH
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
    from PIL import Image, ImageTk
except ImportError:
    print("❌ Установите: pip install pillow")
    exit(1)

try:
    from nozzle_monitor_layer_based import LayerNozzleMonitor, NozzleCondition
except ImportError:
    print("❌ nozzle_monitor_layer_based.py не найден")
    exit(1)

# Локальные импорты
from core_detector import NozzleDetector
from core_printer_controller import PrinterController
from ui_camera_selector import CameraSelector


class NozzleMonitorGUI_v4:
    """GUI приложение для монитора сопла v4.2"""

    def __init__(self, root):
        self.root = root
        self.root.title("🎬 Nozzle Monitor v4.2 - Умный анализ сопла")
        self.root.geometry("1920x1080")
        self.root.configure(bg='#1e1e1e')

        self.config = self._load_config('monitor_config.json')
        self._setup_logging()

        try:
            self.monitor = LayerNozzleMonitor(
                reference_image_path=self.config['reference_image'],
                telegram_token=self.config.get('telegram_token'),
                telegram_chat_id=self.config.get('telegram_chat_id'),
                config=self.config.get('monitor_config', {})
            )
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось инициализировать монитор:\n{e}")
            return

        # Инициализировать компоненты
        self.detector = NozzleDetector()
        self.printer_controller = PrinterController()
        self.camera_selector = CameraSelector(self.root, self)

        # СОСТОЯНИЕ
        self.layer_number = 0
        self.camera_index = self.config.get('camera_index', 2)
        self.video_running = False
        self.cap = None

        # ЛОГИКА v4.2: Диапазон 90% до бесконечности
        self.reference_nozzle_size = None
        self.current_nozzle_size = None
        self.current_percentage = 0
        self.size_history = deque(maxlen=10)
        self.capture_threshold = 90.0  # 90%

        # СНИМАНИЕ 5 ФОТО
        self.series_count = 0
        self.max_series_count = 5
        self.series_in_progress = False
        self.layer_metrics = []
        self.auto_mode_enabled = False

        # АСИНХРОННАЯ ОБРАБОТКА
        self.snapshot_queue = queue.Queue()
        self.worker_running = True

        # UI ПЕРЕМЕННЫЕ
        self.ref_size_var = None
        self.cur_size_var = None
        self.percentage_var = None
        self.in_range_var = None
        self.layer_var = None
        self.series_var = None
        self.status_var = None
        self.video_btn = None
        self.auto_btn = None
        self.stop_btn = None
        self.metric_var = None
        self.recommendation_var = None
        self.status_label = None
        self.video_label = None
        self.last_snapshot_label = None
        self.log_frame = None

        self._create_ui()

        self.worker_thread = threading.Thread(target=self._snapshot_worker, daemon=True)
        self.worker_thread.start()

        self._load_reference_nozzle_size()

        self.logger.info("✅ GUI v4.2 инициализирована")
        self.log_message(f"🎥 Камера: {self.camera_index}")

    def _load_config(self, config_file: str) -> dict:
        """Загрузить конфиг"""
        default_config = {
            'reference_image': 'reference_nozzle.jpg',
            'camera_index': 2,
            'snapshots_dir': 'snapshots',
            'telegram_token': None,
            'telegram_chat_id': None,
            'monitor_config': {
                'send_telegram': False,
                'minor_buildup_area': 300,
                'moderate_buildup_area': 800,
                'severe_buildup_area': 1500,
            }
        }

        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                return json.load(f)

        return default_config

    def _setup_logging(self):
        """Инициализация логирования"""
        os.makedirs('logs', exist_ok=True)
        self.logger = logging.getLogger('MonitorGUI_v4')
        self.logger.setLevel(logging.INFO)

        if not self.logger.handlers:
            handler = logging.FileHandler('logs/monitor_gui_v4.log')
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def _load_reference_nozzle_size(self):
        """Загрузить размер эталонного сопла"""
        try:
            ref_path = self.config.get('reference_image')

            if not os.path.exists(ref_path):
                self.log_message(f"⚠️ Эталон не найден: {ref_path}")
                self.reference_nozzle_size = None
                return

            ref_image = cv2.imread(ref_path)
            if ref_image is None:
                self.log_message(f"⚠️ Не удалось загрузить: {ref_path}")
                self.reference_nozzle_size = None
                return

            self.reference_nozzle_size = self.detector.detect_nozzle_size(ref_image)

            if self.reference_nozzle_size > 0:
                self.log_message(f"📏 Эталон: {self.reference_nozzle_size:.0f} px")
                self.ref_size_var.set(f"{self.reference_nozzle_size:.0f}")
            else:
                self.log_message(f"⚠️ Сопло не найдено в эталоне")

        except Exception as e:
            self.log_message(f"❌ Ошибка загрузки эталона: {e}")

    def update_video(self):
        """Основной цикл видео (30 FPS)"""
        if not self.video_running or not self.cap:
            return

        ret, frame = self.cap.read()
        if not ret:
            self.log_message("❌ Ошибка чтения видео")
            return

        # ДЕТЕКТИРОВАТЬ РАЗМЕР
        self.current_nozzle_size = self.detector.detect_nozzle_size(frame)

        if self.current_nozzle_size > 0:
            self.size_history.append(self.current_nozzle_size)
            self.current_percentage = self.detector.calculate_size_percentage(
                self.current_nozzle_size, self.reference_nozzle_size
            )
            self.cur_size_var.set(f"{self.current_nozzle_size:.0f}")
            self.percentage_var.set(f"{self.current_percentage:.1f}%")
        else:
            self.cur_size_var.set("—")
            self.percentage_var.set("—")
            self.current_percentage = 0

        # ЛОГИКА v4.2: 90% до ∞
        in_range = self.detector.is_in_capture_range(self.current_percentage, self.capture_threshold)
        self.in_range_var.set("✅ ДА" if in_range else "❌ НЕТ")

        # ЛОГИКА ЗАХВАТА
        if in_range and not self.series_in_progress:
            self.log_message(f"🟢 ПРИБЛИЖЕНИЕ! {self.current_percentage:.1f}% (≥90%)")
            self._start_new_series()

        elif self.series_in_progress:
            if in_range:
                if self.series_count < self.max_series_count:
                    self._capture_snapshot_from_frame(frame)
            else:
                if self.series_count > 0:
                    self.log_message(f"⏹️ ВЫХОД ИЗ ДИАПАЗОНА ({self.current_percentage:.1f}% < 90%)")
                    self.log_message(f"✅ Серия завершена ({self.series_count}/5)")
                    self.log_message(f"➡️ ПЕРЕХОД НА СЛОЙ {self.layer_number + 1}")
                    self._finalize_series()

        # ПОКАЗАТЬ ВИДЕОПОТОК
        frame_resized = cv2.resize(frame, (640, 480))
        frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(frame_rgb)
        photo = ImageTk.PhotoImage(image)

        self.video_label.config(image=photo)
        self.video_label.image = photo

        self.root.after(30, self.update_video)

    def _start_new_series(self):
        """Начать новую серию"""
        self.series_in_progress = True
        self.series_count = 0
        self.layer_metrics = []
        self.layer_number += 1
        self.layer_var.set(str(self.layer_number))
        self.log_message(f"📸 СЕРИЯ {self.layer_number} НАЧАТА (5 снимков)")

    def _capture_snapshot_from_frame(self, frame):
        """Снять снимок"""
        self.series_count += 1
        self.snapshot_queue.put((frame.copy(), self.layer_number, self.series_count))
        self.log_message(f"📸 Снимок {self.series_count}/5")
        self.series_var.set(f"{self.series_count}/{self.max_series_count}")

        if self.series_count >= self.max_series_count:
            self.log_message(f"✅ Все 5 снимков сделаны!")

    def _finalize_series(self):
        """Завершить серию"""
        self.series_in_progress = False

        if self.layer_metrics:
            avg_metric = np.mean([m['metric'] for m in self.layer_metrics])
            self.log_message(f"📊 Слой {self.layer_number}: {avg_metric:.1f}%")

        self.series_count = 0
        self.series_var.set("0/5")
        self.current_nozzle_size = None
        self.size_history.clear()

    def _snapshot_worker(self):
        """Рабочий поток для обработки снимков"""
        while self.worker_running:
            try:
                frame, layer, snap_num = self.snapshot_queue.get(timeout=1)

                os.makedirs(self.config['snapshots_dir'], exist_ok=True)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f"{self.config['snapshots_dir']}/layer{layer}_snap{snap_num}_{timestamp}.jpg"

                cv2.imwrite(filename, frame)
                self.log_message(f"✅ Сохранен: {filename}")

                self.root.after(0, lambda f=frame: self._display_snapshot_safe(f))

                self.log_message(f"🔍 Анализирую снимок {snap_num}...")
                result = self.monitor.analyze_layer_image(filename, layer)

                if result['success']:
                    condition = result['condition']
                    metric = result['difference_metric']

                    self.layer_metrics.append({
                        'snapshot': snap_num,
                        'layer': layer,
                        'condition': condition.name,
                        'metric': metric,
                        'recommendation': result['recommendation']
                    })

                    emoji_map = {
                        NozzleCondition.CLEAN: "✅",
                        NozzleCondition.MINOR_BUILDUP: "⚠️",
                        NozzleCondition.MODERATE_BUILDUP: "🔴",
                        NozzleCondition.SEVERE_BUILDUP: "🚨",
                        NozzleCondition.ERROR: "❌",
                    }

                    emoji = emoji_map.get(condition, "❓")
                    self.status_var.set(f"{emoji} {condition.name}")
                    self.metric_var.set(f"{metric:.1f}%")
                    self.recommendation_var.set(result['recommendation'])

                    color_map = {
                        NozzleCondition.CLEAN: "green",
                        NozzleCondition.MINOR_BUILDUP: "orange",
                        NozzleCondition.MODERATE_BUILDUP: "red",
                        NozzleCondition.SEVERE_BUILDUP: "darkred",
                        NozzleCondition.ERROR: "gray",
                    }

                    def update_ui():
                        if self.status_label:
                            self.status_label.config(foreground=color_map.get(condition, "black"))

                    self.root.after(0, update_ui)
                    self.log_message(f"✅ {condition.name} | {metric:.1f}%")

                else:
                    self.log_message(f"❌ Ошибка: {result.get('error')}")

            except queue.Empty:
                continue
            except Exception as e:
                self.logger.error(f"Ошибка рабочего потока: {e}")

    def _display_snapshot_safe(self, frame):
        """Показать снимок"""
        try:
            frame_resized = cv2.resize(frame, (420, 315))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)

            self.last_snapshot_label.config(image=photo)
            self.last_snapshot_label.image = photo

        except Exception as e:
            self.log_message(f"❌ Ошибка: {e}")

    def _create_ui(self):
        """Создать интерфейс"""
        # ЗАГОЛОВОК
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill=tk.X, padx=20, pady=15)

        ttk.Label(
            header_frame,
            text="🎬 Nozzle Monitor v4.2",
            font=("Arial", 24, "bold")
        ).pack(side=tk.LEFT)

        ttk.Label(
            header_frame,
            text="90% до ∞ → 5 снимков → Новый слой"
        ).pack(side=tk.LEFT, padx=20)

        # ОСНОВНОЙ ФРЕЙМ
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # ЛЕВАЯ ЧАСТЬ - ВИДЕО
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 15))

        video_frame = ttk.LabelFrame(left_frame, text="📹 Видеопоток", padding=10)
        video_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        self.video_label = ttk.Label(video_frame, background="black")
        self.video_label.pack(fill=tk.BOTH, expand=True)

        # КНОПКИ
        control_frame = ttk.LabelFrame(left_frame, text="⚙️ Управление", padding=12)
        control_frame.pack(fill=tk.X)

        ttk.Button(
            control_frame,
            text="🎥 Выбрать камеру",
            command=self.camera_selector.open,
            width=22
        ).pack(fill=tk.X, pady=4)

        self.video_btn = ttk.Button(
            control_frame,
            text="▶️ Видео",
            command=self.toggle_video,
            width=22
        )
        self.video_btn.pack(fill=tk.X, pady=4)

        self.auto_btn = ttk.Button(
            control_frame,
            text="🤖 Автоанализ OFF",
            command=self.toggle_auto_mode,
            width=22
        )
        self.auto_btn.pack(fill=tk.X, pady=4)

        self.stop_btn = ttk.Button(
            control_frame,
            text="🛑 STOP ПЕЧАТЬ",
            command=self.stop_print,
            width=22
        )
        self.stop_btn.pack(fill=tk.X, pady=4)

        ttk.Button(
            control_frame,
            text="📊 Статистика",
            command=self.show_statistics,
            width=22
        ).pack(fill=tk.X, pady=4)

        # ПРАВАЯ ЧАСТЬ - ИНФОРМАЦИЯ
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(15, 0))

        info_frame = ttk.LabelFrame(right_frame, text="ℹ️ Данные", padding=10)
        info_frame.pack(fill=tk.X, pady=(0, 15))

        self.ref_size_var = tk.StringVar(value="—")
        self.cur_size_var = tk.StringVar(value="—")
        self.percentage_var = tk.StringVar(value="—")
        self.in_range_var = tk.StringVar(value="—")
        self.layer_var = tk.StringVar(value="0")
        self.series_var = tk.StringVar(value="0/5")
        self.status_var = tk.StringVar(value="—")
        self.metric_var = tk.StringVar(value="—")
        self.recommendation_var = tk.StringVar(value="—")

        info_items = [
            ("Эталон (px):", self.ref_size_var),
            ("Текущий (px):", self.cur_size_var),
            ("Процент:", self.percentage_var),
            ("В диапазоне (≥90%):", self.in_range_var),
            ("Слой:", self.layer_var),
            ("Серия:", self.series_var),
            ("Статус:", self.status_var),
            ("Метрика (%):", self.metric_var),
        ]

        for label_text, var in info_items:
            row_frame = ttk.Frame(info_frame)
            row_frame.pack(fill=tk.X, pady=2)

            ttk.Label(row_frame, text=label_text, font=("Arial", 10, "bold"), width=20).pack(side=tk.LEFT)

            value_label = ttk.Label(row_frame, textvariable=var, font=("Arial", 10))
            value_label.pack(side=tk.LEFT, padx=5)

            if label_text == "Статус:":
                self.status_label = value_label

        ttk.Label(info_frame, text="Рекомендация:", font=("Arial", 10, "bold")).pack(anchor=tk.W, pady=(5, 2))

        ttk.Label(
            info_frame,
            textvariable=self.recommendation_var,
            font=("Arial", 9),
            wraplength=350,
            justify=tk.LEFT
        ).pack(anchor=tk.W)

        # СНИМОК
        snapshot_frame = ttk.LabelFrame(right_frame, text="📸 Последний снимок", padding=10)
        snapshot_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        self.last_snapshot_label = ttk.Label(snapshot_frame, background="black")
        self.last_snapshot_label.pack(fill=tk.BOTH, expand=True)

        # ЛОГ
        log_frame = ttk.LabelFrame(self.root, text="📋 Лог", padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))

        log_canvas = tk.Canvas(log_frame, bg='#1e1e1e', height=100)
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=log_canvas.yview)

        self.log_frame = ttk.Frame(log_canvas)
        self.log_frame.bind(
            "<Configure>",
            lambda e: log_canvas.configure(scrollregion=log_canvas.bbox("all"))
        )

        log_canvas.create_window((0, 0), window=self.log_frame, anchor="nw")
        log_canvas.configure(yscrollcommand=scrollbar.set)

        log_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def log_message(self, message: str):
        """Добавить в лог"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_text = f"[{timestamp}] {message}"

        label = ttk.Label(
            self.log_frame,
            text=log_text,
            font=("Courier", 9),
            wraplength=1800,
            justify=tk.LEFT
        )
        label.pack(anchor=tk.W, pady=1)

        if len(self.log_frame.winfo_children()) > 50:
            self.log_frame.winfo_children()[0].destroy()

        self.logger.info(message)

    def toggle_video(self):
        """Включить/выключить видео"""
        if self.video_running:
            self.video_running = False
            self.video_btn.config(text="▶️ Видео")

            if self.cap:
                self.cap.release()
                self.cap = None

            self.log_message("⏹️ Видео остановлено")

        else:
            self.video_running = True
            self.video_btn.config(text="⏸️ Видео")

            self.cap = cv2.VideoCapture(self.camera_index)

            if not self.cap.isOpened():
                messagebox.showerror("Ошибка", f"Камера {self.camera_index} не открывается")
                self.video_running = False
                self.video_btn.config(text="▶️ Видео")
                return

            self.log_message(f"▶️ Видео включено (камера {self.camera_index})")
            self.update_video()

    def toggle_auto_mode(self):
        """Включить автоанализ"""
        self.auto_mode_enabled = not self.auto_mode_enabled

        if self.auto_mode_enabled:
            self.auto_btn.config(text="🤖 Автоанализ ON")
            self.log_message("🤖 АВТОАНАЛИЗ ВКЛЮЧЕН!")
            self.toggle_video()
        else:
            self.auto_btn.config(text="🤖 Автоанализ OFF")
            self.log_message("🤖 Автоанализ выключен")
            if self.video_running:
                self.toggle_video()

    def stop_print(self):
        """Остановить печать"""
        self.log_message("🛑 Остановка печати...")
        if self.printer_controller.stop_print():
            self.log_message("✅ Печать остановлена!")
            messagebox.showinfo("Успешно", "Печать остановлена")
        else:
            self.log_message("❌ Ошибка остановки печати")
            messagebox.showerror("Ошибка", "Не удалось остановить печать")

    def show_statistics(self):
        """Показать статистику"""
        stats = self.monitor.get_statistics()
        self.log_message("📊 Статистика показана")
        messagebox.showinfo(
            "Статистика",
            f"Слоев: {stats['total_layers_analyzed']}\n"
            f"Успешных: {stats['success_rate']:.1f}%\n"
            f"Чистых: {stats['clean_layers']}\n"
            f"Минорное: {stats['minor_buildup_layers']}\n"
            f"Умеренное: {stats['moderate_buildup_layers']}\n"
            f"Критическое: {stats['severe_buildup_layers']}"
        )

    def quit_app(self):
        """Выход"""
        self.worker_running = False
        self.video_running = False

        if self.cap:
            self.cap.release()

        self.root.quit()
