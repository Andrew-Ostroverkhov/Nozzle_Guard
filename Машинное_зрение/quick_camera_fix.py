#!/usr/bin/env python3
"""
quick_camera_fix.py - быстрая диагностика проблемы с серой картинкой
"""

import cv2
import time

def test_camera(camera_index):
    """Тестировать камеру и выдать полную диагностику"""
    
    print(f"\n{'='*60}")
    print(f"🎥 ТЕСТИРОВАНИЕ КАМЕРЫ {camera_index}")
    print(f"{'='*60}")
    
    # ШАГ 1: Открыть камеру
    cap = cv2.VideoCapture(camera_index)
    
    if not cap.isOpened():
        print(f"❌ ОШИБКА: Камера {camera_index} НЕ открывается")
        print("   Решение: Используйте другой номер камеры")
        return False
    
    print(f"✅ Камера {camera_index} открыта")
    
    # ШАГ 2: Получить параметры
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = int(cap.get(cv2.CAP_PROP_FPS))
    
    print(f"   Разрешение: {width}x{height}")
    print(f"   FPS: {fps}")
    
    # ШАГ 3: НАГРЕТЬ КАМЕРУ (КЛЮЧЕВОЙ МОМЕНТ!)
    print(f"\n🔥 Нагреваю камеру (50 кадров)...")
    
    for i in range(50):
        ret, frame = cap.read()
        if not ret:
            print(f"❌ Ошибка при чтении кадра {i}")
            cap.release()
            return False
        
        if i % 10 == 0:
            print(f"   {i+1}/50", end='\r')
    
    print("✅ Камера нагрета")
    
    # ШАГ 4: Подождать
    print("⏳ Подожди 2 сек...")
    time.sleep(2)
    
    # ШАГ 5: СНЯТЬ КАДРЫ И ПРОАНАЛИЗИРОВАТЬ
    print(f"\n📸 Снимаю 10 кадров для анализа...")
    
    frames = []
    brightnesses = []
    
    for i in range(10):
        ret, frame = cap.read()
        if ret and frame is not None:
            frames.append(frame)
            brightness = frame.mean()
            brightnesses.append(brightness)
            print(f"   Кадр {i+1}: яркость {brightness:.1f}")
    
    cap.release()
    
    if not frames:
        print("❌ Не удалось снять ни одного кадра")
        return False
    
    # ШАГ 6: АНАЛИЗИРОВАТЬ РЕЗУЛЬТАТЫ
    print(f"\n{'='*60}")
    print("📊 АНАЛИЗ РЕЗУЛЬТАТОВ:")
    print(f"{'='*60}")
    
    avg_brightness = sum(brightnesses) / len(brightnesses)
    max_brightness = max(brightnesses)
    min_brightness = min(brightnesses)
    
    print(f"Средняя яркость: {avg_brightness:.1f}")
    print(f"Максимум: {max_brightness:.1f}")
    print(f"Минимум: {min_brightness:.1f}")
    
    # ДИАГНОЗ
    print(f"\n🔍 ДИАГНОЗ:")
    
    if avg_brightness < 30:
        print(f"❌ ОЧЕНЬ ТЕМНО (средняя яркость < 30)")
        print("   Причины:")
        print("   - Плохое освещение")
        print("   - Камера направлена на темное место")
        print("   Решение: Добавьте свет (лампа, LED)")
        
    elif avg_brightness < 80:
        print(f"⚠️  ТЕМНО (средняя яркость < 80)")
        print("   Причины:")
        print("   - Недостаточно освещения")
        print("   Решение: Увеличьте свет на сопле")
        
    elif avg_brightness < 100:
        print(f"⚠️  ТУСКЛО (средняя яркость < 100)")
        print("   Картинка может быть серой")
        print("   Решение: Добавьте свет")
        
    elif avg_brightness < 150:
        print(f"⚠️  НОРМАЛЬНО, но может быть лучше (100-150)")
        print("   Это может быть причина серой картинки")
        print("   Решение: Попробуйте добавить еще свет")
        
    elif avg_brightness <= 220:
        print(f"✅ ОТЛИЧНАЯ ЯРКОСТЬ (150-220)")
        print("   Изображение должно быть четким и ярким")
        print("   Это НЕ причина серой картинки")
        
    else:
        print(f"❌ ПЕРЕЭКСПОЗИЦИЯ (> 220)")
        print("   Слишком ярко, может быть белесое изображение")
        print("   Решение: Уменьшите свет")
    
    # КОНТРАСТНОСТЬ
    best_frame = frames[brightnesses.index(max_brightness)]
    std_dev = best_frame.std()
    
    print(f"\nКонтрастность: {std_dev:.1f}")
    
    if std_dev < 5:
        print("❌ ОЧЕНЬ НИЗКИЙ КОНТРАСТ")
        print("   Изображение просто серое")
        print("   Решение: Фокус, свет, или камера неправильно")
        
    elif std_dev < 15:
        print("⚠️  НИЗКИЙ КОНТРАСТ")
        print("   Может быть причина серой картинки")
        
    else:
        print("✅ НОРМАЛЬНЫЙ КОНТРАСТ")
    
    # СОХРАНИТЬ ЛУЧШИЕ КАДРЫ
    print(f"\n{'='*60}")
    print("💾 СОХРАНЯЮ ЛУЧШИЕ КАДРЫ:")
    print(f"{'='*60}")
    
    best_frame = frames[brightnesses.index(max_brightness)]
    cv2.imwrite(f'test_camera_{camera_index}_best.jpg', best_frame)
    print(f"✅ Сохранено: test_camera_{camera_index}_best.jpg (яркость: {max_brightness:.1f})")
    
    worst_frame = frames[brightnesses.index(min_brightness)]
    cv2.imwrite(f'test_camera_{camera_index}_worst.jpg', worst_frame)
    print(f"✅ Сохранено: test_camera_{camera_index}_worst.jpg (яркость: {min_brightness:.1f})")
    
    # РЕКОМЕНДАЦИЯ
    print(f"\n{'='*60}")
    print("💡 РЕКОМЕНДАЦИЯ:")
    print(f"{'='*60}")
    
    if avg_brightness < 100:
        print("⚠️  ОСНОВНАЯ ПРОБЛЕМА: ПЛОХОЕ ОСВЕЩЕНИЕ!")
        print("Это ОЧЕНЬ ЧАСТО причина серой картинки.")
        print("\nЧТО ДЕЛАТЬ:")
        print("1. Направьте лампу на сопло")
        print("2. Используйте светодиодную ленту (LED strip)")
        print("3. Убедитесь, что свет попадает прямо на сопло")
        print("\nПосле добавления света запустите скрипт снова!")
        
    elif avg_brightness <= 220 and std_dev > 15:
        print("✅ КАМЕРА И ОСВЕЩЕНИЕ ХОРОШИЕ")
        print("   Если получаете серую картинку в анализаторе,")
        print("   проблема в другом (может быть, неправильный эталон)")
        
    else:
        print("⚠️  ЧТО-ТО НЕ ТАК")
        print("   Проверьте камеру вручную (откройте в другом приложении)")
    
    return True


def main():
    print("\n" + "="*60)
    print("🎬 ДИАГНОСТИКА КАМЕРЫ")
    print("="*60)
    
    # Сначала найти доступные камеры
    available = []
    print("\n🔍 Поиск доступных камер...")
    
    for i in range(10):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            available.append(i)
            cap.release()
    
    if not available:
        print("❌ Камеры не найдены!")
        return
    
    print(f"✅ Найдено камер: {available}")
    
    # Спросить, какую тестировать
    if len(available) == 1:
        camera_to_test = available[0]
        print(f"\nТестирую единственную камеру: {camera_to_test}")
    else:
        print(f"\nДоступные камеры: {available}")
        try:
            camera_to_test = int(input("Введите номер камеры для тестирования: "))
            if camera_to_test not in available:
                print(f"❌ Камера {camera_to_test} недоступна!")
                return
        except ValueError:
            print("❌ Неверный ввод")
            return
    
    # Тестировать
    success = test_camera(camera_to_test)
    
    if success:
        print(f"\n✅ Диагностика завершена")
        print(f"Проверьте файлы: test_camera_{camera_to_test}_*.jpg")
    else:
        print(f"\n❌ Диагностика завершена с ошибкой")


if __name__ == '__main__':
    main()
