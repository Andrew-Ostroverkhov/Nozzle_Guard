#!/usr/bin/env python3
"""
setup.py - Скрипт инициализации проекта мониторинга сопла

Этот скрипт:
1. Проверяет все файлы
2. Создает необходимые папки
3. Проверяет зависимости
4. Выводит инструкции по настройке
"""

import os
import sys
import json
from pathlib import Path


def print_header(text):
    """Красивый заголовок"""
    print(f"\n{'='*70}")
    print(f"🎬 {text}")
    print(f"{'='*70}\n")


def check_files():
    """Проверить все необходимые файлы"""
    
    print_header("ПРОВЕРКА ФАЙЛОВ")
    
    required_files = {
        'octoprint_monitor.py': '🚀 Основной скрипт',
        'nozzle_monitor_layer_based.py': '🔍 Монитор сопла',
        'quick_camera_fix.py': '🎥 Диагностика камеры',
        'test_monitor.py': '🧪 Локальное тестирование',
        'monitor_config.json': '⚙️  Конфигурация',
        'reference_nozzle_cam2.jpg': '📷 Эталонное изображение',
        'README.md': '📚 Документация',
    }
    
    all_found = True
    
    for filename, description in required_files.items():
        if os.path.exists(filename):
            print(f"✅ {description:30} {filename}")
        else:
            print(f"❌ {description:30} {filename}")
            all_found = False
    
    return all_found


def check_dependencies():
    """Проверить Python зависимости"""
    
    print_header("ПРОВЕРКА ЗАВИСИМОСТЕЙ")
    
    dependencies = {
        'cv2': 'OpenCV',
        'numpy': 'NumPy',
        'flask': 'Flask',
        'requests': 'Requests',
    }
    
    missing = []
    
    for module_name, package_name in dependencies.items():
        try:
            __import__(module_name)
            print(f"✅ {package_name:20} установлен")
        except ImportError:
            print(f"❌ {package_name:20} НЕ установлен")
            missing.append(package_name)
    
    if missing:
        print(f"\n⚠️  Установите отсутствующие пакеты:")
        print(f"   pip install {' '.join(missing)}")
        return False
    
    return True


def create_directories():
    """Создать необходимые папки"""
    
    print_header("СОЗДАНИЕ ПАПОК")
    
    directories = {
        'logs': '📝 Логирование',
        'snapshots': '📸 Снимки',
    }
    
    for dirname, description in directories.items():
        if not os.path.exists(dirname):
            os.makedirs(dirname)
            print(f"✅ {description:30} {dirname}/")
        else:
            print(f"   {description:30} {dirname}/ (уже существует)")


def check_config():
    """Проверить конфигурацию"""
    
    print_header("ПРОВЕРКА КОНФИГУРАЦИИ")
    
    config_file = 'monitor_config.json'
    
    if not os.path.exists(config_file):
        print(f"❌ {config_file} не найден")
        return False
    
    with open(config_file, 'r') as f:
        config = json.load(f)
    
    issues = []
    
    # Проверить критические поля
    critical_fields = ['reference_image', 'octoprint_url', 'octoprint_api_key']
    
    for field in critical_fields:
        if field not in config:
            issues.append(f"Отсутствует поле: {field}")
        elif field == 'octoprint_api_key' and config[field] == 'YOUR_OCTOPRINT_API_KEY':
            issues.append(f"⚠️  {field} не установлен (используется default)")
    
    if issues:
        print(f"❌ Проблемы в конфигурации:\n")
        for issue in issues:
            print(f"   • {issue}")
        return False
    else:
        print(f"✅ Конфигурация выглядит хорошо")
        print(f"   • reference_image: {config['reference_image']}")
        print(f"   • octoprint_url: {config['octoprint_url']}")
        print(f"   • camera_index: {config.get('camera_index', '?')}")
        print(f"   • snapshot_position: X={config['snapshot_position']['x']}, Y={config['snapshot_position']['y']}")
        return True


