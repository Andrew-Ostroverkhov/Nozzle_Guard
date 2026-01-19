#!/usr/bin/env python3
"""
nozzle_monitor_v4_2.py - ГЛАВНЫЙ ФАЙЛ

✨ ЛОГИКА v4.2:

1️⃣ Экструдер превышает 90% → НАЧИНАЕМ СЕРИЮ (5 снимков)
2️⃣ Экструдер падает ниже 90% → ПЕРЕХОД НА НОВЫЙ СЛОЙ
3️⃣ Кнопка STOP для остановки печати (USB принтер + Cura)
4️⃣ Модульная архитектура (отдельные файлы)
"""

import tkinter as tk
from tkinter import ttk
import sys
import os

# ДОБАВИТЬ ТЕКУЩУЮ ДИРЕКТОРИЮ В PATH
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

# Теперь импортируем локальные модули
from ui_gui import NozzleMonitorGUI_v4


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

    try:
        app = NozzleMonitorGUI_v4(root)
        root.protocol("WM_DELETE_WINDOW", app.quit_app)
        root.mainloop()
    except Exception as e:
        print(f"❌ Ошибка запуска приложения: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
