"""
Система мониторинга сопла между слоями печати 3D-принтера
Версия: 2.1 (Layer-based monitoring)

Особенности:
- Анализ одного снимка между слоями (не видеопоток!)
- Автоматические уведомления в Telegram при аномалиях
- Интеграция с OctoPrint webhook'ами
- Быстрое принятие решения (< 1 сек на кадр)
- Статистика по слоям
"""

import cv2
import numpy as np
import requests
import json
import time
import logging
import os
from enum import Enum
from datetime import datetime
from collections import deque
from typing import Dict, Tuple, Optional, List


class NozzleCondition(Enum):
    """Состояние сопла на момент фотографии"""
    CLEAN = 1          # Чистое, идеально
    MINOR_BUILDUP = 2  # Небольшое нарастание (можно продолжать)
    MODERATE_BUILDUP = 3  # Умеренное нарастание (требует внимания)
    SEVERE_BUILDUP = 4 # Критическое нарастание (нужна остановка)
    ERROR = 5          # Ошибка анализа


class LayerNozzleMonitor:
    """
    Монитор сопла для снимков между слоями печати
    Интегрируется с OctoPrint через webhook'и
    """
    
    def __init__(self, reference_image_path: str, 
                 telegram_token: Optional[str] = None,
                 telegram_chat_id: Optional[str] = None,
                 config: Optional[Dict] = None):
        """
        Инициализация монитора для анализа между слоями
        
        Args:
            reference_image_path: путь к эталонному изображению чистого сопла
            telegram_token: токен Telegram бота (опционально)
            telegram_chat_id: ID чата для уведомлений (опционально)
            config: словарь с параметрами конфигурации
        """
        
        # Параметры конфигурации
        self.config = {
            # MOG2 для фоновой модели
            'use_mog2': False,  # ❌ Не используем для одного кадра!
            
            # Анализ контуров (оптимизирован для одного кадра)
            'min_contour_area': 100,
            'max_contour_area': 5000,
            'circularity_threshold': 0.3,
            
            # Морфология
            'blur_kernel': (5, 5),
            'morph_kernel': (3, 3),
            'morph_iterations': 2,
            
            # Пороги для классификации (для одного кадра)
            'minor_buildup_area': 300,      # Малое нарастание
            'moderate_buildup_area': 800,   # Умеренное
            'severe_buildup_area': 1500,    # Критическое
            
            # Эксцентричность для детектирования деформации
            'max_eccentricity': 0.8,  # Выше = деформировано
            
            # История слоев
            'history_length': 50,  # Хранить последние 50 слоев
            
            # Telegram
            'send_telegram': True,
            'notify_on_condition': [
                NozzleCondition.MODERATE_BUILDUP,
                NozzleCondition.SEVERE_BUILDUP,
                NozzleCondition.ERROR
            ],
        }
        
        if config:
            self.config.update(config)
        
        # Загрузка эталонного изображения
        self.reference_image = cv2.imread(reference_image_path)
        if self.reference_image is None:
            raise FileNotFoundError(f"Эталонное изображение не найдено: {reference_image_path}")
        
        # Подготовка эталона
        self.ref_gray = cv2.cvtColor(self.reference_image, cv2.COLOR_BGR2GRAY)
        self.ref_gray = cv2.GaussianBlur(self.ref_gray, self.config['blur_kernel'], 0)
        
        # Gradients эталона для сравнения
        self.ref_grad_x = cv2.Sobel(self.ref_gray, cv2.CV_32F, 1, 0, ksize=3)
        self.ref_grad_y = cv2.Sobel(self.ref_gray, cv2.CV_32F, 0, 1, ksize=3)
        self.ref_edges = cv2.Canny(self.ref_gray, 50, 150)
        
        # Telegram
        self.telegram_token = telegram_token
        self.telegram_chat_id = telegram_chat_id
        
        # История слоев
        self.layer_history = deque(maxlen=self.config['history_length'])
        self.current_layer = 0
        self.last_condition = NozzleCondition.CLEAN
        self.condition_sequence = []  # Последовательность состояний
        
        # Статистика
        self.stats = {
            'total_layers_analyzed': 0,
            'clean_layers': 0,
            'minor_buildup_layers': 0,
            'moderate_buildup_layers': 0,
            'severe_buildup_layers': 0,
            'error_layers': 0,
            'alerts_sent': 0,
            'avg_processing_time_ms': 0,
        }
        
        # Логирование
        self._setup_logging()
        self.logger.info("Монитор сопла между слоями инициализирован")
        self.logger.info(f"Эталонное изображение: {reference_image_path}")
    
    def _setup_logging(self):
        """Инициализация логирования"""
        self.logger = logging.getLogger('LayerNozzleMonitor')
        self.logger.setLevel(logging.INFO)
        
        if not self.logger.handlers:
            os.makedirs('logs', exist_ok=True)  # Создать папку если её нет
            handler = logging.FileHandler('logs/layer_monitor.log')
            formatter = logging.Formatter(
                '%(asctime)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
    
    def _extract_nozzle_region(self, image: np.ndarray) -> Tuple[np.ndarray, Tuple[int, int, int, int]]:
        """
        Извлечение региона сопла из изображения
        Пытается найти сопло автоматически или использовать статический ROI
        
        Returns:
            (crop, (x, y, w, h)) - вырезанный регион сопла и его координаты
        """
        h, w = image.shape[:2]
        
        # Статический ROI (сопло обычно в центре-нижней части)
        # Адаптируется к размеру изображения
        roi_w = int(w * 0.3)  # 30% ширины
        roi_h = int(h * 0.3)  # 30% высоты
        roi_x = (w - roi_w) // 2  # По центру X
        roi_y = int(h * 0.6)  # В нижней части
        
        crop = image[roi_y:roi_y+roi_h, roi_x:roi_x+roi_w]
        
        return crop, (roi_x, roi_y, roi_w, roi_h)
    
    def _calculate_difference_metric(self, current_gray: np.ndarray) -> float:
        """
        Вычисление метрики различия между текущим кадром и эталоном
        Использует градиенты и edges для устойчивости к освещению
        
        Returns:
            float: метрика различия (0-100), где 0 = идентично, 100 = очень отличается
        """
        
        # Нормализовать размеры если нужно
        if current_gray.shape != self.ref_gray.shape:
            current_gray = cv2.resize(current_gray, 
                                     (self.ref_gray.shape[1], self.ref_gray.shape[0]))
        
        # Метрика 1: Структурное сходство края (более устойчиво к свету)
        current_edges = cv2.Canny(current_gray, 50, 150)
        edge_diff = cv2.matchTemplate(current_edges, self.ref_edges, cv2.TM_CCOEFF)
        edge_metric = float(np.mean(edge_diff))
        
        # Метрика 2: Разница в градиентах
        grad_x = cv2.Sobel(current_gray, cv2.CV_32F, 1, 0, ksize=3)
        grad_y = cv2.Sobel(current_gray, cv2.CV_32F, 0, 1, ksize=3)
        
        grad_diff = np.sqrt(
            np.mean((grad_x - self.ref_grad_x) ** 2) + 
            np.mean((grad_y - self.ref_grad_y) ** 2)
        )
        
        # Метрика 3: Простое различие пикселей
        pixel_diff = np.mean(np.abs(current_gray.astype(float) - 
                                    self.ref_gray.astype(float)))
        
        # Комбинированная метрика
        # Нормализуем и взвешиваем
        combined = (
            0.4 * (pixel_diff / 255.0) * 100 +  # 0-100
            0.4 * (grad_diff / 50.0) * 100 +     # 0-100
            0.2 * edge_metric                     # 0-100
        )
        
        return max(0, min(100, combined))  # Ограничить 0-100
    
    def _analyze_contours(self, mask: np.ndarray) -> Tuple[List[Dict], float]:
        """
        Анализ контуров в маске различий
        
        Returns:
            (features_list, total_anomaly_area)
        """
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, 
                                       cv2.CHAIN_APPROX_SIMPLE)
        
        valid_features = []
        total_area = 0
        
        for contour in contours:
            area = cv2.contourArea(contour)
            
            # Фильтрация по размеру
            if not (self.config['min_contour_area'] < area < 
                   self.config['max_contour_area']):
                continue
            
            perimeter = cv2.arcLength(contour, True)
            if perimeter == 0:
                continue
            
            # Округлость
            circularity = 4 * np.pi * area / (perimeter ** 2)
            if circularity < self.config['circularity_threshold']:
                continue  # Слишком неправильная форма
            
            # Эксцентричность
            if len(contour) >= 5:
                ellipse = cv2.fitEllipse(contour)
                major, minor = ellipse[1]
                eccentricity = np.sqrt(1 - (minor / major) ** 2) if major > 0 else 0
            else:
                eccentricity = 0
            
            # Центр масс
            M = cv2.moments(contour)
            centroid = (
                int(M['m10'] / M['m00']) if M['m00'] != 0 else 0,
                int(M['m01'] / M['m00']) if M['m00'] != 0 else 0
            )
            
            valid_features.append({
                'area': area,
                'perimeter': perimeter,
                'circularity': circularity,
                'eccentricity': eccentricity,
                'centroid': centroid,
                'contour': contour
            })
            
            total_area += area
        
        return valid_features, total_area
    
    def _classify_condition(self, 
                           difference_metric: float,
                           anomaly_area: float,
                           features: List[Dict]) -> NozzleCondition:
        """
        Классификация состояния сопла на основе метрик
        
        Args:
            difference_metric: метрика различия (0-100)
            anomaly_area: общая площадь аномалий (пиксели)
            features: список характеристик контуров
        
        Returns:
            NozzleCondition: состояние сопла
        """
        
        try:
            # Логика классификации
            
            # 1. Проверка деформации (эксцентричность)
            if features:
                max_eccentricity = max(f['eccentricity'] for f in features)
                if max_eccentricity > self.config['max_eccentricity']:
                    # Сопло сильно деформировано
                    return NozzleCondition.SEVERE_BUILDUP
            
            # 2. Проверка площади аномалии
            if anomaly_area > self.config['severe_buildup_area']:
                return NozzleCondition.SEVERE_BUILDUP
            
            if anomaly_area > self.config['moderate_buildup_area']:
                return NozzleCondition.MODERATE_BUILDUP
            
            if anomaly_area > self.config['minor_buildup_area']:
                return NozzleCondition.MINOR_BUILDUP
            
            # 3. Проверка метрики различия
            if difference_metric > 70:
                return NozzleCondition.SEVERE_BUILDUP
            elif difference_metric > 50:
                return NozzleCondition.MODERATE_BUILDUP
            elif difference_metric > 20:
                return NozzleCondition.MINOR_BUILDUP
            
            # 4. Все хорошо
            return NozzleCondition.CLEAN
        
        except Exception as e:
            self.logger.error(f"Ошибка классификации: {e}")
            return NozzleCondition.ERROR
    
    def analyze_layer_image(self, image_path: str, layer_number: int = None) -> Dict:
        """
        Анализ одного снимка между слоями
        
        Args:
            image_path: путь к снимку сопла
            layer_number: номер слоя (опционально, для отслеживания)
        
        Returns:
            dict: результаты анализа с рекомендацией
        """
        
        start_time = time.time()
        
        # Загрузка изображения
        image = cv2.imread(image_path)
        if image is None:
            self.logger.error(f"Не удалось загрузить изображение: {image_path}")
            return {
                'condition': NozzleCondition.ERROR,
                'success': False,
                'error': f'Не удалось загрузить: {image_path}'
            }
        
        try:
            # Извлечение региона сопла
            nozzle_crop, roi_coords = self._extract_nozzle_region(image)
            
            # Конвертирование в серое
            gray = cv2.cvtColor(nozzle_crop, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, self.config['blur_kernel'], 0)
            
            # Вычисление метрики различия
            difference_metric = self._calculate_difference_metric(gray)
            
            # Бинаризация для контуров
            # Используем difference_metric для адаптивного порога
            threshold = int(20 + (difference_metric / 100) * 50)
            _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
            
            # Морфология
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, 
                                              self.config['morph_kernel'])
            binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel,
                                     iterations=self.config['morph_iterations'])
            
            # Анализ контуров
            features, total_area = self._analyze_contours(binary)
            
            # Классификация состояния
            condition = self._classify_condition(
                difference_metric,
                total_area,
                features
            )
            
            # Обновление слоя
            if layer_number is None:
                layer_number = self.current_layer
                self.current_layer += 1
            
            # Сохранение в историю
            layer_result = {
                'layer': layer_number,
                'timestamp': datetime.now().isoformat(),
                'image_path': image_path,
                'condition': condition,
                'difference_metric': difference_metric,
                'anomaly_area': total_area,
                'num_anomalies': len(features),
                'max_eccentricity': max((f['eccentricity'] for f in features), default=0),
            }
            
            self.layer_history.append(layer_result)
            self.last_condition = condition
            self.condition_sequence.append(condition)
            
            # Обновление статистики
            self.stats['total_layers_analyzed'] += 1
            processing_time = (time.time() - start_time) * 1000
            self.stats['avg_processing_time_ms'] = (
                (self.stats['avg_processing_time_ms'] * 
                 (self.stats['total_layers_analyzed'] - 1) + processing_time) /
                self.stats['total_layers_analyzed']
            )
            
            # Учет состояния
            if condition == NozzleCondition.CLEAN:
                self.stats['clean_layers'] += 1
            elif condition == NozzleCondition.MINOR_BUILDUP:
                self.stats['minor_buildup_layers'] += 1
            elif condition == NozzleCondition.MODERATE_BUILDUP:
                self.stats['moderate_buildup_layers'] += 1
            elif condition == NozzleCondition.SEVERE_BUILDUP:
                self.stats['severe_buildup_layers'] += 1
            elif condition == NozzleCondition.ERROR:
                self.stats['error_layers'] += 1
            
            # Отправка уведомления если нужно
            if (self.config['send_telegram'] and 
                condition in self.config['notify_on_condition']):
                self._send_telegram_alert(layer_result)
                self.stats['alerts_sent'] += 1
            
            # Логирование
            self.logger.info(
                f"Слой {layer_number}: {condition.name} | "
                f"Метрика: {difference_metric:.1f} | "
                f"Площадь: {total_area:.0f}px | "
                f"Время: {processing_time:.1f}ms"
            )
            
            return {
                'condition': condition,
                'success': True,
                'layer': layer_number,
                'timestamp': datetime.now().isoformat(),
                'difference_metric': difference_metric,
                'anomaly_area': total_area,
                'num_anomalies': len(features),
                'max_eccentricity': layer_result['max_eccentricity'],
                'processing_time_ms': processing_time,
                'recommendation': self._get_recommendation(condition)
            }
        
        except Exception as e:
            self.logger.error(f"Ошибка при анализе слоя {layer_number}: {e}", exc_info=True)
            return {
                'condition': NozzleCondition.ERROR,
                'success': False,
                'error': str(e)
            }
    
    def _get_recommendation(self, condition: NozzleCondition) -> str:
        """Получить рекомендацию на основе состояния"""
        
        recommendations = {
            NozzleCondition.CLEAN: "✅ Печать может продолжаться",
            NozzleCondition.MINOR_BUILDUP: "⚠️ Наблюдайте, пластик нарастает",
            NozzleCondition.MODERATE_BUILDUP: "🔴 Рекомендуется очистить сопло",
            NozzleCondition.SEVERE_BUILDUP: "🚨 ОСТАНОВИТЬ ПЕЧАТЬ НЕМЕДЛЕННО",
            NozzleCondition.ERROR: "❌ Ошибка анализа, проверьте камеру",
        }
        
        return recommendations.get(condition, "Неизвестное состояние")
    
    def _send_telegram_alert(self, layer_result: Dict) -> bool:
        """
        Отправить оповещение в Telegram
        
        Args:
            layer_result: результаты анализа слоя
        
        Returns:
            bool: успешно ли отправлено
        """
        
        if not self.telegram_token or not self.telegram_chat_id:
            self.logger.warning("Telegram не сконфигурирован")
            return False
        
        try:
            # Формирование сообщения
            condition = layer_result['condition']
            
            emoji = {
                NozzleCondition.MINOR_BUILDUP: "⚠️",
                NozzleCondition.MODERATE_BUILDUP: "🔴",
                NozzleCondition.SEVERE_BUILDUP: "🚨",
                NozzleCondition.ERROR: "❌",
            }.get(condition, "ℹ️")
            
            message = (
                f"{emoji} <b>Слой {layer_result['layer']}</b>\n"
                f"Статус: <b>{condition.name}</b>\n"
                f"Метрика: {layer_result['difference_metric']:.1f}%\n"
                f"Площадь пластика: {layer_result['anomaly_area']:.0f} px\n"
                f"Деформация: {layer_result['max_eccentricity']:.2f}\n"
                f"Время: {layer_result['timestamp']}"
            )
            
            # Отправка текстового сообщения
            url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
            
            response = requests.post(
                url,
                json={
                    "chat_id": self.telegram_chat_id,
                    "text": message,
                    "parse_mode": "HTML"
                },
                timeout=5
            )
            
            # Отправка фото если есть
            if response.status_code == 200 and layer_result.get('image_path'):
                try:
                    photo_url = f"https://api.telegram.org/bot{self.telegram_token}/sendPhoto"
                    with open(layer_result['image_path'], 'rb') as f:
                        requests.post(
                            photo_url,
                            data={"chat_id": self.telegram_chat_id},
                            files={"photo": f},
                            timeout=10
                        )
                except Exception as e:
                    self.logger.warning(f"Не удалось отправить фото: {e}")
            
            return response.status_code == 200
        
        except Exception as e:
            self.logger.error(f"Ошибка отправки Telegram: {e}")
            return False
    
    def get_statistics(self) -> Dict:
        """Получить статистику анализа"""
        
        total = self.stats['total_layers_analyzed']
        
        return {
            'total_layers_analyzed': total,
            'clean_layers': self.stats['clean_layers'],
            'minor_buildup_layers': self.stats['minor_buildup_layers'],
            'moderate_buildup_layers': self.stats['moderate_buildup_layers'],
            'severe_buildup_layers': self.stats['severe_buildup_layers'],
            'error_layers': self.stats['error_layers'],
            'alerts_sent': self.stats['alerts_sent'],
            'avg_processing_time_ms': self.stats['avg_processing_time_ms'],
            'success_rate': (
                (total - self.stats['error_layers']) / total * 100 
                if total > 0 else 0
            ),
            'clean_rate': (
                self.stats['clean_layers'] / total * 100 
                if total > 0 else 0
            ),
            'current_trend': self._analyze_trend()
        }
    
    def _analyze_trend(self) -> str:
        """Анализ тренда состояния сопла"""
        
        if len(self.condition_sequence) < 5:
            return "НЕДОСТАТОЧНО_ДАННЫХ"
        
        # Последние 5 состояний
        recent = self.condition_sequence[-5:]
        
        severe_count = sum(1 for c in recent if c == NozzleCondition.SEVERE_BUILDUP)
        moderate_count = sum(1 for c in recent if c == NozzleCondition.MODERATE_BUILDUP)
        
        if severe_count >= 3:
            return "КРИТИЧЕСКИЙ_ТРЕНД"
        elif moderate_count >= 4:
            return "УХУДШАЕТСЯ"
        elif all(c == NozzleCondition.CLEAN for c in recent):
            return "ОТЛИЧНОЕ_СОСТОЯНИЕ"
        elif sum(1 for c in recent if c == NozzleCondition.CLEAN) >= 4:
            return "ХОРОШЕЕ_СОСТОЯНИЕ"
        else:
            return "НЕСТАБИЛЬНОЕ"
    
    def print_statistics(self):
        """Вывод статистики"""
        stats = self.get_statistics()
        
        print("\n" + "="*70)
        print("СТАТИСТИКА МОНИТОРА СОПЛА МЕЖДУ СЛОЯМИ")
        print("="*70)
        print(f"Всего слоев проанализировано: {stats['total_layers_analyzed']}")
        print(f"Успешных анализов: {stats['success_rate']:.1f}%")
        print()
        print(f"Чистых слоев: {stats['clean_layers']} ({stats['clean_rate']:.1f}%)")
        print(f"Минорное нарастание: {stats['minor_buildup_layers']}")
        print(f"Умеренное нарастание: {stats['moderate_buildup_layers']}")
        print(f"Критическое нарастание: {stats['severe_buildup_layers']}")
        print(f"Ошибок: {stats['error_layers']}")
        print()
        print(f"Отправлено оповещений: {stats['alerts_sent']}")
        print(f"Среднее время обработки: {stats['avg_processing_time_ms']:.1f} мс")
        print()
        print(f"Тренд состояния: {stats['current_trend']}")
        print("="*70 + "\n")


