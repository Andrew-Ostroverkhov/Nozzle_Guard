#!/usr/bin/env python3
"""
test_monitor.py - правильный способ тестировать LayerNozzleMonitor
"""

import os
from pathlib import Path
from nozzle_monitor_layer_based import LayerNozzleMonitor, NozzleCondition

def test_monitor():
    """Тестировать монитор сопла"""
    
    print("\n" + "="*70)
    print("🎬 ТЕСТИРОВАНИЕ МОНИТОРА СОПЛА")
    print("="*70)
    
    # ШАГ 1: Проверить эталонное изображение
    reference_image = 'reference_nozzle_cam2.jpg'
    
    if not os.path.exists(reference_image):
        print(f"\n❌ ОШИБКА: Эталонное изображение не найдено!")
        print(f"   Ищем: {os.path.abspath(reference_image)}")
        print(f"\n💡 Решение: Сначала запустите quick_camera_fix.py чтобы создать эталон")
        return
    
    print(f"\n✅ Эталонное изображение найдено: {reference_image}")
    
    # ШАГ 2: Создать монитор БЕЗ Telegram (для простоты)
    print("\n🔧 Инициализирую монитор...")
    
    try:
        monitor = LayerNozzleMonitor(
            reference_image_path=reference_image,
            # БЕЗ Telegram - просто локальный анализ
            telegram_token=None,
            telegram_chat_id=None,
            config={
                'send_telegram': False,  # Отключить Telegram
                'minor_buildup_area': 300,
                'moderate_buildup_area': 800,
                'severe_buildup_area': 1500,
            }
        )
        print("✅ Монитор инициализирован")
    except Exception as e:
        print(f"❌ Ошибка инициализации: {e}")
        return
    
    # ШАГ 3: Анализировать ЭТАЛОННОЕ изображение
    print(f"\n📸 Анализирую эталонное изображение...")
    
    result = monitor.analyze_layer_image(reference_image, layer_number=0)
    
    if result['success']:
        print(f"✅ Анализ успешен")
        print(f"   Состояние: {result['condition'].name}")
        print(f"   Метрика: {result['difference_metric']:.1f}%")
        print(f"   Площадь: {result['anomaly_area']:.0f} px")
        print(f"   Время обработки: {result['processing_time_ms']:.1f} мс")
        print(f"   Рекомендация: {result['recommendation']}")
    else:
        print(f"❌ Ошибка анализа: {result.get('error', 'Unknown')}")
        return
    
    # ШАГ 4: Найти другие тестовые изображения
    print(f"\n🔍 Ищу другие изображения для анализа...")
    
    test_images = []
    
    # Ищем все JPG файлы
    for file in Path('.').glob('*.jpg'):
        if file.name != reference_image:  # Не анализировать эталон снова
            test_images.append(file.name)
    
    for file in Path('.').glob('*.png'):
        test_images.append(file.name)
    
    if not test_images:
        print(f"⚠️  Других изображений не найдено")
        print(f"   Создайте новое изображение с камеры:")
        print(f"   python quick_camera_fix.py  ->  сохранит test_camera_2_best.jpg")
        print(f"\n📋 Что дальше:")
        print(f"   1. Запустите quick_camera_fix.py")
        print(f"   2. Выберите камеру 2")
        print(f"   3. Добавьте свет на сопло если нужно")
        print(f"   4. Файл test_camera_2_best.jpg будет создан")
        print(f"   5. Запустите test_monitor.py снова")
    else:
        print(f"✅ Найдено {len(test_images)} изображений: {test_images}")
        
        # Анализировать каждое
        print(f"\n{'='*70}")
        print("АНАЛИЗ ИЗОБРАЖЕНИЙ")
        print(f"{'='*70}\n")
        
        for i, test_image in enumerate(test_images, 1):
            print(f"📸 [{i}/{len(test_images)}] {test_image}")
            
            result = monitor.analyze_layer_image(test_image, layer_number=i)
            
            if result['success']:
                condition = result['condition']
                
                # Раскраска в зависимости от состояния
                emoji = {
                    NozzleCondition.CLEAN: "✅",
                    NozzleCondition.MINOR_BUILDUP: "⚠️",
                    NozzleCondition.MODERATE_BUILDUP: "🔴",
                    NozzleCondition.SEVERE_BUILDUP: "🚨",
                    NozzleCondition.ERROR: "❌",
                }.get(condition, "❓")
                
                print(f"   {emoji} Состояние: {condition.name}")
                print(f"   📊 Метрика: {result['difference_metric']:.1f}%")
                print(f"   📐 Площадь: {result['anomaly_area']:.0f} px")
                print(f"   🎯 Деформация: {result['max_eccentricity']:.2f}")
                print(f"   💡 {result['recommendation']}")
                print()
            else:
                print(f"   ❌ Ошибка: {result.get('error', 'Unknown')}")
                print()
    
    # ШАГ 5: Вывести статистику
    print(f"\n{'='*70}")
    monitor.print_statistics()


if __name__ == '__main__':
    test_monitor()
