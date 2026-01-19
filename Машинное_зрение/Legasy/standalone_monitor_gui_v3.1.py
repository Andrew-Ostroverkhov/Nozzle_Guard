#!/usr/bin/env python3
"""
standalone_monitor_gui_v3.1.py - GUI с выбором камеры и АВТОМАТИЧЕСКИМ СНИМКОМ

✨ НОВЫЕ ВОЗМОЖНОСТИ v3.1:
  🎥 Выбор конкретной камеры через окно
  👁️ Предпросмотр изображения перед выбором
  🤖 АВТОМАТИЧЕСКИЙ СНИМОК при подъезде экструдера
  📊 Обнаружение движения в видеопотоке
  🔄 ПЕРЕХОД НА НОВЫЙ СЛОЙ при снимке
  📸 СНИМОК СПРАВА БЕЗ ПРЕРЫВАНИЯ ВИДЕО
  ✅ ВИДЕО ПРОДОЛЖАЕТ ИДТИ БЕЗ ОСТАНОВКИ
"""

import os
import cv2
import time
import json
import logging
import threading
import numpy as np
from datetime import datetime
from pathlib import Path
from enum import Enum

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
    """GUI приложение для монитора сопла с автоматическим обнаружением"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("🎬 Nozzle Monitor - Монитор сопла")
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
        
        # НОВОЕ: Параметры автоснимка
        self.auto_snap_enabled = False
        self.motion_threshold = 15  # Процент изменения для обнаружения движения
        self.prev_frame = None
        self.motion_cooldown = 0  # Чтобы не снимать несколько раз подряд
        self.motion_cooldown_time = 3  # Секунды между автоснимками
        
        # НОВОЕ v3.1: Отображение последнего снимка
        self.last_snapshot_image = None
        self.last_snapshot_label = None
        
        # Создать UI
        self._create_ui()
        
        self.logger.info("✅ GUI инициализирована")
        self.log_message(f"🎥 Выбрана камера {self.camera_index}")
    
    def _load_config(self, config_file: str) -> dict:
        """Загрузить конфиг"""
        default_config = {
            'reference_image': 'reference_nozzle_cam2.jpg',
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
    
    def _create_ui(self):
        """Создать интерфейс"""
        
        # ЗАГОЛОВОК
        header_frame = ttk.Frame(self.root)
        header_frame.pack(fill=tk.X, padx=20, pady=20)
        
        title_label = ttk.Label(
            header_frame,
            text="🎬 Nozzle Monitor",
            font=("Arial", 28, "bold")
        )
        title_label.pack(side=tk.LEFT)
        
        subtitle_label = ttk.Label(
            header_frame,
            text="Мониторинг с автоснимком и переходом на новый слой"
        )
        subtitle_label.pack(side=tk.LEFT, padx=20)
        
        # ОСНОВНОЙ КОНТЕНТ - 2 КОЛОННЫ
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        # ════════════════════════════════════════════════════════════════════
        # ЛЕВАЯ СТОРОНА - ВИДЕО И УПРАВЛЕНИЕ
        # ════════════════════════════════════════════════════════════════════
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        # Видеопоток
        video_frame = ttk.LabelFrame(left_frame, text="📹 Видеопоток", padding=10)
        video_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        self.video_label = ttk.Label(video_frame, background="black")
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        # Управление под видео
        control_frame = ttk.LabelFrame(left_frame, text="⚙️  Управление", padding=15)
        control_frame.pack(fill=tk.X)
        
        # Кнопка: Выбор камеры
        self.camera_btn = ttk.Button(
            control_frame,
            text="🎥 Выбрать камеру",
            command=self.open_camera_selector,
            width=20
        )
        self.camera_btn.pack(fill=tk.X, pady=5)
        
        # Кнопка: Видео вкл/выкл
        self.video_btn = ttk.Button(
            control_frame,
            text="▶️  Видео",
            command=self.toggle_video,
            width=20
        )
        self.video_btn.pack(fill=tk.X, pady=5)
        
        # Кнопка: Автоснимок
        self.auto_snap_btn = ttk.Button(
            control_frame,
            text="🤖 Автоснимок OFF",
            command=self.toggle_auto_snap,
            width=20
        )
        self.auto_snap_btn.pack(fill=tk.X, pady=5)
        
        # Кнопка: Ручной снимок
        self.snap_btn = ttk.Button(
            control_frame,
            text="📸 Снять снимок",
            command=self.capture_snapshot,
            width=20
        )
        self.snap_btn.pack(fill=tk.X, pady=5)
        
        # Кнопка: Статистика
        ttk.Button(
            control_frame,
            text="📊 Статистика",
            command=self.show_statistics,
            width=20
        ).pack(fill=tk.X, pady=5)
        
        # ════════════════════════════════════════════════════════════════════
        # ПРАВАЯ СТОРОНА - ИНФОРМАЦИЯ, ЛОГ И СНИМОК
        # ════════════════════════════════════════════════════════════════════
        right_frame = ttk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))
        
        # БЛОК 1: ИНФОРМАЦИЯ (вверху)
        info_frame = ttk.LabelFrame(right_frame, text="ℹ️  Информация", padding=15)
        info_frame.pack(fill=tk.X, pady=(0, 20))
        
        # Камера
        ttk.Label(info_frame, text="Камера:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.camera_var = tk.StringVar(value=str(self.camera_index))
        ttk.Label(info_frame, textvariable=self.camera_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        # Статус автоснимка
        ttk.Label(info_frame, text="Автоснимок:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.autosnap_status_var = tk.StringVar(value="❌ OFF")
        self.autosnap_label = ttk.Label(info_frame, textvariable=self.autosnap_status_var, font=("Arial", 12))
        self.autosnap_label.pack(anchor=tk.W, pady=(0, 10))
        
        # Слой
        ttk.Label(info_frame, text="Текущий слой:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.layer_var = tk.StringVar(value="0")
        ttk.Label(info_frame, textvariable=self.layer_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        # Состояние
        ttk.Label(info_frame, text="Состояние:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.status_var = tk.StringVar(value="Нет данных")
        self.status_label = ttk.Label(info_frame, textvariable=self.status_var, font=("Arial", 12))
        self.status_label.pack(anchor=tk.W, pady=(0, 10))
        
        # Метрика
        ttk.Label(info_frame, text="Метрика:", font=("Arial", 10, "bold")).pack(anchor=tk.W)
        self.metric_var = tk.StringVar(value="—")
        ttk.Label(info_frame, textvariable=self.metric_var, font=("Arial", 12)).pack(anchor=tk.W, pady=(0, 10))
        
        # Рекомендация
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
        
        # БЛОК 2: ПОСЛЕДНИЙ СНИМОК (в центре)
        snapshot_frame = ttk.LabelFrame(right_frame, text="📸 Последний снимок", padding=10)
        snapshot_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        self.last_snapshot_label = ttk.Label(snapshot_frame, background="black")
        self.last_snapshot_label.pack(fill=tk.BOTH, expand=True)
        
        # БЛОК 3: ЛОГ (внизу)
        log_frame = ttk.LabelFrame(right_frame, text="📝 Лог", padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        # Text с скроллбаром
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
            command=self.root.quit,
            width=20
        ).pack(side=tk.RIGHT)
        
        self.status_bar = ttk.Label(
            footer_frame,
            text="✅ Готово",
            font=("Arial", 10)
        )
        self.status_bar.pack(side=tk.LEFT)
        
        # Запустить обновление видео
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
            self.auto_snap_btn.config(text="🤖 Автоснимок ON")
            self.autosnap_status_var.set("✅ ON")
            self.autosnap_label.config(foreground="green")
            self.log_message("🤖 Автоснимок ВКЛЮЧЕН - ищу движение экструдера...")
            self.motion_cooldown = 0
        else:
            self.auto_snap_btn.config(text="🤖 Автоснимок OFF")
            self.autosnap_status_var.set("❌ OFF")
            self.autosnap_label.config(foreground="red")
            self.log_message("🤖 Автоснимок ВЫКЛЮЧЕН")
    
    def detect_motion(self, frame):
        """Обнаружить движение в кадре"""
        if self.prev_frame is None:
            self.prev_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            return False
        
        # Текущий кадр в серый
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Вычислить разницу
        diff = cv2.absdiff(self.prev_frame, gray)
        
        # Процент изменившихся пиксельей
        changed_pixels = np.count_nonzero(diff > 30)
        total_pixels = diff.size
        change_percent = (changed_pixels / total_pixels) * 100
        
        # Сохранить текущий кадр как предыдущий
        self.prev_frame = gray
        
        # Вернуть True если много движения
        return change_percent > self.motion_threshold
    
    def open_camera_selector(self):
        """Окно выбора камеры с предпросмотром"""
        
        self.log_message("🎥 Открыто окно выбора камеры")
        
        selector = tk.Toplevel(self.root)
        selector.title("🎥 Выбор камеры")
        selector.geometry("900x600")
        selector.configure(bg='#1e1e1e')
        
        # Текущий индекс
        current_index = tk.IntVar(value=self.camera_index)
        
        # ЛЕВАЯ ЧАСТЬ: СПИСОК КАМЕР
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
        
        # Добавить 6 камер (0-5)
        for i in range(6):
            cam_list.insert(tk.END, f"Камера {i}")
        cam_list.selection_set(current_index.get())
        
        # ПРАВАЯ ЧАСТЬ: ПРЕДПРОСМОТР
        right_frame = ttk.LabelFrame(selector, text="👁️  Предпросмотр", padding=15)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Изображение предпросмотра
        self.preview_label = ttk.Label(right_frame, background="black")
        self.preview_label.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Информация о камере
        self.camera_info_var = tk.StringVar(value="Выберите камеру слева")
        info_label = ttk.Label(
            right_frame,
            textvariable=self.camera_info_var,
            font=("Arial", 10),
            wraplength=300,
            justify=tk.LEFT
        )
        info_label.pack(anchor=tk.W, pady=10)
        
        # ФУНКЦИИ
        def on_select(evt=None):
            """Выбрана камера в листе"""
            sel = cam_list.curselection()
            if not sel:
                return
            idx = sel[0]
            current_index.set(idx)
            self.root.after(100, lambda: self.preview_camera(idx))
        
        def apply_camera():
            """Применить выбранную камеру"""
            idx = current_index.get()
            self.camera_index = idx
            self.config['camera_index'] = idx
            self.camera_var.set(str(idx))
            
            # Если видео шло - переоткрыть с новой камерой
            if self.video_running and self.cap is not None:
                self.cap.release()
                self.cap = None
            
            self.log_message(f"✅ Выбрана камера {idx}")
            self.status_bar.config(text=f"✅ Камера {idx}")
            selector.destroy()
        
        def cancel():
            """Отмена"""
            self.log_message("❌ Выбор камеры отменен")
            selector.destroy()
        
        cam_list.bind("<<ListboxSelect>>", on_select)
        
        # КНОПКИ
        btn_frame = ttk.Frame(selector)
        btn_frame.pack(fill=tk.X, padx=15, pady=15)
        
        ttk.Button(
            btn_frame,
            text="✅ Выбрать",
            command=apply_camera,
            width=15
        ).pack(side=tk.RIGHT, padx=5)
        
        ttk.Button(
            btn_frame,
            text="❌ Отмена",
            command=cancel,
            width=15
        ).pack(side=tk.RIGHT, padx=5)
        
        # Первичный предпросмотр
        self.root.after(100, lambda: self.preview_camera(current_index.get()))
    
    def preview_camera(self, index):
        """Сделать кадр с камеры и показать в preview_label"""
        try:
            cap = cv2.VideoCapture(index)
            if not cap.isOpened():
                self.camera_info_var.set(f"❌ Камера {index} недоступна")
                self.preview_label.config(image="")
                self.preview_label.image = None
                return
            
            # Прогреть несколько кадров
            for _ in range(15):
                cap.read()
            
            ret, frame = cap.read()
            cap.release()
            
            if not ret or frame is None:
                self.camera_info_var.set(f"❌ Не удалось получить кадр с камеры {index}")
                self.preview_label.config(image="")
                self.preview_label.image = None
                return
            
            # Анализ кадра
            brightness = frame.mean()
            height, width, _ = frame.shape
            
            # Масштабировать до 450x340
            frame_resized = cv2.resize(frame, (450, 340))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)
            
            self.preview_label.config(image=photo)
            self.preview_label.image = photo
            
            # Информация
            quality = "✅ ОТЛИЧНОЕ" if brightness > 150 else "⚠️  ТЕМНОЕ" if brightness > 80 else "❌ ОЧЕНЬ ТЕМНОЕ"
            info_text = (
                f"✅ Камера {index} работает\n"
                f"Разрешение: {width}x{height}\n"
                f"Яркость: {brightness:.1f}\n"
                f"Качество: {quality}\n"
                f"\nРекомендация:\n"
                f"Яркость должна быть > 150\n"
                f"для четкого анализа"
            )
            self.camera_info_var.set(info_text)
        except Exception as e:
            self.camera_info_var.set(f"❌ Ошибка камеры {index}:\n{str(e)}")
            self.preview_label.config(image="")
            self.preview_label.image = None
    
    def update_video(self):
        """Обновлять видео в реальном времени"""
        
        if not self.video_running:
            # Просто показать черный экран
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
                
                # Нагреть
                for _ in range(20):
                    self.cap.read()
            
            ret, frame = self.cap.read()
            
            if ret:
                # НОВОЕ v3.1: Проверить движение если включен автоснимок
                if self.auto_snap_enabled:
                    self.motion_cooldown -= 0.03  # 30ms между кадрами
                    
                    if self.motion_cooldown <= 0 and self.detect_motion(frame):
                        self.log_message("🎯 ОБНАРУЖЕНО ДВИЖЕНИЕ! Снимаю...")
                        self.motion_cooldown = self.motion_cooldown_time
                        # Снять снимок в отдельном потоке чтобы не зависало видео
                        threading.Thread(target=self.capture_snapshot).start()
                
                # Масштабировать
                frame = cv2.resize(frame, (400, 300))
                
                # Конвертировать в RGB
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                
                # В PIL Image
                image = Image.fromarray(frame_rgb)
                
                # В PhotoImage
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
    
    def capture_snapshot(self):
        """Захватить снимок и анализировать"""
        
        try:
            self.log_message(f"📸 Захватываю снимок (камера {self.camera_index})...")
            
            cap = cv2.VideoCapture(self.camera_index)
            
            if not cap.isOpened():
                self.log_message(f"❌ Ошибка: Камера {self.camera_index} не открывается")
                return
            
            # Нагреть
            for _ in range(20):
                cap.read()
            
            ret, frame = cap.read()
            cap.release()
            
            if not ret:
                self.log_message("❌ Ошибка: Не удалось захватить кадр")
                return
            
            # Сохранить
            os.makedirs(self.config['snapshots_dir'], exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{self.config['snapshots_dir']}/snapshot_{timestamp}_layer{self.layer_number}.jpg"
            
            cv2.imwrite(filename, frame)
            self.log_message(f"✅ Снимок сохранен: {filename}")
            
            # НОВОЕ v3.1: Показать снимок справа БЕЗ ОСТАНОВКИ ВИДЕО
            self.display_snapshot(frame)
            
            # Анализировать
            self.log_message("🔍 Анализирую...")
            result = self.monitor.analyze_layer_image(filename, self.layer_number)
            
            if result['success']:
                condition = result['condition']
                
                # Обновить информацию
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
                
                # Цвет статуса
                color_map = {
                    NozzleCondition.CLEAN: "green",
                    NozzleCondition.MINOR_BUILDUP: "orange",
                    NozzleCondition.MODERATE_BUILDUP: "red",
                    NozzleCondition.SEVERE_BUILDUP: "darkred",
                    NozzleCondition.ERROR: "gray",
                }
                
                self.status_label.config(foreground=color_map.get(condition, "black"))
                
                self.log_message(f"✅ Слой {self.layer_number}: {condition.name} | "
                                f"Метрика: {result['difference_metric']:.1f}%")
                
                # НОВОЕ v3.1: ПЕРЕХОД НА НОВЫЙ СЛОЙ после анализа
                self.auto_next_layer()
            else:
                self.log_message(f"❌ Ошибка анализа: {result.get('error')}")
        
        except Exception as e:
            self.log_message(f"❌ Ошибка: {e}")
    
    def display_snapshot(self, frame):
        """НОВОЕ v3.1: Показать снимок справа в окне ℹ️ Информация"""
        try:
            # Масштабировать до 350x280
            frame_resized = cv2.resize(frame, (350, 280))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)
            
            self.last_snapshot_label.config(image=photo)
            self.last_snapshot_label.image = photo
            self.last_snapshot_image = photo
        except Exception as e:
            self.log_message(f"❌ Ошибка при отображении снимка: {e}")
    
    def auto_next_layer(self):
        """НОВОЕ v3.1: АВТОМАТИЧЕСКИЙ ПЕРЕХОД НА НОВЫЙ СЛОЙ"""
        self.layer_number += 1
        self.layer_var.set(str(self.layer_number))
        self.log_message(f"➡️  АВТОПЕРЕХОД на слой {self.layer_number}")
        
        # Очистить результаты для следующего слоя
        self.status_var.set("Нет данных")
        self.metric_var.set("—")
        self.recommendation_var.set("—")
    
    def next_layer(self):
        """Ручной переход на следующий слой"""
        self.auto_next_layer()
    
    def show_statistics(self):
        """Показать статистику"""
        
        stats = self.monitor.get_statistics()
        
        message = f"""
