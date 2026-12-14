import argparse
import logging
import sys
import time

import config
from drive_sync import PengirimDrive
from kamera import ambil_foto

log = logging.getLogger("webcam")


def atur_log():
    """Konfigurasi log ke file dan stdout."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(config.FILE_LOG, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def kirim_antrean(pengirim: PengirimDrive):
    """Kirim semua foto yang tertunda di folder antre."""
    for foto in sorted(config.FOLDER_ANTRE.glob("*.jpg")):
        try:
            hasil = pengirim.kirim(foto)
        except OSError as error:
            log.error("Gagal mengirim %s, dicoba lagi siklus berikutnya: %s", foto.name, error)
            break

        config.FOLDER_TERKIRIM.mkdir(parents=True, exist_ok=True)
        foto.replace(config.FOLDER_TERKIRIM / foto.name)
        log.info("Disalin ke folder Drive: %s", hasil)

    sisa = len(list(config.FOLDER_ANTRE.glob("*.jpg")))
    if sisa:
        log.warning("%d foto masih menunggu dikirim", sisa)


def satu_siklus(pengirim: PengirimDrive):
    """Jalankan satu siklus: ambil foto lalu kirim seluruh antrean."""
    try:
        foto = ambil_foto()
        log.info("Foto diambil: %s (%.0f KB)", foto.name, foto.stat().st_size / 1024)
    except Exception as error:
        log.error("Pengambilan foto gagal: %s", error)

    kirim_antrean(pengirim)


def main():
    """Titik masuk program utama."""
    parser = argparse.ArgumentParser(description="Foto webcam berkala ke Google Drive")
    parser.add_argument(
        "--interval",
        type=int,
        default=config.INTERVAL_DETIK,
        help="jeda antar foto dalam detik (default: %(default)s)",
    )
    parser.add_argument(
        "--sekali",
        action="store_true",
        help="ambil dan kirim satu foto saja, lalu keluar",
    )
    parser.add_argument(
        "--jumlah",
        type=int,
        default=0,
        help="berhenti setelah N foto (default 0 = terus berjalan)",
    )
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval minimal 1 detik")

    atur_log()
    config.FOLDER_ANTRE.mkdir(parents=True, exist_ok=True)

    try:
        pengirim = PengirimDrive()
    except FileNotFoundError as error:
        log.error("%s", error)
        sys.exit(1)

    log.info("Folder tujuan: %s", pengirim.folder_tujuan)

    batas = 1 if args.sekali else args.jumlah
    log.info("Program berjalan, interval %d detik. Tekan Ctrl+C untuk berhenti.", args.interval)

    jadwal = time.monotonic()
    siklus = 0
    try:
        while True:
            satu_siklus(pengirim)
            siklus += 1
            if batas and siklus >= batas:
                break

            # Hitung dari waktu awal agar durasi proses tidak menggeser jadwal
            jadwal += args.interval
            while jadwal <= time.monotonic():
                jadwal += args.interval
            time.sleep(max(0.0, jadwal - time.monotonic()))
    except KeyboardInterrupt:
        log.info("Dihentikan dengan Ctrl+C")

    log.info("Program selesai, %d siklus dijalankan.", siklus)


if __name__ == "__main__":
    main()
