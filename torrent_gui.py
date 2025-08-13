#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎬 Торрент Студия - GUI приложение
Основной файл для работы с Qt интерфейсом
"""

import sys
import os
import time
import json
import libtorrent as lt
from pathlib import Path
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QFileDialog, QMessageBox, 
    QTableWidget, QTableWidgetItem, QProgressBar, QPushButton,
    QLabel, QLineEdit, QTextEdit, QSpinBox, QCheckBox, QTabWidget
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread
from PyQt5.QtGui import QFont, QIcon
from PyQt5 import uic

# Импортируем функции из наших существующих скриптов
try:
    from client0 import make_torrent, publish_meta_to_dht, save_meta_locally
    from seeder import start_session, add_torrent_from_file, infohash_hex
    from downloader import fetch_meta_from_dht, load_meta_locally
except ImportError as e:
    print(f"⚠️ Предупреждение: Не удалось импортировать функции: {e}")
    print("Некоторые функции могут быть недоступны")


class TorrentStudioGUI(QMainWindow):
    """Основной класс GUI приложения Торрент Студия"""
    
    def __init__(self):
        super().__init__()
        
        # Загружаем UI из файла
        self.ui_file = "window.ui"
        if not os.path.exists(self.ui_file):
            QMessageBox.critical(self, "Ошибка", f"Файл {self.ui_file} не найден!")
            sys.exit(1)
        
        # Загружаем интерфейс
        uic.loadUi(self.ui_file, self)
        
        # Инициализация переменных
        self.selected_file_path = None
        self.current_session = None
        self.active_torrents = {}  # Словарь активных раздач
        self.torrent_sessions = {}  # Словарь сессий для каждого торрента
        self.update_timer = QTimer()  # Таймер для обновления статуса
        
        # Настройка интерфейса
        self.setup_ui()
        self.connect_signals()
        self.setup_timer()
        
        # Обновляем статус
        self.update_status("🟢 Готов к работе")
        
        # Устанавливаем обработчик закрытия окна
        self.closeEvent = self.handle_close_event
        
    def setup_ui(self):
        """Настройка элементов интерфейса"""
        # Устанавливаем заголовок окна
        self.setWindowTitle("🎬 Торрент Студия")
        
        # Настройка таблиц
        self.setup_tables()
        
        # Настройка начальных значений
        self.setup_default_values()
        
    def setup_tables(self):
        """Настройка таблиц в интерфейсе"""
        # Таблица активных раздач
        if hasattr(self, 'activeSeedsTable'):
            self.activeSeedsTable.setAlternatingRowColors(True)
            self.activeSeedsTable.setSelectionBehavior(QTableWidget.SelectRows)
            self.activeSeedsTable.setColumnCount(7)
            self.activeSeedsTable.setHorizontalHeaderLabels([
                "Название", "Размер", "Скорость ↓", "Скорость ↑", "Пиры", "Прогресс", "Действия"
            ])
            
        # Таблица неактивных раздач
        if hasattr(self, 'inactiveSeedsTable'):
            self.inactiveSeedsTable.setAlternatingRowColors(True)
            self.inactiveSeedsTable.setSelectionBehavior(QTableWidget.SelectRows)
            self.inactiveSeedsTable.setColumnCount(5)
            self.inactiveSeedsTable.setHorizontalHeaderLabels([
                "Название", "Размер", "Статус", "Последняя активность", "Действия"
            ])
            
        # Таблица результатов поиска
        if hasattr(self, 'searchResultsTable'):
            self.searchResultsTable.setAlternatingRowColors(True)
            self.searchResultsTable.setSelectionBehavior(QTableWidget.SelectRows)
            
        # Таблица статистики видео
        if hasattr(self, 'videoStatsTable'):
            self.videoStatsTable.setAlternatingRowColors(True)
            self.videoStatsTable.setSelectionBehavior(QTableWidget.SelectRows)
    
    def setup_default_values(self):
        """Установка значений по умолчанию"""
        # Настройки по умолчанию
        if hasattr(self, 'listenPortSpinBox'):
            self.listenPortSpinBox.setValue(6881)
        if hasattr(self, 'maxConnectionsSpinBox'):
            self.maxConnectionsSpinBox.setValue(200)
        if hasattr(self, 'dhtPortSpinBox'):
            self.dhtPortSpinBox.setValue(6882)
        if hasattr(self, 'dhtEnabledCheckBox'):
            self.dhtEnabledCheckBox.setChecked(True)
            
        # Автор по умолчанию
        if hasattr(self, 'authorEdit'):
            self.authorEdit.setText("Саша")
            
    def setup_timer(self):
        """Настройка таймера для обновления статуса"""
        self.update_timer.timeout.connect(self.update_torrent_status)
        self.update_timer.start(2000)  # Обновление каждые 2 секунды
            
    def connect_signals(self):
        """Подключение сигналов к слотам"""
        # Кнопки левого меню
        if hasattr(self, 'btnCreate'):
            self.btnCreate.clicked.connect(lambda: self.switch_page(0))
        if hasattr(self, 'btnSeeds'):
            self.btnSeeds.clicked.connect(lambda: self.switch_page(1))
        if hasattr(self, 'btnSearch'):
            self.btnSearch.clicked.connect(lambda: self.switch_page(2))
        if hasattr(self, 'btnSettings'):
            self.btnSettings.clicked.connect(lambda: self.switch_page(3))
        if hasattr(self, 'btnStats'):
            self.btnStats.clicked.connect(lambda: self.switch_page(4))
            
        # Страница создания торрента
        if hasattr(self, 'btnSelectFile'):
            self.btnSelectFile.clicked.connect(self.select_file)
        if hasattr(self, 'btnCreateTorrent'):
            self.btnCreateTorrent.clicked.connect(self.create_and_seed_torrent)
        if hasattr(self, 'btnCreateOnly'):
            self.btnCreateOnly.clicked.connect(self.create_torrent_only)
            
        # Страница раздач
        if hasattr(self, 'btnRefreshSeeds'):
            self.btnRefreshSeeds.clicked.connect(self.refresh_seeds)
            
        # Страница поиска
        if hasattr(self, 'btnSearch'):
            self.btnSearch.clicked.connect(self.search_videos)
        if hasattr(self, 'btnClearSearch'):
            self.btnClearSearch.clicked.connect(self.clear_search)
            
        # Страница настроек
        if hasattr(self, 'btnSaveSettings'):
            self.btnSaveSettings.clicked.connect(self.save_settings)
        if hasattr(self, 'btnResetSettings'):
            self.btnResetSettings.clicked.connect(self.reset_settings)
            
        # Страница статистики
        if hasattr(self, 'btnRefreshStats'):
            self.btnRefreshStats.clicked.connect(self.refresh_stats)
        if hasattr(self, 'btnExportStats'):
            self.btnExportStats.clicked.connect(self.export_stats)
            
        # Меню приложения
        if hasattr(self, 'actionExit'):
            self.actionExit.triggered.connect(self.exit_application)
        if hasattr(self, 'actionAbout'):
            self.actionAbout.triggered.connect(self.show_about)
    
    def switch_page(self, page_index):
        """Переключение между страницами"""
        if hasattr(self, 'stackedWidget'):
            self.stackedWidget.setCurrentIndex(page_index)
            self.update_status(f"📄 Переключено на страницу {page_index + 1}")
    
    def select_file(self):
        """Выбор файла для создания торрента"""
        try:
            # Открываем диалог выбора файла
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "🎬 Выберите видео файл",
                str(Path.home()),
                "Видео файлы (*.mp4 *.avi *.mov *.mkv *.wmv *.flv *.webm);;Все файлы (*.*)"
            )
            
            if file_path:
                self.selected_file_path = Path(file_path)
                self.update_file_info()
                self.update_status(f"📁 Выбран файл: {self.selected_file_path.name}")
            else:
                self.update_status("❌ Выбор файла отменен")
                
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось выбрать файл: {e}")
            self.update_status("❌ Ошибка при выборе файла")
    
    def update_file_info(self):
        """Обновление информации о выбранном файле"""
        if not self.selected_file_path or not self.selected_file_path.exists():
            return
            
        try:
            # Получаем информацию о файле
            file_size = self.selected_file_path.stat().st_size
            file_size_mb = file_size / (1024 * 1024)
            
            # Обновляем поля в интерфейсе
            if hasattr(self, 'filePathEdit'):
                self.filePathEdit.setText(str(self.selected_file_path))
                
            if hasattr(self, 'fileInfoLabel'):
                self.fileInfoLabel.setText(
                    f"📁 Файл: {self.selected_file_path.name}\n"
                    f"📏 Размер: {file_size_mb:.1f} MB\n"
                    f"📂 Путь: {self.selected_file_path.parent}"
                )
                
            # Автоматически заполняем название, если поле пустое
            if hasattr(self, 'titleEdit') and not self.titleEdit.text().strip():
                self.titleEdit.setText(self.selected_file_path.stem)
                
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось получить информацию о файле: {e}")
    
    def create_and_seed_torrent(self):
        """Создание торрента и начало раздачи"""
        if not self.selected_file_path:
            QMessageBox.warning(self, "Предупреждение", "Сначала выберите файл!")
            return
            
        try:
            self.update_status("🎬 Создание торрента и начало раздачи...")
            
            # Получаем мета-данные из интерфейса
            title = self.titleEdit.text().strip() if hasattr(self, 'titleEdit') else self.selected_file_path.stem
            author = self.authorEdit.text().strip() if hasattr(self, 'authorEdit') else "Саша"
            hashtags = self.hashtagsEdit.text().strip() if hasattr(self, 'hashtagsEdit') else ""
            description = self.descriptionEdit.toPlainText().strip() if hasattr(self, 'descriptionEdit') else ""
            
            # Создаем торрент-файл
            torrent_path, infohash = make_torrent(self.selected_file_path)
            
            # Сохраняем мета-данные локально
            meta_data = {
                "author": author,
                "title": title,
                "hashtags": hashtags,
                "description": description,
                "infohash": infohash,
                "file_size": self.selected_file_path.stat().st_size,
                "torrent_file": str(torrent_path),
                "original_file": str(self.selected_file_path),
                "created_at": time.time()
            }
            
            save_meta_locally(author, infohash, title, torrent_path)
            
            # Публикуем мета-данные в DHT
            dht_success = publish_meta_to_dht(author, infohash, title)
            
            # Запускаем раздачу
            self.start_torrent_seeding(torrent_path, meta_data)
            
            self.update_status("✅ Торрент создан и раздача начата")
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось создать торрент: {e}")
            self.update_status("❌ Ошибка при создании торрента")
    
    def create_torrent_only(self):
        """Создание только торрент-файла без раздачи"""
        if not self.selected_file_path:
            QMessageBox.warning(self, "Предупреждение", "Сначала выберите файл!")
            return
            
        try:
            self.update_status("📄 Создание торрент-файла...")
            
            # Получаем мета-данные из интерфейса
            title = self.titleEdit.text().strip() if hasattr(self, 'titleEdit') else self.selected_file_path.stem
            author = self.authorEdit.text().strip() if hasattr(self, 'authorEdit') else "Саша"
            
            # Создаем торрент-файл
            torrent_path, infohash = make_torrent(self.selected_file_path)
            
            # Сохраняем мета-данные локально
            save_meta_locally(author, infohash, title, torrent_path)
            
            QMessageBox.information(
                self, 
                "Создание торрента", 
                f"Торрент-файл создан:\n"
                f"📁 Файл: {self.selected_file_path.name}\n"
                f"📝 Название: {title}\n"
                f"👤 Автор: {author}\n"
                f"🔗 Infohash: {infohash}\n"
                f"📄 Путь: {torrent_path}"
            )
            
            self.update_status("✅ Торрент-файл создан")
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось создать торрент: {e}")
            self.update_status("❌ Ошибка при создании торрента")
    
    def start_torrent_seeding(self, torrent_path, meta_data):
        """Запуск раздачи торрента"""
        try:
            # Создаем сессию для этого торрента
            session = start_session(6881, 6891)
            
            # Добавляем торрент в сессию
            handle, torrent_info = add_torrent_from_file(
                session, 
                Path(torrent_path), 
                Path(torrent_path).parent, 
                seed=True
            )
            
            # Получаем infohash
            infohash = infohash_hex(handle)
            
            # Сохраняем информацию о раздаче
            self.active_torrents[infohash] = {
                'handle': handle,
                'session': session,
                'meta': meta_data,
                'torrent_path': torrent_path,
                'start_time': time.time()
            }
            
            self.torrent_sessions[infohash] = session
            
            self.update_status(f"🚀 Раздача запущена: {meta_data['title']}")
            
        except Exception as e:
            self.update_status(f"❌ Ошибка запуска раздачи: {e}")
    
    def refresh_seeds(self):
        """Обновление списка раздач"""
        self.update_status("🔄 Обновление списка раздач...")
        self.update_torrent_tables()
        self.update_status("✅ Список раздач обновлен")
    
    def update_torrent_tables(self):
        """Обновление таблиц раздач"""
        try:
            # Очищаем таблицы
            if hasattr(self, 'activeSeedsTable'):
                self.activeSeedsTable.setRowCount(0)
            if hasattr(self, 'inactiveSeedsTable'):
                self.inactiveSeedsTable.setRowCount(0)
            
            # Добавляем активные раздачи
            for infohash, torrent_data in self.active_torrents.items():
                self.add_torrent_to_table(torrent_data, infohash, active=True)
                
        except Exception as e:
            print(f"❌ Ошибка обновления таблиц: {e}")
    
    def add_torrent_to_table(self, torrent_data, infohash, active=True):
        """Добавление торрента в таблицу"""
        try:
            if active and hasattr(self, 'activeSeedsTable'):
                table = self.activeSeedsTable
                row = table.rowCount()
                table.insertRow(row)
                
                # Название
                title = torrent_data['meta']['title']
                table.setItem(row, 0, QTableWidgetItem(title))
                
                # Размер
                size_mb = torrent_data['meta']['file_size'] / (1024 * 1024)
                table.setItem(row, 1, QTableWidgetItem(f"{size_mb:.1f} MB"))
                
                # Скорость загрузки (пока 0 для сидера)
                table.setItem(row, 2, QTableWidgetItem("0 B/s"))
                
                # Скорость отдачи (будет обновляться)
                table.setItem(row, 3, QTableWidgetItem("0 B/s"))
                
                # Количество пиров
                table.setItem(row, 4, QTableWidgetItem("0"))
                
                # Прогресс
                progress_bar = QProgressBar()
                progress_bar.setValue(100)  # Сидер всегда 100%
                progress_bar.setMaximum(100)
                table.setCellWidget(row, 5, progress_bar)
                
                # Кнопка остановки
                stop_btn = QPushButton("Остановить")
                stop_btn.clicked.connect(lambda: self.stop_torrent(infohash))
                table.setCellWidget(row, 6, stop_btn)
                
        except Exception as e:
            print(f"❌ Ошибка добавления в таблицу: {e}")
    
    def update_torrent_status(self):
        """Обновление статуса торрентов"""
        try:
            for infohash, torrent_data in self.active_torrents.items():
                handle = torrent_data['handle']
                status = handle.status()
                
                # Обновляем информацию в таблице
                if hasattr(self, 'activeSeedsTable'):
                    for row in range(self.activeSeedsTable.rowCount()):
                        title_item = self.activeSeedsTable.item(row, 0)
                        if title_item and title_item.text() == torrent_data['meta']['title']:
                            # Обновляем скорость отдачи
                            upload_speed = self.human_readable_size(status.upload_rate)
                            self.activeSeedsTable.setItem(row, 3, QTableWidgetItem(f"{upload_speed}/s"))
                            
                            # Обновляем количество пиров
                            self.activeSeedsTable.setItem(row, 4, QTableWidgetItem(str(status.num_peers)))
                            break
                            
        except Exception as e:
            print(f"❌ Ошибка обновления статуса: {e}")
    
    def stop_torrent(self, infohash):
        """Остановка раздачи торрента"""
        try:
            if infohash in self.active_torrents:
                torrent_data = self.active_torrents[infohash]
                
                # Останавливаем сессию
                session = torrent_data['session']
                session.pause()
                
                # Удаляем из активных
                del self.active_torrents[infohash]
                
                if infohash in self.torrent_sessions:
                    del self.torrent_sessions[infohash]
                
                self.update_status(f"🛑 Раздача остановлена: {torrent_data['meta']['title']}")
                self.update_torrent_tables()
                
        except Exception as e:
            self.update_status(f"❌ Ошибка остановки раздачи: {e}")
    
    def human_readable_size(self, size_bytes):
        """Конвертация размера в человекочитаемый формат"""
        if size_bytes == 0:
            return "0 B"
        
        size_names = ["B", "KB", "MB", "GB", "TB"]
        i = 0
        while size_bytes >= 1024 and i < len(size_names) - 1:
            size_bytes /= 1024.0
            i += 1
        
        return f"{size_bytes:.1f} {size_names[i]}"
    
    def search_videos(self):
        """Поиск видео"""
        self.update_status("🔍 Поиск видео...")
        # Здесь будет логика поиска
        QMessageBox.information(self, "Поиск", "Поиск выполнен")
        self.update_status("✅ Поиск завершен")
    
    def clear_search(self):
        """Очистка результатов поиска"""
        if hasattr(self, 'searchQueryEdit'):
            self.searchQueryEdit.clear()
        if hasattr(self, 'searchAuthorEdit'):
            self.searchAuthorEdit.clear()
        if hasattr(self, 'searchHashtagsEdit'):
            self.searchHashtagsEdit.clear()
        if hasattr(self, 'searchResultsTable'):
            self.searchResultsTable.setRowCount(0)
        self.update_status("🗑️ Поиск очищен")
    
    def save_settings(self):
        """Сохранение настроек"""
        self.update_status("💾 Сохранение настроек...")
        # Здесь будет логика сохранения настроек
        QMessageBox.information(self, "Настройки", "Настройки сохранены")
        self.update_status("✅ Настройки сохранены")
    
    def reset_settings(self):
        """Сброс настроек"""
        self.setup_default_values()
        self.update_status("🔄 Настройки сброшены")
    
    def refresh_stats(self):
        """Обновление статистики"""
        self.update_status("📊 Обновление статистики...")
        # Здесь будет логика обновления статистики
        QMessageBox.information(self, "Статистика", "Статистика обновлена")
        self.update_status("✅ Статистика обновлена")
    
    def export_stats(self):
        """Экспорт статистики в CSV"""
        self.update_status("📊 Экспорт статистики...")
        # Здесь будет логика экспорта
        QMessageBox.information(self, "Экспорт", "Статистика экспортирована в CSV")
        self.update_status("✅ Статистика экспортирована")
    
    def update_status(self, message):
        """Обновление статуса в левой панели"""
        if hasattr(self, 'statusLabel'):
            self.statusLabel.setText(message)
        print(f"[STATUS] {message}")
    
    def exit_application(self):
        """Корректное закрытие приложения"""
        try:
            self.update_status("🔄 Закрытие приложения...")
            
            # Останавливаем таймер обновления
            if self.update_timer:
                self.update_timer.stop()
            
            # Останавливаем все активные торрент-сессии
            for infohash, torrent_data in self.active_torrents.items():
                try:
                    session = torrent_data['session']
                    session.pause()
                    print(f"🛑 Остановлена сессия: {torrent_data['meta']['title']}")
                except Exception as e:
                    print(f"⚠️ Ошибка при остановке сессии: {e}")
            
            # Очищаем активные торренты
            self.active_torrents.clear()
            self.torrent_sessions.clear()
            
            self.update_status("✅ Приложение закрывается...")
            
            # Закрываем приложение
            QApplication.quit()
            
        except Exception as e:
            print(f"❌ Ошибка при закрытии приложения: {e}")
            QApplication.quit()
    
    def show_about(self):
        """Показать информацию о программе"""
        QMessageBox.about(
            self,
            "О программе",
            "🎬 Торрент Студия v1.0.0\n\n"
            "Приложение для создания и управления торрент-раздачами\n"
            "с поддержкой DHT мета-данных.\n\n"
            "Разработчик: Александр Сергеевич\n"
            "© 2024 Все права защищены"
        )
    
    def handle_close_event(self, event):
        """Обработчик события закрытия окна"""
        try:
            # Показываем диалог подтверждения
            reply = QMessageBox.question(
                self,
                "Подтверждение выхода",
                "Вы уверены, что хотите закрыть приложение?\n"
                "Все активные раздачи будут остановлены.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                self.exit_application()
            else:
                event.ignore()  # Отменяем закрытие
                
        except Exception as e:
            print(f"❌ Ошибка в обработчике закрытия: {e}")
            event.accept()  # Принудительно закрываем


def main():
    """Главная функция приложения"""
    app = QApplication(sys.argv)
    
    # Настройка приложения
    app.setApplicationName("🎬 Торрент Студия")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("Александр Сергеевич")
    
    # Создание и отображение главного окна
    window = TorrentStudioGUI()
    window.show()
    
    # Запуск приложения
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
