import shutil
import string
import sys
from pathlib import Path

import config

NAMA_MY_DRIVE = ("My Drive", "Drive Saya")


def _lokasi_kandidat():
    """Hasilkan lokasi umum folder Google Drive for desktop."""
    if sys.platform == "win32":
        for huruf in string.ascii_uppercase[3:]:
            yield Path(f"{huruf}:/")
    elif sys.platform == "darwin":
        cloud = Path.home() / "Library" / "CloudStorage"
        if cloud.is_dir():
            yield from sorted(cloud.glob("GoogleDrive-*"))
    yield Path.home()


def cari_my_drive() -> Path:
    """Cari folder My Drive milik Google Drive for desktop."""
    if config.LOKASI_MY_DRIVE:
        lokasi = Path(config.LOKASI_MY_DRIVE)
        if lokasi.is_dir():
            return lokasi
        raise FileNotFoundError(f"LOKASI_MY_DRIVE di config.py tidak ditemukan: {lokasi}")

    for dasar in _lokasi_kandidat():
        for nama in NAMA_MY_DRIVE:
            try:
                if (dasar / nama).is_dir():
                    return dasar / nama
            except OSError:
                continue

    raise FileNotFoundError(
        "Folder Google Drive tidak ditemukan. Pastikan Google Drive for desktop "
        "sudah terpasang dan login, atau isi LOKASI_MY_DRIVE di config.py."
    )


class PengirimDrive:
    """Menyalin foto ke folder sinkronisasi Google Drive for desktop."""

    def __init__(self):
        self.my_drive = cari_my_drive()
        self.folder_tujuan = self.my_drive / config.NAMA_FOLDER_TUJUAN

    def kirim(self, foto: Path) -> Path:
        """Salin file foto ke folder tujuan di Google Drive."""
        if not self.my_drive.is_dir():
            raise FileNotFoundError(f"Google Drive tidak tersedia: {self.my_drive}")

        self.folder_tujuan.mkdir(exist_ok=True)
        tujuan = self.folder_tujuan / foto.name
        shutil.copyfile(foto, tujuan)

        if tujuan.stat().st_size != foto.stat().st_size:
            raise OSError(f"Salinan tidak lengkap: {tujuan}")
        return tujuan
