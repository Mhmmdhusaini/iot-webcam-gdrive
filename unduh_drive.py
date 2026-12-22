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
