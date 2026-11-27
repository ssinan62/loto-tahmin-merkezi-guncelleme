import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
        url,
        headers={"User-Agent": "LotoTahminMerkezi-Updater/1.0"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def install_updates():
    manifest = json.loads(fetch(MANIFEST_URL).decode("utf-8"))
    remote_version = str(manifest["version"])
    current_version = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "1.0.0"

    if version_tuple(remote_version) <= version_tuple(current_version):
        log(f"Guncelleme yok. Surum: {current_version}")
        return

    files = manifest.get("files", [])
    if not isinstance(files, list) or not files:
        raise ValueError("Yeni surum bildirildi ancak guncellenecek dosya listesi bos.")

    with tempfile.TemporaryDirectory(prefix="loto_update_") as temp_name:
        temp = Path(temp_name)
        staged = {}
        for item in files:
            name = item.get("path")
            url = item.get("url")
            expected = str(item.get("sha256", "")).lower()
            if name not in ALLOWED:
                raise ValueError(f"Izin verilmeyen dosya: {name}")
            parsed = urlparse(url or "")
            if parsed.scheme != "https" or parsed.hostname != "raw.githubusercontent.com":
                raise ValueError(f"Guvenilmeyen indirme adresi: {url}")
            if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
                raise ValueError(f"SHA-256 degeri gecersiz: {name}")
            data = fetch(url)
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected:
                raise ValueError(f"SHA-256 dogrulamasi basarisiz: {name}")
            if not data:
                raise ValueError(f"Dosya bos: {name}")
            if name.endswith(".py"):
                compile(data, name, "exec")
            staged[name] = data

        backup_root = ROOT / "Guncelleme_Yedekleri" / datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_root.mkdir(parents=True, exist_ok=True)
        for name in staged:
            target = ROOT / name
            if not target.is_file():
                raise FileNotFoundError(f"Mevcut dosya bulunamadi: {name}")
            shutil.copy2(target, backup_root / name)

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
            for name in reversed(replaced):
                shutil.copy2(backup_root / name, ROOT / name)
            raise

    log(f"Guncelleme basarili: {current_version} -> {remote_version}")
    print(f"Loto Tahmin Merkezi {remote_version} surumune guncellendi.")


def main():
    try:
        install_updates()
    except Exception as exc:
        log(f"Guncelleme yapilamadi; mevcut surumle devam ediliyor: {exc}")
        print(f"Guncelleme kontrolu tamamlanamadi: {exc}")
        print("Mevcut uygulama acilmaya devam edecek.")

    if not APP.is_file():
        log("Ana uygulama dosyasi bulunamadi.")
        print("HATA: loto_uygulama.py bulunamadi.")
        input("Kapatmak icin Enter...")
        return 1

    try:
        return subprocess.call([sys.executable, str(APP)], cwd=str(ROOT))
    except Exception as exc:
        log(f"Uygulama baslatma hatasi: {exc}")
        print(f"Uygulama baslatilamadi: {exc}")
        input("Kapatmak icin Enter...")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
