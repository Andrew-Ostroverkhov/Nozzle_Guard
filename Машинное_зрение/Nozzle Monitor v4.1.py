#!/usr/bin/env python3
"""
standalone_monitor_gui_v4.0.py - ПОЛНОСТЬЮ РАБОЧАЯ ЛОГИКА!

✨ НОВАЯ ЛОГИКА v4.0:

1️⃣ Камера подъезжает → ДЕТЕКТИРУЕТСЯ ПО РАЗМЕРУ (±10%)
2️⃣ АВТОМАТИЧЕСКИЙ ПЕРЕХОД НА НОВЫЙ СЛОЙ
3️⃣ СНИМАЕМ 5 РАЗ (с паузой между снимками)
4️⃣ АНАЛИЗИРУЕМ каждый снимок
5️⃣ СОХРАНЯЕМ МЕТРИКУ в статистику
6️⃣ ГОТОВЫ К НОВОМУ СЛОЮ!
"""

import os
import cv2
import time
import json
import logging
import threading
import queue
import numpy as np
from datetime import datetime
from pathlib import Path
from collections import deque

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

class NozzleMonitorGUI_v4:
    """GUI приложение для монитора сопла v4.0 (ПОЛНАЯ ЛОГИКА!)"""

    def __init__(self, root):
        self.root = root
        self.root.title("🎬 Nozzle Monitor v4.0 - ПОЛНАЯ ЛОГИКА (5 снимков + анализ)")
        self.root.geometry("1920x1080")
        self.root.configure(bg='#1e1e1e')

        # Загрузить конфиг
        self.config = self._load_config('monitor_config.json')

        # Инициализировать логирование
        self._setup_logging()

        # Инициализировать монитор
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

        # СОСТОЯНИЕ И ПЕРЕМЕННЫЕ
        self.layer_number = 0
        self.camera_index = self.config.get('camera_index', 2)
        self.video_running = False
        self.cap = None

        # КРИТИЧЕСКОЕ: ЛОГИКА РАЗМЕРА ДЛЯ ПРИБЛИЖЕНИЯ
        self.reference_nozzle_size = None
        self.current_nozzle_size = None
        self.size_history = deque(maxlen=10)
        self.size_tolerance = 0.10  # 10%
        self.min_detection_size = 100

        # ЛОГИКА СНИМАНИЯ 5 ФОТО
        self.series_count = 0
        self.max_series_count = 5
        self.series_in_progress = False
        self.initial_snapshot_taken = False
        self.layer_metrics = []
        self.auto_mode_enabled = False  # НОВОЕ! Автоанализ с видео

        # АСИНХРОННАЯ ОБРАБОТКА
        self.snapshot_queue = queue.Queue()
        self.worker_running = True

        # UI ПЕРЕМЕННЫЕ
        self.camera_var = None
        self.ref_size_var = None
        self.cur_size_var = None
        self.in_range_var = None
        self.layer_var = None
        self.series_var = None
        self.status_var = None
        self.video_btn = None  # НОВОЕ!
        self.auto_btn = None   # НОВОЕ!
        self.metric_var = None
        self.recommendation_var = None
        self.status_label = None

        # Создать UI
        self._create_ui()

        # Запустить рабочий поток
        self.worker_thread = threading.Thread(target=self._snapshot_worker, daemon=True)
        self.worker_thread.start()

        # Загрузить размер эталона
        self._load_reference_nozzle_size()

        self.logger.info("✅ GUI инициализирована v4.0 (ПОЛНАЯ ЛОГИКА!)")
        self.log_message(f"🎥 Выбрана камера {self.camera_index}")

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

    def _detect_nozzle_in_frame(self, frame) -> float:
        """Обнаружить экструдер в кадре и вернуть его размер"""
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            inverted = cv2.bitwise_not(gray)
            _, thresh = cv2.threshold(inverted, 100, 255, cv2.THRESH_BINARY)
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
            thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            if not contours:
                return 0

            max_contour = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(max_contour)

            if area < self.min_detection_size:
                return 0

            return float(area)

        except Exception as e:
            self.logger.error(f"Ошибка детектирования сопла: {e}")
            return 0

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

            self.reference_nozzle_size = self._detect_nozzle_in_frame(ref_image)

            if self.reference_nozzle_size > 0:
                self.log_message(f"📏 Размер эталона: {self.reference_nozzle_size:.0f} px")
                self.ref_size_var.set(f"{self.reference_nozzle_size:.0f}")
            else:
                self.log_message(f"⚠️ Не удалось обнаружить сопло в эталоне")
                self.reference_nozzle_size = None

        except Exception as e:
            self.log_message(f"❌ Ошибка загрузки эталона: {e}")
            self.reference_nozzle_size = None

    def _is_camera_in_close_range(self) -> bool:
        """КРИТИЧНО! Проверка диапазона ±10%"""
        if self.reference_nozzle_size is None or self.current_nozzle_size is None:
            return False

        min_size = self.reference_nozzle_size * (1 - self.size_tolerance)
        max_size = self.reference_nozzle_size * (1 + self.size_tolerance)

        in_range = min_size <= self.current_nozzle_size <= max_size

        return in_range

    def _calculate_size_percentage(self) -> float:
        """Вычислить текущий размер как процент от эталона"""
        if self.reference_nozzle_size is None or self.reference_nozzle_size == 0:
            return 0

        return (self.current_nozzle_size / self.reference_nozzle_size) * 100

    def update_video(self):
        """Основной цикл видео (30 FPS)"""
        if not self.video_running or not self.cap:
            return

        ret, frame = self.cap.read()

        if not ret:
            self.log_message("❌ Ошибка чтения видео")
            return

        # ДЕТЕКТИРОВАТЬ РАЗМЕР В ТЕКУЩЕМ КАДРЕ
        self.current_nozzle_size = self._detect_nozzle_in_frame(frame)

        # Добавить в историю
        if self.current_nozzle_size > 0:
            self.size_history.append(self.current_nozzle_size)

        # Обновить UI
        if self.current_nozzle_size > 0:
            percentage = self._calculate_size_percentage()
            self.cur_size_var.set(f"{self.current_nozzle_size:.0f} ({percentage:.0f}%)")
        else:
            self.cur_size_var.set("—")

        # Проверить статус диапазона
        in_range = self._is_camera_in_close_range()
        self.in_range_var.set("✅ ДА" if in_range else "❌ НЕТ")

        # КРИТИЧЕСКАЯ ЛОГИКА: ПРИБЛИЖЕНИЕ → СНИМАНИЕ 5 ФОТО
        if in_range and not self.series_in_progress:
            self.log_message(f"🟢 ПРИБЛИЖЕНИЕ ОБНАРУЖЕНО! Размер в диапазоне ±10%")
            self.log_message(f"➡️ ПЕРЕХОД НА СЛОЙ {self.layer_number + 1}")
            self._start_new_series()

        elif self.series_in_progress:
            if in_range:
                if self.series_count < self.max_series_count:
                    self._capture_snapshot_from_frame(frame)
            else:
                if self.series_count > 0:
                    self.log_message(f"⏹️ Камера вышла из диапазона. Серия завершена ({self.series_count}/5 снимков)")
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
        """Начать новую серию из 5 снимков"""
        self.series_in_progress = True
        self.series_count = 0
        self.initial_snapshot_taken = False
        self.layer_metrics = []
        self.layer_number += 1
        self.layer_var.set(str(self.layer_number))
        self.log_message(f"📸 НАЧАТА СЕРИЯ {self.layer_number} (нужно 5 снимков)")

    def _capture_snapshot_from_frame(self, frame):
        """Снять снимок из текущего кадра"""
        self.series_count += 1
        self.snapshot_queue.put((frame.copy(), self.layer_number, self.series_count))
        self.log_message(f"📸 Снимок {self.series_count}/5 захвачен")
        self.series_var.set(f"{self.series_count}/{self.max_series_count}")

        if self.series_count >= self.max_series_count:
            self.log_message(f"✅ Серия завершена! Все 5 снимков сделаны")
            self._finalize_series()

    def _finalize_series(self):
        """Завершить серию"""
        self.series_in_progress = False

        if self.layer_metrics:
            avg_metric = np.mean([m['metric'] for m in self.layer_metrics])
            self.log_message(f"📊 Слой {self.layer_number}: средняя метрика {avg_metric:.1f}%")

        self.series_count = 0
        self.series_var.set("0/5")
        self.current_nozzle_size = None
        self.size_history.clear()

        self.log_message(f"✨ СЛОЙ {self.layer_number} ГОТОВ К ПЕЧАТИ")
        self.log_message(f"⏳ Ожидаю приближения для слоя {self.layer_number + 1}...")

    def _snapshot_worker(self):
        """Рабочий поток для обработки снимков"""
        while self.worker_running:
            try:
                frame, layer, snap_num = self.snapshot_queue.get(timeout=1)

                os.makedirs(self.config['snapshots_dir'], exist_ok=True)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f"{self.config['snapshots_dir']}/layer{layer}_snap{snap_num}_{timestamp}.jpg"

                cv2.imwrite(filename, frame)
                self.log_message(f"✅ Снимок {snap_num}/5 сохранен: {filename}")

                self.root.after(0, lambda f=frame: self._display_snapshot_safe(f))

                self.log_message(f"🔍 Анализирую снимок {snap_num}/5...")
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
                    status_text = f"{emoji} Снимок {snap_num}: {condition.name}"
                    self.status_var.set(status_text)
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
                    self.log_message(f"✅ Снимок {snap_num}: {condition.name} | Метрика: {metric:.1f}%")

                else:
                    self.log_message(f"❌ Ошибка анализа: {result.get('error')}")

            except queue.Empty:
                continue
            except Exception as e:
                self.logger.error(f"Ошибка рабочего потока: {e}")

    def _display_snapshot_safe(self, frame):
        """Показать снимок в UI"""
        try:
            frame_resized = cv2.resize(frame, (420, 315))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)

            self.last_snapshot_label.config(image=photo)
            self.last_snapshot_label.image = photo

        except Exception as e:
            self.log_message(f"❌ Ошибка отображения: {e}")

    def _create_ui(self):
        """Создать интерфейс"""
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill=tk.X, padx=20, pady=15)

        title_label = ttk.Label(
            header_frame,
            text="🎬 Nozzle Monitor v4.0 - ПОЛНАЯ ЛОГИКА",
            font=("Arial", 24, "bold")
        )
        title_label.pack(side=tk.LEFT)

        subtitle_label = ttk.Label(
            header_frame,
            text="Автоматическое приближение → 5 снимков → Анализ"
        )
        subtitle_label.pack(side=tk.LEFT, padx=20)

        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 15))

        video_frame = ttk.LabelFrame(left_frame, text="📹 Видеопоток", padding=10)
        video_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        self.video_label = ttk.Label(video_frame, background="black")
        self.video_label.pack(fill=tk.BOTH, expand=True)

        control_frame = ttk.LabelFrame(left_frame, text="⚙️ Управление", padding=12)
        control_frame.pack(fill=tk.X)

        ttk.Button(
            control_frame,
            text="🎥 Выбрать камеру",
            command=self.open_camera_selector,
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

        ttk.Button(
            control_frame,
            text="📊 Статистика",
            command=self.show_statistics,
            width=22
        ).pack(fill=tk.X, pady=4)

        ttk.Button(
            control_frame,
            text="🔄 Сброс слоя",
            command=self.reset_layer,
            width=22
        ).pack(fill=tk.X, pady=4)

        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(15, 0))

        info_frame = ttk.LabelFrame(right_frame, text="ℹ️ Данные", padding=10)
        info_frame.pack(fill=tk.X, pady=(0, 15))

        self.ref_size_var = tk.StringVar(value="—")
        self.cur_size_var = tk.StringVar(value="—")
        self.in_range_var = tk.StringVar(value="—")
        self.layer_var = tk.StringVar(value="0")
        self.series_var = tk.StringVar(value="0/5")
        self.status_var = tk.StringVar(value="—")
        self.metric_var = tk.StringVar(value="—")
        self.recommendation_var = tk.StringVar(value="—")

        info_items = [
            ("Эталон (px):", self.ref_size_var, 10),
            ("Текущий (px):", self.cur_size_var, 10),
            ("В диапазоне?", self.in_range_var, 10),
            ("Слой:", self.layer_var, 10),
            ("Серия:", self.series_var, 10),
            ("Статус:", self.status_var, 10),
            ("Метрика (%):", self.metric_var, 10),
        ]

        for label_text, var, font_size in info_items:
            row_frame = ttk.Frame(info_frame)
            row_frame.pack(fill=tk.X, pady=2)

            ttk.Label(row_frame, text=label_text, font=("Arial", font_size, "bold"), width=12).pack(side=tk.LEFT)

            value_label = ttk.Label(row_frame, textvariable=var, font=("Arial", font_size))
            value_label.pack(side=tk.LEFT, padx=5)

            if label_text == "Статус:":
                self.status_label = value_label

        ttk.Label(info_frame, text="Рекомендация:", font=("Arial", 10, "bold")).pack(anchor=tk.W, pady=(5, 2))

        recommendation_label = ttk.Label(
            info_frame,
            textvariable=self.recommendation_var,
            font=("Arial", 9),
            wraplength=350,
            justify=tk.LEFT
        )
        recommendation_label.pack(anchor=tk.W)

        snapshot_frame = ttk.LabelFrame(right_frame, text="📸 Последний снимок", padding=10)
        snapshot_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        self.last_snapshot_label = ttk.Label(snapshot_frame, background="black")
        self.last_snapshot_label.pack(fill=tk.BOTH, expand=True)

        log_frame = ttk.LabelFrame(self.root, text="📋 Лог событий", padding=10)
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

        ttk.Button(log_frame, text="🗑️ Очистить лог", command=self._clear_log, width=15).pack(pady=5)

    def log_message(self, message: str):
        """Добавить сообщение в лог"""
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

    def _clear_log(self):
        """Очистить лог"""
        for widget in self.log_frame.winfo_children():
            widget.destroy()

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
                messagebox.showerror("Ошибка", f"Не удалось открыть камеру {self.camera_index}")
                self.video_running = False
                self.video_btn.config(text="▶️ Видео")
                return

            self.log_message(f"▶️ Видео запущено (камера {self.camera_index})")
            self.update_video()

    def reset_layer(self):
        """Сброс текущего слоя"""
        self.series_in_progress = False
        self.series_count = 0
        self.series_var.set("0/5")
        self.current_nozzle_size = None
        self.size_history.clear()
        self.layer_metrics = []

        self.log_message(f"🔄 СБРОС СЛОЯ {self.layer_number}")

    def show_statistics(self):
        """Показать статистику"""
        stats = self.monitor.get_statistics()

        stats_window = tk.Toplevel(self.root)
        stats_window.title("📊 Статистика Монитора v4.0")
        stats_window.geometry("900x700")
        stats_window.configure(bg='#1e1e1e')

        canvas = tk.Canvas(stats_window, bg='#1e1e1e', highlightthickness=0)
        scrollbar = ttk.Scrollbar(stats_window, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=20, pady=20)
        scrollbar.pack(side="right", fill="y", padx=10, pady=20)

        ttk.Label(scrollable_frame, text="СТАТИСТИКА МОНИТОРА v4.0", font=("Arial", 18, "bold")).pack(anchor=tk.W, pady=(0, 20))

        stats_items = [
            ("Всего слоев:", str(stats['total_layers_analyzed'])),
            ("Успешных анализов:", f"{stats['success_rate']:.1f}%"),
            ("Чистых слоев:", str(stats['clean_layers'])),
            ("Минорное загрязнение:", str(stats['minor_buildup_layers'])),
            ("Умеренное загрязнение:", str(stats['moderate_buildup_layers'])),
            ("Критическое загрязнение:", str(stats['severe_buildup_layers'])),
            ("Тренд:", str(stats['current_trend'])),
        ]

        for label_text, value_text in stats_items:
            row_frame = ttk.Frame(scrollable_frame)
            row_frame.pack(fill=tk.X, pady=8)

            ttk.Label(row_frame, text=label_text, font=("Arial", 14, "bold"), width=25).pack(side=tk.LEFT)
            ttk.Label(row_frame, text=value_text, font=("Arial", 14), foreground="cyan").pack(side=tk.LEFT, padx=10)

        if self.layer_metrics:
            ttk.Label(scrollable_frame, text="Метрики по снимкам текущего слоя:", font=("Arial", 14, "bold")).pack(anchor=tk.W, pady=(30, 10))

            for metric in self.layer_metrics:
                metric_text = f"Слой {metric['layer']}, Снимок {metric['snapshot']}: {metric['condition']} | {metric['metric']:.1f}%"
                ttk.Label(scrollable_frame, text=metric_text, font=("Arial", 12)).pack(anchor=tk.W, pady=4)

        button_frame = ttk.Frame(stats_window)
        button_frame.pack(fill=tk.X, padx=20, pady=20)

        ttk.Button(button_frame, text="✅ Закрыть", command=stats_window.destroy, width=20).pack(side=tk.LEFT, padx=10)
        ttk.Button(button_frame, text="💾 Экспорт", command=lambda: self.export_statistics(), width=20).pack(side=tk.LEFT, padx=10)

        self.log_message("📊 Статистика показана")

    def export_statistics(self):
        """Экспортировать статистику"""
        filename = f"statistics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        stats = self.monitor.get_statistics()

        with open(filename, 'w', encoding='utf-8') as f:
            f.write("СТАТИСТИКА МОНИТОРА v4.0\n")
            f.write("="*50 + "\n\n")
            f.write(f"Дата: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"Всего слоев: {stats['total_layers_analyzed']}\n")
            f.write(f"Успешных анализов: {stats['success_rate']:.1f}%\n\n")
            f.write(f"Чистых: {stats['clean_layers']}\n")
            f.write(f"Минорное: {stats['minor_buildup_layers']}\n")
            f.write(f"Умеренное: {stats['moderate_buildup_layers']}\n")
            f.write(f"Критическое: {stats['severe_buildup_layers']}\n\n")
            f.write(f"Тренд: {stats['current_trend']}\n\n")
            f.write("МЕТРИКИ ПО СНИМКАМ:\n")

            for metric in self.layer_metrics:
                f.write(f" Слой {metric['layer']}, Снимок {metric['snapshot']}: {metric['condition']} | {metric['metric']:.1f}%\n")

        self.log_message(f"✅ Статистика экспортирована в {filename}")
        messagebox.showinfo("Успешно", f"Статистика экспортирована в {filename}")

    def open_camera_selector(self):
        """Открыть диалог выбора камеры"""
        self.log_message("📷 Открыт выбор камеры")
        selector = tk.Toplevel(self.root)
        selector.title("Выбор камеры")
        selector.geometry("900x600")
        selector.configure(bg='#1e1e1e')

        current_index = tk.IntVar(value=self.camera_index)

        left_frame = ttk.LabelFrame(selector, text="📋 Доступные камеры", padding=15)
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)

        ttk.Label(left_frame, text="Выберите камеру:", font=("Arial", 10, "bold")).pack(anchor=tk.W)

        cam_list = tk.Listbox(left_frame, height=12, width=20, bg="#2e2e2e", fg="#ffffff", font=("Arial", 10))
        cam_list.pack(fill=tk.BOTH, expand=True, pady=10)

        for i in range(6):
            cam_list.insert(tk.END, f"Камера {i}")
        cam_list.selection_set(current_index.get())

        right_frame = ttk.LabelFrame(selector, text="👁️ Превью", padding=15)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.preview_label = ttk.Label(right_frame, background="black")
        self.preview_label.pack(fill=tk.BOTH, expand=True, pady=10)

        self.camera_info_var = tk.StringVar(value="")
        info_label = ttk.Label(
            right_frame, textvariable=self.camera_info_var,
            font=("Arial", 10), wraplength=300, justify=tk.LEFT
        )
        info_label.pack(anchor=tk.W, pady=10)

        def on_select(evt=None):
            sel = cam_list.curselection()
            if not sel:
                return
            idx = sel[0]
            current_index.set(idx)
            self.root.after(100, lambda: self.preview_camera(idx))

        def apply_camera():
            idx = current_index.get()
            self.camera_index = idx
            self.config['camera_index'] = idx

            if self.video_running and self.cap is not None:
                self.cap.release()
                self.cap = None
                self.video_running = False
                self.video_btn.config(text="▶️ Видео")

            self.log_message(f"✅ Выбрана камера {idx}")
            selector.destroy()

        def cancel():
            self.log_message("❌ Выбор камеры отменен")
            selector.destroy()

        cam_list.bind("<<ListboxSelect>>", on_select)

        btn_frame = ttk.Frame(selector)
        btn_frame.pack(fill=tk.X, padx=15, pady=15)

        ttk.Button(btn_frame, text="✅ Применить", command=apply_camera, width=15).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="❌ Отмена", command=cancel, width=15).pack(side=tk.RIGHT, padx=5)

        self.root.after(100, lambda: self.preview_camera(current_index.get()))

    def preview_camera(self, index):
        """Показать превью камеры"""
        try:
            cap = cv2.VideoCapture(index)

            if not cap.isOpened():
                self.camera_info_var.set(f"❌ Камера {index} недоступна")
                self.preview_label.config(image="")
                self.preview_label.image = None
                return

            for _ in range(15):
                cap.read()

            ret, frame = cap.read()
            cap.release()

            if not ret or frame is None:
                self.camera_info_var.set(f"⚠️ Камера {index} не читает кадры")
                return

            brightness = frame.mean()
            height, width, _ = frame.shape

            frame_resized = cv2.resize(frame, (450, 340))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)

            self.preview_label.config(image=photo)
            self.preview_label.image = photo

            quality = "✅ Отличное" if brightness > 150 else "⚠️ Тускло" if brightness > 80 else "❌ Темно"

            info_text = f"Камера {index}\n{width}x{height}\nЯркость: {brightness:.1f}\n{quality}"
            self.camera_info_var.set(info_text)

        except Exception as e:
            self.camera_info_var.set(f"❌ Ошибка: {str(e)}")

    def toggle_auto_mode(self):
        """Включить/выключить автоанализ с видео"""
        self.auto_mode_enabled = not self.auto_mode_enabled

        if self.auto_mode_enabled:
            self.auto_btn.config(text="🤖 Автоанализ ON")
            self.log_message("🤖 АВТОАНАЛИЗ ВКЛЮЧЕН!")
            self.log_message("▶️ Видео включается автоматически...")
            self.toggle_video()
        else:
            self.auto_btn.config(text="🤖 Автоанализ OFF")
            self.log_message("🤖 Автоанализ отключен")
            if self.video_running:
                self.toggle_video()

    def quit_app(self):
        """Выход"""
        self.worker_running = False
        self.video_running = False

        if self.cap:
            self.cap.release()

        self.root.quit()


def main():
    """Главная функция"""
    root = tk.Tk()

    style = ttk.Style()
    style.theme_use('clam')

    style.configure('TLabel', background='#1e1e1e', foreground='#ffffff')
    style.configure('TFrame', background='#1e1e1e')
    style.configure('TLabelframe', background='#1e1e1e', foreground='#ffffff')
    style.configure('TLabelframe.Label', background='#1e1e1e', foreground='#ffffff')
    style.configure('TButton', background='#2e2e2e', foreground='#ffffff')

    app = NozzleMonitorGUI_v4(root)

    root.protocol("WM_DELETE_WINDOW", app.quit_app)
    root.mainloop()


if __name__ == '__main__':
    main()