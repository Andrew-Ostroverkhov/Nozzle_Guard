#!/usr/bin/env python3
"""
standalone_monitor_gui_v3.9.py - НОВАЯ ЛОГИКА! 5 СНИМКОВ + АНАЛИЗ + СТАТИСТИКА!

✨ НОВАЯ ЛОГИКА v3.9:
  1️⃣ Камера подъезжает → ПЕРЕХОД НА НОВЫЙ СЛОЙ (автоматический)
  2️⃣ СНИМАЕМ 5 РАЗА (в одном слое!)
  3️⃣ АНАЛИЗИРУЕМ каждый снимок
  4️⃣ ВЫВОДИМ МЕТРИКУ в статистику
  5️⃣ ГОТОВЫ К НОВОМУ СЛОЮ!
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


class NozzleMonitorGUI:
    """GUI приложение для монитора сопла v3.9 (5 снимков + анализ каждого)"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("🎬 Nozzle Monitor v3.9 - 5 снимков + анализ + статистика")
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
        
        # Состояние
        self.layer_number = 0
        self.camera_index = self.config.get('camera_index', 2)
        self.video_running = False
        self.cap = None
        
        # НОВОЕ v3.9: 5 снимков
        self.auto_snap_enabled = False
        self.reference_nozzle_size = None
        self.current_nozzle_size = None
        self.series_count = 0
        self.max_series_count = 5  # 5 снимков!
        self.layer_metrics = []  # НОВОЕ: метрики для каждого слоя
        
        # История размеров
        self.size_history = deque(maxlen=5)
        self.avg_growth_rate = 0.0
        
        # Параметры для фото
        self.size_tolerance = 0.10
        self.growth_multiplier = 1.5
        self.snapshot_taken_in_range = False
        
        self.motion_cooldown = 0
        self.motion_cooldown_time = 1
        
        # Очередь для асинхронной обработки
        self.snapshot_queue = queue.Queue()
        
        self.worker_running = True
        
        # Переменные для UI
        self.camera_var = None
        self.autosnap_status_var = None
        self.ref_size_var = None
        self.cur_size_var = None
        self.in_range_var = None
        self.growth_var = None
        self.layer_var = None
        self.status_var = None
        self.metric_var = None
        self.recommendation_var = None
        self.status_label = None
        
        # Создать UI
        self._create_ui()
        
        # Запустить рабочий поток
        self.worker_thread = threading.Thread(target=self._snapshot_worker, daemon=True)
        self.worker_thread.start()
        
        self.logger.info("✅ GUI инициализирована v3.9 (5 снимков + анализ каждого)")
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
        
        self.logger = logging.getLogger('MonitorGUI')
        self.logger.setLevel(logging.INFO)
        
        if not self.logger.handlers:
            handler = logging.FileHandler('logs/monitor_gui.log')
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
    
    def _snapshot_worker(self):
        """Рабочий поток для обработки снимков"""
        while self.worker_running:
            try:
                frame, layer = self.snapshot_queue.get(timeout=1)
                
                # Сохранить
                os.makedirs(self.config['snapshots_dir'], exist_ok=True)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f"{self.config['snapshots_dir']}/snapshot_{timestamp}_layer{layer}_snap{self.series_count}.jpg"
                
                cv2.imwrite(filename, frame)
                self.log_message(f"✅ Снимок {self.series_count}/5 сохранен: {filename}")
                
                # Показать снимок справа
                self.root.after(0, lambda f=frame: self._display_snapshot_safe(f))
                
                # НОВОЕ v3.9: АНАЛИЗИРУЕМ КАЖДЫЙ СНИМОК!
                self.log_message(f"🔍 Анализирую снимок {self.series_count}/5...")
                result = self.monitor.analyze_layer_image(filename, layer)
                
                if result['success']:
                    condition = result['condition']
                    metric = result['difference_metric']
                    
                    # НОВОЕ v3.9: Сохранять метрику для каждого снимка
                    self.layer_metrics.append({
                        'snapshot': self.series_count,
                        'condition': condition.name,
                        'metric': metric,
                        'recommendation': result['recommendation']
                    })
                    
                    def update_ui():
                        emoji_map = {
                            NozzleCondition.CLEAN: "✅",
                            NozzleCondition.MINOR_BUILDUP: "⚠️",
                            NozzleCondition.MODERATE_BUILDUP: "🔴",
                            NozzleCondition.SEVERE_BUILDUP: "🚨",
                            NozzleCondition.ERROR: "❌",
                        }
                        
                        emoji = emoji_map.get(condition, "❓")
                        self.status_var.set(f"{emoji} Снимок {self.series_count}: {condition.name}")
                        self.metric_var.set(f"{metric:.1f}%")
                        self.recommendation_var.set(result['recommendation'])
                        
                        color_map = {
                            NozzleCondition.CLEAN: "green",
                            NozzleCondition.MINOR_BUILDUP: "orange",
                            NozzleCondition.MODERATE_BUILDUP: "red",
                            NozzleCondition.SEVERE_BUILDUP: "darkred",
                            NozzleCondition.ERROR: "gray",
                        }
                        
                        self.status_label.config(foreground=color_map.get(condition, "black"))
                        
                        self.log_message(f"✅ Снимок {self.series_count}: {condition.name} | Метрика: {metric:.1f}%")
                    
                    self.root.after(0, update_ui)
                else:
                    self.log_message(f"❌ Ошибка анализа: {result.get('error')}")
            
            except queue.Empty:
                continue
            except Exception as e:
                self.log_message(f"❌ Ошибка рабочего потока: {e}")
    
    def _display_snapshot_safe(self, frame):
        """Показать снимок справа"""
        try:
            frame_resized = cv2.resize(frame, (420, 315))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)
            
            self.last_snapshot_label.config(image=photo)
            self.last_snapshot_label.image = photo
        except Exception as e:
            self.log_message(f"❌ Ошибка при отображении снимка: {e}")
    
    # ========== МЕТОДЫ ДЛЯ ЛОГИКИ ==========
    
    def _detect_nozzle_in_frame(self, frame):
        """Обнаружить экструдер в кадре"""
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
            
            if area < 50:
                return 0
            
            return area
        
        except Exception as e:
            return 0
    
    def _load_reference_nozzle_size(self):
        """Загрузить размер эталона"""
        try:
            ref_path = self.config.get('reference_image')
            if not os.path.exists(ref_path):
                self.log_message(f"⚠️  Эталон не найден: {ref_path}")
                self.reference_nozzle_size = None
                return
            
            ref_image = cv2.imread(ref_path)
            if ref_image is None:
                self.log_message(f"⚠️  Не удалось загрузить: {ref_path}")
                self.reference_nozzle_size = None
                return
            
            self.reference_nozzle_size = self._detect_nozzle_in_frame(ref_image)
            
            if self.reference_nozzle_size > 0:
                self.log_message(f"📏 Эталон: {self.reference_nozzle_size:.0f} px")
            else:
                self.log_message(f"⚠️  Не удалось обнаружить экструдер в эталоне")
                self.reference_nozzle_size = None
        
        except Exception as e:
            self.log_message(f"❌ Ошибка загрузки эталона: {e}")
            self.reference_nozzle_size = None
    
    def _get_average_growth_rate(self):
        """Средний прирост размера"""
        if len(self.size_history) < 2:
            return 0
        
        growth_rates = []
        history_list = list(self.size_history)
        
        for i in range(1, len(history_list)):
            if history_list[i-1] > 0:
                growth = history_list[i] - history_list[i-1]
                growth_rates.append(growth)
        
        if not growth_rates:
            return 0
        
        return sum(growth_rates) / len(growth_rates)
    
    def _is_size_in_range(self):
        """Размер в диапазоне ±10%?"""
        if self.reference_nozzle_size is None or self.current_nozzle_size is None:
            return False
        
        min_size = self.reference_nozzle_size * (1 - self.size_tolerance)
        max_size = self.reference_nozzle_size * (1 + self.size_tolerance)
        
        return min_size <= self.current_nozzle_size <= max_size
    
    def _should_take_snapshot_v37(self):
        """Проверить, нужно ли снимать"""
        
        if self.series_count >= self.max_series_count:  # НОВОЕ: проверка на 5 снимков
            return False
        
        if self.snapshot_taken_in_range:
            return False
        
        if not self._is_size_in_range():
            return False
        
        if len(self.size_history) < 2:
            return True
        
        prev_size = list(self.size_history)[-2]
        curr_size = list(self.size_history)[-1]
        
        if prev_size <= 0:
            return True
        
        current_growth = curr_size - prev_size
        avg_growth = self._get_average_growth_rate()
        
        if avg_growth > 0 and current_growth > avg_growth * self.growth_multiplier:
            return True
        
        if len(self.size_history) < 2:
            return True
        
        return False
    
    def _create_ui(self):
        """Создать интерфейс для 1920x1080"""
        
        # ЗАГОЛОВОК
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill=tk.X, padx=20, pady=15)
        
        title_label = ttk.Label(
            header_frame,
            text="🎬 Nozzle Monitor v3.9",
            font=("Arial", 24, "bold")
        )
        title_label.pack(side=tk.LEFT)
        
        subtitle_label = ttk.Label(
            header_frame,
            text="5 снимков + анализ каждого + статистика"
        )
        subtitle_label.pack(side=tk.LEFT, padx=20)
        
        # ОСНОВНОЙ КОНТЕНТ
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        # ЛЕВАЯ СТОРОНА (ВИДЕО + УПРАВЛЕНИЕ)
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 15))
        
        # Видеопоток
        video_frame = ttk.LabelFrame(left_frame, text="📹 Видеопоток", padding=10)
        video_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))
        
        self.video_label = ttk.Label(video_frame, background="black")
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        # Управление
        control_frame = ttk.LabelFrame(left_frame, text="⚙️  Управление", padding=12)
        control_frame.pack(fill=tk.X)
        
        ttk.Button(
            control_frame,
            text="🎥 Выбрать камеру",
            command=self.open_camera_selector,
            width=22
        ).pack(fill=tk.X, pady=4)
        
        self.video_btn = ttk.Button(
            control_frame,
            text="▶️  Видео",
            command=self.toggle_video,
            width=22
        )
        self.video_btn.pack(fill=tk.X, pady=4)
        
        self.auto_snap_btn = ttk.Button(
            control_frame,
            text="🤖 Автоснимок OFF",
            command=self.toggle_auto_snap,
            width=22
        )
        self.auto_snap_btn.pack(fill=tk.X, pady=4)
        
        ttk.Button(
            control_frame,
            text="📸 Ручной снимок",
            command=self.capture_snapshot_manual,
            width=22
        ).pack(fill=tk.X, pady=4)
        
        ttk.Button(
            control_frame,
            text="📊 Статистика",
            command=self.show_statistics,
            width=22
        ).pack(fill=tk.X, pady=4)
        
        # ПРАВАЯ СТОРОНА (ИНФОРМАЦИЯ + СНИМОК)
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(15, 0))
        
        # ИНФОРМАЦИЯ (компактная)
        info_frame = ttk.LabelFrame(right_frame, text="ℹ️  Данные", padding=10)
        info_frame.pack(fill=tk.X, pady=(0, 15))
        
        # Инициализировать переменные
        self.camera_var = tk.StringVar(value=str(self.camera_index))
        self.autosnap_status_var = tk.StringVar(value="❌ OFF")
        self.ref_size_var = tk.StringVar(value="—")
        self.cur_size_var = tk.StringVar(value="—")
        self.in_range_var = tk.StringVar(value="—")
        self.growth_var = tk.StringVar(value="—")
        self.layer_var = tk.StringVar(value="0")
        self.status_var = tk.StringVar(value="—")
        self.metric_var = tk.StringVar(value="—")
        self.recommendation_var = tk.StringVar(value="—")
        
        # Компактный столбец
        info_items = [
            ("Камера:", self.camera_var, 10),
            ("Автоснимок:", self.autosnap_status_var, 10),
            ("Эталон (px):", self.ref_size_var, 10),
            ("Текущий (px):", self.cur_size_var, 10),
            ("В диапазоне?", self.in_range_var, 10),
            ("Прирост (px):", self.growth_var, 10),
            ("Слой:", self.layer_var, 10),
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
        
        # Рекомендация
        ttk.Label(info_frame, text="Рекомендация:", font=("Arial", 10, "bold")).pack(anchor=tk.W, pady=(5, 2))
        recommendation_label = ttk.Label(
            info_frame,
            textvariable=self.recommendation_var,
            font=("Arial", 9),
            wraplength=350,
            justify=tk.LEFT
        )
        recommendation_label.pack(anchor=tk.W)
        
        # СНИМОК
        snapshot_frame = ttk.LabelFrame(right_frame, text="📸 Последний снимок", padding=10)
        snapshot_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))
        
        self.last_snapshot_label = ttk.Label(snapshot_frame, background="black")
        self.last_snapshot_label.pack(fill=tk.BOTH, expand=True)
        
        # ЛОГ (компактный)
        log_frame = ttk.LabelFrame(right_frame, text="📝 Лог", padding=8)
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(log_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.log_text = tk.Text(
            log_frame,
            height=10,
            width=40,
            bg='#2e2e2e',
            fg='#00ff00',
            font=("Courier", 8),
            yscrollcommand=scrollbar.set
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.log_text.yview)
        
        # НИЖНЯЯ СТРОКА
        footer_frame = ttk.Frame(self.root)
        footer_frame.pack(fill=tk.X, padx=20, pady=15)
        
        ttk.Button(
            footer_frame,
            text="❌ Выход",
            command=self.quit_app,
            width=20
        ).pack(side=tk.RIGHT)
        
        self.status_bar = ttk.Label(
            footer_frame,
            text="✅ Готово v3.9 (5 снимков + анализ каждого)",
            font=("Arial", 10)
        )
        self.status_bar.pack(side=tk.LEFT)
        
        self.update_video()
    
    def log_message(self, message: str):
        """Вывести сообщение в лог"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        text = f"[{timestamp}] {message}\n"
        
        self.log_text.insert(tk.END, text)
        self.log_text.see(tk.END)
        self.log_text.update()
    
    def toggle_auto_snap(self):
        """Включить/выключить автоснимок"""
        self.auto_snap_enabled = not self.auto_snap_enabled
        
        if self.auto_snap_enabled:
            self._load_reference_nozzle_size()
            self.size_history.clear()
            self.snapshot_taken_in_range = False
            self.series_count = 0
            self.layer_metrics = []  # НОВОЕ
            
            self.auto_snap_btn.config(text="🤖 Автоснимок ON")
            self.autosnap_status_var.set("✅ ON")
            self.log_message("🤖 Автоснимок v3.9 ВКЛЮЧЕН (5 снимков на слой!)")
            self.motion_cooldown = 0
        else:
            self.auto_snap_btn.config(text="🤖 Автоснимок OFF")
            self.autosnap_status_var.set("❌ OFF")
            self.log_message("🤖 Автоснимок ВЫКЛЮЧЕН")
    
    def open_camera_selector(self):
        """Окно выбора камеры"""
        self.log_message("🎥 Открыто окно выбора камеры")
        
        selector = tk.Toplevel(self.root)
        selector.title("🎥 Выбор камеры")
        selector.geometry("900x600")
        selector.configure(bg='#1e1e1e')
        
        current_index = tk.IntVar(value=self.camera_index)
        
        left_frame = ttk.LabelFrame(selector, text="📋 Доступные камеры", padding=15)
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)
        
        ttk.Label(left_frame, text="Выберите камеру:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        
        cam_list = tk.Listbox(
            left_frame,
            height=12,
            width=20,
            bg='#2e2e2e',
            fg='#ffffff',
            font=("Arial", 10)
        )
        cam_list.pack(fill=tk.BOTH, expand=True, pady=10)
        
        for i in range(6):
            cam_list.insert(tk.END, f"Камера {i}")
        cam_list.selection_set(current_index.get())
        
        right_frame = ttk.LabelFrame(selector, text="👁️  Предпросмотр", padding=15)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.preview_label = ttk.Label(right_frame, background="black")
        self.preview_label.pack(fill=tk.BOTH, expand=True, pady=10)
        
        self.camera_info_var = tk.StringVar(value="Выберите камеру слева")
        info_label = ttk.Label(
            right_frame,
            textvariable=self.camera_info_var,
            font=("Arial", 10),
            wraplength=300,
            justify=tk.LEFT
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
            self.camera_var.set(str(idx))
            
            if self.video_running and self.cap is not None:
                self.cap.release()
                self.cap = None
            
            self.log_message(f"✅ Выбрана камера {idx}")
            self.status_bar.config(text=f"✅ Камера {idx}")
            selector.destroy()
        
        def cancel():
            self.log_message("❌ Выбор камеры отменен")
            selector.destroy()
        
        cam_list.bind("<<ListboxSelect>>", on_select)
        
        btn_frame = ttk.Frame(selector)
        btn_frame.pack(fill=tk.X, padx=15, pady=15)
        
        ttk.Button(btn_frame, text="✅ Выбрать", command=apply_camera, width=15).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="❌ Отмена", command=cancel, width=15).pack(side=tk.RIGHT, padx=5)
        
        self.root.after(100, lambda: self.preview_camera(current_index.get()))
    
    def preview_camera(self, index):
        """Предпросмотр камеры"""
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
                self.camera_info_var.set(f"❌ Не удалось получить кадр с камеры {index}")
                return
            
            brightness = frame.mean()
            height, width, _ = frame.shape
            
            frame_resized = cv2.resize(frame, (450, 340))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)
            
            self.preview_label.config(image=photo)
            self.preview_label.image = photo
            
            quality = "✅ ОТЛИЧНОЕ" if brightness > 150 else "⚠️  ТЕМНОЕ" if brightness > 80 else "❌ ОЧЕНЬ ТЕМНОЕ"
            info_text = (
                f"✅ Камера {index} работает\n"
                f"Разрешение: {width}x{height}\n"
                f"Яркость: {brightness:.1f}\n"
                f"Качество: {quality}"
            )
            self.camera_info_var.set(info_text)
        except Exception as e:
            self.camera_info_var.set(f"❌ Ошибка камеры {index}:\n{str(e)}")
    
    def update_video(self):
        """Видеопоток с логикой"""
        
        if not self.video_running:
            blank = Image.new('RGB', (640, 480), color='black')
            photo = ImageTk.PhotoImage(blank)
            self.video_label.config(image=photo)
            self.video_label.image = photo
            self.root.after(30, self.update_video)
            return
        
        try:
            if self.cap is None:
                self.cap = cv2.VideoCapture(self.camera_index)
                if not self.cap.isOpened():
                    self.log_message(f"❌ Ошибка: Камера {self.camera_index} не открывается")
                    self.video_running = False
                    self.update_video()
                    return
                
                for _ in range(20):
                    self.cap.read()
            
            ret, frame = self.cap.read()
            
            if ret:
                if self.auto_snap_enabled and self.reference_nozzle_size is not None:
                    self.motion_cooldown -= 0.03
                    
                    # Определить размер
                    self.current_nozzle_size = self._detect_nozzle_in_frame(frame)
                    
                    # Добавить в историю
                    if self.current_nozzle_size > 0:
                        self.size_history.append(self.current_nozzle_size)
                    
                    # Обновить UI
                    if self.current_nozzle_size > 0:
                        self.cur_size_var.set(f"{self.current_nozzle_size:.0f}")
                    else:
                        self.cur_size_var.set("—")
                    
                    if self.reference_nozzle_size > 0:
                        self.ref_size_var.set(f"{self.reference_nozzle_size:.0f}")
                    
                    # Проверить диапазон
                    if self._is_size_in_range():
                        self.in_range_var.set("✅ ДА!")
                    else:
                        self.in_range_var.set("❌ Нет")
                    
                    # Показать прирост
                    if len(self.size_history) > 1:
                        last_two = list(self.size_history)[-2:]
                        growth = last_two[1] - last_two[0]
                        self.growth_var.set(f"{growth:+.0f}")
                    else:
                        self.growth_var.set("—")
                    
                    # НОВОЕ v3.9: СНИМАТЬ 5 РАЗ!
                    if self._should_take_snapshot_v37() and self.motion_cooldown <= 0:
                        self.series_count += 1
                        
                        self.log_message(f"📸 Снимок {self.series_count}/5!")
                        self.snapshot_queue.put((frame.copy(), self.layer_number))
                        
                        self.motion_cooldown = self.motion_cooldown_time
                        
                        # НОВОЕ v3.9: Проверить, завершена ли серия из 5
                        if self.series_count >= self.max_series_count:
                            self.log_message(f"✅ Серия из 5 снимков завершена! Переход на слой {self.layer_number + 1}...")
                            self.auto_next_layer()
                    else:
                        # Сброс если вышли из диапазона
                        if not self._is_size_in_range():
                            self.snapshot_taken_in_range = False
                            self.series_count = 0
                
                # Масштабировать и вывести
                frame = cv2.resize(frame, (640, 480))
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = Image.fromarray(frame_rgb)
                photo = ImageTk.PhotoImage(image)
                
                self.video_label.config(image=photo)
                self.video_label.image = photo
        
        except Exception as e:
            self.log_message(f"❌ Ошибка видео: {e}")
        
        self.root.after(30, self.update_video)
    
    def toggle_video(self):
        """Включить/выключить видео"""
        
        if self.video_running:
            self.video_running = False
            self.video_btn.config(text="▶️  Видео")
            if self.cap:
                self.cap.release()
                self.cap = None
            self.log_message("⏹️  Видео остановлено")
        else:
            self.video_running = True
            self.video_btn.config(text="⏸️  Видео")
            self.log_message(f"▶️  Видео запущено (камера {self.camera_index})")
    
    def capture_snapshot_manual(self):
        """Ручной снимок"""
        if self.video_running and self.cap:
            ret, frame = self.cap.read()
            if ret:
                self.log_message("📸 Ручной снимок инициирован...")
                self.snapshot_queue.put((frame.copy(), self.layer_number))
        else:
            self.log_message("❌ Включите видео для снимка")
    
    def auto_next_layer(self):
        """Автопереход на новый слой"""
        self.layer_number += 1
        self.layer_var.set(str(self.layer_number))
        
        # Сброс метрики
        self.status_var.set("—")
        self.metric_var.set("—")
        self.recommendation_var.set("—")
        
        # Сброс параметров
        self.current_nozzle_size = None
        self.size_history.clear()
        self.snapshot_taken_in_range = False
        self.series_count = 0
        
        self.cur_size_var.set("—")
        self.in_range_var.set("—")
        self.growth_var.set("—")
        
        self.log_message(f"➡️  СЛОЙ {self.layer_number} (готова серия из 5 снимков)")
    
    def show_statistics(self):
        """Показать статистику - УВЕЛИЧЕННОЕ ОКНО И КНОПКИ"""
        stats = self.monitor.get_statistics()
        
        # Создать отдельное окно для статистики
        stats_window = tk.Toplevel(self.root)
        stats_window.title("📊 Статистика Монитора v3.9")
        stats_window.geometry("900x700")  # ИСПРАВЛЕНО: В 5 РАЗ БОЛЬШЕ!
        stats_window.configure(bg='#1e1e1e')
        
        # Основной фрейм с прокруткой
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
        
        # Содержимое статистики
        ttk.Label(scrollable_frame, text="СТАТИСТИКА МОНИТОРА v3.9", font=("Arial", 18, "bold")).pack(anchor=tk.W, pady=(0, 20))
        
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
        
        # НОВОЕ v3.9: Показать метрики по слоям
        if self.layer_metrics:
            ttk.Label(scrollable_frame, text="Метрики по снимкам:", font=("Arial", 14, "bold")).pack(anchor=tk.W, pady=(30, 10))
            
            for metric in self.layer_metrics:
                metric_text = f"Снимок {metric['snapshot']}: {metric['condition']} | Метрика: {metric['metric']:.1f}%"
                ttk.Label(scrollable_frame, text=metric_text, font=("Arial", 12)).pack(anchor=tk.W, pady=4)
        
        ttk.Label(scrollable_frame, text="УЛУЧШЕНИЯ v3.9:", font=("Arial", 14, "bold")).pack(anchor=tk.W, pady=(30, 10))
        
        improvements = [
            "✅ 5 снимков на слой",
            "✅ Анализ каждого снимка",
            "✅ Метрика для каждого",
            "✅ Статистика сохраняется",
            "✅ Автопереход на слой",
            "✅ Увеличенное окно статистики",
        ]
        
        for improvement in improvements:
            ttk.Label(scrollable_frame, text=improvement, font=("Arial", 12)).pack(anchor=tk.W, pady=2)
        
        # КНОПКИ в конце (БЕЗ ПРОКРУТКИ!) - ИСПРАВЛЕНО
        button_frame = ttk.Frame(stats_window)
        button_frame.pack(fill=tk.X, padx=20, pady=20)
        
        ttk.Button(button_frame, text="✅ Закрыть", command=stats_window.destroy, width=20).pack(side=tk.LEFT, padx=10)
        ttk.Button(button_frame, text="💾 Экспорт", command=lambda: self.export_statistics(), width=20).pack(side=tk.LEFT, padx=10)
        ttk.Button(button_frame, text="🔄 Обновить", command=lambda: self.show_statistics(), width=20).pack(side=tk.LEFT, padx=10)
        
        self.log_message("📊 Статистика показана")
    
    def export_statistics(self):
        """Экспортировать статистику"""
        filename = f"statistics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        stats = self.monitor.get_statistics()
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("СТАТИСТИКА МОНИТОРА v3.9\n")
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
                f.write(f"  Слой {metric.get('layer', '?')}, Снимок {metric['snapshot']}: "
                       f"{metric['condition']} | {metric['metric']:.1f}%\n")
        
        self.log_message(f"✅ Статистика экспортирована в {filename}")
        messagebox.showinfo("Успешно", f"Статистика экспортирована в {filename}")
    
    def quit_app(self):
        """Выход из приложения"""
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
    
    app = NozzleMonitorGUI(root)
    
    root.mainloop()


if __name__ == '__main__':
    main()
