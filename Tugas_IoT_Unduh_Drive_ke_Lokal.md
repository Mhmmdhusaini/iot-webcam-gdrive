# Tugas IoT Lanjutan: Unduh Data dari Google Drive ke Folder Lokal (Python)

**Lanjutan dari proyek:** https://github.com/Mhmmdhusaini/iot-webcam-gdrive

---

## 1. Alur Sistem

Tugas sebelumnya **mengirim** foto webcam ke Google Drive. Tugas ini **mengambil kembali** foto-foto itu dari Google Drive (cloud) ke folder di laptop menggunakan Python.

```
TUGAS 1 (sebelumnya) — KIRIM
Webcam → main.py → G:\My Drive\Webcam-IoT → (Google Drive for desktop) → Google Drive (cloud)

TUGAS 2 (sekarang) — UNDUH
Google Drive (cloud) → (Google Drive API) → unduh_drive.py → folder unduhan\ di laptop
```

### Langkah Kerja `unduh_drive.py`

1. **Login** ke akun Google lewat browser (OAuth 2.0). Cukup sekali; setelah itu login tersimpan di `token.json`.
2. **Cari folder** `Webcam-IoT` di Google Drive. Nama folder diambil dari `config.py`, sama dengan program kirim.
3. **Ambil daftar file** di folder itu: nama, ukuran, dan MD5 checksum.
4. **Cek satu per satu**: jika file sudah ada di `unduhan\` dan MD5-nya sama, file dilewati.
5. **Unduh** file yang belum ada. File ditulis ke `.part` dulu, dicek MD5-nya, lalu diganti ke nama asli.
6. Dengan opsi `--interval 300`, langkah 3–5 diulang setiap 5 menit.

> **Catatan:** Program **menyalin**, bukan memindahkan. Foto di Google Drive tetap ada, karena program hanya punya izin **baca** (`drive.readonly`).

### Peran Komponen (IoT)

| Komponen | Peran |
|---|---|
| Webcam | Sensor, sumber data gambar |
| Laptop + `main.py` | Edge device: mengambil dan mengirim foto |
| Google Drive | Penyimpanan cloud |
| Google Drive API | Antarmuka untuk mengakses data cloud lewat program |
| Laptop + `unduh_drive.py` | Konsumen data: mengunduh foto untuk disimpan atau diolah |

---

## 2. Perubahan pada Proyek

| File | Status | Keterangan |
|---|---|---|
| `unduh_drive.py` | **Baru** | Program unduh dari Google Drive |
| `config.py` | Ditambah | 4 baris pengaturan unduh di bagian bawah |
| `requirements.txt` | Ditambah | 3 library Google API |
| `.gitignore` | Ditambah | `unduhan/`, `credentials.json`, `token.json` |
| `kamera.py`, `drive_sync.py`, `main.py` | Tetap | Tidak diubah |

Struktur folder setelah ditambah:

```
webcam/
├── config.py           ← ditambah pengaturan unduh
├── kamera.py
├── drive_sync.py
├── main.py
├── unduh_drive.py      ← BARU
├── requirements.txt    ← ditambah library Google
├── .gitignore          ← ditambah file rahasia
├── credentials.json    ← dari Google Cloud (RAHASIA, jangan di-push)
├── token.json          ← dibuat otomatis saat login (RAHASIA)
├── unduh.log           ← dibuat otomatis
└── unduhan/            ← hasil unduhan, dibuat otomatis
```

---

## 3. Setup Google Cloud (Sekali Saja, ±10 Menit)

1. Buka **https://console.cloud.google.com/** dan login dengan **akun Google yang sama** dengan Google Drive for desktop.
2. Klik pilihan project di kiri atas → **New Project** → beri nama, misalnya `iot-webcam` → **Create**.
3. Menu **APIs & Services → Library** → cari **Google Drive API** → **Enable**.
4. Atur halaman izin. Di konsol versi baru, menu ini bernama **Google Auth Platform**:
   - **Branding**: isi nama aplikasi (misalnya `IoT Webcam`) dan emailmu.
   - **Audience**: pilih **External**. Di bagian **Test users**, klik **Add users** dan masukkan **email Gmail-mu sendiri**.
5. Menu **Clients** (atau **Credentials → Create Credentials → OAuth client ID**):
   - Application type: **Desktop app** → **Create** → **Download JSON**.
6. Ganti nama file hasil unduhan menjadi **`credentials.json`**, lalu taruh di folder `webcam\`.

> ⚠️ Selama aplikasi berstatus *Testing*, login berlaku sekitar **7 hari**. Jika muncul error `invalid_grant`, hapus `token.json` lalu jalankan ulang.

---

## 4. Kode Program

### `config.py` (lengkap, setelah ditambah)

```python
from pathlib import Path