# ============================================================================
# ИНТЕГРАЦИЯ С OCTOPRINT ЧЕРЕЗ WEBHOOK
# ============================================================================

def create_octoprint_webhook_handler(monitor: LayerNozzleMonitor):
    """
    Создать Flask приложение для получения webhook'ов от OctoPrint
    
    Usage:
        from flask import Flask, request
        
        app = Flask(__name__)
        webhook_handler = create_octoprint_webhook_handler(monitor)
        
        # Зарегистрировать обработчик
        app.add_url_rule('/octoprint_webhook', 'webhook', webhook_handler, methods=['POST'])
        
        # Запустить
        app.run(host='0.0.0.0', port=5001)
    """
    
    def webhook():
        """Обработчик webhook'а OctoPrint"""
        try:
            data = request.get_json()
            
            # OctoPrint отправляет событие и данные слоя
            if data.get('event') == 'LayerAnalysis':
                image_path = data.get('image_path')
                layer_number = data.get('layer', None)
                
                # Анализ снимка
                result = monitor.analyze_layer_image(image_path, layer_number)
                
                return {
                    'success': result.get('success', False),
                    'condition': result.get('condition').name if result.get('condition') else 'ERROR',
                    'recommendation': result.get('recommendation', ''),
                    'processing_time_ms': result.get('processing_time_ms', 0)
                }
            
            return {'error': 'Unknown event'}, 400
        
        except Exception as e:
            monitor.logger.error(f"Ошибка webhook'а: {e}")
            return {'error': str(e)}, 500
    
    return webhook


