#!/usr/bin/env python3
"""
standalone_monitor_gui_v3.6.py - ФИНАЛЬНЫЙ ПОДХОД!

✨ НОВАЯ ЛОГИКА v3.6 (ТО, ЧТО ТЫ ПРЕДЛОЖИЛ!):
  🎯 РЕЗКИЙ СКАЧЕК размера → ПРИБЛИЖЕНИЕ ✅
  📏 Размер близко к эталону (±10%) → СНИМАЕМ! 📸
  📉 Уменьшение размера → ОТЪЕЗД ❌
  ⏸️  Стоит на месте → ЖДЕМ УЛУЧШЕНИЯ
  🚀 ОЧЕНЬ УМНАЯ И ПРОСТАЯ ЛОГИКА!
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
    """GUI приложение для монитора сопла v3.6 (финальный подход)"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("🎬 Nozzle Monitor v3.6")
        self.root.geometry("1400x900")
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
        
        # ========== НОВОЕ v3.6: Параметры для новой логики ==========
        self.auto_snap_enabled = False
        self.reference_nozzle_size = None  # Размер эталона
        self.prev_nozzle_size = None       # Размер в предыдущем кадре
        self.current_nozzle_size = None    # Размер в текущем кадре
        
        # НОВОЕ v3.6: Параметры для детекции резкого скачка
        self.size_jump_threshold = 1.3     # 30% скачок = резкое приближение!
        self.max_size_detected = 0         # Максимальный размер достигнутый
        self.in_approaching_phase = False  # Находимся в фазе приближения?
        
        # НОВОЕ v3.6: Параметры для фото при близости к эталону
        self.size_tolerance = 0.10         # ±10% от эталона
        self.ready_to_snapshot = False     # Готовы ли к фото?
        self.snapshot_attempted = False    # Уже пытались снимать на этом приближении?
        
        self.motion_cooldown = 0
        self.motion_cooldown_time = 3
        
        # Очередь для асинхронной обработки
        self.snapshot_queue = queue.Queue()
        self.last_snapshot_label = None
        
        # Флаг для остановки рабочего потока
        self.worker_running = True
        
        # Создать UI
        self._create_ui()
        
        # Запустить рабочий поток
        self.worker_thread = threading.Thread(target=self._snapshot_worker, daemon=True)
        self.worker_thread.start()
        
        self.logger.info("✅ GUI инициализирована v3.6 (резкие скачки + близость к эталону)")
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
                filename = f"{self.config['snapshots_dir']}/snapshot_{timestamp}_layer{layer}.jpg"
                
                cv2.imwrite(filename, frame)
                self.log_message(f"✅ Снимок сохранен: {filename}")
                
                # Показать снимок справа
                self.root.after(0, lambda f=frame: self._display_snapshot_safe(f))
                
                # Анализировать
                self.log_message("🔍 Анализирую...")
                result = self.monitor.analyze_layer_image(filename, layer)
                
                if result['success']:
                    condition = result['condition']
                    
                    def update_ui():
                        emoji_map = {
                            NozzleCondition.CLEAN: "✅",
                            NozzleCondition.MINOR_BUILDUP: "⚠️",
                            NozzleCondition.MODERATE_BUILDUP: "🔴",
                            NozzleCondition.SEVERE_BUILDUP: "🚨",
                            NozzleCondition.ERROR: "❌",
                        }
                        
                        emoji = emoji_map.get(condition, "❓")
                        self.status_var.set(f"{emoji} {condition.name}")
                        self.metric_var.set(f"{result['difference_metric']:.1f}%")
                        self.recommendation_var.set(result['recommendation'])
                        
                        color_map = {
                            NozzleCondition.CLEAN: "green",
                            NozzleCondition.MINOR_BUILDUP: "orange",
                            NozzleCondition.MODERATE_BUILDUP: "red",
                            NozzleCondition.SEVERE_BUILDUP: "darkred",
                            NozzleCondition.ERROR: "gray",
                        }
                        
                        self.status_label.config(foreground=color_map.get(condition, "black"))
                        
                        self.log_message(f"✅ Слой {layer}: {condition.name} | "
                                        f"Метрика: {result['difference_metric']:.1f}%")
                        
                        # АВТОПЕРЕХОД НА СЛОЙ
                        self.auto_next_layer()
                    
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
            frame_resized = cv2.resize(frame, (350, 280))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)
            
            self.last_snapshot_label.config(image=photo)
            self.last_snapshot_label.image = photo
        except Exception as e:
            self.log_message(f"❌ Ошибка при отображении снимка: {e}")
    
    # ========== НОВОЕ v3.6: Методы для новой логики ==========
    
    def _detect_nozzle_in_frame(self, frame):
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
            
            if area < 50:
                return 0
            
            return area
        
        except Exception as e:
            return 0
    
    def _load_reference_nozzle_size(self):
        """Загрузить размер эталонного экструдера"""
        try:
            ref_path = self.config.get('reference_image')
            if not os.path.exists(ref_path):
                self.log_message(f"⚠️  Эталонное изображение не найдено: {ref_path}")
                self.reference_nozzle_size = None
                return
            
            ref_image = cv2.imread(ref_path)
            if ref_image is None:
                self.log_message(f"⚠️  Не удалось загрузить эталон: {ref_path}")
                self.reference_nozzle_size = None
                return
            
            self.reference_nozzle_size = self._detect_nozzle_in_frame(ref_image)
            
            if self.reference_nozzle_size > 0:
                self.log_message(f"📏 Эталонный размер: {self.reference_nozzle_size:.0f} px")
            else:
                self.log_message(f"⚠️  Не удалось обнаружить экструдер в эталоне")
                self.reference_nozzle_size = None
        
        except Exception as e:
            self.log_message(f"❌ Ошибка загрузки эталона: {e}")
            self.reference_nozzle_size = None
    
    def _analyze_nozzle_movement(self):
        """НОВОЕ v3.6: Анализ движения по резким скачкам
        
        Логика:
        1. Резкий скачек (размер > 1.3x) → ПРИБЛИЖЕНИЕ НАЧИНАЕТСЯ!
        2. Размер близко к эталону (±10%) → СНИМАЕМ!
        3. Уменьшение размера → ОТЪЕЗД
        """
        
        if self.current_nozzle_size == 0:
            return None
        
        # ===== ФАЗА 1: ОБНАРУЖИТЬ РЕЗКИЙ СКАЧЕК =====
        if self.prev_nozzle_size is not None and self.prev_nozzle_size > 0:
            jump_ratio = self.current_nozzle_size / self.prev_nozzle_size
            
            # РЕЗКИЙ СКАЧЕК? (размер вырос на 30% за один кадр)
            if jump_ratio > self.size_jump_threshold:
                self.in_approaching_phase = True
                self.max_size_detected = self.current_nozzle_size
                self.snapshot_attempted = False
                self.log_message(f"🚀 РЕЗКИЙ СКАЧЕК! {self.prev_nozzle_size:.0f} → {self.current_nozzle_size:.0f} "
                               f"({jump_ratio:.2f}x)")
                return "APPROACHING"
            
            # УМЕНЬШЕНИЕ? (размер упал)
            if self.current_nozzle_size < self.prev_nozzle_size:
                self.in_approaching_phase = False
                self.log_message(f"📉 Уменьшение размера: {self.prev_nozzle_size:.0f} → {self.current_nozzle_size:.0f}")
                return "RECEDING"
            
            # СТОИТ НА МЕСТЕ?
            if abs(self.current_nozzle_size - self.prev_nozzle_size) <= self.prev_nozzle_size * 0.05:
                return "STATIONARY"
        
        return None
    
    def _should_take_snapshot(self):
        """НОВОЕ v3.6: Проверить, нужно ли снимать
        
        Условия:
        1. Мы в фазе приближения
        2. Еще не пытались снимать на этом приближении
        3. Размер близок к эталону (±10%)
        """
        
        if not self.in_approaching_phase or self.snapshot_attempted:
            return False
        
        if self.reference_nozzle_size is None or self.reference_nozzle_size == 0:
            return False
        
        # Размер в допустимом диапазоне?
        min_size = self.reference_nozzle_size * (1 - self.size_tolerance)
        max_size = self.reference_nozzle_size * (1 + self.size_tolerance)
        
        is_close_to_reference = min_size <= self.current_nozzle_size <= max_size
        
        if is_close_to_reference:
            percent_diff = abs(self.current_nozzle_size - self.reference_nozzle_size) / self.reference_nozzle_size * 100
            self.log_message(f"🎯 БЛИЗКО К ЭТАЛОНУ! Размер: {self.current_nozzle_size:.0f} px "
                           f"(эталон: {self.reference_nozzle_size:.0f}, разница: {percent_diff:.1f}%)")
            return True
        
        return False
    
    def _create_ui(self):
        """Создать интерфейс"""
        
        # ЗАГОЛОВОК
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill=tk.X, padx=20, pady=20)
        
        title_label = ttk.Label(
            header_frame,
            text="🎬 Nozzle Monitor v3.6",
            font=("Arial", 28, "bold")
        )
        title_label.pack(side=tk.LEFT)
        
        subtitle_label = ttk.Label(
            header_frame,
            text="Резкие скачки + близость к эталону = идеальные снимки!"
        )
        subtitle_label.pack(side=tk.LEFT, padx=20)
        
        # ОСНОВНОЙ КОНТЕНТ
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # ЛЕВАЯ СТОРОНА
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        # Видеопоток
        video_frame = ttk.LabelFrame(left_frame, text="📹 Видеопоток", padding=10)
        video_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        self.video_label = ttk.Label(video_frame, background="black")
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        # Управление
        control_frame = ttk.LabelFrame(left_frame, text="⚙️  Управление", padding=15)
        control_frame.pack(fill=tk.X)
        
        ttk.Button(
            control_frame,
            text="🎥 Выбрать камеру",
            command=self.open_camera_selector,
            width=20
        ).pack(fill=tk.X, pady=5)
        
        self.video_btn = ttk.Button(
            control_frame,
            text="▶️  Видео",
            command=self.toggle_video,
            width=20
        )
        self.video_btn.pack(fill=tk.X, pady=5)
        
        self.auto_snap_btn = ttk.Button(
            control_frame,
            text="🤖 Автоснимок OFF",
            command=self.toggle_auto_snap,
            width=20
        )
        self.auto_snap_btn.pack(fill=tk.X, pady=5)
        
        ttk.Button(
            control_frame,
            text="📸 Снять снимок",
            command=self.capture_snapshot_manual,
            width=20
        ).pack(fill=tk.X, pady=5)
        
        ttk.Button(
            control_frame,
            text="📊 Статистика",
            command=self.show_statistics,
            width=20
        ).pack(fill=tk.X, pady=5)
        
        # ПРАВАЯ СТОРОНА
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))
        
        # ИНФОРМАЦИЯ
        info_frame = ttk.LabelFrame(right_frame, text="ℹ️  Информация", padding=15)
        info_frame.pack(fill=tk.X, pady=(0, 20))
        
        ttk.Label(info_frame, text="Камера:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.camera_var = tk.StringVar(value=str(self.camera_index))
        ttk.Label(info_frame, textvariable=self.camera_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Автоснимок:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.autosnap_status_var = tk.StringVar(value="❌ OFF")
        self.autosnap_label = ttk.Label(info_frame, textvariable=self.autosnap_status_var, font=("Arial", 12))
        self.autosnap_label.pack(anchor=tk.W, pady=(0, 10))
        
        # НОВОЕ v3.6: Показывать параметры
        ttk.Label(info_frame, text="Размер эталона:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.ref_size_var = tk.StringVar(value="—")
        ttk.Label(info_frame, textvariable=self.ref_size_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Размер текущий:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.cur_size_var = tk.StringVar(value="—")
        ttk.Label(info_frame, textvariable=self.cur_size_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Максимум достигнут:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.max_size_var = tk.StringVar(value="—")
        ttk.Label(info_frame, textvariable=self.max_size_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Фаза:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.phase_var = tk.StringVar(value="—")
        ttk.Label(info_frame, textvariable=self.phase_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Текущий слой:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.layer_var = tk.StringVar(value="0")
        ttk.Label(info_frame, textvariable=self.layer_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Состояние:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.status_var = tk.StringVar(value="Нет данных")
        self.status_label = ttk.Label(info_frame, textvariable=self.status_var, font=("Arial", 12))
        self.status_label.pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Метрика:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.metric_var = tk.StringVar(value="—")
        ttk.Label(info_frame, textvariable=self.metric_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        ttk.Label(info_frame, text="Рекомендация:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.recommendation_var = tk.StringVar(value="—")
        self.recommendation_label = ttk.Label(
            info_frame,
            textvariable=self.recommendation_var,
            font=("Arial", 10),
            wraplength=350,
            justify=tk.LEFT
        )
        self.recommendation_label.pack(anchor=tk.W, pady=(0, 10))
        
        # СНИМОК
        snapshot_frame = ttk.LabelFrame(right_frame, text="📸 Последний снимок", padding=10)
        snapshot_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        self.last_snapshot_label = ttk.Label(snapshot_frame, background="black")
        self.last_snapshot_label.pack(fill=tk.BOTH, expand=True)
        
        # ЛОГ
        log_frame = ttk.LabelFrame(right_frame, text="📝 Лог", padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(log_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.log_text = tk.Text(
            log_frame,
            height=8,
            width=40,
            bg='#2e2e2e',
            fg='#00ff00',
            font=("Courier", 9),
            yscrollcommand=scrollbar.set
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.log_text.yview)
        
        # НИЖНЯЯ СТРОКА
        footer_frame = ttk.Frame(self.root)
        footer_frame.pack(fill=tk.X, padx=20, pady=20)
        
        ttk.Button(
            footer_frame,
            text="❌ Выход",
            command=self.quit_app,
            width=20
        ).pack(side=tk.RIGHT)
        
        self.status_bar = ttk.Label(
            footer_frame,
            text="✅ Готово (v3.6 - резкие скачки + близость)",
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
            
            self.auto_snap_btn.config(text="🤖 Автоснимок ON")
            self.autosnap_status_var.set("✅ ON")
            self.autosnap_label.config(foreground="green")
            self.log_message("🤖 Автоснимок ВКЛЮЧЕН v3.6 - резкие скачки + близость к эталону!")
            self.motion_cooldown = 0
        else:
            self.auto_snap_btn.config(text="🤖 Автоснимок OFF")
            self.autosnap_status_var.set("❌ OFF")
            self.autosnap_label.config(foreground="red")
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
        """НОВОЕ v3.6: Видеопоток с логикой резких скачков"""
        
        if not self.video_running:
            blank = Image.new('RGB', (400, 300), color='black')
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
                # НОВОЕ v3.6: Логика со скачками и близостью
                if self.auto_snap_enabled and self.reference_nozzle_size is not None:
                    self.motion_cooldown -= 0.03
                    
                    # Определить размер в текущем кадре
                    self.current_nozzle_size = self._detect_nozzle_in_frame(frame)
                    
                    # Обновить UI
                    if self.current_nozzle_size > 0:
                        self.cur_size_var.set(f"{self.current_nozzle_size:.0f} px")
                    else:
                        self.cur_size_var.set("—")
                    
                    if self.reference_nozzle_size > 0:
                        self.ref_size_var.set(f"{self.reference_nozzle_size:.0f} px")
                    
                    if self.max_size_detected > 0:
                        self.max_size_var.set(f"{self.max_size_detected:.0f} px")
                    
                    # АНАЛИЗИРОВАТЬ ДВИЖЕНИЕ
                    phase = self._analyze_nozzle_movement()
                    
                    if phase:
                        self.phase_var.set(phase)
                    
                    # ПРОВЕРИТЬ УСЛОВИЯ ДЛЯ СНИМКА
                    if self._should_take_snapshot() and self.motion_cooldown <= 0:
                        self.log_message(f"📸 СНИМАЮ! (размер близок к эталону)")
                        self.snapshot_queue.put((frame.copy(), self.layer_number))
                        self.motion_cooldown = self.motion_cooldown_time
                        self.snapshot_attempted = True
                    
                    # Запомнить размер
                    self.prev_nozzle_size = self.current_nozzle_size
                
                # Масштабировать и вывести
                frame = cv2.resize(frame, (400, 300))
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
        if self.video_running:
            ret, frame = self.cap.read()
            if ret:
                self.log_message("📸 Снимок инициирован...")
                self.snapshot_queue.put((frame.copy(), self.layer_number))
        else:
            self.log_message("❌ Включите видео для снимка")
    
    def auto_next_layer(self):
        """Автопереход на новый слой"""
        self.layer_number += 1
        self.layer_var.set(str(self.layer_number))
        
        # Сброс метрики
        self.status_var.set("Нет данных")
        self.metric_var.set("—")
        self.recommendation_var.set("—")
        
        # Сброс параметров
        self.prev_nozzle_size = None
        self.current_nozzle_size = None
        self.max_size_detected = 0
        self.in_approaching_phase = False
        self.snapshot_attempted = False
        
        self.cur_size_var.set("—")
        self.max_size_var.set("—")
        self.phase_var.set("—")
        
        self.log_message(f"➡️  АВТОПЕРЕХОД на слой {self.layer_number}")
    
    def show_statistics(self):
        """Показать статистику"""
        stats = self.monitor.get_statistics()
        
        message = f"""
СТАТИСТИКА МОНИТОРА
{'='*50}

Всего слоев: {stats['total_layers_analyzed']}
Успешных анализов: {stats['success_rate']:.1f}%

Чистых слоев: {stats['clean_layers']}
Минорное: {stats['minor_buildup_layers']}
Умеренное: {stats['moderate_buildup_layers']}
Критическое: {stats['severe_buildup_layers']}

Тренд: {stats['current_trend']}
        """
        
        messagebox.showinfo("Статистика", message)
        self.log_message("📊 Статистика показана")
    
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