FOLDER_PROYEK = Path(__file__).resolve().parent

INTERVAL_DETIK = 300        # 5 menit
INDEX_KAMERA = 0            # 0 = webcam utama
FRAME_PEMANASAN = 15        # buang frame awal agar exposure stabil
KUALITAS_JPEG = 90
TULIS_WAKTU = True

FOLDER_ANTRE = FOLDER_PROYEK / "foto" / "antre"
FOLDER_TERKIRIM = FOLDER_PROYEK / "foto" / "terkirim"
FILE_LOG = FOLDER_PROYEK / "webcam.log"

# Isi manual jika deteksi otomatis gagal, misal: r"G:\My Drive"
LOKASI_MY_DRIVE = None
NAMA_FOLDER_TUJUAN = "Webcam-IoT"

# --- Unduh dari Google Drive (unduh_drive.py) ---
FOLDER_UNDUHAN = FOLDER_PROYEK / "unduhan"
FILE_CREDENTIALS = FOLDER_PROYEK / "credentials.json"   # dari Google Cloud
FILE_TOKEN = FOLDER_PROYEK / "token.json"               # dibuat otomatis
FILE_LOG_UNDUH = FOLDER_PROYEK / "unduh.log"
```

### `unduh_drive.py`

```python
"""
unduh_drive.py
==============
Lanjutan proyek iot-webcam-gdrive: mengunduh foto dari folder Google Drive
(nama folder diambil dari config.NAMA_FOLDER_TUJUAN) ke laptop menggunakan
Google Drive API v3. Pengaturan lain ada di config.py.

Cara pakai:
    python unduh_drive.py                      # unduh sekali, lalu selesai
    python unduh_drive.py --interval 300       # cek file baru setiap 5 menit
    python unduh_drive.py --folder Webcam-IoT --tujuan unduhan
"""
import argparse
import hashlib
import io
import logging
import sys
import time
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

import config

MAKS_PERCOBAAN = 3

# readonly: program hanya bisa MEMBACA Drive, tidak bisa mengubah/menghapus.
# (drive.file tidak cukup karena foto diunggah oleh Google Drive for desktop,
#  bukan oleh program ini.)
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

log = logging.getLogger("unduh")


