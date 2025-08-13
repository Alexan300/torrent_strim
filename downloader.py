#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для скачивания торрента
Использует существующий .torrent файл и скачивает его
"""

import os, sys, time, json, hashlib, subprocess, shutil
from pathlib import Path

# === НАСТРОЙКИ ===
TORRENT_PATH = Path(r"D:\торренты\торенсохраним\IMG_6511_1.torrent")
DOWNLOAD_DIR = Path(r"D:\торренты\торенсохраним\downloads")
DHT_GET = Path("dht_tools/dht_get.js")

def ensure_utf8_console():
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8")
        except Exception: pass

def human(n):
    for u in ["B","KiB","MiB","GiB","TiB"]:
        if n < 1024: return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} PiB"

def infohash_hex(h):
    try:  # 2.0
        return h.info_hashes().get_best().to_string()
    except Exception:  # 1.1/1.2
        return h.info_hash().to_string()

def fetch_meta_from_dht(author: str, max_retries=3):
    if not DHT_GET.exists():
        print("[DHT] dht_get.js не найден:", DHT_GET); return None
    
    for attempt in range(max_retries):
        try:
            cmd = ["node", str(DHT_GET), author]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if r.returncode == 0:
                print(f"[DHT] GET ok (попытка {attempt+1}):", r.stdout.strip())
                try:
                    data = json.loads(r.stdout)
                    value = data.get("value")
                    if value:
                        print(f"[DHT] Получены мета-данные: author={value.get('author')} infohash={value.get('infohash')} title={value.get('title')}")
                        return value
                    else:
                        print(f"[DHT] Пустые мета-данные (попытка {attempt+1})")
                except Exception as e:
                    print(f"[DHT] parse error (попытка {attempt+1}):", e)
            else:
                print(f"[DHT] GET error (попытка {attempt+1}):", r.stderr.strip())
                
        except subprocess.TimeoutExpired:
            print(f"[DHT] GET timeout (попытка {attempt+1})")
        except Exception as e:
            print(f"[DHT] GET exception (попытка {attempt+1}):", e)
        
        if attempt < max_retries - 1:
            print(f"[DHT] Повторная попытка GET через 3 секунды...")
            time.sleep(3)
    
    print("[DHT] Все попытки GET завершились неудачно")
    return None

def start_session(low=6981, high=6991):
    import libtorrent as lt
    if hasattr(lt, "settings_pack"):  # 1.2/2.0
        sp = lt.settings_pack()
        try:
            sp.set_bool(lt.settings_pack.enable_dht, True)
            sp.set_bool(lt.settings_pack.enable_lsd, True)
            sp.set_bool(lt.settings_pack.enable_upnp, True)
            sp.set_bool(lt.settings_pack.enable_natpmp, True)
            sp.set_int(lt.settings_pack.alert_mask,
                       lt.alert.category_t.status_notification
                     | lt.alert.category_t.error_notification
                     | lt.alert.category_t.storage_notification)
        except Exception:
            pass
        ses = lt.session(sp)
        try:
            ses.listen_on(low, high)
            ses.start_dht(); ses.start_lsd(); ses.start_upnp(); ses.start_natpmp()
        except Exception:
            pass
        return ses
    # 1.1.x
    ses = lt.session()
    try:
        st = ses.get_settings()
        for k in ("enable_dht","enable_lsd","enable_upnp","enable_natpmp"):
            if k in st: st[k] = True
        ses.set_settings(st)
    except Exception:
        pass
    try:
        ses.listen_on(low, high)
        ses.start_dht(); ses.start_lsd(); ses.start_upnp(); ses.start_natpmp()
    except Exception:
        pass
    return ses

def add_torrent_from_file(session, torrent_file: Path, save_path: Path, seed: bool):
    import libtorrent as lt
    ti = lt.torrent_info(str(torrent_file))
    if hasattr(lt, "add_torrent_params"):
        atp = lt.add_torrent_params()
        atp.ti = ti
        atp.save_path = str(save_path)
        if seed:
            try: atp.flags |= lt.torrent_flags.seed_mode
            except Exception: pass
        else:
            try: atp.flags |= lt.torrent_flags.sequential_download
            except Exception: pass
        h = session.add_torrent(atp)
        return h, ti
    # 1.1.x
    params = {"ti": ti, "save_path": str(save_path)}
    if seed: params["seed_mode"] = True
    h = session.add_torrent(params)
    try:
        if not seed:
            h.set_sequential_download(True)
    except Exception:
        pass
    return h, ti

def print_status(prefix, h):
    s = h.status()
    try:
        dr = s.download_rate; ur = s.upload_rate
    except Exception:
        dr = ur = 0
    # дружелюбное имя
    state_name = ""
    try: state_name = str(s.state)
    except Exception: pass
    if (not state_name) or state_name.isdigit():
        states = ["queued","checking","downloading metadata","downloading","finished","seeding","allocating","checking resume"]
        try: state_name = states[int(getattr(s,"state",0))]
        except Exception: pass
    print(f"{prefix} {s.progress*100:5.1f}% | peers:{s.num_peers:3d} | ↓{human(dr)}/s ↑{human(ur)}/s | {state_name}")

def main():
    ensure_utf8_console()
    
    print("=== ТОРРЕНТ ДАУНЛОАДЕР ===")
    print(f"Торрент файл: {TORRENT_PATH}")
    print(f"Папка загрузки: {DOWNLOAD_DIR}")
    print()
    
    # Проверяем файлы
    if not TORRENT_PATH.exists():
        print(f"[err] Торрент файл не найден: {TORRENT_PATH}")
        return 1
    
    # Создаем папку для загрузки
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    
    # Получаем информацию о торренте
    import libtorrent as lt
    ti = lt.torrent_info(str(TORRENT_PATH))
    ih = hashlib.sha1(lt.bencode(ti.info())).hexdigest()
    
    print(f"[TORRENT] Информация о торренте:")
    print(f"    Название: {ti.name()}")
    print(f"    Infohash: {ih}")
    print(f"    Размер: {human(ti.total_size())}")
    print(f"    Количество файлов: {ti.num_files()}")
    print()
    
    # Пытаемся получить мета-данные из DHT
    print("[*] Поиск мета-данных в DHT...")
    meta = fetch_meta_from_dht("Саша")  # Используем автора из предыдущего теста
    if meta:
        print(f"[DHT] ✓ Мета-данные получены из DHT:")
        print(f"    Автор: {meta.get('author')}")
        print(f"    Название: {meta.get('title')}")
        print(f"    Описание: {meta.get('description')}")
        print(f"    Размер: {human(meta.get('file_size', 0))}")
    else:
        print("[DHT] ✗ Мета-данные не найдены в DHT")
    
    # Создаем сессию
    print("[*] Запуск сессии...")
    ses = start_session(6981, 6991)
    
    # Добавляем торрент
    print("[*] Добавление торрента...")
    h, ti = add_torrent_from_file(ses, TORRENT_PATH, DOWNLOAD_DIR, seed=False)
    
    print(f"[ok] Загрузчик запущен: {infohash_hex(h)}")
    print()
    print("[*] Начинается загрузка. Нажмите Ctrl+C для остановки...")
    print()
    
    # Основной цикл загрузки
    t0 = time.time()
    finished = False
    try:
        while True:
            print_status("[GET ]", h)
            s = h.status()
            
            # Проверяем завершение
            if s.is_seeding or s.progress >= 0.9999:
                finished = True
                print("[ok] Загрузка завершена!")
                break
            
            # Таймаут
            if time.time() - t0 > 15*60:  # 15 минут
                print("[warn] Таймаут ожидания загрузки")
                break
            
            # Показываем статистику каждые 10 секунд
            if int(time.time() - t0) % 10 == 0:
                print(f"[INFO] Время загрузки: {int(time.time() - t0)}с | "
                      f"Прогресс: {s.progress*100:.1f}% | "
                      f"Скорость: ↓{human(s.download_rate)}/s")
            
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n[warn] Остановка загрузки...")
    
    # Очистка
    try:
        ses.pause()
        print("[ok] Сессия остановлена")
    except Exception:
        pass
    
    # Проверяем загруженные файлы
    print("\n=== РЕЗУЛЬТАТЫ ЗАГРУЗКИ ===")
    s = h.status()
    print(f"Время загрузки: {int(time.time() - t0)} секунд")
    print(f"Прогресс: {s.progress*100:.1f}%")
    print(f"Всего загружено: {human(s.total_done)}")
    print(f"Всего отдано: {human(s.total_upload)}")
    
    if finished:
        print("\n[SUCCESS] Файлы загружены в папку:", DOWNLOAD_DIR)
        # Показываем загруженные файлы
        for file_path in DOWNLOAD_DIR.rglob("*"):
            if file_path.is_file():
                print(f"    {file_path.name} ({human(file_path.stat().st_size)})")
    else:
        print("\n[WARNING] Загрузка не завершена полностью")
    
    return 0 if finished else 2

if __name__ == "__main__":
    sys.exit(main())



