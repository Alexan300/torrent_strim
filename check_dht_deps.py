#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для проверки и установки DHT зависимостей
"""

import subprocess
import sys
import os
from pathlib import Path

def check_nodejs():
    """Проверяет установку Node.js"""
    try:
        result = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print(f"✓ Node.js установлен: {result.stdout.strip()}")
            return True
        else:
            print("✗ Node.js не найден")
            return False
    except Exception as e:
        print(f"✗ Ошибка проверки Node.js: {e}")
        return False

def check_npm():
    """Проверяет установку npm"""
    try:
        result = subprocess.run(["npm", "--version"], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print(f"✓ npm установлен: {result.stdout.strip()}")
            return True
        else:
            print("✗ npm не найден")
            return False
    except Exception as e:
        print(f"✗ Ошибка проверки npm: {e}")
        return False

def check_dht_dependencies():
    """Проверяет установку DHT зависимостей"""
    dht_dir = Path("dht_tools")
    if not dht_dir.exists():
        print("✗ Папка dht_tools не найдена")
        return False
    
    package_json = dht_dir / "package.json"
    node_modules = dht_dir / "node_modules"
    
    if not package_json.exists():
        print("✗ package.json не найден в dht_tools")
        return False
    
    if not node_modules.exists():
        print("⚠ node_modules не найден - зависимости не установлены")
        return False
    
    # Проверяем основные пакеты
    required_packages = ["bittorrent-dht", "bencode", "tweetnacl"]
    missing_packages = []
    
    for package in required_packages:
        package_dir = node_modules / package
        if not package_dir.exists():
            missing_packages.append(package)
    
    if missing_packages:
        print(f"✗ Отсутствуют пакеты: {', '.join(missing_packages)}")
        return False
    
    print("✓ Все DHT зависимости установлены")
    return True

def install_dht_dependencies():
    """Устанавливает DHT зависимости"""
    dht_dir = Path("dht_tools")
    if not dht_dir.exists():
        print("✗ Папка dht_tools не найдена")
        return False
    
    print("[*] Установка DHT зависимостей...")
    try:
        result = subprocess.run(
            ["npm", "install", "bittorrent-dht", "bencode", "tweetnacl"],
            cwd=dht_dir,
            capture_output=True,
            text=True,
            timeout=120
        )
        
        if result.returncode == 0:
            print("✓ DHT зависимости успешно установлены")
            return True
        else:
            print(f"✗ Ошибка установки: {result.stderr}")
            return False
            
    except subprocess.TimeoutExpired:
        print("✗ Таймаут установки зависимостей")
        return False
    except Exception as e:
        print(f"✗ Ошибка установки: {e}")
        return False

def create_package_json():
    """Создает package.json если его нет"""
    dht_dir = Path("dht_tools")
    package_json = dht_dir / "package.json"
    
    if package_json.exists():
        print("✓ package.json уже существует")
        return True
    
    package_content = {
        "name": "dht-tools",
        "version": "1.0.0",
        "description": "DHT tools for torrent metadata",
        "dependencies": {
            "bittorrent-dht": "^10.0.0",
            "bencode": "^2.0.2",
            "tweetnacl": "^1.0.3"
        }
    }
    
    try:
        import json
        with open(package_json, 'w', encoding='utf-8') as f:
            json.dump(package_content, f, indent=2)
        print("✓ package.json создан")
        return True
    except Exception as e:
        print(f"✗ Ошибка создания package.json: {e}")
        return False

def main():
    print("=== ПРОВЕРКА DHT ЗАВИСИМОСТЕЙ ===\n")
    
    # Проверяем Node.js
    if not check_nodejs():
        print("\n❌ Node.js не установлен!")
        print("Скачайте и установите Node.js с https://nodejs.org/")
        return 1
    
    # Проверяем npm
    if not check_npm():
        print("\n❌ npm не установлен!")
        return 1
    
    # Создаем package.json если нужно
    if not create_package_json():
        return 1
    
    # Проверяем DHT зависимости
    if not check_dht_dependencies():
        print("\n[*] Устанавливаем DHT зависимости...")
        if not install_dht_dependencies():
            print("\n❌ Не удалось установить DHT зависимости!")
            return 1
    
    print("\n=== ВСЕ ЗАВИСИМОСТИ ГОТОВЫ ===")
    print("Теперь можно запускать client0.py")
    return 0

if __name__ == "__main__":
    sys.exit(main())