def atur_log():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(config.FILE_LOG_UNDUH, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


# ============================================================
# 1. LOGIN GOOGLE (OAuth 2.0)
# ============================================================
def login_drive():
    """Login ke Google Drive. Pertama kali akan membuka browser."""
    creds = None
    if config.FILE_TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(config.FILE_TOKEN), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            log.warning("Token kedaluwarsa, perlu login ulang.")
            creds = None

    if not creds or not creds.valid:
        if not config.FILE_CREDENTIALS.exists():
            log.error("File credentials.json tidak ditemukan di %s", config.FOLDER_PROYEK)
            sys.exit(1)
        flow = InstalledAppFlow.from_client_secrets_file(str(config.FILE_CREDENTIALS), SCOPES)
        creds = flow.run_local_server(port=0)
        log.info("Login berhasil.")

    config.FILE_TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


# ============================================================
# 2. CARI FOLDER & DAFTAR FILE
# ============================================================
def cari_folder(service, nama):
    """Kembalikan ID folder Drive dengan nama tertentu."""
    nama_aman = nama.replace("\\", "\\\\").replace("'", "\\'")
    hasil = service.files().list(
        q=(f"name = '{nama_aman}' and trashed = false and "
           "mimeType = 'application/vnd.google-apps.folder'"),
        fields="files(id, name)",
    ).execute()
    folder = hasil.get("files", [])
    if not folder:
        raise FileNotFoundError(f"Folder '{nama}' tidak ditemukan di Google Drive")
    if len(folder) > 1:
        log.warning("Ada %d folder bernama '%s', memakai yang pertama.", len(folder), nama)
    return folder[0]["id"]


def daftar_file(service, folder_id):
    """Ambil semua file di dalam folder (per halaman, 100 file sekali ambil)."""
    semua, token_halaman = [], None
    while True:
        hasil = service.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="nextPageToken, files(id, name, mimeType, size, md5Checksum, modifiedTime)",
            orderBy="name",
            pageSize=100,
            pageToken=token_halaman,
        ).execute()
        semua.extend(hasil.get("files", []))
        token_halaman = hasil.get("nextPageToken")
        if not token_halaman:
            return semua


# ============================================================
# 3. UNDUH FILE
# ============================================================
def md5_lokal(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1024 * 1024), b""):
            h.update(blok)
    return h.hexdigest()


def sudah_ada(file, tujuan):
    """True jika file lokal sudah ada dan isinya sama persis (cek MD5)."""
    if not tujuan.exists():
        return False
    if file.get("md5Checksum"):
        return md5_lokal(tujuan) == file["md5Checksum"]
    return tujuan.stat().st_size == int(file.get("size", -1))


def unduh_satu(service, file, tujuan):
    """Unduh satu file ke .part dulu, lalu ganti nama setelah lengkap."""
    sementara = tujuan.with_name(tujuan.name + ".part")
    for percobaan in range(1, MAKS_PERCOBAAN + 1):
        try:
            permintaan = service.files().get_media(fileId=file["id"])
            with io.FileIO(sementara, "wb") as fh:
                pengunduh = MediaIoBaseDownload(fh, permintaan, chunksize=1024 * 1024)
                selesai = False
                while not selesai:
                    _, selesai = pengunduh.next_chunk()

            if file.get("md5Checksum") and md5_lokal(sementara) != file["md5Checksum"]:
                raise IOError("MD5 tidak cocok, file rusak saat diunduh")

            sementara.replace(tujuan)
            return True
        except (HttpError, OSError) as error:
            jeda = 2 ** percobaan
            log.warning("Gagal unduh %s (percobaan %d/%d): %s",
                        file["name"], percobaan, MAKS_PERCOBAAN, error)
            time.sleep(jeda)

    sementara.unlink(missing_ok=True)
    return False


def sinkron(service, folder_id, folder_tujuan):
    """Unduh file yang belum ada di laptop. Kembalikan (baru, dilewati, gagal)."""
    folder_tujuan.mkdir(parents=True, exist_ok=True)
    baru = dilewati = gagal = 0

    for file in daftar_file(service, folder_id):
        if file["mimeType"].startswith("application/vnd.google-apps"):
            # Google Docs/Sheets/folder tidak bisa diunduh langsung
            log.info("Dilewati (bukan file biasa): %s", file["name"])
            continue

        tujuan = folder_tujuan / file["name"]
        if sudah_ada(file, tujuan):
            dilewati += 1
            continue

        if unduh_satu(service, file, tujuan):
            baru += 1
            log.info("Terunduh: %s (%.0f KB)", file["name"], int(file.get("size", 0)) / 1024)
        else:
            gagal += 1
            log.error("Gagal mengunduh: %s", file["name"])

    log.info("Selesai: %d baru, %d sudah ada, %d gagal. Lokasi: %s",
             baru, dilewati, gagal, folder_tujuan)
    return baru, dilewati, gagal