# ============================================================================
# ПРИМЕР ИСПОЛЬЗОВАНИЯ
# ============================================================================

if __name__ == "__main__":
    
    # Создать монитор
    monitor = LayerNozzleMonitor(
        reference_image_path='reference_nozzle.jpg',
        telegram_token='YOUR_BOT_TOKEN',
        telegram_chat_id='YOUR_CHAT_ID',
        config={
            'send_telegram': True,
            'minor_buildup_area': 300,
            'moderate_buildup_area': 800,
            'severe_buildup_area': 1500,
        }
    )
    
    # Анализ снимков между слоями (для тестирования)
    test_images = [
        'layer_1.jpg',
        'layer_2.jpg',
        'layer_3.jpg',
    ]
    
    for i, image_path in enumerate(test_images, 1):
        print(f"\nАнализ слоя {i}...")
        result = monitor.analyze_layer_image(image_path, layer_number=i)
        
        if result['success']:
            print(f"Состояние: {result['condition'].name}")
            print(f"Рекомендация: {result['recommendation']}")
            print(f"Метрика различия: {result['difference_metric']:.1f}%")
            print(f"Площадь аномалии: {result['anomaly_area']:.0f} px")
        else:
            print(f"Ошибка: {result.get('error', 'Unknown')}")
    
    # Вывести статистику
    monitor.print_statistics()
