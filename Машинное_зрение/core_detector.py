#!/usr/bin/env python3
"""
core_detector.py - ДЕТЕКТИРОВАНИЕ СОПЛА (ЛОГИКА ЗАХВАТА)
"""

import cv2
import numpy as np


class NozzleDetector:
    """Детектирование сопла в видео кадре"""

    def __init__(self, min_detection_size=100):
        self.min_detection_size = min_detection_size

    def detect_nozzle_size(self, frame) -> float:
        """Обнаружить размер сопла в кадре"""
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
            print(f"❌ Ошибка детектирования: {e}")
            return 0

    def calculate_size_percentage(self, current_size: float, reference_size: float) -> float:
        """Вычислить текущий размер как % от эталона"""
        if reference_size is None or reference_size == 0:
            return 0
        return (current_size / reference_size) * 100

    def is_in_capture_range(self, percentage: float, threshold: float = 90.0) -> bool:
        """Проверить находится ли в диапазоне ≥ threshold%"""
        return percentage >= threshold