# ============================================================
# 4. PROGRAM UTAMA
# ============================================================
def main():
    parser = argparse.ArgumentParser(description="Unduh foto dari Google Drive")
    parser.add_argument("--folder", default=config.NAMA_FOLDER_TUJUAN,
                        help="nama folder di Google Drive (default: %(default)s)")
    parser.add_argument("--tujuan", default=str(config.FOLDER_UNDUHAN),
                        help="folder tujuan di laptop")
    parser.add_argument("--interval", type=int, default=0,
                        help="cek file baru setiap N detik (0 = sekali saja)")
    args = parser.parse_args()

    atur_log()
    service = login_drive()
    try:
        folder_id = cari_folder(service, args.folder)
    except FileNotFoundError as error:
        log.error("%s", error)
        sys.exit(1)
    log.info("Folder sumber: %s (id=%s)", args.folder, folder_id)

    try:
        while True:
            try:
                sinkron(service, folder_id, Path(args.tujuan))
            except HttpError as error:
                log.error("Gagal menghubungi Google Drive: %s", error)
            if args.interval <= 0:
                break
            log.info("Cek berikutnya dalam %d detik. Ctrl+C untuk berhenti.", args.interval)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        log.info("Dihentikan dengan Ctrl+C")


if __name__ == "__main__":
    main()
```

### `requirements.txt`

```text
opencv-python
google-api-python-client
google-auth-httplib2
google-auth-oauthlib
```

### `.gitignore`

```text
foto/
*.log
__pycache__/
venv/
unduhan/
credentials.json
token.json
```

### Penjelasan Bagian Kode `unduh_drive.py`

| Bagian | Fungsi |
|---|---|
| `SCOPES = drive.readonly` | Izin hanya-baca. Scope `drive.file` tidak bisa dipakai karena foto diunggah oleh Google Drive for desktop, bukan oleh program ini. |
| `login_drive()` | Login OAuth 2.0. Pertama kali membuka browser, lalu menyimpan `token.json`. |
| `cari_folder()` | Mencari ID folder `Webcam-IoT`. Google Drive mengenali file lewat **ID**, bukan nama. |
| `daftar_file()` | Mengambil daftar file per halaman (*pagination*, 100 file per permintaan). |
| `sudah_ada()` + `md5_lokal()` | Membandingkan MD5 file lokal dengan MD5 di Drive. Jika sama, file dilewati. |
| `unduh_satu()` | Mengunduh per potongan 1 MB ke `.part`, memeriksa MD5, lalu mengganti nama. Mencoba ulang 3 kali jika gagal. |
| `sinkron()` | Satu putaran: daftar file → lewati yang sudah ada → unduh yang baru → ringkasan. |
| `main()` | Opsi `--folder`, `--tujuan`, `--interval`. Dengan `--interval`, program berulang sampai Ctrl+C. |

---

## 5. Cara Menjalankan

```bash
cd C:\Users\ASUS\Documents\semster7\IoT\webcam
python -m pip install -r requirements.txt

# Unduh sekali
python unduh_drive.py

