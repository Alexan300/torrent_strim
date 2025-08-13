# -*- coding: utf-8 -*-
import os, sys, time, json, shutil, hashlib, subprocess
from pathlib import Path

# === НАСТРОЙКИ ===
VIDEO_PATH = Path(r"D:\торренты\торенсохраним\IMG_6511_1.MOV")
PIECE_LEN = 256 * 1024
AUTHOR = "Саша"
DESCRIPTION = "Саша ковыряет нос."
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

def make_torrent(file_path: Path):
    import libtorrent as lt
    fs = lt.file_storage()
    lt.add_files(fs, str(file_path))
    t = lt.create_torrent(fs, PIECE_LEN)
    
    # Улучшенные мета-данные в торренте
    t.set_creator(f"Автор: {AUTHOR}")
    t.set_comment(f"{DESCRIPTION} | Размер: {human(file_path.stat().st_size)} | Создан: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Добавляем дополнительные узлы для лучшей доступности
    nodes = [
        ("router.bittorrent.com", 6881),
        ("dht.transmissionbt.com", 6881),
        ("router.utorrent.com", 6881),
        ("dht.libtorrent.org", 25401),
        ("router.bitcomet.com", 6881)
    ]
    
    for node in nodes:
        try:
            t.add_node(node)
        except Exception:
            pass
    
    print("[*] Считаю хэши кусков…")
    lt.set_piece_hashes(t, str(file_path.parent))
    torrent = t.generate()
    ih = hashlib.sha1(lt.bencode(torrent[b"info"])).hexdigest()
    torrent_path = file_path.with_suffix(".torrent")
    torrent_path.write_bytes(lt.bencode(torrent))
    print(f"[ok] .torrent: {torrent_path}")
    print(f"[ok] infohash: {ih}")
    print(f"[ok] Размер файла: {human(file_path.stat().st_size)}")
    return torrent_path, ih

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

def save_meta_locally(author: str, infohash: str, title: str, torrent_path: Path):
    """Сохраняет мета-данные в локальный файл как резервный способ"""
    meta = {
        "author": author, 
        "description": DESCRIPTION, 
        "title": title, 
        "infohash": infohash, 
        "ts": int(time.time()),
        "file_size": VIDEO_PATH.stat().st_size if VIDEO_PATH.exists() else 0,
        "piece_length": PIECE_LEN,
        "torrent_file": str(torrent_path),
        "original_file": str(VIDEO_PATH)
    }
    
    meta_file = VIDEO_PATH.parent / f"meta_{author}_{infohash[:8]}.json"
    try:
        with open(meta_file, 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print(f"[LOCAL] Мета-данные сохранены локально: {meta_file}")
        return meta_file
    except Exception as e:
        print(f"[LOCAL] Ошибка сохранения: {e}")
        return None

def load_meta_locally(author: str, infohash: str):
    """Загружает мета-данные из локального файла"""
    meta_file = VIDEO_PATH.parent / f"meta_{author}_{infohash[:8]}.json"
    if meta_file.exists():
        try:
            with open(meta_file, 'r', encoding='utf-8') as f:
                meta = json.load(f)
            print(f"[LOCAL] Мета-данные загружены из: {meta_file}")
            return meta
        except Exception as e:
            print(f"[LOCAL] Ошибка загрузки: {e}")
    return None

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
        "description": DESCRIPTION, 
        "title": title, 
        "infohash": infohash, 
        "ts": int(time.time()),
        "file_size": VIDEO_PATH.stat().st_size if VIDEO_PATH.exists() else 0,
        "piece_length": PIECE_LEN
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
                if "ENOENT" in r.stderr or "Cannot find module" in r.stderr:
                    print("[DHT] Возможно, не установлены npm пакеты. Выполните: npm install bittorrent-dht bencode tweetnacl")
                
        except subprocess.TimeoutExpired:
            print(f"[DHT] PUT timeout (попытка {attempt+1})")
        except Exception as e:
            print(f"[DHT] PUT exception (попытка {attempt+1}):", e)
        
        if attempt < max_retries - 1:
            print(f"[DHT] Повторная попытка через 2 секунды...")
            time.sleep(2)
    
    print("[DHT] Все попытки PUT завершились неудачно")
    return False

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

def main():
    ensure_utf8_console()
    if not VIDEO_PATH.exists():
        print(f"[err] Файл не найден: {VIDEO_PATH}"); return 1

    # 1) .torrent
    torrent_path, ih = make_torrent(VIDEO_PATH)

    # 2) сидер
    print("[*] Сидирование…")
    ses_seed = start_session(6881, 6891)
    h_seed, _ = add_torrent_from_file(ses_seed, torrent_path, VIDEO_PATH.parent, seed=True)
    print("[ok] сидер:", infohash_hex(h_seed))

    # 3) Гибридный подход: DHT + локальное сохранение мета-данных
    print("[*] Сохранение мета-данных...")
    
    # Всегда сохраняем локально как резерв
    local_meta_file = save_meta_locally(AUTHOR, ih, VIDEO_PATH.name, torrent_path)
    
    # Пытаемся сохранить в DHT
    print("[*] Публикация мета-данных в DHT...")
    dht_success = publish_meta_to_dht(AUTHOR, ih, VIDEO_PATH.name)
    
    # Пытаемся получить из DHT
    meta = None
    if dht_success:
        print("[*] Получение мета-данных из DHT для проверки...")
        meta = fetch_meta_from_dht(AUTHOR)
        if meta:
            print(f"[DHT] ✓ Мета-данные успешно получены из DHT:")
            print(f"    Автор: {meta.get('author')}")
            print(f"    Название: {meta.get('title')}")
            print(f"    Infohash: {meta.get('infohash')}")
            print(f"    Размер файла: {human(meta.get('file_size', 0))}")
            print(f"    Время создания: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(meta.get('ts', 0)))}")
        else:
            print("[DHT] ⚠ Мета-данные не получены из DHT, но публикация была успешной")
    else:
        print("[DHT] ✗ Не удалось опубликовать мета-данные в DHT")
    
    # Если DHT не сработал, используем локальные данные
    if not meta and local_meta_file:
        print("[*] Загрузка мета-данных из локального файла...")
        meta = load_meta_locally(AUTHOR, ih)
        if meta:
            print(f"[LOCAL] ✓ Мета-данные загружены из локального файла:")
            print(f"    Автор: {meta.get('author')}")
            print(f"    Название: {meta.get('title')}")
            print(f"    Infohash: {meta.get('infohash')}")
            print(f"    Размер файла: {human(meta.get('file_size', 0))}")
            print(f"    Время создания: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(meta.get('ts', 0)))}")
    
    if not meta:
        print("[WARN] Не удалось получить мета-данные ни из DHT, ни из локального файла")
        # Создаем базовые мета-данные из торрента
        meta = {
            "author": AUTHOR,
            "title": VIDEO_PATH.name,
            "infohash": ih,
            "file_size": VIDEO_PATH.stat().st_size if VIDEO_PATH.exists() else 0,
            "ts": int(time.time()),
            "source": "torrent_only"
        }

    # 4) качалка в ОТДЕЛЬНУЮ папку
    dl_dir = VIDEO_PATH.parent / "dl_tmp"
    dl_dir.mkdir(exist_ok=True)
    print("[*] Загрузчик →", dl_dir)
    ses_dl = start_session(6981, 6991)
    h_dl, _ = add_torrent_from_file(ses_dl, torrent_path, dl_dir, seed=False)

    finished = False
    t0 = time.time()
    try:
        while True:
            print_status("[SEED]", h_seed)
            print_status("[GET ]", h_dl)
            s = h_dl.status()
            if s.is_seeding or s.progress >= 0.9999:
                finished = True
                print("[ok] загрузка завершена")
                break
            if time.time() - t0 > 15*60:
                print("[warn] таймаут ожидания загрузки")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[warn] прервано пользователем")

    # 5) перенос и переименование
    target_name = VIDEO_PATH.stem + "__from_dht" + VIDEO_PATH.suffix
    src_downloaded = dl_dir / VIDEO_PATH.name
    dst_final = VIDEO_PATH.parent / target_name
    try:
        if src_downloaded.exists():
            if dst_final.exists(): dst_final.unlink()
            shutil.move(str(src_downloaded), str(dst_final))
            print("[ok] перенесён и переименован →", dst_final)
        else:
            print("[warn] не найден скачанный файл:", src_downloaded)
    except Exception as e:
        print("[warn] перенос не удался:", e)

    try:
        ses_dl.pause(); ses_seed.pause()
    except Exception:
        pass

    print("\nСводка:")
    print("  .torrent:", torrent_path)
    print("  infohash:", ih)
    print("  DHT meta:", meta)
    print("  исходник:", VIDEO_PATH)
    print("  загружено:", dst_final)
    return 0 if finished else 2

if __name__ == "__main__":
    sys.exit(main())

