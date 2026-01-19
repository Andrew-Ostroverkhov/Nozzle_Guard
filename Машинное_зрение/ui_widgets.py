#!/usr/bin/env python3
"""
ui/widgets.py - ПЕРЕИСПОЛЬЗУЕМЫЕ ВИДЖЕТЫ
"""

import tkinter as tk
from tkinter import ttk


def create_info_frame(parent, label_text, var, font_size=10):
    """Создать строку информации"""
    row_frame = ttk.Frame(parent)
    row_frame.pack(fill=tk.X, pady=2)

    ttk.Label(
        row_frame,
        text=label_text,
        font=("Arial", font_size, "bold"),
        width=20
    ).pack(side=tk.LEFT)

    value_label = ttk.Label(
        row_frame,
        textvariable=var,
        font=("Arial", font_size)
    )
    value_label.pack(side=tk.LEFT, padx=5)

    return value_label