# Pantau terus: cek foto baru setiap 5 menit
python unduh_drive.py --interval 300
```

Saat pertama dijalankan, browser akan terbuka:
1. Pilih akun Google-mu.
2. Jika muncul **"Google hasn't verified this app"**, klik **Continue**. Ini wajar untuk aplikasi Testing.
3. Izinkan akses **"See and download all your Google Drive files"**.
4. Kembali ke terminal: proses unduh dimulai.

### Uji Alur Lengkap (Kirim + Unduh)

Buka **dua jendela CMD** di folder `webcam`:

```
CMD 1:  python main.py                         ← ambil & kirim foto setiap 5 menit
CMD 2:  python unduh_drive.py --interval 300   ← unduh foto baru setiap 5 menit
```

### Contoh Output

```
[INFO] Folder sumber: Webcam-IoT (id=1AbC...)
[INFO] Terunduh: webcam_20261222_163000.jpg (84 KB)
[INFO] Terunduh: webcam_20261222_163500.jpg (86 KB)
[INFO] Selesai: 2 baru, 0 sudah ada, 0 gagal. Lokasi: ...\unduhan
```

Jika dijalankan lagi, file yang sudah ada dilewati:

```
[INFO] Selesai: 0 baru, 2 sudah ada, 0 gagal. Lokasi: ...\unduhan
```

---

## 6. Push ke GitHub

```bash
git status        # pastikan credentials.json & token.json TIDAK muncul
git add .
git commit -m "Tambah program unduh foto dari Google Drive"
git push
```

---

## 7. Pengujian

| No | Skenario | Cara | Hasil yang Diharapkan | ✔ |
|---|---|---|---|---|
| 1 | Login pertama | Jalankan tanpa `token.json` | Browser terbuka, `token.json` terbentuk | ☐ |
| 2 | Unduh semua | `python unduh_drive.py` | Semua foto Webcam-IoT ada di `unduhan\` | ☐ |
| 3 | Tidak unduh ulang | Jalankan lagi | Log `0 baru, N sudah ada` | ☐ |
| 4 | Foto baru | `python main.py --sekali`, tunggu tersinkron, lalu `python unduh_drive.py` | Log `1 baru` | ☐ |
| 5 | Alur lengkap | `main.py` dan `unduh_drive.py --interval 300` bersamaan | Setiap 5 menit foto baru ikut terunduh | ☐ |
| 6 | Folder salah | `python unduh_drive.py --folder TidakAda` | Log ERROR "Folder tidak ditemukan", program berhenti rapi | ☐ |

### Screenshot untuk Laporan

- [ ] Halaman Google Cloud: Google Drive API **Enabled**
- [ ] Terminal saat program mengunduh (log `Terunduh: ...`)
- [ ] Folder `unduhan\` di File Explorer berisi foto-foto
- [ ] Terminal saat dijalankan kedua kali (`0 baru, N sudah ada`)
- [ ] (Opsional) Dua jendela CMD: `main.py` dan `unduh_drive.py` berjalan bersamaan

---

## 8. Troubleshooting

| Masalah | Solusi |
|---|---|
| `credentials.json tidak ditemukan` | Ulangi langkah 3.5–3.6. Pastikan namanya bukan `credentials.json.json` (aktifkan *File name extensions* di Explorer). |
| `Error 403: access_denied` saat login | Emailmu belum ada di **Test users** (langkah 3.4). |
| `Folder 'Webcam-IoT' tidak ditemukan` | Akun yang dipakai login di browser berbeda dengan akun Google Drive for desktop. Hapus `token.json`, lalu login ulang dengan akun yang benar. |
| `Google Drive API has not been used in project` | Drive API belum di-*Enable* (langkah 3.3). |
| `invalid_grant` | Login kedaluwarsa (7 hari). Hapus `token.json`, lalu jalankan ulang. |
| `ModuleNotFoundError: googleapiclient` | `python -m pip install -r requirements.txt` |

---

## 9. Poin yang Mungkin Ditanya Dosen

1. **Kenapa kirim tanpa API, tapi unduh pakai API?** Mengirim cukup dengan menyalin ke folder sinkron. Untuk mengunduh dari cloud secara terprogram (cari folder, cek file yang sudah ada, pantau file baru), dibutuhkan API.
2. **OAuth 2.0**: program tidak pernah melihat password Google. Pengguna login di halaman Google, lalu program menerima **token** dengan izin terbatas (hanya-baca).
3. **MD5 checksum** memastikan file terunduh utuh dan mencegah unduhan ganda, sehingga kuota internet lebih hemat.
4. **Pagination**: API mengembalikan file per halaman. `nextPageToken` dipakai untuk mengambil halaman berikutnya.
5. **Menyalin, bukan memindahkan**: foto di Drive tetap ada sebagai cadangan di cloud.