СТАТИСТИКА МОНИТОРА
{'='*50}

Всего слоев: {stats['total_layers_analyzed']}
Успешных анализов: {stats['success_rate']:.1f}%

Чистых слоев: {stats['clean_layers']} ({stats['clean_rate']:.1f}%)
Минорное: {stats['minor_buildup_layers']}
Умеренное: {stats['moderate_buildup_layers']}
Критическое: {stats['severe_buildup_layers']}
Ошибок: {stats['error_layers']}

Среднее время обработки: {stats['avg_processing_time_ms']:.1f} мс

Тренд: {stats['current_trend']}
        """
        
        messagebox.showinfo("Статистика", message)
        self.log_message("📊 Статистика показана")


def main():
    """Главная функция"""
    
    root = tk.Tk()
    
    # Стиль
    style = ttk.Style()
    style.theme_use('clam')
    
    # Цвета
    style.configure('TLabel', background='#1e1e1e', foreground='#ffffff')
    style.configure('TFrame', background='#1e1e1e')
    style.configure('TLabelframe', background='#1e1e1e', foreground='#ffffff')
    style.configure('TLabelframe.Label', background='#1e1e1e', foreground='#ffffff')
    style.configure('TButton', background='#2e2e2e', foreground='#ffffff')
    
    app = NozzleMonitorGUI(root)
    
    root.mainloop()


if __name__ == '__main__':
    main()