def check_reference_image():
    """Проверить эталонное изображение"""
    
    print_header("ПРОВЕРКА ЭТАЛОННОГО ИЗОБРАЖЕНИЯ")
    
    try:
        import cv2
    except ImportError:
        print("⚠️  OpenCV не установлен, пропускаю проверку")
        return False
    
    # Загрузить конфигурацию
    with open('monitor_config.json', 'r') as f:
        config = json.load(f)
    
    ref_image = config['reference_image']
    
    if not os.path.exists(ref_image):
        print(f"❌ {ref_image} не найден")
        print(f"   Решение: запустите python quick_camera_fix.py")
        return False
    
    # Проверить качество изображения
    image = cv2.imread(ref_image)
    
    if image is None:
        print(f"❌ {ref_image} не является изображением")
        return False
    
    brightness = image.mean()
    print(f"✅ {ref_image} найдено")
    print(f"   Размер: {image.shape[1]}x{image.shape[0]} пиксели")
    print(f"   Яркость: {brightness:.1f}")
    
    if brightness < 80:
        print(f"   ⚠️  ВНИМАНИЕ: Изображение ТЕМНОЕ!")
        print(f"       Решение: добавьте свет и переснимите")
        print(f"       python quick_camera_fix.py")
        return False
    
    return True


def print_next_steps():
    """Вывести следующие шаги"""
    
    print_header("СЛЕДУЮЩИЕ ШАГИ")
    
    print("1️⃣  Отредактируйте monitor_config.json:")
    print("    • octoprint_api_key - скопируйте из OctoPrint Settings > API")
    print("    • snapshot_position - установите координаты камеры")
    print("    • camera_index - если нужно (0, 1 или 2)")
    print()
    
    print("2️⃣  Если нет эталонного изображения:")
    print("    python quick_camera_fix.py")
    print("    # Выберите камеру 2, добавьте свет")
    print()
    
    print("3️⃣  Запустить сервер мониторинга:")
    print("    python octoprint_monitor.py")
    print()
    
    print("4️⃣  Проверить что работает:")
    print("    curl http://localhost:5001/health")
    print()
    
    print("5️⃣  Убедитесь что OctoPrint настроен:")
    print("    • Settings > API - скопируйте ключ")
    print("    • Webhook добавлен на http://localhost:5001/octoprint_webhook")
    print()
    
    print("📚 Полная документация в README.md")


def main():
    """Главная функция"""
    
    print("\n")
    print("╔" + "="*68 + "╗")
    print("║" + " "*68 + "║")
    print("║" + "  🎬 OCTOPRINT NOZZLE MONITOR - ИНИЦИАЛИЗАЦИЯ ПРОЕКТА".center(68) + "║")
    print("║" + " "*68 + "║")
    print("╚" + "="*68 + "╝")
    
    # Проверить файлы
    files_ok = check_files()
    
    if not files_ok:
        print("\n❌ Не все файлы найдены!")
        print("   Убедитесь что вы в правильной директории")
        return False
    
    # Создать папки
    create_directories()
    
    # Проверить зависимости
    deps_ok = check_dependencies()
    
    if not deps_ok:
        print("\n❌ Установите зависимости:")
        print("   pip install flask requests opencv-python numpy")
        return False
    
    # Проверить конфигурацию
    config_ok = check_config()
    
    # Проверить эталонное изображение
    ref_ok = check_reference_image()
    
    # Вывести следующие шаги
    print_next_steps()
    
    # Итоговый статус
    print_header("СТАТУС")
    
    if files_ok and deps_ok and config_ok and ref_ok:
        print("✅ ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ!")
        print("\n🚀 Готово к запуску:")
        print("   python octoprint_monitor.py")
        return True
    else:
        print("⚠️  ЕСТЬ ПРОБЛЕМЫ, ПРОВЕРЬТЕ ВЫШЕ")
        return False


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
