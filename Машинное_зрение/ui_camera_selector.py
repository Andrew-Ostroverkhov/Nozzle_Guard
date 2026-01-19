#!/usr/bin/env python3
"""
ui_camera_selector.py - ДИАЛОГ ВЫБОРА КАМЕРЫ
"""

import tkinter as tk
from tkinter import ttk
import cv2
import sys
import os

# Добавить текущую директорию в PATH
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

from PIL import Image, ImageTk


class CameraSelector:
    """Диалог выбора камеры с превью"""

    def __init__(self, root, gui):
        self.root = root
        self.gui = gui
        self.preview_label = None
        self.camera_info_var = None

    def open(self):
        """Открыть диалог"""
        self.gui.log_message("📷 Выбор камеры")
        selector = tk.Toplevel(self.root)
        selector.title("Выбор камеры")
        selector.geometry("900x600")
        selector.configure(bg='#1e1e1e')

        current_index = tk.IntVar(value=self.gui.camera_index)

        # ЛЕВАЯ ЧАСТЬ
        left_frame = ttk.LabelFrame(selector, text="📋 Камеры", padding=15)
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)

        ttk.Label(left_frame, text="Выберите:", font=("Arial", 10, "bold")).pack(anchor=tk.W)

        cam_list = tk.Listbox(left_frame, height=12, width=20, bg="#2e2e2e", fg="#ffffff", font=("Arial", 10))
        cam_list.pack(fill=tk.BOTH, expand=True, pady=10)

        for i in range(6):
            cam_list.insert(tk.END, f"Камера {i}")
        cam_list.selection_set(current_index.get())

        # ПРАВАЯ ЧАСТЬ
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
            self.root.after(100, lambda: self._preview_camera(idx))

        def apply_camera():
            idx = current_index.get()
            self.gui.camera_index = idx
            self.gui.config['camera_index'] = idx

            if self.gui.video_running and self.gui.cap is not None:
                self.gui.cap.release()
                self.gui.cap = None
                self.gui.video_running = False
                self.gui.video_btn.config(text="▶️ Видео")

            self.gui.log_message(f"✅ Камера {idx}")
            selector.destroy()

        def cancel():
            self.gui.log_message("❌ Отмена")
            selector.destroy()

        cam_list.bind("<<ListboxSelect>>", on_select)

        btn_frame = ttk.Frame(selector)
        btn_frame.pack(fill=tk.X, padx=15, pady=15)

        ttk.Button(btn_frame, text="✅ OK", command=apply_camera, width=15).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text="❌ Отмена", command=cancel, width=15).pack(side=tk.RIGHT, padx=5)

        self.root.after(100, lambda: self._preview_camera(current_index.get()))

    def _preview_camera(self, index):
        """Превью камеры"""
        try:
            cap = cv2.VideoCapture(index)

            if not cap.isOpened():
                self.camera_info_var.set(f"❌ Не доступна")
                self.preview_label.config(image="")
                self.preview_label.image = None
                return

            for _ in range(15):
                cap.read()

            ret, frame = cap.read()
            cap.release()

            if not ret or frame is None:
                self.camera_info_var.set(f"⚠️ Не читает")
                return

            brightness = frame.mean()
            height, width, _ = frame.shape

            frame_resized = cv2.resize(frame, (450, 340))
            frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(frame_rgb)
            photo = ImageTk.PhotoImage(image)

            self.preview_label.config(image=photo)
            self.preview_label.image = photo

            quality = "✅" if brightness > 150 else "⚠️" if brightness > 80 else "❌"
            info_text = f"Камера {index}\n{width}x{height}\nЯркость: {brightness:.0f}\n{quality} Качество"
            self.camera_info_var.set(info_text)

        except Exception as e:
            self.camera_info_var.set(f"❌ Ошибка")
