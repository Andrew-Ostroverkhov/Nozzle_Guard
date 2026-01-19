#!/usr/bin/env python3
"""
standalone_monitor.py - Независимый монитор сопла БЕЗ OctoPrint

Использование:
1. python standalone_monitor.py
2. Переместите экструдер к камере вручную (в принтере)
3. Нажмите SPACE чтобы снять снимок и анализировать
   или
   'a' для АВТОМАТИЧЕСКОГО режима (мониторит видеопоток)

Работает полностью независимо, без какого-либо подключения к OctoPrint!
"""

import os
import cv2
import time
import json
import logging
from datetime import datetime
from pathlib import Path

try:
    from nozzle_monitor_layer_based import LayerNozzleMonitor, NozzleCondition
except ImportError:
    print("❌ nozzle_monitor_layer_based.py не найден")
    exit(1)


class StandaloneNozzleMonitor:
    """Автономный монитор сопла без OctoPrint"""
    
    def __init__(self, config_file: str = 'monitor_config.json'):
        """Инициализация"""
        
        # Загрузить конфиг
        self.config = self._load_config(config_file)
        
        # Логирование
        self._setup_logging()
        
        # Инициализировать монитор
        try:
            self.monitor = LayerNozzleMonitor(
                reference_image_path=self.config['reference_image'],
                telegram_token=self.config.get('telegram_token'),
                telegram_chat_id=self.config.get('telegram_chat_id'),
                config=self.config.get('monitor_config', {})
            )
            self.logger.info("✅ Монитор сопла инициализирован")
        except Exception as e:
            self.logger.error(f"❌ Ошибка инициализации: {e}")
            raise
        
        # Состояние
        self.layer_number = 0
        self.is_running = True
        self.auto_mode = False
        
        # Для автоматического режима
        self.last_z = None
        self.camera_index = self.config.get('camera_index', 2)
    
    def _load_config(self, config_file: str) -> dict:
        """Загрузить конфиг или создать"""
        
        default_config = {
            'reference_image': 'reference_nozzle_cam2.jpg',
            'camera_index': 2,
            'telegram_token': None,
            'telegram_chat_id': None,
            'snapshots_dir': 'snapshots',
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
        
        self.logger = logging.getLogger('StandaloneMonitor')
        self.logger.setLevel(logging.INFO)
        
        if not self.logger.handlers:
            handler = logging.FileHandler('logs/standalone_monitor.log')
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
            
            # Также в консоль
            console = logging.StreamHandler()
            console.setFormatter(formatter)
            self.logger.addHandler(console)
    
    def capture_and_analyze(self):
        """Захватить кадр и анализировать"""
        
        try:
            # Захватить кадр
            cap = cv2.VideoCapture(self.camera_index)
            
            if not cap.isOpened():
                print(f"❌ Не удалось открыть камеру {self.camera_index}")
                return
            
            # Нагреть камеру
            for _ in range(20):
                cap.read()
            
            ret, frame = cap.read()
            cap.release()
            
            if not ret or frame is None:
                print("❌ Ошибка захвата кадра")
                return
            
            # Сохранить снимок
            os.makedirs(self.config['snapshots_dir'], exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{self.config['snapshots_dir']}/snapshot_{timestamp}_layer{self.layer_number}.jpg"
            
            cv2.imwrite(filename, frame)
            print(f"\n📸 Снимок: {filename}")
            
            # Анализировать
            print(f"🔍 Анализирую...")
            result = self.monitor.analyze_layer_image(filename, self.layer_number)
            
            if result['success']:
                condition = result['condition']
                
                # Красивый вывод
                emoji = {
                    NozzleCondition.CLEAN: "✅",
                    NozzleCondition.MINOR_BUILDUP: "⚠️",
                    NozzleCondition.MODERATE_BUILDUP: "🔴",
                    NozzleCondition.SEVERE_BUILDUP: "🚨",
                    NozzleCondition.ERROR: "❌",
                }.get(condition, "❓")
                
                print(f"\n{emoji} СОСТОЯНИЕ: {condition.name}")
                print(f"   Метрика: {result['difference_metric']:.1f}%")
                print(f"   Площадь: {result['anomaly_area']:.0f} px")
                print(f"   Деформация: {result['max_eccentricity']:.2f}")
                print(f"   Время: {result['processing_time_ms']:.1f} мс")
                print(f"   💡 {result['recommendation']}")
                
                self.logger.info(
                    f"Слой {self.layer_number}: {condition.name} | "
                    f"Метрика: {result['difference_metric']:.1f}% | "
                    f"Площадь: {result['anomaly_area']:.0f}px"
                )
                
                self.layer_number += 1
            else:
                print(f"❌ Ошибка: {result.get('error')}")
        
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            self.logger.error(f"Ошибка анализа: {e}")
    
    def auto_monitor(self):
        """Автоматический мониторинг видеопотока"""
        
        print("\n🎥 АВТОМАТИЧЕСКИЙ РЕЖИМ")
        print("   Мониторю видеопоток")
        print("   Нажмите 'q' для выхода")
        print("   Нажмите SPACE для снимка")
        print("   Нажмите 'z' для имитации нового слоя\n")
        
        cap = cv2.VideoCapture(self.camera_index)
        
        if not cap.isOpened():
            print(f"❌ Не удалось открыть камеру {self.camera_index}")
            return
        
        # Нагреть
        for _ in range(20):
            cap.read()
        
        frame_count = 0
        last_snapshot_time = 0
        
        while self.is_running:
            ret, frame = cap.read()
            
            if not ret:
                break
            
            frame_count += 1
            
            # Добавить инфо на экран
            cv2.putText(
                frame,
                f"Press SPACE for snapshot | z for new layer | q to quit",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
            )
            
            cv2.putText(
                frame,
                f"Layer: {self.layer_number} | Frames: {frame_count}",
                (10, 70),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2
            )
            
            # Показать видео
            cv2.imshow(f'Nozzle Monitor - Camera {self.camera_index}', frame)
            
            key = cv2.waitKey(30) & 0xFF
            
            if key == ord('q'):  # Выход
                break
            elif key == ord(' '):  # SPACE - снимок
                current_time = time.time()
                if current_time - last_snapshot_time > 1:  # Минимум 1 сек между снимками
                    # Сохранить и анализировать
                    os.makedirs(self.config['snapshots_dir'], exist_ok=True)
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    filename = f"{self.config['snapshots_dir']}/snapshot_{timestamp}_layer{self.layer_number}.jpg"
                    
                    cv2.imwrite(filename, frame)
                    print(f"\n📸 Снимок сохранен: {filename}")
                    
                    # Анализировать в отдельном потоке (чтобы видео не зависало)
                    print(f"🔍 Анализирую...")
                    result = self.monitor.analyze_layer_image(filename, self.layer_number)
                    
                    if result['success']:
                        condition = result['condition']
                        emoji = {
                            NozzleCondition.CLEAN: "✅",
                            NozzleCondition.MINOR_BUILDUP: "⚠️",
                            NozzleCondition.MODERATE_BUILDUP: "🔴",
                            NozzleCondition.SEVERE_BUILDUP: "🚨",
                            NozzleCondition.ERROR: "❌",
                        }.get(condition, "❓")
                        
                        print(f"{emoji} {condition.name} | "
                              f"Метрика: {result['difference_metric']:.1f}% | "
                              f"Площадь: {result['anomaly_area']:.0f}px")
                    
                    last_snapshot_time = current_time
            
            elif key == ord('z'):  # Новый слой
                self.layer_number += 1
                print(f"\n➡️  Переход на слой {self.layer_number}")
        
        cap.release()
        cv2.destroyAllWindows()
    
    def manual_mode(self):
        """Интерактивный режим"""
        
        print("\n" + "="*70)
        print("🎬 STANDALONE NOZZLE MONITOR - ИНТЕРАКТИВНЫЙ РЕЖИМ")
        print("="*70 + "\n")
        
        while self.is_running:
            print("\n📋 ОПЦИИ:")
            print("  1 - Снять и анализировать снимок")
            print("  2 - Автоматический мониторинг видео")
            print("  3 - Просмотреть статистику")
            print("  4 - Выход")
            print()
            
            choice = input("Выберите опцию (1-4): ").strip()
            
            if choice == '1':
                self.capture_and_analyze()
            elif choice == '2':
                self.auto_monitor()
            elif choice == '3':
                self.show_statistics()
            elif choice == '4':
                print("\n👋 До свидания!")
                self.is_running = False
            else:
                print("❌ Неверный выбор")
    
    def show_statistics(self):
        """Показать статистику"""
        
        stats = self.monitor.get_statistics()
        
        print("\n" + "="*70)
        print("📊 СТАТИСТИКА")
        print("="*70 + "\n")
        
        print(f"Всего слоев: {stats['total_layers_analyzed']}")
        print(f"Чистых: {stats['clean_layers']} ({stats['clean_rate']:.1f}%)")
        print(f"Минорное: {stats['minor_buildup_layers']}")
        print(f"Умеренное: {stats['moderate_buildup_layers']}")
        print(f"Критическое: {stats['severe_buildup_layers']}")
        print(f"Ошибок: {stats['error_layers']}")
        print(f"Среднее время: {stats['avg_processing_time_ms']:.1f} мс")
        print(f"Тренд: {stats['current_trend']}")
        print()


def main():
    """Главная функция"""
    
    print("\n")
    print("╔" + "="*68 + "╗")
    print("║" + "🎬 STANDALONE NOZZLE MONITOR (без OctoPrint)".center(68) + "║")
    print("╚" + "="*68 + "╝\n")
    
    try:
        monitor = StandaloneNozzleMonitor()
        monitor.manual_mode()
    except KeyboardInterrupt:
        print("\n\n⏹️  Остановлено")
    except Exception as e:
        print(f"\n❌ Ошибка: {e}")
        exit(1)


if __name__ == '__main__':
    main()
