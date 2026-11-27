import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
APP = ROOT / "loto_uygulama.py"
MANIFEST_URL = "https://raw.githubusercontent.com/ssinan62/loto-tahmin-merkezi-guncelleme/main/manifest.json"
VERSION_FILE = ROOT / ".loto_version"
ALLOWED = {
    "loto_uygulama.py",
    "loto_yeni_kupom_uret.py",
    "mandel_quantum_motor.py",
}
LOG = ROOT / "loto_guncelleme.log"
STARTUP_TEST_SECONDS = 8


def log(message):
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat(timespec='seconds')}] {message}\n")
    except Exception:
        pass


def version_tuple(value):
    parts = str(value).split(".")
    if not parts or any(not p.isdigit() for p in parts):
        raise ValueError("Gecersiz surum numarasi")
    return tuple(int(p) for p in parts)


def fetch(url, timeout=25):
    request = urllib.request.Request(
        url, headers={"User-Agent": "LotoTahminMerkezi-Updater/1.1"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def rollback(backup_root, names, old_version):
    errors = []
    for name in reversed(names):
        try:
            shutil.copy2(backup_root / name, ROOT / name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    try:
        if old_version is None:
            VERSION_FILE.unlink(missing_ok=True)
        else:
            VERSION_FILE.write_text(old_version, encoding="utf-8")
    except Exception as exc:
        errors.append(f".loto_version: {exc}")
    if errors:
        raise RuntimeError("Geri alma tam tamamlanamadi: " + "; ".join(errors))
    log("Guncelleme geri alindi; onceki dosyalar geri yuklendi.")


def install_updates():
    manifest = json.loads(fetch(MANIFEST_URL).decode("utf-8"))
    remote_version = str(manifest["version"])
    current_version = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "1.0.0"

    if version_tuple(remote_version) <= version_tuple(current_version):
        log(f"Guncelleme yok. Surum: {current_version}")
        return None

    files = manifest.get("files", [])
    if not isinstance(files, list) or not files:
        raise ValueError("Guncellenecek dosya listesi bos.")

    with tempfile.TemporaryDirectory(prefix="loto_update_") as temp_name:
        temp = Path(temp_name)
        staged = {}
        for item in files:
            name = item.get("path")
            url = item.get("url")
            expected = str(item.get("sha256", "")).lower()
            if name not in ALLOWED or name in staged:
                raise ValueError(f"Izin verilmeyen veya tekrar eden dosya: {name}")
            parsed = urlparse(url or "")
            if parsed.scheme != "https" or parsed.hostname != "raw.githubusercontent.com":
                raise ValueError(f"Guvenilmeyen indirme adresi: {url}")
            if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
                raise ValueError(f"SHA-256 degeri gecersiz: {name}")
            data = fetch(url)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"SHA-256 dogrulamasi basarisiz: {name}")
            if not data:
                raise ValueError(f"Dosya bos: {name}")
            if name.endswith(".py"):
                compile(data, name, "exec")
            staged[name] = data

        backup_root = ROOT / "Guncelleme_Yedekleri" / datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_root.mkdir(parents=True, exist_ok=False)
        for name in staged:
            target = ROOT / name
            if not target.is_file():
                raise FileNotFoundError(f"Mevcut dosya bulunamadi: {name}")
            shutil.copy2(target, backup_root / name)

        old_version = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else None
        if old_version is not None:
            (backup_root / ".loto_version").write_text(old_version, encoding="utf-8")

        replaced = []
        try:
            for name, data in staged.items():
                target = ROOT / name
                temp_file = temp / (name + ".new")
                temp_file.write_bytes(data)
                os.replace(temp_file, target)
                replaced.append(name)

            version_temp = temp / ".loto_version.new"
            version_temp.write_text(remote_version, encoding="utf-8")
            os.replace(version_temp, VERSION_FILE)
        except Exception:
            rollback(backup_root, replaced, old_version)
            raise

    log(f"Guncelleme dosyalari kuruldu: {current_version} -> {remote_version}; yedek: {backup_root}")
    print(f"Loto Tahmin Merkezi {remote_version} dosyalari kuruldu; acilis testi bekleniyor.")
    return {"backup": backup_root, "files": list(staged), "old_version": old_version, "new_version": remote_version}


def launch_app(update_info=None):
    if not APP.is_file():
        log("Ana uygulama dosyasi bulunamadi.")
        print("HATA: loto_uygulama.py bulunamadi.")
        input("Kapatmak icin Enter...")
        return 1

    try:
        process = subprocess.Popen([sys.executable, str(APP)], cwd=str(ROOT))
        if update_info:
            time.sleep(STARTUP_TEST_SECONDS)
            code = process.poll()
            if code is not None:
                log(f"Yeni surum acilis testini gecemedi; cikis kodu: {code}")
                rollback(update_info["backup"], update_info["files"], update_info["old_version"])
                print("Yeni surum acilamadi. Onceki surum geri yuklendi.")
                old_process = subprocess.Popen([sys.executable, str(APP)], cwd=str(ROOT))
                return old_process.wait()
            log(f"Yeni surum acilis testi basarili: {update_info['new_version']}")
            print("Acilis testi basarili. Guncelleme tamamlandi.")
        return process.wait()
    except Exception as exc:
        log(f"Uygulama baslatma/test hatasi: {exc}")
        if update_info:
            try:
                rollback(update_info["backup"], update_info["files"], update_info["old_version"])
                print("Acilis hatasi nedeniyle onceki surum geri yuklendi.")
                return subprocess.call([sys.executable, str(APP)], cwd=str(ROOT))
            except Exception as rollback_exc:
                log(f"GERI ALMA HATASI: {rollback_exc}")
        print(f"Uygulama baslatilamadi: {exc}")
        input("Kapatmak icin Enter...")
        return 1


def main():
    update_info = None
    try:
        update_info = install_updates()
    except Exception as exc:
        log(f"Guncelleme yapilamadi; mevcut surumle devam ediliyor: {exc}")
        print(f"Guncelleme kontrolu tamamlanamadi: {exc}")
        print("Mevcut uygulama acilmaya devam edecek.")
    return launch_app(update_info)


if __name__ == "__main__":
    raise SystemExit(main())
