#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для раздачи торрента
Использует существующий .torrent файл и раздает его через DHT
"""

import os, sys, time, json, hashlib, subprocess
from pathlib import Path

# === НАСТРОЙКИ ===
TORRENT_PATH = Path(r"D:\торренты\торенсохраним\IMG_6511_1.torrent")
META_FILE = Path(r"D:\торренты\торенсохраним\meta_Саша_9a0976d7.json")
DHT_PUT = Path("dht_tools/dht_put.js")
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

def load_meta_from_file():
    """Загружает мета-данные из локального файла"""
    if not META_FILE.exists():
        print(f"[META] Файл мета-данных не найден: {META_FILE}")
        return None
    
    try:
        with open(META_FILE, 'r', encoding='utf-8') as f:
            meta = json.load(f)
        print(f"[META] ✓ Мета-данные загружены из: {META_FILE}")
        return meta
    except Exception as e:
        print(f"[META] Ошибка загрузки: {e}")
        return None

def start_session(low=6881, high=6891):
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

def publish_meta_to_dht(author: str, infohash: str, title: str, max_retries=3):
    if not DHT_PUT.exists():
        print("[DHT] dht_put.js не найден:", DHT_PUT); return False
    
    # Проверяем Node.js
    try:
        node_check = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=5)
        if node_check.returncode != 0:
            print("[DHT] Node.js не найден или не работает")
            return False
        print(f"[DHT] Node.js версия: {node_check.stdout.strip()}")
    except Exception as e:
        print(f"[DHT] Ошибка проверки Node.js: {e}")
        return False
    
    meta = {
        "author": author, 
        "description": "Раздача через seeder.py", 
        "title": title, 
        "infohash": infohash, 
        "ts": int(time.time()),
        "seeder": True,
        "source": "seeder_script"
    }
    
    for attempt in range(max_retries):
        try:
            cmd = ["node", str(DHT_PUT), author, json.dumps(meta, ensure_ascii=False)]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if r.returncode == 0:
                print(f"[DHT] PUT ok (попытка {attempt+1}):", r.stdout.strip())
                return True
            else:
                print(f"[DHT] PUT error (попытка {attempt+1}):", r.stderr.strip())
                
        except subprocess.TimeoutExpired:
            print(f"[DHT] PUT timeout (попытка {attempt+1})")
        except Exception as e:
            print(f"[DHT] PUT exception (попытка {attempt+1}):", e)
        
        if attempt < max_retries - 1:
            print(f"[DHT] Повторная попытка через 2 секунды...")
            time.sleep(2)
    
    print("[DHT] Все попытки PUT завершились неудачно")
    return False

def main():
    ensure_utf8_console()
    
    print("=== ТОРРЕНТ СИДЕР ===")
    print(f"Торрент файл: {TORRENT_PATH}")
    print(f"Мета файл: {META_FILE}")
    print()
    
    # Проверяем файлы
    if not TORRENT_PATH.exists():
        print(f"[err] Торрент файл не найден: {TORRENT_PATH}")
        return 1
    
    # Загружаем мета-данные
    meta = load_meta_from_file()
    if meta:
        print(f"[META] Информация о торренте:")
        print(f"    Автор: {meta.get('author')}")
        print(f"    Название: {meta.get('title')}")
        print(f"    Infohash: {meta.get('infohash')}")
        print(f"    Размер: {human(meta.get('file_size', 0))}")
        print(f"    Описание: {meta.get('description')}")
        print()
    
    # Создаем сессию
    print("[*] Запуск сессии...")
    ses = start_session(6881, 6891)
    
    # Добавляем торрент
    print("[*] Добавление торрента...")
    h, ti = add_torrent_from_file(ses, TORRENT_PATH, TORRENT_PATH.parent, seed=True)
    
    # Получаем infohash
    ih = infohash_hex(h)
    print(f"[ok] Сидер запущен: {ih}")
    
    # Публикуем мета-данные в DHT
    if meta:
        author = meta.get('author', 'Unknown')
        title = meta.get('title', 'Unknown')
        print(f"[*] Публикация мета-данных в DHT...")
        dht_success = publish_meta_to_dht(author, ih, title)
        if dht_success:
            print("[DHT] ✓ Мета-данные опубликованы в DHT")
        else:
            print("[DHT] ✗ Не удалось опубликовать мета-данные")
    else:
        print("[META] ⚠ Мета-данные не загружены, DHT публикация пропущена")
    
    print()
    print("[*] Раздача началась. Нажмите Ctrl+C для остановки...")
    print()
    
    # Основной цикл раздачи
    t0 = time.time()
    try:
        while True:
            print_status("[SEED]", h)
            s = h.status()
            
            # Показываем статистику каждые 10 секунд
            if int(time.time() - t0) % 10 == 0:
                print(f"[INFO] Время работы: {int(time.time() - t0)}с | "
                      f"Всего загружено: {human(s.total_done)} | "
                      f"Всего отдано: {human(s.total_upload)}")
            
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n[warn] Остановка раздачи...")
    
    # Очистка
    try:
        ses.pause()
        print("[ok] Сессия остановлена")
    except Exception:
        pass
    
    print("\n=== СТАТИСТИКА ===")
    s = h.status()
    print(f"Время работы: {int(time.time() - t0)} секунд")
    print(f"Всего загружено: {human(s.total_done)}")
    print(f"Всего отдано: {human(s.total_upload)}")
    print(f"Пиковая скорость отдачи: {human(s.upload_rate)}/s")
    print(f"Количество пиров: {s.num_peers}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
